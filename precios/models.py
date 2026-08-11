from django.db import models

from recipes.models import Ingredient
from recipes.units import a_unidad_de_referencia


class Proveedor(models.TextChoices):
    """
    De dónde salen los precios.

    Hoy solo hay uno. Está como campo y no como constante para que añadir otra
    cadena más adelante no obligue a migrar los datos existentes.
    """
    MERCADONA = 'MERCADONA', 'Mercadona'


class Producto(models.Model):
    """
    Copia local de un producto del catálogo del supermercado.

    Se guarda en nuestra base de datos a propósito: así la aplicación no
    depende de que el catálogo del supermercado responda cada vez que alguien
    abre la lista de la compra, y se puede decir desde cuándo es el precio.
    """
    proveedor = models.CharField(max_length=20, choices=Proveedor.choices)
    # Identificador en el catálogo del supermercado
    id_externo = models.CharField(max_length=50)

    nombre = models.CharField(max_length=255)
    marca = models.CharField(max_length=120, blank=True)
    formato = models.CharField(max_length=120, blank=True, help_text="Ej: 'Bandeja 800 g'")

    # Precio del envase completo
    precio = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    # Precio por unidad de referencia y cuál es ('kg', 'l', 'ud')
    precio_referencia = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    unidad_referencia = models.CharField(max_length=10, blank=True)

    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['nombre']
        constraints = [
            models.UniqueConstraint(
                fields=['proveedor', 'id_externo'], name='producto_unico_por_proveedor'
            ),
        ]

    def coste_de(self, cantidad, unidad):
        """
        Cuánto cuesta esa cantidad de este producto, o None si no se puede saber.

        Devuelve None (y no cero) cuando falta el precio o la unidad no es
        convertible: en la interfaz se ve como "sin precio", que es honesto,
        en lugar de sumar un cero que falsea el total.
        """
        if self.precio_referencia is None or not self.unidad_referencia:
            return None

        convertida, referencia = a_unidad_de_referencia(cantidad, unidad)
        if convertida is None or referencia != self.unidad_referencia:
            return None

        return round(float(self.precio_referencia) * convertida, 2)

    def __str__(self):
        return f"{self.nombre} ({self.get_proveedor_display()})"


class EquivalenciaIngrediente(models.Model):
    """
    Qué producto del supermercado corresponde a un ingrediente.

    Es lo que hace posible pasar de "200 g de pollo" a un precio: el catálogo
    vende "Pechuga de pollo fileteada, bandeja 800 g" y no hay forma fiable de
    adivinar la correspondencia. Se elige una vez y se reutiliza siempre.
    """
    ingrediente = models.ForeignKey(
        Ingredient, on_delete=models.CASCADE, related_name='equivalencias'
    )
    producto = models.ForeignKey(
        Producto, on_delete=models.CASCADE, related_name='equivalencias'
    )
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            # Un ingrediente se empareja con un único producto por proveedor.
            models.UniqueConstraint(
                fields=['ingrediente', 'producto'], name='equivalencia_unica'
            ),
        ]

    def __str__(self):
        return f"{self.ingrediente} -> {self.producto}"
