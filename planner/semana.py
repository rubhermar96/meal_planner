"""Operaciones sobre una semana del menú: mover, repetir y completar."""

from collections import Counter
from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone

from . import almacen
from .models import DailyPlan

PRINCIPALES = ('LUNCH', 'DINNER')


def lunes_de(dia):
    return dia - timedelta(days=dia.weekday())


def _dias_por_delante(lunes):
    """Los días de esa semana que aún no han pasado: planificar ayer no sirve."""
    hoy = timezone.localdate()
    return [d for d in (lunes + timedelta(days=i) for i in range(7)) if d >= hoy]


@transaction.atomic
def mover(plan, dia, franja):
    """
    Lleva un plato a otro día o a otra comida.

    Si allí ya había algo se intercambian: mover la lasaña al martes no debería
    dejar el martes con dos comidas y el lunes sin ninguna.
    """
    if (plan.date, plan.meal_slot) == (dia, franja):
        return []

    desplazados = list(
        DailyPlan.objects.filter(group=plan.group_id, date=dia, meal_slot=franja).exclude(pk=plan.pk)
    )
    for movido in [plan, *desplazados]:
        # Ya no es el día en que se cocinó: se devuelve y se verá cuando toque.
        if movido.cooked is not None:
            almacen.descocinar(movido)
    for otro in desplazados:
        otro.date, otro.meal_slot = plan.date, plan.meal_slot
        otro.save(update_fields=['date', 'meal_slot'])

    plan.date, plan.meal_slot = dia, franja
    plan.save(update_fields=['date', 'meal_slot'])
    return desplazados


def repetir(plan):
    """Pone el mismo plato, a la misma hora, en los días libres de su semana."""
    lunes = lunes_de(plan.date)
    ocupados = set(
        DailyPlan.objects
        .filter(group=plan.group_id, meal_slot=plan.meal_slot,
                date__range=[lunes, lunes + timedelta(days=6)])
        .values_list('date', flat=True)
    )
    return DailyPlan.objects.bulk_create([
        DailyPlan(
            group_id=plan.group_id, date=dia, meal_slot=plan.meal_slot, meal_id=plan.meal_id,
            custom_name=plan.custom_name, is_eating_out=plan.is_eating_out,
            target_servings=plan.target_servings,
        )
        for dia in _dias_por_delante(lunes) if dia not in ocupados
    ])


def historial(grupo):
    """
    {id de receta: {'last': última fecha, 'slots': {franja: veces}}}

    Sirve para decir "hace 3 semanas" y para ofrecer primero, en cada comida, lo
    que se suele tomar a esa hora.
    """
    hoy = timezone.localdate()
    resumen = {}
    planes = (
        DailyPlan.objects
        .filter(group=grupo, meal__isnull=False)
        .values_list('meal_id', 'date', 'meal_slot')
    )
    for receta, dia, franja in planes:
        datos = resumen.setdefault(receta, {'last': None, 'slots': Counter()})
        datos['slots'][franja] += 1
        if dia <= hoy and (datos['last'] is None or dia > datos['last']):
            datos['last'] = dia
    return resumen


@transaction.atomic
def completar(grupo, lunes):
    """
    Rellena las comidas y cenas que faltan: primero con lo que hay en casa y,
    entre eso, con lo que hace más que no se come.

    Los desayunos y los extras se dejan: son más de costumbre que de variar, y
    para eso está repetir.
    """
    dias = _dias_por_delante(lunes)
    if not dias:
        return []

    planes = list(DailyPlan.objects.filter(
        group=grupo, date__range=[lunes, lunes + timedelta(days=6)]
    ))
    ocupados = {(p.date, p.meal_slot) for p in planes}
    veces = Counter(p.meal_id for p in planes if p.meal_id)
    por_dia = {(p.date, p.meal_id) for p in planes}

    pasado = historial(grupo)
    ultima = {receta: datos['last'] for receta, datos in pasado.items() if datos['last']}
    for plan in planes:
        if plan.meal_id:
            ultima[plan.meal_id] = max(plan.date, ultima.get(plan.meal_id, plan.date))

    def franjas(receta):
        return pasado.get(receta.id, {}).get('slots', {})

    # Lo que solo se ha tomado para desayunar o entre horas no es una cena.
    recetas = [
        r for r in almacen.recetas_del_grupo(grupo)
        if not franjas(r) or any(franjas(r).get(f) for f in PRINCIPALES)
    ]
    if not recetas:
        return []

    hoy = timezone.localdate()
    existencias = almacen.Existencias.de(grupo)
    existencias.reservar(almacen.necesidades(grupo, hoy, max(dias[-1], hoy + timedelta(days=6))))
    lleva = {r.id: almacen.lo_que_lleva(r, grupo.default_servings) for r in recetas}
    prisa = {c for c, i in existencias.items.items() if almacen.corre_prisa(i, hoy)}

    nuevos = []
    for dia in dias:
        for franja in PRINCIPALES:
            if (dia, franja) in ocupados:
                continue

            def orden(receta):
                usos, suyo = franjas(receta), lleva[receta.id]
                return (
                    (dia, receta.id) in por_dia,              # Nunca dos veces el mismo día
                    veces[receta.id],
                    not usos,                                 # Sin estrenar: podría ser un desayuno
                    not suyo or bool(existencias.faltan(suyo)),
                    not any(c in prisa and existencias.quedan(c) for c in suyo),
                    not usos.get(franja),                     # Mejor a su hora habitual
                    ultima.get(receta.id, date.min),
                )

            elegida = min(recetas, key=orden)
            veces[elegida.id] += 1
            ultima[elegida.id] = dia
            existencias.reservar(lleva[elegida.id])
            por_dia.add((dia, elegida.id))
            nuevos.append(DailyPlan(
                group=grupo, date=dia, meal_slot=franja, meal=elegida,
                target_servings=grupo.default_servings,
            ))

    return DailyPlan.objects.bulk_create(nuevos)
