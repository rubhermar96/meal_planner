"""
El valor nutricional exacto de un producto, si alguien lo ha subido.

Open Food Facts es una base abierta (licencia ODbL) que rellenan voluntarios a
partir de las etiquetas. Se busca por el código de barras, que Mercadona solo da en
la ficha de cada producto: son dos consultas por producto, así que se hace una vez,
solo para los que se usan en alguna receta, y se guarda también si no está.
"""

import logging
from datetime import timedelta

import requests
from django.utils import timezone

from recipes.texto import palabras
from .models import EtiquetaNutricional
from .proveedores import ErrorDeProveedor, obtener_proveedor

logger = logging.getLogger(__name__)

URL = 'https://world.openfoodfacts.org/api/v2/product/{ean}.json'
# Piden que cada programa se identifique.
CABECERAS = {'User-Agent': 'MealPlanner/1.0 (uso personal)'}
TIEMPO_MAXIMO = 8

# Cuándo volver a mirar un producto: los que faltan se van añadiendo.
CADUCA = timedelta(days=180)
# De una vez, para que una receta muy larga no tenga a nadie esperando.
MAXIMO_POR_VEZ = 15

_CAMPOS = {
    'kcal': 'energy-kcal_100g', 'proteinas': 'proteins_100g', 'hidratos': 'carbohydrates_100g',
    'azucares': 'sugars_100g', 'grasas': 'fat_100g', 'saturadas': 'saturated-fat_100g', 'fibra': 'fiber_100g',
}
_DE_LA_CASA = {'mercadona', 'hacendado'}


def _valores(datos):
    """
    Los valores por 100 g, o None si no son creíbles.

    Los escribe gente: hay calorías en kilojulios y comas mal puestas. Si las
    calorías no salen de sumar los nutrientes, es mejor la tabla.
    """
    nutrientes = datos.get('nutriments') or {}
    valores = {}
    for nuestro, suyo in _CAMPOS.items():
        try:
            valores[nuestro] = round(float(nutrientes[suyo]), 2)
        except (KeyError, TypeError, ValueError):
            valores[nuestro] = None

    basicos = [valores[v] for v in ('kcal', 'proteinas', 'hidratos', 'grasas')]
    if None in basicos or any(v is not None and v < 0 for v in valores.values()):
        return None
    kcal, proteinas, hidratos, grasas = basicos
    if kcal > 900 or proteinas + hidratos + grasas > 105:
        return None
    calculadas = 4 * proteinas + 4 * hidratos + 9 * grasas + 2 * (valores['fibra'] or 0)
    return valores if abs(calculadas - kcal) <= max(15, kcal * 0.2) else None


def _es_el_mismo(producto, ean, datos):
    """
    ¿Es de verdad ese producto? Los códigos que empiezan por 2 son internos de cada
    tienda, y otra cadena puede usar el mismo para otra cosa.
    """
    suyas = set(palabras(datos.get('product_name')))
    if not suyas & set(palabras(producto.nombre)) - _DE_LA_CASA:
        return False
    return not ean.startswith('2') or bool(_DE_LA_CASA & (suyas | set(palabras(datos.get('brands')))))


def _pedir(ean):
    try:
        respuesta = requests.get(
            URL.format(ean=ean), headers=CABECERAS, timeout=TIEMPO_MAXIMO,
            params={'fields': 'product_name,brands,nutriments'},
        )
        if respuesta.status_code == 404:
            return {}
        respuesta.raise_for_status()
        return respuesta.json().get('product') or {}
    except (requests.RequestException, ValueError) as e:
        raise ErrorDeProveedor("Open Food Facts no responde ahora mismo") from e


def sin_mirar(productos):
    """Los que no se han buscado nunca, o hace mucho."""
    recientes = set(
        EtiquetaNutricional.objects
        .filter(producto__in=[p.id for p in productos], consultada__gte=timezone.now() - CADUCA)
        .values_list('producto', flat=True)
    )
    return [p for p in {p.id: p for p in productos}.values() if p.id not in recientes]


def buscar(productos):
    """
    Busca y guarda los valores de los que falten. Devuelve cuántos se han encontrado.

    Si algún servicio no responde se deja para otra vez: no saberlo hoy no quiere
    decir que no esté.
    """
    encontrados = 0
    for producto in sin_mirar(productos)[:MAXIMO_POR_VEZ]:
        try:
            ean = obtener_proveedor(producto.proveedor).codigo_de_barras(producto.id_externo)
            datos = _pedir(ean) if ean else {}
        except ErrorDeProveedor as e:
            logger.warning("Sin valores de %s: %s", producto, e)
            break
        valores = _valores(datos) if datos and _es_el_mismo(producto, ean, datos) else None
        EtiquetaNutricional.objects.update_or_create(
            producto=producto, defaults={'ean': ean or '', 'valores': valores, 'consultada': timezone.now()})
        encontrados += valores is not None
    return encontrados


def exactos(productos):
    """{id de producto: valores por 100 g} de los que se tienen."""
    return dict(
        EtiquetaNutricional.objects
        .filter(producto__in={p.id for p in productos}, valores__isnull=False)
        .values_list('producto', 'valores')
    )
