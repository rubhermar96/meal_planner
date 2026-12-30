from django.contrib.auth.models import User
from django.core.validators import MinValueValidator
from django.db import models
from users.models import PlanningGroup
from recipes.models import Meal
from recipes.categorias import CATEGORIAS, CATEGORIA_POR_DEFECTO, sugerir_categoria
from recipes.units import normalize_unit
from recipes.texto import clave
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
    # Al borrar una receta el plan se queda, con el nombre del plato apuntado (ver
    # signals.py). Con CASCADE desaparecía del menú de toda la casa sin avisar.
    meal = models.ForeignKey(Meal, on_delete=models.SET_NULL, null=True, blank=True)

    meal_slot = models.CharField(
        max_length=20, 
        choices=SLOT_CHOICES, 
        default='LUNCH', # Por defecto que sea comida
        verbose_name="Franja horaria"
    )

    # Lo que se come cuando no hay receta: "Café con leche", "Pizzería".
    custom_name = models.CharField(max_length=200, null=True, blank=True)
    is_eating_out = models.BooleanField(default=False)
    
    # CLAVE DEL PROYECTO:
    # Aquí definimos para cuántas personas es la comida ESTE día.
    # Esto permite recalcular ingredientes sin tocar la receta original.
    # Vacío: aún no se sabe. Al pasar el día se da por hecho (ver almacen.py).
    cooked = models.BooleanField(null=True, blank=True, verbose_name="Se ha cocinado")
    # Lo que se descontó del almacén, para poder devolverlo tal cual.
    consumed = models.JSONField(default=list, blank=True, editable=False)

    # Los platos que se cocinan juntos comparten tanda: el primero se cocina y los
    # demás son sobras (ver tandas.py). Vacío: se cocina solo para ese día.
    batch = models.UUIDField(null=True, blank=True, db_index=True, verbose_name="Tanda")

    target_servings = models.PositiveIntegerField(
        default=4, validators=[MinValueValidator(1)], verbose_name="Raciones para este día",
    )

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
    quantity = models.FloatField(default=0, validators=[MinValueValidator(0)])
    unit = models.CharField(max_length=20, blank=True)
    # Lo que no se puede sumar a la cantidad ("100 g y además 1 unidad"): va en la
    # misma línea, porque en la tienda se compra una sola vez.
    extra_quantity = models.CharField(max_length=100, blank=True)
    is_purchased = models.BooleanField(default=False)
    # Quién lo ha cogido, para que no lo coja también la otra persona.
    purchased_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, editable=False, related_name='+',
    )
    # "Ya lo tengo en casa": no hace falta comprarlo esta semana.
    at_home = models.BooleanField(default=False)
    # Lo que esta línea metió en el almacén al tacharla. Si se destacha hay que
    # sacar justo eso, no lo que hubiera de antes.
    stored_quantity = models.FloatField(default=0, editable=False)
    stored_unit = models.CharField(max_length=20, blank=True, editable=False)
    # Se guarda en el propio item (y no se lee del ingrediente) porque los
    # productos añadidos a mano no vienen de ninguna receta.
    category = models.CharField(
        max_length=20, choices=CATEGORIAS, default=CATEGORIA_POR_DEFECTO,
        verbose_name="Categoría",
    )
    # Los añadidos a mano (ej: 'Papel higiénico') no vienen de ninguna receta,
    # así que hay que respetarlos al regenerar la lista.
    is_custom = models.BooleanField(default=False)
    # Lo pone el móvil al apuntar algo sin cobertura. Si se corta justo al
    # guardarlo, lo reintenta con el mismo y no sale dos veces.
    client_id = models.UUIDField(null=True, blank=True, editable=False)

    # Producto concreto elegido para ESTA lista. Si está vacío se usa el
    # preferido del ingrediente: así se puede comprar el arroz barato una semana
    # y el bueno otra sin cambiar la preferencia general.
    producto_elegido = models.ForeignKey(
        'precios.Producto', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='+',
    )

    class Meta:
        ordering = ['is_purchased', 'name']
        constraints = [
            models.UniqueConstraint(fields=['shopping_list', 'client_id'], name='una_linea_por_client_id'),
        ]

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
    Algo que hay en casa: nevera, congelador o armario.

    Se mantiene casi solo. Entra al tachar la compra o leer el ticket y sale al
    cocinar; a mano solo hace falta corregir. Las reglas están en almacen.py.
    """
    group = models.ForeignKey(PlanningGroup, on_delete=models.CASCADE, related_name='pantry')
    name = models.CharField(max_length=100)
    # El nombre sin mayúsculas, acentos ni plurales: "Tomates" y "tomate" son uno.
    clave = models.CharField(max_length=100, editable=False)
    category = models.CharField(
        max_length=20, choices=CATEGORIAS, default=CATEGORIA_POR_DEFECTO, verbose_name="Categoría",
    )
    # Sin cantidad: se sabe que hay, pero no cuánto.
    quantity = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0)])
    unit = models.CharField(max_length=20, blank=True)

    # De la sal interesa si hay o no. Si se acaba no se borra: así vuelve sola a
    # la lista de la compra.
    is_staple = models.BooleanField(default=False, verbose_name="Básico")
    available = models.BooleanField(default=True, verbose_name="Hay")

    bought_on = models.DateField(null=True, blank=True)
    use_by = models.DateField(null=True, blank=True, verbose_name="Gastar antes del")

    class Meta:
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(fields=['group', 'clave'], name='una_linea_por_alimento_en_casa'),
        ]

    def save(self, *args, **kwargs):
        self.name = self.name.strip()
        self.clave = clave(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Ticket(models.Model):
    """
    Un ticket ya leído. Solo sirve para no meter dos veces la misma compra: el PDF
    no se guarda.
    """
    group = models.ForeignKey(PlanningGroup, on_delete=models.CASCADE, related_name='tickets')
    huella = models.CharField(max_length=64)
    date = models.DateField()
    total = models.DecimalField(max_digits=8, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['group', 'huella'], name='ticket_unico_por_grupo'),
        ]

    def __str__(self):
        return f"Ticket del {self.date} ({self.total} €)"


class Gasto(models.Model):
    """
    Dinero ya gastado en la compra. Las reglas están en gastos.py.
    """
    LISTA, MANUAL, TICKET = 'LIST', 'MANUAL', 'TICKET'
    ORIGENES = [(LISTA, 'Tachado en la lista'), (MANUAL, 'Apuntado a mano'), (TICKET, 'Ticket')]

    group = models.ForeignKey(PlanningGroup, on_delete=models.CASCADE, related_name='gastos')
    origen = models.CharField(max_length=10, choices=ORIGENES)
    concepto = models.CharField(max_length=100)
    amount = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    date = models.DateField(verbose_name="Día en que se pagó")
    week = models.DateField(verbose_name="Lunes de la semana para la que cuenta")
    # La línea que se tachó, para poder deshacerlo. Sin ella, el gasto se queda.
    item = models.ForeignKey(
        ShoppingListItem, on_delete=models.SET_NULL, null=True, blank=True, related_name='gastos',
    )
    # Otro que dice lo mismo con más exactitud. Mientras exista, este no cuenta.
    cubierto_por = models.ForeignKey(
        'self', on_delete=models.SET_NULL, null=True, blank=True, related_name='cubre',
    )

    class Meta:
        ordering = ['date', 'id']
        indexes = [models.Index(fields=['group', 'week'])]

    def __str__(self):
        return f"{self.concepto}: {self.amount} €"


class NombreDeTicket(models.Model):
    """
    Qué es para este grupo cada abreviatura del ticket ("Q RALLADO FUNDIR").

    Se aprende de lo que se corrige al revisar un ticket, para no tener que
    corregirlo también en el siguiente.
    """
    group = models.ForeignKey(PlanningGroup, on_delete=models.CASCADE, related_name='+')
    texto = models.CharField(max_length=100)
    name = models.CharField(max_length=100)
    # Lo que no se quiere llevar en el almacén: pasta de dientes, lejía...
    ignorar = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['group', 'texto'], name='nombre_unico_por_texto_de_ticket'),
        ]

    def __str__(self):
        return f"{self.texto} -> {self.name}"
