from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator
from PIL import Image, ImageOps
from io import BytesIO
from django.core.files.base import ContentFile
import logging
import os
import uuid

from .categorias import CATEGORIAS, CATEGORIA_POR_DEFECTO, sugerir_categoria
from .units import normalize_unit

logger = logging.getLogger(__name__)


class Ingredient(models.Model):
    name = models.CharField(max_length=100)
    # Pasillo del supermercado, para agrupar la lista de la compra.
    category = models.CharField(
        max_length=20, choices=CATEGORIAS, default=CATEGORIA_POR_DEFECTO,
        verbose_name="Categoría",
    )
    # user=Null -> Ingrediente Global (Agua, Sal)
    # user=User -> Ingrediente Privado
    user = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, related_name='ingredients')

    # Tipo genérico del supermercado ("Arroz"), que agrupa todos los productos
    # concretos que sirven para este ingrediente. Se rellena solo al crear el
    # ingrediente cuando el nombre coincide; se puede cambiar a mano.
    tipo_producto = models.ForeignKey(
        'precios.TipoProducto', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='ingredientes',
    )

    class Meta:
        # Sin esto el selector creaba "Tomate", "tomate" y "TOMATE" como
        # ingredientes distintos, que luego salían en tres líneas de la compra.
        # Hacen falta dos restricciones porque en SQL dos NULL no se consideran
        # iguales, así que la de los privados no cubre los globales.
        constraints = [
            models.UniqueConstraint(
                Lower('name'), 'user',
                condition=Q(user__isnull=False),
                name='ingrediente_unico_por_usuario',
            ),
            models.UniqueConstraint(
                Lower('name'),
                condition=Q(user__isnull=True),
                name='ingrediente_global_unico',
            ),
        ]

    def save(self, *args, **kwargs):
        # Al crear uno nuevo intentamos adivinar el pasillo para no dejarlo todo
        # en "Otros". Si el usuario lo cambia después, no se vuelve a tocar.
        if not self.pk and self.category == CATEGORIA_POR_DEFECTO:
            self.category = sugerir_categoria(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

class Meal(models.Model):
    # Nota: aquí hubo un campo meal_type (HOME/OUT) que nunca llegó a usarse.
    # Comer fuera se resuelve en DailyPlan.is_eating_out, que no necesita que
    # exista una receta.
    name = models.CharField(max_length=200)
    base_servings = models.PositiveIntegerField(default=2, validators=[MinValueValidator(1)])
    # Opcional: sin dato no se enseña nada, en vez de un "0 min".
    prep_minutes = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1)], verbose_name="Minutos",
    )

    # Local storage for images
    image = models.ImageField(upload_to='meals/', blank=True, null=True)
    instructions = models.TextField(blank=True, null=True)
    
    # La receta pertenece al USUARIO, no al grupo
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='meals')
    # Marcar favorita es cosa de cada uno: también se puede marcar la receta de
    # un compañero de grupo sin copiarla a la biblioteca propia.
    favorited_by = models.ManyToManyField(
        User, related_name='favorite_meals', blank=True
    )
    source_meal = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='copies')
    
    MAX_IMAGE_WIDTH = 800

    def save(self, *args, **kwargs):
        # Solo comprimimos cuando llega una imagen nueva sin guardar todavía.
        # Antes se recomprimía en CADA save(), así que editar el nombre de una
        # receta reescribía el JPEG y le quitaba un poco de calidad cada vez.
        if self.image and not self.image._committed:
            try:
                img = Image.open(self.image)
                # Corregir orientación basada en EXIF (móviles verticales)
                img = ImageOps.exif_transpose(img)

                if img.mode != 'RGB':
                    img = img.convert('RGB')

                if img.width > self.MAX_IMAGE_WIDTH:
                    ratio = self.MAX_IMAGE_WIDTH / float(img.width)
                    height = int(float(img.height) * ratio)
                    img = img.resize((self.MAX_IMAGE_WIDTH, height), Image.Resampling.LANCZOS)

                im_io = BytesIO()
                img.save(im_io, format='JPEG', quality=75)

                original_name = self.image.name or f"meal_{uuid.uuid4()}.jpg"
                filename = os.path.splitext(os.path.basename(original_name))[0] + '.jpg'

                self.image = ContentFile(im_io.getvalue(), name=filename)
            except Exception:
                # Si la imagen no se puede procesar la guardamos tal cual, pero
                # dejamos rastro: antes el fallo desaparecía en silencio.
                logger.warning("No se pudo comprimir la imagen de la receta", exc_info=True)

        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

class RecipeIngredient(models.Model):
    meal = models.ForeignKey(Meal, on_delete=models.CASCADE, related_name='ingredients')
    ingredient = models.ForeignKey(Ingredient, on_delete=models.CASCADE)
    # Cero es "al gusto": se apunta en la lista, pero sin cantidad.
    quantity = models.FloatField(validators=[MinValueValidator(0)])
    unit = models.CharField(max_length=50)

    class Meta:
        ordering = ['id']   # El orden en que se escribieron

    def save(self, *args, **kwargs):
        # Guardamos siempre la unidad canónica para que la lista de la compra
        # pueda sumar cantidades de recetas creadas en momentos distintos.
        self.unit = normalize_unit(self.unit)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.quantity} {self.unit} of {self.ingredient.name}"