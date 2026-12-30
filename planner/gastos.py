"""
Lo que se lleva gastado cada semana en la compra.

Va aparte de la lista porque la lista cambia: si se añade un plato, algo ya
comprado vuelve a hacer falta, y los precios del catálogo se actualizan. Lo que ya
se ha pagado no cambia por eso.

Cada gasto tiene tres orígenes posibles, de menos a más fiable: lo que se tacha en
la lista (a precio de catálogo), lo que alguien apunta y un ticket. Cuando llega
uno mejor, los peores quedan `cubiertos` y dejan de contar, pero no se borran: si
se quita el bueno, vuelven.
"""

from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from .models import Gasto
from .semana import lunes_de

# Cuántas semanas pasadas se enseñan.
SEMANAS_ANTERIORES = 8


def _vigentes(grupo):
    return Gasto.objects.filter(group=grupo, cubierto_por__isnull=True)


def al_comprar(item, coste):
    """
    Apunta lo que cuesta algo recién tachado. Cuenta para la semana de la lista, no
    para la del día: mucha gente compra el sábado lo del lunes.
    """
    if coste is None:
        return
    Gasto.objects.create(
        group=item.shopping_list.group, origen=Gasto.LISTA, item=item, concepto=item.name,
        amount=Decimal(str(coste)), date=timezone.localdate(),
        week=lunes_de(item.shopping_list.start_date),
    )


def al_devolver(item):
    """Se destacha: no se había comprado."""
    item.gastos.all().delete()


def al_volver_a_pedir(item):
    """Se compró, pero ahora hace falta más. Lo pagado se queda, suelto de la línea."""
    item.gastos.update(item=None)


def pagado_por_linea(items):
    """{id de línea: euros} de lo tachado. Cero si lo cubre un ticket."""
    return {
        fila['item']: float(fila['total'])
        for fila in Gasto.objects.filter(item__in=items, cubierto_por__isnull=True)
        .values('item').annotate(total=Sum('amount'))
    }


def fuera_de_la_lista(lista):
    """Lo gastado esa semana que no corresponde a nada que siga tachado en la lista."""
    total = (
        _vigentes(lista.group).filter(week=lunes_de(lista.start_date))
        .exclude(item__shopping_list=lista, item__is_purchased=True)
        .aggregate(total=Sum('amount'))['total']
    )
    return float(total or 0)


@transaction.atomic
def apuntar(grupo, semana, cantidad, concepto='', sustituye=False):
    """
    Apunta un gasto a mano. Con `sustituye` es lo que se ha pagado de verdad por lo
    tachado hasta ahora, así que ocupa su lugar.
    """
    gasto = Gasto.objects.create(
        group=grupo, origen=Gasto.MANUAL, amount=cantidad, concepto=concepto or 'Compra', week=semana,
        date=min(timezone.localdate(), semana + timedelta(days=6)),
    )
    if sustituye:
        _vigentes(grupo).filter(week=semana, origen=Gasto.LISTA).update(cubierto_por=gasto)
    return gasto


def al_leer_ticket(ticket, items, semana):
    """
    El ticket manda sobre lo que se tachó ese mismo día, aunque no se haya
    reconocido alguna línea, y sobre lo que se apuntó como pagado.
    """
    gasto = Gasto.objects.create(
        group=ticket.group, origen=Gasto.TICKET, amount=ticket.total, concepto='Ticket de Mercadona',
        date=ticket.date, week=semana,
    )
    del_mismo_dia = Q(date=ticket.date) & (Q(origen=Gasto.LISTA) | Q(cubre__isnull=False))
    cubiertos = set(
        _vigentes(ticket.group).exclude(pk=gasto.pk).exclude(origen=Gasto.TICKET)
        .filter(del_mismo_dia | Q(item__in=items)).values_list('pk', flat=True)
    )
    Gasto.objects.filter(pk__in=cubiertos).update(cubierto_por=gasto)


def de_la_semana(grupo, semana):
    """Los gastos de una semana y el total de las anteriores."""
    suyos = _vigentes(grupo).filter(week=semana)
    tachado = suyos.filter(origen=Gasto.LISTA).aggregate(total=Sum('amount'), productos=Count('id'))
    anteriores = (
        _vigentes(grupo).filter(week__lt=semana).values('week')
        .annotate(total=Sum('amount')).order_by('-week')[:SEMANAS_ANTERIORES]
    )
    return {
        'tachado': {'total': float(tachado['total'] or 0), 'productos': tachado['productos']},
        'apuntados': [
            {'id': g.id, 'date': g.date, 'concepto': g.concepto, 'amount': float(g.amount),
             'se_puede_quitar': g.origen == Gasto.MANUAL, 'sustituye': g.cuantos > 0}
            for g in suyos.exclude(origen=Gasto.LISTA)
            .annotate(cuantos=Count('cubre')).order_by('date', 'id')
        ],
        'anteriores': [{'week': a['week'], 'total': float(a['total'])} for a in anteriores],
    }
