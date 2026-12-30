"""
Calorías y nutrientes de las recetas.

Mercadona no publica estos valores, así que salen de dos sitios:

  1. El valor exacto del producto, si está en Open Food Facts (ver etiquetas.py).
  2. Si no, el de su tipo de alimento en la tabla Ciqual 2020 de la agencia
     francesa ANSES (datos/alimentos.csv). No distingue una marca de otra.

Es una estimación, y se dice. Sirve para saber si un plato tiene 400 o 900
kilocalorías, no para afinar una dieta: no sabe la sal que se echa a ojo ni cuánto
aceite se queda en la sartén.
"""

import csv
from collections import namedtuple
from functools import lru_cache
from pathlib import Path

from recipes.medidas import a_gramos
from recipes.texto import CORTES, palabras

VALORES = ('kcal', 'proteinas', 'hidratos', 'azucares', 'grasas', 'saturadas', 'fibra')

Alimento = namedtuple('Alimento', 'nombre palabras valores')
Aporte = namedtuple('Aporte', 'gramos valores exacto')

_FICHERO = Path(__file__).parent / 'datos' / 'alimentos.csv'


# Los 100 ml de aceite de una tortilla no se comen: se escurren. De ahí para arriba
# no se cuenta. Son dos cucharadas por persona, en gramos.
_ACEITE_POR_PERSONA = 2 * 15 * 0.92

# Lo que va detrás no lo lleva: "sin azúcares", "0% grasa".
_NIEGAN = {'sin', '0', 'menos'}


@lru_cache(maxsize=1)
def _tabla():
    """
    {palabra: [Alimento]} con los que llevan esa palabra.

    Los que vienen sin valores están para no confundirlos con otra cosa: un batido
    de fresa no son fresas, y es mejor decir que no se sabe.
    """
    indice = {}
    with _FICHERO.open(encoding='utf-8') as f:
        for fila in csv.DictReader(f, delimiter=';'):
            valores = {v: float(fila[v]) if fila[v] else None for v in VALORES}
            alimento = Alimento(fila['nombre'], frozenset(palabras(fila['nombre'])), valores)
            for palabra in alimento.palabras:
                indice.setdefault(palabra, []).append(alimento)
    return indice


@lru_cache(maxsize=4000)
def en_la_tabla(nombre):
    """
    El alimento de la tabla que más se ajusta a ese nombre, o None.

    Manda el que nombra lo primero que se lee: el "atún en aceite de oliva" es
    atún. Entre esos, el más concreto: "arroz integral" antes que "arroz".
    """
    todas = palabras(nombre)
    escritas = [p for antes, p in zip(['', *todas], todas) if antes not in _NIEGAN]
    utiles = [p for p in escritas if p not in CORTES] or escritas
    if not utiles:
        return None
    lleva, tabla = set(escritas), _tabla()

    posibles = [a for p in lleva for a in tabla.get(p, ()) if a.palabras <= lleva]
    if not posibles:
        return None
    mejor = max(posibles, key=lambda a: (
        utiles[0] in a.palabras, len(a.palabras), -min(escritas.index(p) for p in a.palabras), a.nombre,
    ))
    return mejor if mejor.valores['kcal'] is not None else None


def _de_que(linea, producto, exactos):
    """(valores por 100 g, si son los del producto) de un ingrediente, o (None, False)."""
    alimento = (producto and en_la_tabla(producto.nombre)) or en_la_tabla(linea.ingredient.name)
    exacto = producto and exactos.get(producto.id)
    if exacto:
        # La fibra es voluntaria en las etiquetas: si no viene, no es que no tenga.
        return {v: n if n is not None or alimento is None else alimento.valores[v] for v, n in exacto.items()}, True
    return (alimento.valores, False) if alimento else (None, False)


def aporte(gasto, exactos, raciones):
    """
    Lo que aporta una línea del desglose de coste.desglose(), con las cantidades de
    la receta. None si no se sabe qué es o cuánto pesa.
    """
    linea, producto = gasto.linea, gasto.producto
    valores, exacto = _de_que(linea, producto, exactos)
    if valores is None:
        return None
    gramos = a_gramos(linea.ingredient.name, linea.quantity, linea.unit)
    if gramos is None and producto is not None:
        # "1 pizza", "2 botes": lo que pese el envase.
        gramos = producto.gramos_de(linea.quantity, linea.unit, linea.ingredient.name)
    if gramos is None:
        return None
    if palabras(linea.ingredient.name)[:1] == ['aceite']:
        gramos = min(gramos, _ACEITE_POR_PERSONA * raciones)
    return Aporte(gramos, {v: None if n is None else n * gramos / 100 for v, n in valores.items()}, exacto)


def kcal_por_persona(receta, gastos, exactos):
    """
    Kilocalorías por persona, o None si se desconoce la mitad de los ingredientes o
    más. Es la misma regla que para el coste (ver coste.resumen).
    """
    raciones = max(receta.base_servings, 1)
    cuentan = [aporte(g, exactos, raciones) for g in gastos if g.cuenta]
    conocidos = [a for a in cuentan if a is not None]
    if not cuentan or (len(cuentan) - len(conocidos)) * 2 >= len(cuentan):
        return None
    return round(sum(a.valores['kcal'] for a in conocidos) / raciones)
