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


class TipoProducto(models.Model):
    """
    Tipo genérico de producto: "Arroz", "Tomate frito", "Leche entera".

    Sale del tercer nivel del árbol del supermercado, que resulta ser justo lo
    que hace falta: agrupa todos los arroces concretos bajo un mismo concepto.
    Así un ingrediente de receta ("arroz") no se ata a una marca, y al hacer la
    compra se elige cuál de los quince arroces se lleva uno.
    """
    proveedor = models.CharField(max_length=20, choices=Proveedor.choices)
    id_externo = models.CharField(max_length=50)
    nombre = models.CharField(max_length=150)
    # Camino completo, para desambiguar tipos que se llaman igual en secciones
    # distintas (p. ej. "Otras salsas" cuelga de varias).
    ruta = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ['nombre']
        verbose_name = "Tipo de producto"
        verbose_name_plural = "Tipos de producto"
        constraints = [
            models.UniqueConstraint(
                fields=['proveedor', 'id_externo'], name='tipo_unico_por_proveedor'
            ),
        ]

    def __str__(self):
        return self.nombre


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

    tipo = models.ForeignKey(
        TipoProducto, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='productos',
    )

    nombre = models.CharField(max_length=255)
    # Ojo: la marca solo viene en la ficha individual de cada producto, que
    # costaría una petición por producto. Del listado no llega, así que suele
    # estar vacía; el nombre casi siempre la incluye ("Arroz redondo Hacendado").
    marca = models.CharField(max_length=120, blank=True)
    formato = models.CharField(max_length=120, blank=True, help_text="Ej: 'Bandeja 800 g'")
    envase = models.CharField(max_length=60, blank=True, help_text="Ej: 'Paquete'")

    # Tamaño del envase, en la unidad de referencia (1.0 kg, 0.75 l...)
    tamano = models.FloatField(null=True, blank=True)
    es_pack = models.BooleanField(default=False)
    unidades_pack = models.PositiveIntegerField(null=True, blank=True)

    miniatura = models.URLField(max_length=500, blank=True)
    url_ficha = models.URLField(max_length=500, blank=True)

    # Precio del envase completo
    precio = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    # Precio por unidad de referencia y cuál es ('kg', 'l', 'ud')
    precio_referencia = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    unidad_referencia = models.CharField(max_length=10, blank=True)
    # Lo que costaba antes, cuando el supermercado lo indica: permite ver si ha
    # subido o bajado sin tener que guardar un histórico propio.
    precio_anterior = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    precio_bajado = models.BooleanField(default=False)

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
