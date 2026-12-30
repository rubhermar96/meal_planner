"""
Lo que hay en casa.

La despensa anterior había que rellenarla a mano y nunca se gastaba, así que a
las dos semanas no servía. Esta se mantiene con lo que ya se hace en la
aplicación:

  - entra al tachar la compra o al leer el ticket (guardar),
  - sale al cocinar un plato (cocinar),
  - y de ahí salen las sugerencias (sugerencias).

Las cuentas son a ojo. Es mejor equivocarse en 50 gramos que pedirle a alguien
que pese las patatas.
"""

from collections import namedtuple
from datetime import date, timedelta

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from recipes.categorias import CATEGORIA_POR_DEFECTO, sugerir_categoria
from recipes.medidas import (
    AL_GUSTO, SIN_CANTIDAD, a_medida_base, convertir, duracion, es_basico,
)
from recipes.models import Meal
from recipes.texto import clave
from recipes.units import normalize_unit
from users.models import PlanningGroup
from .models import DailyPlan, PantryItem
from .tandas import raciones_a_cocinar, tandas_de

# Marca de "entró un básico" en ShoppingListItem.stored_unit.
BASICO = 'basico'

# Con cuántos días de margen se avisa de que algo hay que gastarlo.
MARGEN_PRONTO = 2

# Restos que no merece la pena recordar: 5 g de arroz o un cuarto de cebolla.
_RESTO = {'gramos': 10, 'mililitros': 10}

# Lo que pide el menú de un ingrediente. `extra` es lo que no se ha podido sumar.
Necesidad = namedtuple('Necesidad', 'nombre categoria cantidad unidad extra')


def bloquear(grupo):
    """
    Dentro de una transacción, hace que los demás cambios del grupo esperen.

    Empezar escribiendo funciona en todas las bases de datos; select_for_update
    no, porque SQLite lo ignora.
    """
    PlanningGroup.objects.filter(pk=grupo.pk).update(name=F('name'))


# --- Lo que pide el menú ---------------------------------------------------

def _texto(cantidad, unidad):
    numero = f'{round(cantidad, 2):g}'.replace('.', ',')
    corta = {'gramos': 'g', 'mililitros': 'ml'}.get(unidad)
    if corta:
        return f'{numero} {corta}'
    if unidad == 'unidades':
        unidad = 'unidad' if cantidad == 1 else 'unidades'
    elif cantidad > 1 and unidad[-1:] in 'aeo':
        unidad += 's'            # 2 cucharadas, 3 latas
    return f'{numero} {unidad}'


def _resumir(nombre, por_unidad):
    """
    (cantidad, unidad, extra) de lo que hace falta de un ingrediente.

    "100 g de cebolla" en una receta y "1 cebolla" en otra son 250 g. Lo que no
    hay forma de pasar a la misma medida se apunta aparte.
    """
    medibles = {u: c for u, c in por_unidad.items() if u not in SIN_CANTIDAD and c > 0}
    if not medibles:
        return 0, AL_GUSTO, ''

    orden = ('gramos', 'mililitros', 'unidades')
    principal, *resto = sorted(
        medibles, key=lambda u: (orden.index(u) if u in orden else len(orden), u)
    )
    total, aparte = medibles[principal], []
    for unidad in resto:
        convertida = convertir(nombre, medibles[unidad], unidad, principal)
        if convertida is None:
            aparte.append(_texto(medibles[unidad], unidad))
        else:
            total += convertida
    return round(total, 2), principal, ' y '.join(aparte)[:100]


def _sumar(raciones):
    """{clave: Necesidad} de varias recetas. `raciones`: [(receta, personas)]."""
    acumulado = {}
    for receta, personas in raciones:
        proporcion = personas / max(receta.base_servings, 1)
        for linea in receta.ingredients.all():
            ingrediente = linea.ingredient
            cantidad, unidad = a_medida_base(linea.quantity * proporcion, linea.unit)

            entrada = acumulado.setdefault(clave(ingrediente.name), {
                'nombre': ingrediente.name, 'categoria': CATEGORIA_POR_DEFECTO, 'por_unidad': {},
            })
            # Si a uno le falta el pasillo y a otro no, sirve el que lo tenga.
            if entrada['categoria'] == CATEGORIA_POR_DEFECTO:
                entrada['categoria'] = ingrediente.category
            entrada['por_unidad'][unidad] = entrada['por_unidad'].get(unidad, 0) + cantidad

    return {
        c: Necesidad(e['nombre'], e['categoria'], *_resumir(e['nombre'], e['por_unidad']))
        for c, e in acumulado.items()
    }


def necesidades(grupo, desde, hasta):
    """Todo lo que piden los platos sin cocinar de esos días. Las sobras, nada."""
    planes = list(
        DailyPlan.objects
        .filter(group=grupo, date__range=[desde, hasta], meal__isnull=False, cooked__isnull=True)
        .select_related('meal')
        .prefetch_related('meal__ingredients__ingredient')
    )
    tandas = tandas_de(planes)
    raciones = [(p.meal, raciones_a_cocinar(p, tandas)) for p in planes]
    return _sumar([(receta, personas) for receta, personas in raciones if personas])


# --- Entrar y salir --------------------------------------------------------

def guardar(grupo, nombre, cantidad, unidad, categoria='', comprado=None, gastar_antes=None):
    """
    Mete algo en el almacén, sumándolo a lo que hubiera.

    Devuelve (cantidad, unidad) tal como ha quedado apuntado, que es lo que hay
    que pasarle a sacar() para deshacerlo.
    """
    nombre = ' '.join(str(nombre).split())[:100]
    unidad = normalize_unit(unidad) if unidad else ''
    cantidad, unidad = a_medida_base(cantidad or 0, unidad) if unidad else (cantidad or 0, '')
    comprado = comprado or timezone.localdate()
    item = PantryItem.objects.filter(group=grupo, clave=clave(nombre)).first()

    if item is None:
        basico = es_basico(nombre)
        con_cantidad = not basico and cantidad > 0 and unidad not in SIN_CANTIDAD
        PantryItem.objects.create(
            group=grupo, name=nombre[:1].upper() + nombre[1:],
            category=categoria or sugerir_categoria(nombre),
            quantity=round(cantidad, 2) if con_cantidad else None,
            unit=unidad if con_cantidad else '',
            is_staple=basico, bought_on=None if basico else comprado, use_by=gastar_antes,
        )
        return (1, BASICO) if basico else (cantidad if con_cantidad else 0, unidad or AL_GUSTO)

    if item.is_staple:
        habia = item.available
        item.available = True
        item.save(update_fields=['available'])
        return (0 if habia else 2, BASICO)

    item.category = categoria or item.category   # Esta vez pudo ser congelado
    item.bought_on = comprado
    item.use_by = gastar_antes or None    # La fecha era la del paquete anterior
    if cantidad <= 0 or unidad in SIN_CANTIDAD:
        item.save()
        return 0, AL_GUSTO

    sumada = None
    if item.quantity is not None:
        sumada = convertir(nombre, cantidad, unidad, item.unit)
    if sumada is None:
        # No había cantidad, o no se puede comparar: vale lo último que ha entrado.
        item.quantity, item.unit, sumada = 0, unidad, cantidad
    item.quantity = round(item.quantity + sumada, 2)
    item.save()
    return round(sumada, 2), item.unit


def sacar(grupo, nombre, cantidad, unidad):
    """Deshace un guardar(), con lo que este devolvió."""
    item = PantryItem.objects.filter(group=grupo, clave=clave(nombre)).first()
    if item is None:
        return

    if unidad == BASICO:
        # 1: no constaba. 2: constaba como agotado. 0: ya había de antes.
        if cantidad == 1:
            item.delete()
        elif cantidad == 2:
            item.available = False
            item.save(update_fields=['available'])
        return

    if item.is_staple:
        return
    if item.quantity is None:
        item.delete()
        return
    quitar = convertir(nombre, cantidad, unidad, item.unit)
    if quitar is None:
        return
    if item.quantity - quitar <= _RESTO.get(item.unit, 0.05):
        item.delete()
    else:
        item.quantity = round(item.quantity - quitar, 2)
        item.save(update_fields=['quantity'])


@transaction.atomic
def cocinar(plan):
    """Descuenta del almacén lo que lleva un plato. No hace nada si ya está hecho."""
    if not plan.meal_id:
        return
    bloquear(plan.group)
    # Ya con el turno: puede haberlo marcado otra persona ahora mismo.
    plan.refresh_from_db(fields=['cooked', 'consumed'])
    if plan.cooked:
        return
    if plan.cooked is False:
        # Se había dicho que no, así que no contaba para su tanda.
        plan.cooked = None
        plan.save(update_fields=['cooked'])
    _gastar(plan)


def _gastar(plan):
    gastado = []
    personas = raciones_a_cocinar(plan, tandas_de([plan]))
    lleva = _sumar([(plan.meal, personas)]) if personas else {}
    en_casa = PantryItem.objects.filter(
        group=plan.group_id, clave__in=lleva, is_staple=False, quantity__isnull=False
    )
    for item in en_casa:
        pide = lleva[item.clave]
        usado = convertir(item.name, pide.cantidad, pide.unidad, item.unit)
        if not usado:
            continue
        queda = item.quantity - usado
        if queda <= _RESTO.get(item.unit, 0.3):
            usado = item.quantity
            item.delete()
        else:
            item.quantity = round(queda, 2)
            item.save(update_fields=['quantity'])
        gastado.append({
            'name': item.name, 'category': item.category,
            'quantity': round(usado, 2), 'unit': item.unit,
            'bought_on': item.bought_on and item.bought_on.isoformat(),
            'use_by': item.use_by and item.use_by.isoformat(),
        })

    plan.cooked, plan.consumed = True, gastado
    plan.save(update_fields=['cooked', 'consumed'])


@transaction.atomic
def descocinar(plan, cocinado=None):
    """
    Devuelve al almacén lo que gastó un plato y lo deja como `cocinado`: None es
    "aún no" y False "al final no se hizo".
    """
    bloquear(plan.group)
    plan.refresh_from_db(fields=['cooked', 'consumed'])
    for g in plan.consumed or []:
        fecha = g['bought_on'] and date.fromisoformat(g['bought_on'])
        gastar_antes = g['use_by'] and date.fromisoformat(g['use_by'])
        item = PantryItem.objects.filter(group=plan.group_id, clave=clave(g['name'])).first()
        if item is None:
            PantryItem.objects.create(
                group_id=plan.group_id, name=g['name'], category=g['category'], quantity=g['quantity'],
                unit=g['unit'], bought_on=fecha, use_by=gastar_antes,
            )
        elif item.quantity is not None and not item.is_staple:
            vuelve = convertir(g['name'], g['quantity'], g['unit'], item.unit)
            if vuelve is not None:
                item.quantity = round(item.quantity + vuelve, 2)
                item.save(update_fields=['quantity'])
    plan.cooked, plan.consumed = cocinado, []
    plan.save(update_fields=['cooked', 'consumed'])


def poner_al_dia(grupo):
    """
    Da por cocinado lo que estaba en el menú de los días pasados.

    Casi siempre es verdad, y nadie se acuerda de marcarlo. Cuando no lo es, se
    dice en el plato y los ingredientes vuelven.
    """
    pendientes = DailyPlan.objects.filter(
        group=grupo, date__lt=timezone.localdate(), cooked__isnull=True, meal__isnull=False
    )
    if not pendientes.exists():
        return
    with transaction.atomic():
        bloquear(grupo)
        # Otra vez, ya con el turno: pudo hacerlo otra petición mientras tanto.
        for plan in pendientes.select_related('meal', 'group').prefetch_related(
            'meal__ingredients__ingredient'
        ).order_by('date', 'id'):
            _gastar(plan)


# --- ¿Con esto llega? ------------------------------------------------------

class Existencias:
    """
    Copia en memoria del almacén, para echar cuentas sin tocarlo.

    Se le van reservando los platos ya planificados: el pollo del jueves no puede
    servir también para el viernes.
    """

    def __init__(self, items):
        self.items = {i.clave: i for i in items}
        self._queda = {i.clave: i.quantity for i in items}

    @classmethod
    def de(cls, grupo):
        return cls(PantryItem.objects.filter(group=grupo))

    def falta(self, clave_, pide):
        """Cuánto falta, en la unidad en que se pide. Cero si con lo que hay llega."""
        item = self.items.get(clave_)
        if item is None:
            return pide.cantidad or 1
        if item.is_staple:
            return 0 if item.available else pide.cantidad or 1

        queda = self._queda[clave_]
        if queda is None or not pide.cantidad:
            return 0          # Hay, aunque no se sepa cuánto
        if queda <= 0:
            return pide.cantidad
        disponible = convertir(item.name, queda, item.unit, pide.unidad)
        if disponible is None:
            return 0
        falta = pide.cantidad - disponible
        # Por un pellizco no se va a la tienda.
        return round(falta, 2) if falta > pide.cantidad * 0.05 else 0

    def reservar(self, pedidos):
        for clave_, pide in pedidos.items():
            queda = self._queda.get(clave_)
            if queda is None:
                continue
            usa = convertir(self.items[clave_].name, pide.cantidad, pide.unidad, self.items[clave_].unit)
            if usa:
                self._queda[clave_] = max(queda - usa, 0)

    def faltan(self, pedidos):
        """
        Nombres de lo que no hay para una receta.

        Lo que va "al gusto" y los básicos que nadie ha apuntado no cuentan: decir
        que falta sal porque no consta sería una lata.
        """
        return [
            pide.nombre for clave_, pide in pedidos.items()
            if pide.cantidad
            and not (clave_ not in self.items and es_basico(pide.nombre))
            and self.falta(clave_, pide)
        ]

    def quedan(self, clave_):
        queda = self._queda.get(clave_)
        return clave_ in self.items and (queda is None or queda > 0)


def gastar_antes_de(item):
    """Hasta cuándo conviene gastarlo, o None si aguanta."""
    if item.is_staple:
        return None
    if item.use_by:
        return item.use_by
    dias = duracion(item.name, item.category)
    return item.bought_on + timedelta(days=dias) if dias and item.bought_on else None


def corre_prisa(item, hoy=None):
    limite = gastar_antes_de(item)
    return limite is not None and limite <= (hoy or timezone.localdate()) + timedelta(days=MARGEN_PRONTO)


def recetas_del_grupo(grupo):
    return (
        Meal.objects.filter(user__in=grupo.members.all())
        .prefetch_related('ingredients__ingredient').order_by('id')
    )


def lo_que_lleva(receta, personas):
    return _sumar([(receta, personas)])


def sugerencias(grupo):
    """
    {id de receta: {'missing': [...], 'soon': [...]}} para las personas habituales.

    `missing` es lo que habría que comprar y `soon` lo que ayudaría a gastar. Con
    el almacén vacío no dice nada: faltaría todo en todas.
    """
    hoy = timezone.localdate()
    existencias = Existencias.de(grupo)
    if not existencias.items:
        return {}
    existencias.reservar(necesidades(grupo, hoy, hoy + timedelta(days=13)))
    prisa = {c for c, i in existencias.items.items() if corre_prisa(i, hoy) and existencias.quedan(c)}

    resultado = {}
    for receta in recetas_del_grupo(grupo):
        lleva = lo_que_lleva(receta, grupo.default_servings)
        if lleva:
            resultado[receta.id] = {
                'missing': existencias.faltan(lleva),
                'soon': [lleva[c].nombre for c in lleva if c in prisa],
            }
    return resultado
