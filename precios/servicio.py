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
from django.utils import timezone

from recipes.models import Ingredient
from recipes.texto import clave
from .catalogo import tipo_de
from .models import EquivalenciaIngrediente, Producto, Proveedor, TipoProducto
from .proveedores import ErrorDeProveedor, obtener_proveedor

logger = logging.getLogger(__name__)


def guardar_tipo(datos_tipo, proveedor, ruta=''):
    """Crea o actualiza un tipo genérico ('Arroz') del árbol del supermercado."""
    tipo, _ = TipoProducto.objects.update_or_create(
        proveedor=proveedor,
        id_externo=datos_tipo['id_externo'],
        defaults={'nombre': datos_tipo['nombre'], 'ruta': ruta},
    )
    return tipo


def guardar_producto(datos, tipo=None):
    """Crea o actualiza un producto del catálogo a partir de los datos crudos."""
    return Producto.objects.update_or_create(
        proveedor=datos['proveedor'],
        id_externo=datos['id_externo'],
        defaults={
            'tipo': tipo,
            'nombre': datos['nombre'],
            'marca': datos.get('marca') or '',
            'formato': datos.get('formato') or '',
            'envase': datos.get('envase') or '',
            'tamano': datos.get('tamano'),
            'es_pack': bool(datos.get('es_pack')),
            'unidades_pack': datos.get('unidades_pack'),
            'miniatura': datos.get('miniatura') or '',
            'url_ficha': datos.get('url_ficha') or '',
            'precio': datos.get('precio'),
            'precio_referencia': datos.get('precio_referencia'),
            'unidad_referencia': datos.get('unidad_referencia') or '',
            'precio_anterior': datos.get('precio_anterior'),
            'precio_bajado': bool(datos.get('precio_bajado')),
            'retirado': False,
        },
    )


def sincronizar_catalogo(proveedor=Proveedor.MERCADONA, registrar=logger.info):
    """
    Vuelca el catálogo del supermercado a nuestra base de datos.

    Pensado para una tarea periódica (ver la orden actualizar_precios), no para
    ejecutarse durante una petición: recorre todas las categorías y tarda.
    """
    cliente = obtener_proveedor(proveedor)

    creados = actualizados = fallidas = 0
    vistos = set()
    categorias = cliente.categorias()
    registrar(f"{len(categorias)} categorías que recorrer")

    tipos_vistos = set()

    for categoria in categorias:
        for subcategoria in categoria.get('categories') or [categoria]:
            try:
                productos = cliente.productos_de_categoria(subcategoria['id'])
            except ErrorDeProveedor as e:
                # Una categoría que falla no debe tirar la actualización entera.
                registrar(f"  aviso: {subcategoria.get('name')}: {e}")
                fallidas += 1
                continue

            ruta = f"{categoria.get('name')} > {subcategoria.get('name')}"

            for datos in productos:
                tipo = None
                if datos.get('tipo'):
                    tipo = guardar_tipo(datos.pop('tipo'), proveedor, ruta=ruta)
                    tipos_vistos.add(tipo.id)

                producto, creado = guardar_producto(datos, tipo=tipo)
                vistos.add(producto.id)
                if creado:
                    creados += 1
                else:
                    actualizados += 1

            registrar(f"  {subcategoria.get('name')}: {len(productos)} productos")

    # Solo si se ha visto entero: si no, se retiraría lo de las secciones que han
    # fallado.
    retirados = 0
    if vistos and not fallidas:
        antiguos = [
            i for i in Producto.objects.filter(proveedor=proveedor, retirado=False).values_list('id', flat=True)
            if i not in vistos
        ]
        for desde in range(0, len(antiguos), 500):
            retirados += Producto.objects.filter(pk__in=antiguos[desde:desde + 500]).update(
                retirado=True, actualizado_en=timezone.now())

    return {
        'retirados': retirados,
        'fallidas': fallidas,
        'creados': creados,
        'actualizados': actualizados,
        'tipos': len(tipos_vistos),
    }


def vincular_ingredientes_con_tipos():
    """
    Asocia cada ingrediente con el tipo genérico ("Arroz") del producto que más
    se le parece. Solo se tocan los que aún no tienen tipo: una elección hecha a
    mano no se pisa nunca.
    """
    vinculados = 0
    for ingrediente in Ingredient.objects.filter(tipo_producto__isnull=True):
        tipo = tipo_de(ingrediente.name, ingrediente.category)
        if tipo is not None:
            ingrediente.tipo_producto_id = tipo
            ingrediente.save(update_fields=['tipo_producto'])
            vinculados += 1

    return vinculados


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


def _ingredientes_del_grupo(grupo):
    return Ingredient.objects.filter(Q(user__in=grupo.members.all()) | Q(user__isnull=True))


def recordar_producto(grupo, nombre, producto, usuario):
    """
    Deja ese producto como el habitual del grupo para ese ingrediente.

    Cada miembro puede tener su propio "Arroz", así que se guarda en todos: la
    compra es de la casa, y no debe depender de quién escribió la receta.
    """
    buscada = clave(nombre)
    iguales = [i for i in _ingredientes_del_grupo(grupo).filter(user__isnull=False)
               if clave(i.name) == buscada]
    if not iguales:
        # Es un ingrediente de todos, o de alguien de otra casa: se apunta en uno
        # propio para no cambiárselo a los demás.
        iguales = [Ingredient.objects.create(name=nombre, user=usuario)]
    for ingrediente in iguales:
        emparejar(ingrediente, producto)


def productos_habituales(grupo, proveedor=Proveedor.MERCADONA):
    """
    {clave del nombre: Producto} con lo que ese grupo suele comprar.

    Solo mira los ingredientes del grupo. Antes se buscaba entre los de toda la
    plataforma, y lo que elegía un desconocido aparecía en tu lista.
    """
    equivalencias = (
        EquivalenciaIngrediente.objects
        .filter(producto__proveedor=proveedor, producto__retirado=False, ingrediente__in=_ingredientes_del_grupo(grupo))
        .select_related('producto__tipo', 'ingrediente')
        .order_by('creada_en')
    )
    # En orden de creación: si dos miembros discrepan, manda lo último elegido.
    return {clave(e.ingrediente.name): e.producto for e in equivalencias}
