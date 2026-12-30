"""
Pasar de unas medidas de cocina a otras.

Las recetas piden "2 cebollas" y la tienda vende una malla de un kilo. Para saber
si con lo que hay en casa llega, hay que poder compararlas, aunque sea a ojo: las
cifras son aproximadas a propósito y sirven para decidir, no para pesar.
"""

from .texto import palabras
from .units import normalize_unit

AL_GUSTO = 'al gusto'

# De estas no se lleva la cuenta: basta con que haya.
SIN_CANTIDAD = {AL_GUSTO, 'pizca'}

# {unidad: (magnitud, cuánto)}. Gramos y mililitros se tratan como iguales.
_MAGNITUDES = {
    'gramos': ('peso', 1),
    'kilogramos': ('peso', 1000),
    'mililitros': ('peso', 1),
    'litros': ('peso', 1000),
    'cucharada': ('peso', 15),
    'cucharadita': ('peso', 5),
    'taza': ('peso', 240),
    'vaso': ('peso', 200),
    'diente': ('peso', 5),
    'loncha': ('peso', 20),
    'rebanada': ('peso', 30),
    'puñado': ('peso', 30),
    'manojo': ('peso', 100),
    'rama': ('peso', 10),
    'hoja': ('peso', 1),
    'unidades': ('piezas', 1),
    'lata': ('piezas', 1),
    'bote': ('piezas', 1),
    'paquete': ('piezas', 1),
    'sobre': ('piezas', 1),
}

# Lo que pesa una pieza, en gramos.
_PESO_DE_UNA = {
    'aguacate': 200, 'ajo': 5, 'alcachofa': 150, 'apio': 60, 'berenjena': 300, 'boniato': 250,
    'brocoli': 400, 'calabacin': 300, 'calabaza': 1000, 'cebolla': 150, 'cebolleta': 60,
    'champinon': 15, 'coliflor': 800, 'endibia': 120, 'huevo': 60, 'kiwi': 80, 'lechuga': 400,
    'lima': 70, 'limon': 120, 'mandarina': 80, 'mango': 300, 'manzana': 180, 'melocoton': 150,
    'naranja': 200, 'patata': 180, 'pechuga': 200, 'pepino': 250, 'pera': 170, 'pimiento': 180,
    'platano': 150, 'puerro': 150, 'tomate': 120, 'yogur': 125, 'zanahoria': 80,
    # "4 de bacon" son cuatro lonchas.
    'bacon': 20, 'jamon': 20, 'salchicha': 40, 'chorizo': 80, 'morcilla': 100,
}

# Se piden por envases: "2 botes de garbanzos" son dos botes, pesen lo que pesen.
ENVASES = {'lata', 'bote', 'paquete', 'sobre'}

# Lo que se come de una pieza: la cáscara y el hueso pesan, pero no alimentan.
_SE_APROVECHA = {
    'aguacate': 0.7, 'alcachofa': 0.4, 'cebolla': 0.9, 'cereza': 0.9, 'gamba': 0.6, 'huevo': 0.88, 'kiwi': 0.85,
    'langostino': 0.6, 'limon': 0.65, 'mandarina': 0.75, 'mango': 0.7, 'mejillon': 0.3, 'melon': 0.6, 'naranja': 0.73,
    'patata': 0.9, 'pina': 0.55, 'platano': 0.65, 'sandia': 0.55,
}

# Si ya viene así, se come todo.
_YA_LIMPIO = {'pelado', 'pelada', 'limpio', 'limpia', 'cocido', 'cocida', 'congelado', 'congelada', 'frito', 'frita'}

# Un litro de aceite no pesa un kilo.
_DENSIDAD = {'aceite': 0.92, 'miel': 1.4, 'nata': 1.0}

# Se compran de tarde en tarde y duran meses: interesa si hay o no, no cuánto.
_BASICOS = {
    'aceite', 'agua', 'azucar', 'bicarbonato', 'canela', 'clavo', 'comino', 'curcuma', 'curry',
    'especia', 'jengibre', 'laurel', 'levadura', 'nuez moscada', 'oregano', 'pimenton', 'pimienta',
    'romero', 'sal', 'tomillo', 'vinagre',
}

# Días que suele aguantar desde que se compra. Es una ayuda para no olvidarse de
# algo al fondo de la nevera, no una fecha de caducidad.
_DURACION_POR_PASILLO = {'PESCADO': 2, 'CARNE': 3, 'PANADERIA': 3, 'VERDURA': 7, 'LACTEOS': 14}
_DURACION = {
    'ajo': 60, 'boniato': 30, 'calabaza': 30, 'cebolla': 30, 'patata': 30,
    'limon': 21, 'naranja': 14, 'manzana': 21, 'zanahoria': 14,
    'huevo': 28, 'mantequilla': 60, 'queso': 21, 'leche': 60,
    'chorizo': 30, 'jamon': 10, 'bacon': 14, 'fuet': 30, 'salchichon': 30,
    'atun': 365, 'anchoa': 60, 'mejillon': 365, 'pan rallado': 180,
}


def _buscar(tabla, nombre):
    """
    Valor de la tabla para ese alimento.

    Se mira la primera palabra que figure, para que el "zumo de limón" no pese
    como un limón: solo valen las que encabezan el nombre.
    """
    escritas = palabras(nombre)
    for largo in (2, 1):
        valor = tabla.get(' '.join(escritas[:largo]))
        if valor is not None:
            return valor
    return None


def es_basico(nombre):
    escritas = palabras(nombre)
    return bool(escritas) and (escritas[0] in _BASICOS or ' '.join(escritas[:2]) in _BASICOS)


def duracion(nombre, pasillo):
    """Días que suele aguantar, o None si no es algo que se estropee pronto."""
    propia = _buscar(_DURACION, nombre)
    return propia if propia is not None else _DURACION_POR_PASILLO.get(pasillo)


def a_medida_base(cantidad, unidad):
    """Kilos a gramos, litros a mililitros y cucharadas a mililitros."""
    unidad = normalize_unit(unidad)
    if unidad in ('kilogramos',):
        return cantidad * 1000, 'gramos'
    if unidad in ('litros',):
        return cantidad * 1000, 'mililitros'
    return cantidad, unidad


def se_pesa(unidad):
    """Si esa unidad es de peso o volumen, y no de contar piezas."""
    return _MAGNITUDES.get(normalize_unit(unidad), ('',))[0] == 'peso'


def a_gramos(nombre, cantidad, unidad):
    """
    Los gramos que se comen de esa cantidad, o None si no hay forma de saberlo.

    Una lata o un paquete no se saben pesar aquí: depende del producto.
    """
    unidad = normalize_unit(unidad)
    if unidad in ENVASES:
        return None
    gramos = convertir(nombre, cantidad, unidad, 'gramos')
    if gramos is None:
        return None
    if unidad in ('mililitros', 'litros', 'cucharada', 'cucharadita', 'taza', 'vaso'):
        gramos *= _buscar(_DENSIDAD, nombre) or 1
    if _YA_LIMPIO.intersection(palabras(nombre)):
        return gramos
    return gramos * (_buscar(_SE_APROVECHA, nombre) or 1)


def convertir(nombre, cantidad, de, a):
    """Esa cantidad en otra unidad, o None si no hay forma razonable."""
    de, a = normalize_unit(de), normalize_unit(a)
    if de == a:
        return cantidad
    if de not in _MAGNITUDES or a not in _MAGNITUDES:
        return None

    magnitud, factor = _MAGNITUDES[de]
    otra, divisor = _MAGNITUDES[a]
    if magnitud != otra:
        pesa = _buscar(_PESO_DE_UNA, nombre)
        if pesa is None:
            return None
        factor = factor * pesa if magnitud == 'piezas' else factor / pesa
    return cantidad * factor / divisor
