"""
Leer lo que llega en una petición sin fiarse de que tenga buena pinta.

Django lanza un error interno si se filtra por ?group=x o por una fecha mal
escrita. Aquí se comprueba antes, para contestar qué es lo que está mal.
"""

from datetime import date

from rest_framework.exceptions import ValidationError

from users.models import PlanningGroup

# Un entero más grande no cabe en la base de datos.
_MAXIMO = 2 ** 63 - 1


def entero(datos, campo, obligatorio=False):
    """El número de ese campo, None si no viene, o un 400."""
    valor = datos.get(campo)
    if valor in (None, '') and not obligatorio:
        return None
    try:
        if isinstance(valor, bool):
            raise ValueError
        numero = int(valor)
        if not 0 <= numero <= _MAXIMO:
            raise ValueError
        return numero
    except (TypeError, ValueError):
        raise ValidationError({campo: ["Tiene que ser un número."]})


def fecha(datos, campo, obligatorio=True):
    """La fecha de ese campo, None si no viene y no hace falta, o un 400."""
    valor = datos.get(campo)
    if valor in (None, '') and not obligatorio:
        return None
    try:
        dia = date.fromisoformat(valor)
        # Con margen para sumar y restar semanas sin salirse del calendario.
        if not 2000 <= dia.year <= 2100:
            raise ValueError
        return dia
    except (TypeError, ValueError):
        raise ValidationError({"error": f"Indica {campo} con formato AAAA-MM-DD."})


def grupo_de(request, datos):
    """El grupo indicado, si quien pregunta es miembro; si no, un 400."""
    grupo = PlanningGroup.objects.filter(pk=entero(datos, 'group'), members=request.user).first()
    if grupo is None:
        raise ValidationError({"group": ["Selecciona un grupo al que pertenezcas."]})
    return grupo
