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
from recipes.texto import CORTES, palabras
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
COMESTIBLE = (
    'Aceite', 'Agua', 'Aperitivos', 'Arroz', 'Azúcar', 'Bodega', 'Cacao', 'Carne', 'Cereales',
    'Charcutería', 'Congelados', 'Conservas', 'Fruta', 'Huevos', 'Marisco', 'Panadería',
    'Pizzas', 'Postres', 'Zumos',
)

# No distinguen un producto de otro, así que no hay que exigirlas.
_PRESCINDIBLES = {'fresco', 'fresca', 'natural', 'entero', 'entera', 'hacendado'}

# Versiones que casi nunca son lo que se busca, salvo que se pidan.
_ESPECIALES = {
    'spray', 'codorniz', 'sobre', 'infantil', 'light', 'macho',
    # Ya preparado: quien pide merluza no la quiere rebozada.
    'salsa', 'empanado', 'empanada', 'rebozado', 'rebozada', 'romana', 'relleno', 'rellena', 'ahumado', 'ahumada',
    'escabeche', 'adobado', 'adobada', 'marinado', 'marinada', 'cocido', 'cocida', 'microonda',
}

# El pescado que en una receta suele ser de lata. El resto, mejor fresco.
_DE_LATA = {'atun', 'bonito', 'melva', 'anchoa', 'berberecho', 'caballa', 'sardinilla'}

# Donde "cocido" es lo mismo: unos garbanzos cocidos son garbanzos. En lo demás
# no: nadie hace una tortilla con huevos cocidos.
_VALE_COCIDO = ('Arroz, legumbres y pasta > Legumbres', 'Charcutería')

# A partir de aquí el parecido es demasiado flojo como para proponerlo sin que
# nadie lo elija ("ternera" solo encontraría unos callos preparados).
UMBRAL_SUGERENCIA = 8

_Entrada = namedtuple('_Entrada', 'id nombre marca tipo subseccion ruta inicios envase')

# `sugeridos` recuerda lo ya resuelto: el recetario pregunta siempre por lo mismo.
_indice = {'version': None, 'entradas': [], 'sugeridos': {}}
_MAXIMO_SUGERIDOS = 5000
_cerrojo = Lock()


def _inicios(escritas):
    """Con qué letras empiezan, para descartar de un vistazo lo que no se parece."""
    return {p[:n] for p in escritas for n in (1, 2)}


def _entradas(proveedor=Proveedor.MERCADONA):
    """
    Índice en memoria del catálogo, que se rehace cuando el catálogo cambia.

    Trocear 3.500 nombres en cada petición costaría más que el resto de la
    respuesta junta.
    """
    datos = Producto.objects.filter(
        proveedor=proveedor, precio__isnull=False, retirado=False
    )
    version = tuple(datos.aggregate(n=Count('id'), m=Max('actualizado_en')).values())

    with _cerrojo:
        if _indice['version'] != version:
            entradas = []
            for id_, nombre, marca, tipo, ruta, envase in datos.values_list(
                'id', 'nombre', 'marca', 'tipo__nombre', 'tipo__ruta', 'envase'
            ):
                ruta = ruta or ''
                entradas.append(_Entrada(
                    id=id_,
                    nombre=palabras(nombre),
                    marca=palabras(marca),
                    tipo=set(palabras(tipo)),
                    subseccion=set(palabras(ruta.partition('>')[2])),
                    ruta=ruta,
                    inicios=_inicios(palabras(nombre)),
                    envase=palabras(envase),
                ))
            _indice.update(version=version, entradas=entradas, sugeridos={})
        return _indice['entradas']


def _distancia(pedidas, entrada, categoria):
    """Lo lejos que queda un producto de lo pedido, o None si no encaja."""
    nombre = entrada.nombre
    if not all(p in nombre for p in pedidas):
        return None
    # "Filete de salmón" empieza por el salmón, y "salsa pesto", por el pesto.
    while nombre[0] not in pedidas and (nombre[0] in CORTES or nombre[0] == 'salsa'):
        nombre = nombre[1:]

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
    if entrada.ruta and not entrada.ruta.startswith(COMESTIBLE):
        puntos += 0 if categoria == CATEGORIA_POR_DEFECTO else 8

    sobran = [p for p in nombre if p not in pedidas and p not in _PRESCINDIBLES]
    # El spray no lo dice el nombre, sino el envase.
    raros = _ESPECIALES.intersection(sobran + [p for p in entrada.envase if p not in pedidas])
    if entrada.ruta.startswith(_VALE_COCIDO):
        raros -= {'cocido', 'cocida'}
    puntos += 3 * len(raros)
    if categoria == 'PESCADO' and entrada.ruta.startswith('Conservas') and not _DE_LATA.intersection(pedidas):
        puntos += 3
    return puntos + 0.7 * min(len(sobran), 6)


def _exigibles(nombre):
    todas = palabras(nombre)
    return [p for p in todas if p not in _PRESCINDIBLES] or todas


def candidatos(nombre, categoria=None, cantidad=None, unidad='', limite=12, entradas=None):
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
    if entradas is None:
        entradas = _entradas()

    # Si no hay "arroz bomba" se ofrece arroz, pero como algo más lejano: vale
    # para elegirlo de una lista, no para proponerlo por las buenas.
    puntuados = []
    for sobrantes in range(len(pedidas)):
        buscadas = pedidas[:len(pedidas) - sobrantes]
        for entrada in entradas:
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
        compra = producto.compra_para(cantidad or 0, unidad, nombre)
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
    return sugerir_varios([(nombre, categoria, cantidad, unidad)])[0]


def sugerir_varios(pedidos):
    """
    Lo mismo para muchos de una vez: [(nombre, categoria, cantidad, unidad)].

    Solo se mira una vez si el catálogo ha cambiado, y lo que ya se resolvió no se
    vuelve a buscar. Un recetario de cien recetas pide unos quinientos.
    """
    entradas = _entradas()
    with _cerrojo:
        # Si entretanto ha cambiado el catálogo, lo de esta petición no se recuerda.
        recordados = _indice['sugeridos'] if _indice['entradas'] is entradas else {}
        if len(recordados) > _MAXIMO_SUGERIDOS:
            recordados.clear()

    resultado = []
    for nombre, categoria, cantidad, unidad in pedidos:
        pedido = (tuple(palabras(nombre)), categoria, round(cantidad or 0, 1), unidad)
        # Con un valor por defecto: None también es una respuesta, y otra petición
        # puede vaciarlo a mitad.
        producto = recordados.get(pedido, pedido)
        if producto is pedido:
            mejor = candidatos(nombre, categoria, cantidad, unidad, limite=1, entradas=entradas)
            producto = next((p for p, d in mejor if d < UMBRAL_SUGERENCIA), None)
            recordados[pedido] = producto
        resultado.append(producto)
    return resultado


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


# Hablan del envase, no de lo que lleva dentro.
_MEDIDAS_DE_TICKET = {'pack', 'gr', 'kg', 'ml', 'ud', 'g', 'l'}


def _se_parecen(del_ticket, del_nombre):
    """
    El ticket recorta las palabras largas ("MOLID", "ALBAHAC") y abrevia otras
    ("Q" por queso). Vale que una sea el principio de la otra.
    """
    if del_ticket == del_nombre:
        return 1
    corta, larga = sorted((del_ticket, del_nombre), key=len)
    if larga.startswith(corta):
        return 0.9 if len(corta) >= 4 else 0.4
    return 0


def parecido_de_ticket(texto, precio, a_peso=False):
    """
    El producto del catálogo al que se refiere una línea de ticket, o None.

    La descripción sola engaña ("ARROZ LARGO" son varios); el precio desempata,
    porque es el de la misma tienda. No tiene que coincidir: puede haber subido.
    """
    pedidas = [p for p in palabras(texto) if not p.isdigit() and p not in _MEDIDAS_DE_TICKET]
    if not pedidas:
        return None
    peso = {p: min(len(p), 7) for p in pedidas}
    maximo = sum(peso.values())

    puntuados = []
    empiezan = {p[:2] for p in pedidas}
    for entrada in _entradas():
        if not empiezan & entrada.inicios:
            continue
        puntos = sum(
            peso[p] * max(_se_parecen(p, n) for n in entrada.nombre) for p in pedidas
        ) / maximo
        if puntos >= 0.6:
            # Una infusión de cúrcuma no es cúrcuma, aunque lleve la palabra.
            if not any(_se_parecen(p, entrada.nombre[0]) for p in pedidas):
                puntos -= 0.15
            sobran = [n for n in entrada.nombre
                      if n not in _PRESCINDIBLES and not any(_se_parecen(p, n) for p in pedidas)]
            puntuados.append((puntos - 0.04 * min(len(sobran), 5), entrada.id))
    if not puntuados:
        return None
    puntuados.sort(reverse=True)

    productos = Producto.objects.select_related('tipo').in_bulk([i for _, i in puntuados[:60]])

    def nota(par):
        puntos, id_ = par
        producto = productos[id_]
        suyo = producto.precio_referencia if a_peso else producto.precio
        if suyo:
            diferencia = abs(float(suyo) - precio) / max(precio, 0.01)
            puntos += 0.3 if diferencia < 0.005 else 0.15 if diferencia < 0.12 else 0
            if diferencia > 1:
                puntos -= 0.3      # El doble o más: es otra cosa
        return puntos

    mejor = max((p for p in puntuados[:60] if p[1] in productos), key=nota)
    return productos[mejor[1]] if nota(mejor) >= 0.75 else None


def sirve_para(ingrediente, categoria, producto, nombre):
    """
    ¿Lo que se ha comprado es ese ingrediente? Los "garbanzos cocidos" valen para
    "garbanzos", pero el "tomate frito" no es "tomate".
    """
    pedidas = _exigibles(ingrediente)
    if not pedidas:
        return False
    if producto is None:
        comprado = [p for p in palabras(nombre) if not p.isdigit() and p not in _PRESCINDIBLES]
        return len(comprado) <= len(pedidas) + 1 and comprado[:len(pedidas)] == pedidas

    ruta = producto.tipo.ruta if producto.tipo_id else ''
    entrada = _Entrada(
        id=producto.id, nombre=palabras(producto.nombre), marca=[],
        tipo=set(palabras(producto.tipo.nombre)) if producto.tipo_id else set(),
        subseccion=set(palabras(ruta.partition('>')[2])), ruta=ruta, inicios=set(),
        envase=palabras(producto.envase),
    )
    distancia = _distancia(pedidas, entrada, categoria)
    return distancia is not None and distancia < 4


def categoria_por_catalogo(producto):
    """Pasillo de la lista al que corresponde la sección de un producto."""
    ruta = producto.tipo.ruta if producto.tipo_id else ''
    if ruta.startswith('Congelados'):
        return 'CONGELADOS'
    # La sección más concreta: el queso está en "Charcutería y quesos".
    encajan = [
        (len(seccion), categoria)
        for categoria, secciones in _SECCIONES.items()
        for seccion in secciones if ruta.startswith(seccion)
    ]
    # max() se queda con la primera de las más largas, en el orden de _SECCIONES.
    return max(encajan, key=lambda e: e[0])[1] if encajan else CATEGORIA_POR_DEFECTO


def donde_se_guarda(producto, pasillo):
    """
    Pasillo con el que apuntar en casa lo comprado. Un salmón congelado o en lata
    no hay que gastarlo en dos días, aunque en la receta sea pescado.
    """
    ruta = producto.tipo.ruta if producto.tipo_id else ''
    if ruta.startswith('Congelados'):
        return 'CONGELADOS'
    if ruta.startswith('Conservas'):
        return 'DESPENSA'
    return pasillo
