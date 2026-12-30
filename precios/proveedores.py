"""
De dónde salen los precios.

Aviso importante sobre esto: Mercadona no publica una API para terceros. Lo que
se usa aquí es el mismo servicio JSON que alimenta su tienda online, que está
sin documentar y puede cambiar o dejar de responder sin previo aviso. Además, su
robots.txt pide que los programas automáticos no entren en /api, así que conviene
usarlo poco: para uso personal y sin programarlo. Por eso:

  - todo lo que se obtiene se guarda en nuestra base de datos (ver Producto),
  - los fallos no rompen nada: la aplicación sigue funcionando sin precios,
  - las peticiones llevan un tiempo máximo corto y no se reintentan en bucle.

Para añadir otra cadena basta con escribir otra clase con los mismos dos
métodos y registrarla en PROVEEDORES.
"""

import logging

import requests

from .models import Proveedor

logger = logging.getLogger(__name__)

TIEMPO_MAXIMO = 8  # segundos


class ErrorDeProveedor(Exception):
    """El catálogo del supermercado no ha respondido o ha respondido raro."""


class ProveedorBase:
    clave = None
    nombre = None

    def buscar(self, texto):
        """Devuelve una lista de dicts con los datos de Producto."""
        raise NotImplementedError

    def obtener(self, id_externo):
        """Datos actualizados de un producto concreto, o None si ya no existe."""
        raise NotImplementedError


class ProveedorMercadona(ProveedorBase):
    clave = Proveedor.MERCADONA
    nombre = 'Mercadona'

    BUSQUEDA = 'https://7uzjkl1dj0-dsn.algolia.net/1/indexes/products_prod_{almacen}_es/query'
    DETALLE = 'https://tienda.mercadona.es/api/products/{id}/'

    # El catálogo se sirve por almacén. Se puede cambiar por entorno si algún
    # día importa la disponibilidad por zona.
    ALMACEN = 'mad1'

    def __init__(self, almacen=None):
        self.almacen = almacen or self.ALMACEN

    # -- Búsqueda --------------------------------------------------------
    def buscar(self, texto):
        """
        Busca por nombre dentro del catálogo.

        Se resuelve recorriendo el catálogo cacheado en nuestra base de datos y,
        si no hay nada, pidiéndolo al supermercado. Ver ServicioDePrecios.
        """
        raise NotImplementedError(
            "La búsqueda se hace sobre el catálogo local; ver ServicioDePrecios.buscar"
        )

    # -- Detalle ---------------------------------------------------------
    def obtener(self, id_externo):
        url = self.DETALLE.format(id=id_externo)
        datos = self._pedir(url, params={'lang': 'es', 'wh': self.almacen})
        if datos is None:
            return None
        return self._traducir(datos)

    def codigo_de_barras(self, id_externo):
        """Solo viene en la ficha de cada producto. None si ya no existe o no lo da."""
        datos = self._pedir(self.DETALLE.format(id=id_externo), params={'lang': 'es', 'wh': self.almacen})
        return str((datos or {}).get('ean') or '') or None

    def categorias(self):
        """Árbol de categorías: es el punto de entrada para volcar el catálogo."""
        datos = self._pedir('https://tienda.mercadona.es/api/categories/',
                            params={'lang': 'es', 'wh': self.almacen})
        return (datos or {}).get('results', [])

    def productos_de_categoria(self, id_categoria):
        """
        Productos de una subcategoría, con el tipo al que pertenece cada uno.

        Los productos cuelgan del tercer nivel del árbol ("Arroz"), no de la
        subcategoría madre, y ese tercer nivel es justo el tipo genérico.
        """
        datos = self._pedir(f'https://tienda.mercadona.es/api/categories/{id_categoria}/',
                            params={'lang': 'es', 'wh': self.almacen})
        if not datos:
            return []

        traducidos = []

        # Algunas subcategorías cuelgan los productos directamente.
        for producto in datos.get('products') or []:
            traducidos.append(self._traducir(producto, tipo=datos))

        for tipo in datos.get('categories') or []:
            for producto in tipo.get('products') or []:
                traducidos.append(self._traducir(producto, tipo=tipo))

        return traducidos

    # -- Interno ---------------------------------------------------------
    def _pedir(self, url, params=None):
        try:
            respuesta = requests.get(
                url,
                params=params,
                timeout=TIEMPO_MAXIMO,
                headers={'User-Agent': 'MealPlanner/1.0 (uso personal)'},
            )
        except requests.RequestException as e:
            logger.warning("Mercadona no responde (%s): %s", url, e)
            raise ErrorDeProveedor("El catálogo de Mercadona no responde ahora mismo") from e

        if respuesta.status_code == 404:
            return None

        if respuesta.status_code != 200:
            logger.warning("Mercadona devolvió %s en %s", respuesta.status_code, url)
            raise ErrorDeProveedor("El catálogo de Mercadona ha devuelto una respuesta inesperada")

        try:
            return respuesta.json()
        except ValueError as e:
            raise ErrorDeProveedor("El catálogo de Mercadona ha devuelto algo que no es JSON") from e

    @staticmethod
    def _traducir(producto, tipo=None):
        """Del formato de Mercadona al nuestro."""
        precios = producto.get('price_instructions') or {}

        def numero(valor):
            try:
                return float(valor)
            except (TypeError, ValueError):
                return None

        def entero(valor):
            try:
                return int(valor)
            except (TypeError, ValueError):
                return None

        datos = {
            'proveedor': Proveedor.MERCADONA,
            'id_externo': str(producto.get('id')),
            'nombre': producto.get('display_name') or '',
            # La marca solo viene en la ficha individual; del listado no llega.
            'marca': producto.get('brand') or '',
            'formato': precios.get('unit_name') or '',
            'envase': producto.get('packaging') or '',
            'tamano': numero(precios.get('unit_size')),
            'es_pack': bool(precios.get('is_pack')),
            'unidades_pack': entero(precios.get('total_units')),
            'miniatura': producto.get('thumbnail') or '',
            'url_ficha': producto.get('share_url') or '',
            'precio': numero(precios.get('unit_price')),
            'precio_referencia': numero(precios.get('bulk_price')),
            'unidad_referencia': (precios.get('reference_format') or '').lower(),
            'precio_anterior': numero(precios.get('previous_unit_price')),
            'precio_bajado': bool(precios.get('price_decreased')),
        }

        if tipo is not None:
            datos['tipo'] = {
                'id_externo': str(tipo.get('id')),
                'nombre': tipo.get('name') or '',
            }

        return datos


PROVEEDORES = {
    Proveedor.MERCADONA: ProveedorMercadona,
}


def obtener_proveedor(clave=Proveedor.MERCADONA):
    clase = PROVEEDORES.get(clave)
    if clase is None:
        raise ErrorDeProveedor(f"No hay ningún proveedor de precios llamado {clave}")
    return clase()

