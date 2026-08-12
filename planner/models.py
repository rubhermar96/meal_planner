from django.db import models
from django.db.models.functions import Lower
from users.models import PlanningGroup
from recipes.models import Meal
from recipes.categorias import CATEGORIAS, CATEGORIA_POR_DEFECTO, sugerir_categoria
from recipes.units import normalize_unit
import uuid

class DailyPlan(models.Model):
    """
    Asigna una comida a una fecha específica para un grupo.
    """
    SLOT_CHOICES = [
        ('BREAKFAST', 'Desayuno'),
        ('LUNCH', 'Comida'),
        ('DINNER', 'Cena'),
        ('SNACK', 'Otros'),
    ]
    group = models.ForeignKey(PlanningGroup, on_delete=models.CASCADE, related_name='plans')
    date = models.DateField(verbose_name="Fecha de consumo")
    meal = models.ForeignKey(Meal, on_delete=models.CASCADE, null=True, blank=True)

    meal_slot = models.CharField(
        max_length=20, 
        choices=SLOT_CHOICES, 
        default='LUNCH', # Por defecto que sea comida
        verbose_name="Franja horaria"
    )

    custom_name = models.CharField(max_length=200, null=True, blank=True)
    is_eating_out = models.BooleanField(default=False)
    
    # CLAVE DEL PROYECTO:
    # Aquí definimos para cuántas personas es la comida ESTE día.
    # Esto permite recalcular ingredientes sin tocar la receta original.
    target_servings = models.PositiveIntegerField(default=4, verbose_name="Raciones para este día")

    class Meta:
        ordering = ['date', 'meal_slot'] # Ordenamos por fecha y luego por franja

    def __str__(self):
        # meal puede ser NULL (comidas fuera de casa), así que no se puede
        # acceder a .name sin comprobarlo: el admin daba error 500.
        if self.meal:
            descripcion = self.meal.name
        else:
            descripcion = self.custom_name or 'Sin asignar'
        return f"{self.date} ({self.get_meal_slot_display()}) - {descripcion}"

class ShoppingList(models.Model):
    """
    Cabecera de la lista de la compra generada para un rango de fechas.
    """
    group = models.ForeignKey(PlanningGroup, on_delete=models.CASCADE)
    start_date = models.DateField()
    end_date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    # Enlace para quien va a comprar sin tener cuenta. Nulo = no compartida.
    share_token = models.UUIDField(null=True, blank=True, unique=True, editable=False)

    def compartir(self):
        if not self.share_token:
            self.share_token = uuid.uuid4()
            self.save(update_fields=['share_token'])
        return self.share_token

    def dejar_de_compartir(self):
        self.share_token = None
        self.save(update_fields=['share_token'])

    def __str__(self):
        return f"Lista del {self.start_date} al {self.end_date}"

class ShoppingListItem(models.Model):
    """
    Cada ítem de la lista.
    Guardamos el nombre como texto (no ForeignKey) para permitir que el usuario
    edite la lista libremente (ej: añadir 'Papel higiénico' que no es una receta).
    """
    shopping_list = models.ForeignKey(ShoppingList, related_name='items', on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    quantity = models.FloatField(default=0)
    unit = models.CharField(max_length=20, blank=True)
    is_purchased = models.BooleanField(default=False)
    # Se guarda en el propio item (y no se lee del ingrediente) porque los
    # productos añadidos a mano no vienen de ninguna receta.
    category = models.CharField(
        max_length=20, choices=CATEGORIAS, default=CATEGORIA_POR_DEFECTO,
        verbose_name="Categoría",
    )
    # Los añadidos a mano (ej: 'Papel higiénico') no vienen de ninguna receta,
    # así que hay que respetarlos al regenerar la lista.
    is_custom = models.BooleanField(default=False)

    # Producto concreto elegido para ESTA lista. Si está vacío se usa el
    # preferido del ingrediente: así se puede comprar el arroz barato una semana
    # y el bueno otra sin cambiar la preferencia general.
    producto_elegido = models.ForeignKey(
        'precios.Producto', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='+',
    )

    class Meta:
        ordering = ['is_purchased', 'name']

    def save(self, *args, **kwargs):
        self.unit = normalize_unit(self.unit) if self.unit else ''
        if not self.pk and self.category == CATEGORIA_POR_DEFECTO:
            self.category = sugerir_categoria(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        status = "[X]" if self.is_purchased else "[ ]"
        return f"{status} {self.name} ({self.quantity} {self.unit})"

class PantryItem(models.Model):
    """
    Lo que el grupo ya tiene en casa.

    Al generar la lista de la compra se descuenta de lo que hace falta: sin
    esto, la lista repetía cada semana el kilo de arroz que sigue en el armario.
    """
    group = models.ForeignKey(PlanningGroup, on_delete=models.CASCADE, related_name='pantry')
    name = models.CharField(max_length=100)
    quantity = models.FloatField(default=0)
    unit = models.CharField(max_length=20, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        constraints = [
            # Una sola entrada por producto y unidad dentro del grupo: si no,
            # la despensa acumularía líneas sueltas del mismo arroz.
            models.UniqueConstraint(
                Lower('name'), 'unit', 'group',
                name='producto_unico_en_la_despensa',
            ),
        ]

    def save(self, *args, **kwargs):
        self.name = self.name.strip()
        self.unit = normalize_unit(self.unit) if self.unit else ''
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} ({self.quantity} {self.unit})"
