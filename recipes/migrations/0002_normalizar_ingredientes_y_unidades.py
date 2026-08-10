"""
Limpia los datos existentes antes de aplicar las restricciones de unicidad:

 - Fusiona los ingredientes duplicados que solo se diferencian en mayúsculas
   o espacios ("Tomate" / "tomate " ), repuntando las recetas al que se queda.
 - Convierte las unidades ya guardadas a su forma canónica ("gr" -> "gramos"),
   para que la lista de la compra pueda sumarlas entre sí.
"""

from django.db import migrations

from recipes.units import normalize_unit


def fusionar_ingredientes_duplicados(apps, schema_editor):
    Ingredient = apps.get_model('recipes', 'Ingredient')
    RecipeIngredient = apps.get_model('recipes', 'RecipeIngredient')

    supervivientes = {}
    for ingrediente in Ingredient.objects.order_by('id'):
        clave = (ingrediente.user_id, ingrediente.name.strip().lower())
        if clave in supervivientes:
            RecipeIngredient.objects.filter(ingredient=ingrediente).update(
                ingredient=supervivientes[clave]
            )
            ingrediente.delete()
        else:
            supervivientes[clave] = ingrediente.id
            nombre_limpio = ingrediente.name.strip()
            if nombre_limpio != ingrediente.name:
                Ingredient.objects.filter(pk=ingrediente.pk).update(name=nombre_limpio)


def normalizar_unidades(apps, schema_editor):
    RecipeIngredient = apps.get_model('recipes', 'RecipeIngredient')
    for fila in RecipeIngredient.objects.all().iterator():
        canonica = normalize_unit(fila.unit)
        if canonica != fila.unit:
            RecipeIngredient.objects.filter(pk=fila.pk).update(unit=canonica)


def sin_marcha_atras(apps, schema_editor):
    """No se puede deshacer: los datos originales duplicados ya no existen."""


class Migration(migrations.Migration):

    dependencies = [
        ('recipes', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(fusionar_ingredientes_duplicados, sin_marcha_atras),
        migrations.RunPython(normalizar_unidades, sin_marcha_atras),
    ]
