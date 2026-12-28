"""
Unidades de medida canónicas.

Espejo de meal_frontend/src/utils/unitConstants.js. La normalización tiene que
vivir también aquí porque la lista de la compra agrupa los ingredientes por
(nombre, unidad): si una receta antigua guardó "g" y otra "gramos", sin
normalizar salen como dos líneas distintas en la misma lista.
"""

UNITS = {
    'gramos': ('g', 'gr', 'grs', 'gramo'),
    'kilogramos': ('kg', 'kgs', 'kilo', 'kilos', 'kilogramo'),
    'mililitros': ('ml', 'mls', 'mililitro'),
    'litros': ('l', 'lt', 'litro'),
    'unidades': ('u', 'ud', 'uds', 'unds', 'unidad'),
    'cucharada': ('tbsp', 'cda', 'cda.', 'cdas', 'cucharadas'),
    'cucharadita': ('tsp', 'cdta', 'cdta.', 'cdtas', 'cucharaditas'),
    'pizca': ('pizcas',),
    'taza': ('cup', 'cups', 'tazas'),
    'al gusto': ('a gusto', 'c/s'),
}

DEFAULT_UNIT = 'gramos'

# Índice alias -> unidad canónica, construido una sola vez al importar.
_ALIAS_TO_UNIT = {}
for _canonical, _aliases in UNITS.items():
    _ALIAS_TO_UNIT[_canonical] = _canonical
    for _alias in _aliases:
        _ALIAS_TO_UNIT[_alias] = _canonical


def normalize_unit(unit):
    """
    Devuelve la unidad canónica. Si no se reconoce, se respeta lo que escribió
    el usuario (limpio de espacios) en vez de forzar un valor incorrecto.
    """
    if not unit:
        return DEFAULT_UNIT
    limpio = str(unit).strip().lower()
    return _ALIAS_TO_UNIT.get(limpio, limpio)


# --- Conversión a unidades de referencia ---
# Los catálogos de supermercado dan el precio por unidad de referencia
# ("6,90 €/kg"), así que para calcular cuánto cuestan 200 g hay que llevar la
# cantidad a esa misma unidad.

UNIDADES_DE_REFERENCIA = {
    'gramos': ('kg', 0.001),
    'kilogramos': ('kg', 1),
    'mililitros': ('l', 0.001),
    'litros': ('l', 1),
    'unidades': ('ud', 1),
}


def a_unidad_de_referencia(cantidad, unidad):
    """
    Devuelve (cantidad, unidad_de_referencia) o (None, None) si no se puede.

    Las medidas de cocina (cucharadas, pizcas, tazas) se quedan fuera a
    propósito: equivalen a pesos distintos según el ingrediente, y convertirlas
    a la ligera daría precios falsos.
    """
    equivalencia = UNIDADES_DE_REFERENCIA.get(normalize_unit(unidad))
    if equivalencia is None:
        return None, None

    referencia, factor = equivalencia
    return cantidad * factor, referencia
