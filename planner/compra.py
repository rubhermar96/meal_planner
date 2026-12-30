"""
La lista de la compra: lo que pide el menú menos lo que ya hay en casa.

La lista está siempre al día: se recalcula al abrirla. Por eso no se borra y se
vuelve a crear, sino que se ajusta línea a línea. Rehacerla de cero perdía el
producto elegido y lo que se había tachado.
"""

import hashlib
from collections import namedtuple
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from precios.catalogo import donde_se_guarda
from precios.coste import elegir
from precios.servicio import productos_habituales
from recipes.medidas import AL_GUSTO, es_basico
from recipes.models import Ingredient, RecipeIngredient
from recipes.texto import clave
from . import almacen, gastos
from .models import DailyPlan, Gasto, PantryItem, ShoppingList, ShoppingListItem
from .semana import lunes_de

# Producto que se comprará en una línea y por cuánto. `sugerido` es verdadero
# cuando no lo ha elegido nadie y es la aplicación la que lo propone.
Eleccion = namedtuple('Eleccion', 'producto compra sugerido')


def elegir_productos(items, grupo):
    """
    {id de línea: Eleccion} con el producto que le toca a cada una:
      1. el elegido para ESTA lista,
      2. el que el grupo compra habitualmente,
      3. el que más se parece del catálogo, marcado como sugerencia.
    """
    items = list(items)
    if not items:
        return {}

    sin_elegir = [i for i in items if i.producto_elegido is None]
    propuestos = dict(zip([i.id for i in sin_elegir], elegir(
        [(i.name, i.category, i.quantity, i.unit) for i in sin_elegir], productos_habituales(grupo),
    )))
    elecciones = {}
    for item in items:
        producto, sugerido = propuestos.get(item.id) or (item.producto_elegido, False)
        if producto is not None:
            elecciones[item.id] = Eleccion(
                producto, producto.compra_para(item.quantity, item.unit, item.name), sugerido
            )
    return elecciones


# --- De la lista al almacén ------------------------------------------------

@transaction.atomic
def comprar(item):
    """Lo tachado entra en casa: el envase entero, no solo lo que pide la receta."""
    if item.stored_unit:
        return
    grupo = item.shopping_list.group
    almacen.bloquear(grupo)

    cantidad, unidad, pasillo = item.quantity, item.unit, item.category
    eleccion = elegir_productos([item], grupo).get(item.id)
    if eleccion and eleccion.compra and not es_basico(item.name):
        cantidad, unidad = eleccion.producto.lo_que_trae(eleccion.compra.paquetes, item.unit)
        pasillo = donde_se_guarda(eleccion.producto, pasillo)
    _apuntar(item, almacen.guardar(grupo, item.name, cantidad, unidad, pasillo))
    if eleccion and eleccion.compra:
        gastos.al_comprar(item, eleccion.compra.coste)


@transaction.atomic
def ya_lo_tengo(item):
    """
    Se da por hecho que hay lo justo para el menú. Es prudente: si hubiera más,
    la próxima vez se vuelve a decir; si se supusiera un paquete entero, la
    lista dejaría de avisar cuando ya no quedara.
    """
    if item.stored_unit:
        return
    grupo = item.shopping_list.group
    almacen.bloquear(grupo)
    _apuntar(item, almacen.guardar(grupo, item.name, item.quantity, item.unit, item.category))


@transaction.atomic
def devolver(item, de_verdad_no_hay=False):
    """
    Deshace lo anterior. Con `de_verdad_no_hay` alguien ha mirado y no queda, así
    que si constaba de antes también se quita.
    """
    grupo = item.shopping_list.group
    almacen.bloquear(grupo)
    gastos.al_devolver(item)
    if item.stored_unit:
        almacen.sacar(grupo, item.name, item.stored_quantity, item.stored_unit)
        _apuntar(item, (0, ''))
    elif de_verdad_no_hay:
        en_casa = PantryItem.objects.filter(group=grupo, clave=clave(item.name)).first()
        if en_casa and en_casa.is_staple:
            en_casa.available = False
            en_casa.save(update_fields=['available'])
        elif en_casa:
            en_casa.delete()


def _apuntar(item, entrada):
    item.stored_quantity, item.stored_unit = entrada
    item.save(update_fields=['stored_quantity', 'stored_unit'])


@transaction.atomic
def cambiar_de_pasillo(item):
    """
    Corrige dónde está algo en la tienda, también para las próximas listas: el
    pasillo sale del ingrediente, y si no se cambiara ahí volvería al de antes.
    """
    grupo = item.shopping_list.group
    buscada = clave(item.name)
    iguales = [i.pk for i in Ingredient.objects.filter(user__in=grupo.members.all())
               if clave(i.name) == buscada]
    Ingredient.objects.filter(pk__in=iguales).update(category=item.category)
    PantryItem.objects.filter(group=grupo, clave=buscada).update(category=item.category)


# --- Enterarse de los cambios de otra persona ------------------------------

def _resumir(*consultas):
    return hashlib.sha256(repr([list(c) for c in consultas]).encode()).hexdigest()[:16]


def huella(grupo, desde, hasta):
    """
    Cambia si cambia algo de lo que sale la lista: ella misma, el menú, las recetas
    que lleva, lo que hay en casa o lo gastado.

    Quien tiene la lista abierta pregunta con ella cada pocos segundos. Se calcula
    mirando los datos, y no apuntando cada cambio en un contador, para que no haya
    un sitio más donde olvidarse de hacerlo.
    """
    hoy = timezone.localdate()
    # También lo de después: las sobras de la semana que viene se cocinan en esta.
    planes = list(
        DailyPlan.objects.filter(group=grupo, date__gte=min(hoy, desde)).order_by('id')
        .values_list('id', 'date', 'meal_slot', 'meal', 'meal__base_servings', 'target_servings', 'cooked', 'batch')
    )
    return _resumir(
        [hoy],
        ShoppingListItem.objects
        .filter(shopping_list__group=grupo, shopping_list__start_date=desde, shopping_list__end_date=hasta)
        .order_by('id').values_list(
            'id', 'name', 'quantity', 'unit', 'extra_quantity', 'is_purchased', 'purchased_by', 'at_home',
            'category', 'producto_elegido'),
        planes,
        # Al editar una receta sus ingredientes se crean de nuevo, con otro id.
        RecipeIngredient.objects.filter(meal__in={p[3] for p in planes if p[3]}).order_by('id').values_list('id'),
        PantryItem.objects.filter(group=grupo).order_by('id').values_list('id', 'clave', 'quantity', 'unit', 'available'),
        Gasto.objects.filter(group=grupo, week=lunes_de(desde)).order_by('id').values_list('id', 'amount', 'item', 'cubierto_por'),
    )


def huella_publica(lista):
    """Lo mismo para quien solo tiene el enlace, que no ve más que las líneas."""
    return _resumir(lista.items.filter(at_home=False).order_by('id').values_list(
        'id', 'name', 'quantity', 'unit', 'extra_quantity', 'is_purchased', 'category', 'producto_elegido'))


# --- Poner la lista al día -------------------------------------------------

def _ajustar(item, pide, falta):
    """Deja la línea como toca. Devuelve si ha cambiado algo."""
    vuelve = False
    if item.is_purchased:
        # stored_unit vacío: se tachó antes de que hubiera almacén. Se respeta.
        if not falta or not item.stored_unit:
            return False
        # Se compró y aun así no llega (se ha añadido otro plato): hay que volver.
        gastos.al_volver_a_pedir(item)
        vuelve = True
        item.is_purchased, item.purchased_by = False, None
        item.stored_quantity, item.stored_unit = 0, ''

    nuevo = {
        'name': pide.nombre,
        # Si hay una parte en casa, en la lista va solo lo que falta.
        'quantity': falta if falta and pide.cantidad else pide.cantidad,
        'unit': pide.unidad,
        'extra_quantity': pide.extra,
        'category': pide.categoria,
        'at_home': not falta,
        'is_purchased': item.is_purchased,
    }
    if not nuevo['at_home'] and item.at_home:
        item.stored_quantity, item.stored_unit = 0, ''
    if item.pk and not vuelve and all(getattr(item, k) == v for k, v in nuevo.items()):
        return False
    for k, v in nuevo.items():
        setattr(item, k, v)
    return True


@transaction.atomic
def sincronizar_lista(grupo, desde, hasta):
    """
    La lista de esos días, puesta al día con el menú y con lo que hay en casa.

    Se respeta lo que ha decidido la gente: lo tachado, el producto elegido y lo
    añadido a mano. Las semanas pasadas se dejan como quedaron.
    """
    almacen.bloquear(grupo)
    hoy = timezone.localdate()
    # Antes de nada: si alguien cambia algo a partir de aquí, tiene que notarse.
    al_empezar = huella(grupo, desde, hasta)

    lista = (
        ShoppingList.objects
        .filter(group=grupo, start_date=desde, end_date=hasta)
        .order_by('-created_at')
        .first()
    )
    if lista is None:
        lista = ShoppingList.objects.create(group=grupo, start_date=desde, end_date=hasta)
    lista.huella = al_empezar
    if hasta < hoy:
        return lista

    almacen.poner_al_dia(grupo)
    existencias = almacen.Existencias.de(grupo)
    if desde > hoy:
        # Lo que se va a gastar antes de que llegue esa semana no cuenta para ella.
        existencias.reservar(almacen.necesidades(grupo, hoy, desde - timedelta(days=1)))

    pedidos = almacen.necesidades(grupo, max(desde, hoy), hasta)
    if desde <= hoy:
        # Un básico que se ha acabado hay que comprarlo aunque no lo pida nadie.
        for c, en_casa in existencias.items.items():
            if en_casa.is_staple and not en_casa.available:
                pedidos.setdefault(c, almacen.Necesidad(en_casa.name, en_casa.category, 0, AL_GUSTO, ''))

    for item in lista.items.filter(is_custom=False):
        # pop y no get: si quedara una línea repetida de antes, la segunda sobra.
        pide = pedidos.get(clave(item.name))
        if pide is None:
            # Lo comprado se queda: es lo que se ha comprado, aunque ya esté comido.
            if not item.is_purchased:
                item.delete()
            continue
        pedidos.pop(clave(item.name))
        if _ajustar(item, pide, existencias.falta(clave(item.name), pide)):
            item.save()

    nuevos = []
    for c, pide in pedidos.items():
        item = ShoppingListItem(shopping_list=lista)
        _ajustar(item, pide, existencias.falta(c, pide))
        nuevos.append(item)
    ShoppingListItem.objects.bulk_create(nuevos)

    return lista
