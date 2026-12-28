"""
Búsqueda en el catálogo guardado: qué productos sirven para un ingrediente.

"Tomate" tiene que ofrecer tomates, no kétchup ni crema de tomate. Se compara
por palabras enteras (sin acentos ni plurales) y se puntúa lo lejos que queda
cada producto de lo que se ha pedido: cuanto menos, mejor.
"""

from collections import namedtuple
from threading import Lock

from django.db.models import Count, Max

from recipes.categorias import CATEGORIA_POR_DEFECTO
from recipes.texto import palabras
from .models import Producto, Proveedor

# De qué secciones del supermercado sale cada pasillo de la lista.
_SECCIONES = {
    'VERDURA': ('Fruta y verdura',),
    'CARNE': ('Carne', 'Charcutería'),
    'PESCADO': ('Marisco', 'Congelados > Pescado', 'Congelados > Marisco',
                'Conservas, caldos y cremas > Atún'),
    'LACTEOS': ('Huevos', 'Charcutería y quesos > Queso', 'Postres'),
    'DESPENSA': ('Aceite', 'Arroz', 'Azúcar', 'Conservas', 'Cacao', 'Cereales', 'Aperitivos',
                 'Panadería y pastelería > Harina'),
    'BEBIDAS': ('Agua', 'Bodega', 'Cacao', 'Zumos'),
    'PANADERIA': ('Panadería', 'Cereales'),
    'CONGELADOS': ('Congelados',),
}

# Lo que se come. El resto del catálogo (limpieza, higiene...) solo se propone
# si no hay ningún alimento que encaje: es el caso del papel de cocina.
_COMESTIBLE = (
    'Aceite', 'Agua', 'Aperitivos', 'Arroz', 'Azúcar', 'Bodega', 'Cacao', 'Carne', 'Cereales',
    'Charcutería', 'Congelados', 'Conservas', 'Fruta', 'Huevos', 'Marisco', 'Panadería',
    'Pizzas', 'Postres', 'Zumos',
)

# No distinguen un producto de otro, así que no hay que exigirlas.
_PRESCINDIBLES = {'fresco', 'fresca', 'natural', 'entero', 'entera', 'hacendado'}

# Versiones que casi nunca son lo que se busca, salvo que se pidan.
_ESPECIALES = {'spray', 'codorniz', 'sobre', 'infantil', 'light', 'macho'}

# A partir de aquí el parecido es demasiado flojo como para proponerlo sin que
# nadie lo elija ("ternera" solo encontraría unos callos preparados).
UMBRAL_SUGERENCIA = 8

_Entrada = namedtuple('_Entrada', 'id nombre marca tipo subseccion ruta')

_indice = {'version': None, 'entradas': []}
_cerrojo = Lock()


def _entradas(proveedor=Proveedor.MERCADONA):
    """
    Índice en memoria del catálogo, que se rehace cuando el catálogo cambia.

    Trocear 3.500 nombres en cada petición costaría más que el resto de la
    respuesta junta.
    """
    datos = Producto.objects.filter(proveedor=proveedor, precio__isnull=False)
    version = tuple(datos.aggregate(n=Count('id'), m=Max('actualizado_en')).values())

    with _cerrojo:
        if _indice['version'] != version:
            entradas = []
            for id_, nombre, marca, tipo, ruta in datos.values_list(
                'id', 'nombre', 'marca', 'tipo__nombre', 'tipo__ruta'
            ):
                ruta = ruta or ''
                entradas.append(_Entrada(
                    id=id_,
                    nombre=palabras(nombre),
                    marca=palabras(marca),
                    tipo=set(palabras(tipo)),
                    subseccion=set(palabras(ruta.partition('>')[2])),
                    ruta=ruta,
                ))
            _indice.update(version=version, entradas=entradas)
        return _indice['entradas']


def _distancia(pedidas, entrada, categoria):
    """Lo lejos que queda un producto de lo pedido, o None si no encaja."""
    nombre = entrada.nombre
    if not all(p in nombre for p in pedidas):
        return None

    puntos = 0
    if nombre[:len(pedidas)] != pedidas:
        puntos += 1 if nombre[0] in pedidas else 6

    if not set(pedidas) & entrada.tipo:
        puntos += 1 if set(pedidas) & entrada.subseccion else 3

    secciones = _SECCIONES.get(categoria)
    if secciones and not entrada.ruta.startswith(secciones):
        puntos += 4
    if entrada.ruta.startswith('Congelados') and categoria != 'CONGELADOS':
        puntos += 3
    if entrada.ruta and not entrada.ruta.startswith(_COMESTIBLE):
        puntos += 0 if categoria == CATEGORIA_POR_DEFECTO else 8

    sobran = [p for p in nombre if p not in pedidas and p not in _PRESCINDIBLES]
    puntos += 3 * len(_ESPECIALES.intersection(sobran))
    return puntos + 0.7 * min(len(sobran), 6)


def _exigibles(nombre):
    todas = palabras(nombre)
    return [p for p in todas if p not in _PRESCINDIBLES] or todas


def candidatos(nombre, categoria=None, cantidad=None, unidad='', limite=12):
    """
    [(Producto, distancia)] que sirven para ese ingrediente, el mejor primero.

    Entre los que encajan más o menos igual de bien se ordena por lo que cuesta
    comprar la cantidad que hace falta: el precio por kilo siempre premiaría la
    garrafa de cinco litros, aunque la receta pida una cucharada. El parecido
    sigue pesando, para no cambiar cebollas por cebolletas por ahorrar céntimos.
    """
    pedidas = _exigibles(nombre)
    if not pedidas:
        return []

    # Si no hay "arroz bomba" se ofrece arroz, pero como algo más lejano: vale
    # para elegirlo de una lista, no para proponerlo por las buenas.
    puntuados = []
    for sobrantes in range(len(pedidas)):
        buscadas = pedidas[:len(pedidas) - sobrantes]
        for entrada in _entradas():
            distancia = _distancia(buscadas, entrada, categoria)
            if distancia is not None:
                puntuados.append((distancia + sobrantes * UMBRAL_SUGERENCIA, entrada.id))
        if puntuados:
            break
    puntuados.sort()
    # Margen de sobra para que el orden por precio tenga entre qué elegir.
    puntuados = puntuados[:max(limite * 4, 40)]

    productos = Producto.objects.select_related('tipo').in_bulk([id_ for _, id_ in puntuados])
    encontrados = [(productos[id_], d) for d, id_ in puntuados if id_ in productos]

    def orden(par):
        producto, distancia = par
        compra = producto.compra_para(cantidad or 0, unidad)
        coste = compra.coste if compra else float('inf')
        return (distancia // 3, coste + 1.5 * distancia)

    return sorted(encontrados, key=orden)[:limite]


def tipo_de(nombre, categoria=None):
    """Identificador del tipo genérico ("Arroz") de ese ingrediente, o None."""
    for producto, _ in candidatos(nombre, categoria, limite=1):
        return producto.tipo_id
    return None


def sugerir(nombre, categoria=None, cantidad=None, unidad=''):
    """El producto más razonable, o None si ninguno se parece lo bastante."""
    for producto, distancia in candidatos(nombre, categoria, cantidad, unidad, limite=1):
        if distancia < UMBRAL_SUGERENCIA:
            return producto
    return None


def buscar(texto, limite=20):
    """
    Búsqueda libre: cada palabra escrita tiene que empezar alguna del nombre.
    Así "lech ent" encuentra la leche entera y los acentos dan igual.
    """
    pedidas = palabras(texto)
    if not pedidas:
        return Producto.objects.none()

    puntuados = []
    for entrada in _entradas():
        if all(any(p.startswith(q) for p in entrada.nombre + entrada.marca) for q in pedidas):
            empieza = bool(entrada.nombre) and entrada.nombre[0].startswith(pedidas[0])
            puntuados.append((not empieza, len(entrada.nombre), entrada.id))
    puntuados.sort()

    ids = [id_ for *_, id_ in puntuados[:limite]]
    productos = Producto.objects.select_related('tipo').in_bulk(ids)
    return [productos[i] for i in ids if i in productos]


def categoria_por_catalogo(producto):
    """Pasillo de la lista al que corresponde la sección de un producto."""
    ruta = producto.tipo.ruta if producto.tipo_id else ''
    for categoria, secciones in _SECCIONES.items():
        if ruta.startswith(secciones):
            return categoria
    return CATEGORIA_POR_DEFECTO
