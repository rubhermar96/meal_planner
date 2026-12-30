"""
Lo que cuesta cocinar una receta.

No es lo que se paga al hacer la compra. En la caja se pagan envases enteros; aquí
se cuenta la parte que se gasta de cada uno, que es lo que sirve para comparar un
plato con otro.
"""

from collections import namedtuple

from recipes.medidas import SIN_CANTIDAD
from recipes.texto import clave
from recipes.units import normalize_unit
from .catalogo import sugerir_varios

# `linea` es el RecipeIngredient. `coste` es None si no se sabe el precio, y
# `cuenta` es falso para lo que no se tiene en cuenta: la sal al gusto o el agua.
Gasto = namedtuple('Gasto', 'linea producto sugerido coste cuenta')


def _cuenta(linea):
    return (
        linea.quantity > 0
        and normalize_unit(linea.unit) not in SIN_CANTIDAD
        and clave(linea.ingredient.name) != 'agua'       # Es la del grifo
    )


def elegir(pedidos, habituales):
    """
    [(producto, sugerido)] para [(nombre, categoria, cantidad, unidad)]: el que se
    compra habitualmente o, si no hay, el que más se parece del catálogo.
    """
    propios = [habituales.get(clave(p[0])) for p in pedidos]
    propuestos = iter(sugerir_varios([p for p, propio in zip(pedidos, propios) if propio is None]))
    resultado = []
    for propio in propios:
        producto = propio or next(propuestos)
        resultado.append((producto, producto is not None and propio is None))
    return resultado


def desglose(recetas, habituales):
    """{id de receta: [Gasto]} con las cantidades de la receta tal como está escrita."""
    lineas = [(r.id, linea, _cuenta(linea)) for r in recetas for linea in r.ingredients.all()]
    productos = iter(elegir([
        (linea.ingredient.name, linea.ingredient.category, linea.quantity, linea.unit)
        for _, linea, cuenta in lineas if cuenta
    ], habituales))

    resultado = {r.id: [] for r in recetas}
    for receta, linea, cuenta in lineas:
        producto, sugerido = next(productos) if cuenta else (None, False)
        coste = producto.coste_de_usar(linea.quantity, linea.unit, linea.ingredient.name) if producto else None
        resultado[receta].append(Gasto(linea, producto, sugerido, coste, cuenta))
    return resultado


def resumen(receta, gastos):
    """
    {'por_persona', 'sin_precio'} o None si no hay nada que contar.

    `por_persona` es None cuando se desconoce la mitad o más: decir que unos
    espaguetis al pesto cuestan 16 céntimos porque no se sabe el precio del pesto
    es peor que no decir nada.
    """
    cuentan = [g for g in gastos if g.cuenta]
    if not cuentan:
        return None
    sin_precio = [g.linea.ingredient.name for g in cuentan if g.coste is None]
    total = sum(g.coste for g in cuentan if g.coste is not None)
    se_sabe = len(sin_precio) * 2 < len(cuentan)
    return {
        'por_persona': round(total / max(receta.base_servings, 1), 2) if se_sabe else None,
        'sin_precio': sin_precio,
    }
