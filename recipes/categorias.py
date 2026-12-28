"""
Categorías de producto (pasillos del supermercado).

Sirven para agrupar la lista de la compra en el orden en que se recorre una
tienda, en vez de en el orden en que aparecen en las recetas.

El identificador se guarda en base de datos, así que no se debe cambiar; la
etiqueta es solo lo que se muestra. El orden de esta lista es el de la lista de
la compra.
"""

from .texto import palabras

CATEGORIAS = [
    ('VERDURA', 'Frutas y verduras'),
    ('PANADERIA', 'Panadería'),
    ('CARNE', 'Carnicería'),
    ('PESCADO', 'Pescadería'),
    ('LACTEOS', 'Lácteos y huevos'),
    ('DESPENSA', 'Despensa'),
    ('CONGELADOS', 'Congelados'),
    ('BEBIDAS', 'Bebidas'),
    ('OTROS', 'Otros'),
]

CATEGORIA_POR_DEFECTO = 'OTROS'

# Posición de cada categoría, para ordenar sin depender del orden alfabético.
ORDEN = {clave: posicion for posicion, (clave, _) in enumerate(CATEGORIAS)}


# Pistas para sugerir la categoría de un ingrediente nuevo. Es solo una ayuda
# para no dejarlo todo en "Otros": el usuario puede corregirla, y la corrección
# se guarda en el ingrediente para la próxima vez.
_PISTAS = {
    'VERDURA': (
        'lechuga', 'tomate', 'cebolla', 'ajo', 'patata', 'zanahoria', 'pimiento',
        'calabacin', 'calabacín', 'berenjena', 'brocoli', 'brócoli', 'espinaca',
        'champiñon', 'champiñón', 'seta', 'puerro', 'apio', 'pepino', 'manzana',
        'platano', 'plátano', 'naranja', 'limon', 'limón', 'fresa', 'pera', 'uva',
        'aguacate', 'melon', 'melón', 'sandia', 'sandía', 'kiwi', 'piña', 'mango',
        'judia verde', 'judía verde', 'guisante', 'col', 'coliflor', 'acelga', 'ajo',
        'rucula', 'canonigo', 'remolacha', 'nabo', 'calabaza', 'mandarina', 'melocoton',
    ),
    'CARNE': (
        'pollo', 'ternera', 'cerdo', 'cordero', 'pavo', 'jamon', 'jamón', 'chorizo',
        'conejo', 'hamburguesa', 'bacon', 'panceta', 'salchicha', 'lomo', 'carne', 'costilla', 'solomillo',
        'chuleta', 'longaniza', 'morcilla', 'fuet', 'salchichon', 'salchichón',
    ),
    'PESCADO': (
        'merluza', 'salmon', 'salmón', 'atun', 'atún', 'bacalao', 'gamba', 'langostino',
        'mejillon', 'mejillón', 'calamar', 'pulpo', 'sardina', 'boqueron', 'boquerón',
        'dorada', 'lubina', 'pescado', 'marisco', 'almeja', 'anchoa',
    ),
    'LACTEOS': (
        'leche', 'queso', 'yogur', 'nata', 'mantequilla', 'huevo', 'cuajada',
        'requeson', 'requesón', 'kefir', 'kéfir', 'mozzarella', 'parmesano',
    ),
    'PANADERIA': (
        'pan', 'baguette', 'chapata', 'bollo', 'croissant', 'tostada', 'pan molde',
        'masa', 'hojaldre', 'pizza',
    ),
    'CONGELADOS': ('helado', 'hielo'),
    'BEBIDAS': (
        'agua', 'vino', 'cerveza', 'refresco', 'zumo', 'cafe', 'café', 'te', 'té',
        'infusion', 'infusión', 'coca', 'gaseosa', 'sidra',
    ),
    'DESPENSA': (
        'arroz', 'pasta', 'espagueti', 'macarron', 'macarrón', 'harina', 'azucar',
        'azúcar', 'sal', 'aceite', 'vinagre', 'lenteja', 'garbanzo', 'alubia',
        'judia', 'judía', 'conserva', 'tomate frito', 'caldo', 'especia', 'pimienta',
        'oregano', 'orégano', 'comino', 'canela', 'levadura', 'chocolate', 'miel',
        'mermelada', 'galleta', 'cereal', 'fideo', 'cuscus', 'cuscús', 'quinoa',
        'avena', 'almendra', 'nuez', 'pasa', 'aceituna', 'mostaza', 'mayonesa',
        'ketchup', 'soja', 'curry', 'azafran', 'azafrán', 'laurel', 'perejil', 'pesto', 'pimenton', 'maiz',
        'tomate triturado', 'cacao', 'nuez moscada', 'pan rallado',
    ),
}


def _indice_de_pistas():
    """[(palabras de la pista, categoría)], calculado una sola vez."""
    return [
        (palabras(pista), clave)
        for clave, pistas in _PISTAS.items()
        for pista in pistas
    ]


_INDICE = _indice_de_pistas()


def sugerir_categoria(nombre):
    """
    Adivina el pasillo a partir del nombre. Ante la duda devuelve 'OTROS':
    más vale dejarlo sin clasificar que mandar el pollo a la frutería.

    Compara palabras enteras. Antes buscaba trozos de texto, y "chocolate"
    acababa en la verdura porque contiene "col".
    """
    escritas = palabras(nombre)
    if not escritas:
        return CATEGORIA_POR_DEFECTO

    if any(p.startswith('congelad') or p.startswith('ultracongelad') for p in escritas):
        return 'CONGELADOS'

    mejor = None
    for pista, categoria in _INDICE:
        if not pista or not all(p in escritas for p in pista):
            continue
        # Gana la pista más concreta ("tomate frito" sobre "tomate") y, a
        # igualdad, la que va antes: el caldo de pollo es un caldo.
        puntos = (len(pista), -escritas.index(pista[0]))
        if mejor is None or puntos > mejor[0]:
            mejor = (puntos, categoria)

    return mejor[1] if mejor else CATEGORIA_POR_DEFECTO
