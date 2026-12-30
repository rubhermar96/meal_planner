"""
Cocinar una vez y comer varias.

Los platos de una misma tanda (DailyPlan.batch) se cocinan juntos el primer día.
Los demás son sobras: se comen, pero ni se compran ni gastan nada más.

Cuál se cocina no se guarda, se calcula. Así, si el primero se mueve, se quita o al
final no se hizo, pasa a cocinarse el siguiente sin tener que retocar nada, y al
deshacerlo todo vuelve a como estaba.
"""

from .models import DailyPlan

_ORDEN = {franja: i for i, (franja, _) in enumerate(DailyPlan.SLOT_CHOICES)}


def momento(dia, franja):
    """Para saber qué va antes: el día y, dentro de él, la comida."""
    return dia, _ORDEN[franja]


class Tanda:
    def __init__(self, platos):
        # Lo que al final no se hizo no da sobras ni las es.
        self.platos = sorted(
            (p for p in platos if p.cooked is not False), key=lambda p: (*momento(p.date, p.meal_slot), p.id))
        # Si uno ya ha gastado los ingredientes es ese, aunque luego se ponga otro
        # delante: no se cocina dos veces.
        self.cocina = next((p for p in self.platos if p.consumed), self.platos[0] if self.platos else None)
        self.sobras = [p for p in self.platos if p is not self.cocina]
        self.raciones = sum(p.target_servings for p in self.platos)


def tandas_de(planes):
    """{batch: Tanda} de esos platos, contando con los que caigan en otra semana."""
    con_tanda = [p for p in planes if p.batch]
    if not con_tanda:
        return {}
    grupos = {}
    for plato in DailyPlan.objects.filter(
        batch__in={p.batch for p in con_tanda}, group__in={p.group_id for p in con_tanda},
    ):
        grupos.setdefault(plato.batch, []).append(plato)
    return {batch: Tanda(platos) for batch, platos in grupos.items()}


def de_que_sobra(plan, tandas):
    """El plato que se cocinó, si este son sus sobras."""
    tanda = tandas.get(plan.batch)
    return tanda.cocina if tanda and any(p.pk == plan.pk for p in tanda.sobras) else None


def raciones_a_cocinar(plan, tandas):
    """Para cuántos se cocina ese día: cero si son sobras."""
    if de_que_sobra(plan, tandas):
        return 0
    tanda = tandas.get(plan.batch)
    if tanda and tanda.cocina and tanda.cocina.pk == plan.pk:
        return tanda.raciones
    return plan.target_servings
