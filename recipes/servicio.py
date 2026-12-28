"""Alta de ingredientes a partir de lo que escribe la gente."""

from django.db.models import F, Q

from .categorias import CATEGORIA_POR_DEFECTO
from .models import Ingredient
from .texto import clave


def obtener_ingrediente(usuario, nombre):
    """
    El ingrediente de ese nombre, creándolo si hace falta.

    Se compara por clave, así que "tomates" devuelve el "Tomate" que ya había en
    lugar de crear otro.
    """
    nombre = ' '.join(str(nombre).split())[:100]
    buscada = clave(nombre)

    visibles = Ingredient.objects.filter(Q(user=usuario) | Q(user__isnull=True))
    # Los propios primero: ganan a los globales a igualdad de nombre.
    for ingrediente in visibles.order_by(F('user').asc(nulls_last=True), 'id'):
        if clave(ingrediente.name) == buscada:
            return ingrediente

    ingrediente = Ingredient(name=nombre[:1].upper() + nombre[1:], user=usuario)
    ingrediente.save()

    # Import local: recipes no debe depender de precios al cargarse.
    from precios.catalogo import categoria_por_catalogo, sugerir, tipo_de
    if ingrediente.category == CATEGORIA_POR_DEFECTO:
        producto = sugerir(nombre, ingrediente.category)
        if producto is not None:
            ingrediente.category = categoria_por_catalogo(producto)
    ingrediente.tipo_producto_id = tipo_de(nombre, ingrediente.category)
    ingrediente.save(update_fields=['category', 'tipo_producto'])

    return ingrediente
