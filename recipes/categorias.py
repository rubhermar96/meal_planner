"""
Categorías de producto (pasillos del supermercado).

Sirven para agrupar la lista de la compra en el orden en que se recorre una
tienda, en vez de en el orden en que aparecen en las recetas.

El identificador se guarda en base de datos, así que no se debe cambiar; la
etiqueta es solo lo que se muestra. El orden de esta lista es el de la lista de
la compra.
"""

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
        'judia verde', 'judía verde', 'guisante', 'col', 'coliflor', 'acelga',
    ),
    'CARNE': (
        'pollo', 'ternera', 'cerdo', 'cordero', 'pavo', 'jamon', 'jamón', 'chorizo',
        'bacon', 'panceta', 'salchicha', 'lomo', 'carne', 'costilla', 'solomillo',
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
        'pan', 'baguette', 'chapata', 'bollo', 'croissant', 'tostada', 'molde',
        'pan rallado', 'masa', 'hojaldre', 'pizza',
    ),
    'CONGELADOS': ('congelad', 'helado', 'hielo'),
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
        'ketchup', 'soja', 'curry', 'azafran', 'azafrán', 'laurel', 'perejil',
    ),
}


def sugerir_categoria(nombre):
    """
    Adivina el pasillo a partir del nombre. Ante la duda devuelve 'OTROS':
    más vale dejarlo sin clasificar que mandar el pollo a la frutería.
    """
    if not nombre:
        return CATEGORIA_POR_DEFECTO

    texto = str(nombre).strip().lower()

    # Se recorre en el orden de CATEGORIAS para que el resultado sea estable.
    for clave, _ in CATEGORIAS:
        for pista in _PISTAS.get(clave, ()):
            if pista in texto:
                return clave

    return CATEGORIA_POR_DEFECTO
