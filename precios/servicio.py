"""
Lógica de precios, entre las vistas y el proveedor.

La búsqueda se hace siempre contra el catálogo guardado en nuestra base de
datos, no contra el supermercado. Así una lista de la compra no dispara treinta
peticiones a un servicio ajeno, y la aplicación sigue funcionando aunque ese
servicio esté caído.
"""

import logging

from django.db import transaction
from django.db.models import Q

from recipes.models import Ingredient
from .models import EquivalenciaIngrediente, Producto, Proveedor
from .proveedores import ErrorDeProveedor, obtener_proveedor

logger = logging.getLogger(__name__)


def buscar_productos(texto, proveedor=Proveedor.MERCADONA, limite=20):
    """Busca en el catálogo local por nombre o marca."""
    texto = (texto or '').strip()
    if not texto:
        return Producto.objects.none()

    return Producto.objects.filter(
        Q(nombre__icontains=texto) | Q(marca__icontains=texto),
        proveedor=proveedor,
    )[:limite]


def guardar_producto(datos):
    """Crea o actualiza un producto del catálogo a partir de los datos crudos."""
    return Producto.objects.update_or_create(
        proveedor=datos['proveedor'],
        id_externo=datos['id_externo'],
        defaults={
            'nombre': datos['nombre'],
            'marca': datos.get('marca') or '',
            'formato': datos.get('formato') or '',
            'precio': datos.get('precio'),
            'precio_referencia': datos.get('precio_referencia'),
            'unidad_referencia': datos.get('unidad_referencia') or '',
        },
    )


def sincronizar_catalogo(proveedor=Proveedor.MERCADONA, registrar=logger.info):
    """
    Vuelca el catálogo del supermercado a nuestra base de datos.

    Pensado para una tarea periódica (ver la orden actualizar_precios), no para
    ejecutarse durante una petición: recorre todas las categorías y tarda.
    """
    cliente = obtener_proveedor(proveedor)

    creados = actualizados = 0
    categorias = cliente.categorias()
    registrar(f"{len(categorias)} categorías que recorrer")

    for categoria in categorias:
        for subcategoria in categoria.get('categories') or [categoria]:
            try:
                productos = cliente.productos_de_categoria(subcategoria['id'])
            except ErrorDeProveedor as e:
                # Una categoría que falla no debe tirar la actualización entera.
                registrar(f"  aviso: {subcategoria.get('name')}: {e}")
                continue

            for datos in productos:
                _, creado = guardar_producto(datos)
                if creado:
                    creados += 1
                else:
                    actualizados += 1

            registrar(f"  {subcategoria.get('name')}: {len(productos)} productos")

    return {'creados': creados, 'actualizados': actualizados}


@transaction.atomic
def emparejar(ingrediente, producto):
    """
    Asocia un ingrediente con un producto, sustituyendo la asociación anterior
    del mismo proveedor si la hubiera.
    """
    EquivalenciaIngrediente.objects.filter(
        ingrediente=ingrediente, producto__proveedor=producto.proveedor
    ).delete()
    return EquivalenciaIngrediente.objects.create(ingrediente=ingrediente, producto=producto)


def productos_por_nombre(nombres, proveedor=Proveedor.MERCADONA):
    """
    {nombre en minúsculas: Producto} para una lista de nombres de ingrediente.

    Las líneas de la compra guardan el nombre como texto (para poder añadir a
    mano cosas que no son ingredientes), así que la equivalencia se busca por
    nombre en lugar de por clave ajena.
    """
    nombres_limpios = {n.strip().lower() for n in nombres if n}
    if not nombres_limpios:
        return {}

    equivalencias = (
        EquivalenciaIngrediente.objects
        .filter(producto__proveedor=proveedor)
        .select_related('producto', 'ingrediente')
    )

    resultado = {}
    for equivalencia in equivalencias:
        clave = equivalencia.ingrediente.name.strip().lower()
        if clave in nombres_limpios and clave not in resultado:
            resultado[clave] = equivalencia.producto

    return resultado


def ingredientes_por_nombre(nombres):
    """Ingredientes existentes que coinciden con esos nombres."""
    nombres_limpios = {n.strip().lower() for n in nombres if n}
    if not nombres_limpios:
        return {}

    encontrados = {}
    for ingrediente in Ingredient.objects.all().only('id', 'name'):
        clave = ingrediente.name.strip().lower()
        if clave in nombres_limpios and clave not in encontrados:
            encontrados[clave] = ingrediente
    return encontrados
