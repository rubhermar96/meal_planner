"""
La lista de la compra, calculada a partir del menú.

La lista está siempre al día: se recalcula al abrirla. Por eso no se borra y se
vuelve a crear, sino que se ajusta línea a línea. Rehacerla de cero perdía el
producto elegido y lo que se había marcado como "ya lo tengo".
"""

from collections import namedtuple

from django.db import transaction
from django.db.models import F

from precios.catalogo import sugerir
from precios.servicio import productos_habituales
from recipes.categorias import CATEGORIA_POR_DEFECTO
from recipes.texto import clave
from recipes.units import normalize_unit
from users.models import PlanningGroup
from .models import DailyPlan, ShoppingList, ShoppingListItem

Linea = namedtuple('Linea', 'nombre cantidad unidad extra categoria')

# Producto que se comprará en una línea y por cuánto. `sugerido` es verdadero
# cuando no lo ha elegido nadie y es la aplicación la que lo propone.
Eleccion = namedtuple('Eleccion', 'producto compra sugerido')

AL_GUSTO = 'al gusto'

# Se suman todas en gramos y mililitros: medio kilo y 200 gramos de arroz eran
# dos líneas distintas en la misma lista.
_BASE = {'kilogramos': ('gramos', 1000), 'litros': ('mililitros', 1000)}

# Con estas basta saber que hace falta; no aportan una cantidad que sumar.
_SIN_CANTIDAD = {AL_GUSTO, 'pizca'}

_ABREVIATURA = {'gramos': 'g', 'mililitros': 'ml'}


def _texto(cantidad, unidad):
    numero = f'{round(cantidad, 2):g}'.replace('.', ',')
    if unidad in _ABREVIATURA:
        return f'{numero} {_ABREVIATURA[unidad]}'
    if unidad == 'unidades':
        unidad = 'unidad' if cantidad == 1 else 'unidades'
    elif cantidad > 1 and unidad[-1:] in 'aeo':
        unidad += 's'            # 2 cucharadas, 3 dientes
    return f'{numero} {unidad}'


def _resumir(por_unidad):
    """
    (cantidad, unidad, extra) de lo que hace falta de un ingrediente.

    Manda lo que se pueda pesar o medir; lo demás se apunta aparte.
    """
    medibles = {u: c for u, c in por_unidad.items() if u not in _SIN_CANTIDAD and c > 0}
    if not medibles:
        return 0, AL_GUSTO, ''

    orden = ('gramos', 'mililitros', 'unidades')
    unidades = sorted(medibles, key=lambda u: (orden.index(u) if u in orden else len(orden), u))
    principal, *resto = unidades
    extra = ' y '.join(_texto(medibles[u], u) for u in resto)
    return round(medibles[principal], 2), principal, extra[:100]


def calcular_lineas(grupo, desde, hasta):
    """{clave: Linea} con todo lo que piden las recetas de esos días."""
    planes = (
        DailyPlan.objects
        .filter(group=grupo, date__range=[desde, hasta], is_eating_out=False, meal__isnull=False)
        .select_related('meal')
        .prefetch_related('meal__ingredients__ingredient')
    )

    acumulado = {}
    for plan in planes:
        proporcion = plan.target_servings / max(plan.meal.base_servings, 1)

        for ingrediente_de_receta in plan.meal.ingredients.all():
            ingrediente = ingrediente_de_receta.ingredient
            unidad = normalize_unit(ingrediente_de_receta.unit)
            unidad, factor = _BASE.get(unidad, (unidad, 1))

            entrada = acumulado.setdefault(
                clave(ingrediente.name), {'nombre': ingrediente.name, 'categoria': None, 'por_unidad': {}}
            )
            # Si a uno le falta el pasillo y a otro no, sirve el que lo tenga.
            if entrada['categoria'] in (None, CATEGORIA_POR_DEFECTO):
                entrada['categoria'] = ingrediente.category
            entrada['por_unidad'][unidad] = (
                entrada['por_unidad'].get(unidad, 0)
                + ingrediente_de_receta.quantity * factor * proporcion
            )

    return {
        c: Linea(e['nombre'], *_resumir(e['por_unidad']), e['categoria'])
        for c, e in acumulado.items()
    }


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

    habituales = productos_habituales(grupo)
    elecciones = {}
    for item in items:
        producto, sugerido = item.producto_elegido, False
        if producto is None:
            producto = habituales.get(clave(item.name))
        if producto is None:
            producto = sugerir(item.name, item.category, item.quantity, item.unit)
            sugerido = producto is not None

        if producto is not None:
            elecciones[item.id] = Eleccion(
                producto, producto.compra_para(item.quantity, item.unit), sugerido
            )
    return elecciones


def _hace_falta_mas(item, linea, habituales):
    """
    ¿Hay que volver a la tienda por algo que ya estaba comprado?

    Solo si con lo comprado no llega: añadir 100 g de arroz a la semana no
    destacha el paquete de un kilo.
    """
    if item.unit != linea.unidad:
        return False   # No son comparables: se respeta lo que marcó la persona

    producto = item.producto_elegido or habituales.get(clave(item.name)) or sugerir(
        item.name, item.category, item.quantity, item.unit
    )
    if producto is not None:
        antes = producto.compra_para(item.quantity, item.unit)
        ahora = producto.compra_para(linea.cantidad, linea.unidad)
        if antes and ahora:
            return ahora.paquetes > antes.paquetes

    return linea.cantidad > item.quantity + 0.01


@transaction.atomic
def sincronizar_lista(grupo, desde, hasta):
    """
    La lista de esos días, puesta al día con el menú.

    Se respeta lo que ha decidido la gente: lo tachado, lo que ya hay en casa,
    el producto elegido y lo añadido a mano.
    """
    # Empezar escribiendo hace que dos personas que abren la lista a la vez pasen
    # de una en una; si no, cada una crearía la suya. select_for_update no sirve:
    # SQLite lo ignora.
    PlanningGroup.objects.filter(pk=grupo.pk).update(name=F('name'))

    lista = (
        ShoppingList.objects
        .filter(group=grupo, start_date=desde, end_date=hasta)
        .order_by('-created_at')
        .first()
    )
    if lista is None:
        lista = ShoppingList.objects.create(group=grupo, start_date=desde, end_date=hasta)

    lineas = calcular_lineas(grupo, desde, hasta)
    habituales = productos_habituales(grupo)

    for item in lista.items.filter(is_custom=False).select_related('producto_elegido__tipo'):
        # pop y no get: si quedara una línea repetida de antes, la segunda sobra.
        linea = lineas.pop(clave(item.name), None)
        if linea is None:
            item.delete()
            continue

        actual = Linea(item.name, item.quantity, item.unit, item.extra_quantity, item.category)
        if actual == linea:
            continue   # Lo normal: se abre la lista sin haber tocado el menú

        if item.is_purchased and _hace_falta_mas(item, linea, habituales):
            item.is_purchased = False
        item.name, item.quantity, item.unit, item.extra_quantity, item.category = linea
        item.save()

    ShoppingListItem.objects.bulk_create([
        ShoppingListItem(
            shopping_list=lista,
            name=linea.nombre,
            quantity=linea.cantidad,
            unit=linea.unidad,
            extra_quantity=linea.extra,
            category=linea.categoria,
        )
        for linea in lineas.values()
    ])

    return lista
