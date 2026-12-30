import math
from collections import namedtuple

from django.db import models

from recipes.models import Ingredient
from recipes.medidas import ENVASES, SIN_CANTIDAD, convertir, es_basico, se_pesa
from recipes.units import normalize_unit


# Lo que hay que pagar en caja: envases enteros y su precio. `exacta` es falso
# cuando la receta y el envase miden cosas distintas (dos cucharadas de aceite,
# tres cebollas de una malla de un kilo) y se supone que con uno basta.
Compra = namedtuple('Compra', 'paquetes coste exacta')

# En qué se mide el contenido de un envase según cómo dé el precio el catálogo.
_MAGNITUD = {
    'kg': 'kg', '100 g': 'kg',
    'l': 'l', '100 ml': 'l',
    'ud': 'ud', 'dc': 'ud', 'dz': 'ud',
}


def _numero(valor):
    """1.0 -> '1', 0.5 -> '0,5'"""
    return f'{round(valor, 2):g}'.replace('.', ',')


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

    # Ya no está en la tienda. No se borra: puede estar elegido en alguna lista.
    retirado = models.BooleanField(default=False)

    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['nombre']
        constraints = [
            models.UniqueConstraint(
                fields=['proveedor', 'id_externo'], name='producto_unico_por_proveedor'
            ),
        ]

    @property
    def contenido(self):
        """Cuánto trae un envase, en cada unidad en que se puede contar."""
        contenido = {}
        magnitud = _MAGNITUD.get(self.unidad_referencia)

        if magnitud in ('kg', 'l') and self.tamano:
            contenido[magnitud] = self.tamano

        if self.unidades_pack and not self._son_lonchas:
            contenido['ud'] = self.unidades_pack
        elif magnitud == 'ud':
            # Algunas piezas vienen con "0,35 unidades": es una pieza.
            contenido['ud'] = max(self.tamano or 1, 1)
        elif self.envase.lower() == 'pieza' and self.tipo_id and self.tipo.ruta.startswith('Fruta'):
            # Dos limones son dos piezas. Pero cuatro "unidades" de bacon son
            # lonchas, no cuatro piezas enteras.
            contenido['ud'] = 1

        return contenido

    @property
    def _son_lonchas(self):
        """Un pack de dos sobres de bacon no son dos unidades de bacon."""
        seccion, _, subseccion = self.tipo.ruta.partition(' > ') if self.tipo_id else ('', '', '')
        return seccion.startswith('Charcutería') and not subseccion.startswith('Queso')

    @property
    def es_comida(self):
        from .catalogo import COMESTIBLE   # catalogo importa este módulo
        return not self.tipo_id or self.tipo.ruta.startswith(COMESTIBLE)

    @property
    def presentacion(self):
        """Cómo se vende: 'Paquete de 1 kg', 'Pack de 6, 720 g'."""
        magnitud = _MAGNITUD.get(self.unidad_referencia)
        cantidad = self.contenido.get(magnitud)
        if not cantidad or (magnitud == 'ud' and cantidad == 1):
            medida = ''
        elif magnitud == 'ud':
            medida = f'{_numero(cantidad)} unidades'
        elif cantidad < 1:
            medida = f"{_numero(cantidad * 1000)} {'g' if magnitud == 'kg' else 'ml'}"
        else:
            medida = f'{_numero(cantidad)} {magnitud}'

        envase = self.envase.strip()
        if envase.lower().startswith('pack-'):
            return ', '.join(filter(None, [f'Pack de {envase[5:]}', medida]))
        if envase and medida:
            return f'{envase} de {medida}'
        return envase or medida[:1].upper() + medida[1:] or 'Unidad'

    def lo_que_trae(self, paquetes, unidad_pedida=''):
        """
        (cantidad, unidad) que entra en casa al comprar esos envases.

        La fruta suelta y los huevos se cuentan, salvo que la receta la pida por
        peso: seis patatas de 220 g son 1.320 g, y contarlas como seis patatas
        cualquiera se quedaba corto y volvía a pedirlas. Un pack se cuenta solo si
        la receta lo pedía así (tres yogures), y si no se pesa (240 g de atún).
        """
        contenido = self.contenido
        pesa = next(((u, contenido[m]) for m, u in (('kg', 'gramos'), ('l', 'mililitros')) if m in contenido), None)
        if self.unidades_pack:
            se_cuenta = normalize_unit(unidad_pedida) == 'unidades'
        else:
            # Sin unidad (viene de un ticket) no hay receta que mirar.
            se_cuenta = not unidad_pedida or not se_pesa(unidad_pedida)
        if 'ud' in contenido and (pesa is None or se_cuenta):
            return contenido['ud'] * paquetes, 'unidades'
        if pesa:
            return round(pesa[1] * 1000 * paquetes, 1), pesa[0]
        return paquetes, 'unidades'

    def _envases(self, cantidad, unidad, nombre):
        """
        Cuántos envases son esa cantidad (0,4 paquetes), o None si no hay forma de
        saberlo: nadie sabe cuánto pesa "una unidad" de harina.
        """
        if not cantidad:
            return None
        unidad = normalize_unit(unidad)
        if unidad in ENVASES:
            # Una lata de un pack de tres es un tercio; un paquete es el pack entero.
            return cantidad / (1 if unidad == 'paquete' else self.unidades_pack or 1)

        # Primero en la misma medida que pide la receta; si no, pasando de piezas
        # a peso: de una malla de un kilo salen seis cebollas.
        contenido = self.contenido
        opciones = [('ud', 'unidades', 1), ('kg', 'gramos', 1000), ('l', 'mililitros', 1000)]
        if unidad != 'unidades':
            opciones = opciones[1:] + opciones[:1]
        for magnitud, en, factor in opciones:
            if contenido.get(magnitud):
                convertida = convertir(nombre or self.nombre, cantidad, unidad, en)
                if convertida is not None:
                    return convertida / (contenido[magnitud] * factor)
        return None

    def gramos_de(self, cantidad, unidad, nombre=''):
        """Lo que pesan esos envases ("2 botes"), o None si el envase no dice cuánto trae."""
        contenido = self.contenido
        pesa = contenido.get('kg') or contenido.get('l')
        envases = self._envases(cantidad, unidad, nombre)
        if envases is None and pesa:
            envases = min(cantidad, 1)      # Igual que en coste_de_usar()
        return envases * pesa * 1000 if envases is not None and pesa else None

    def coste_de_usar(self, cantidad, unidad, nombre=''):
        """
        Lo que cuesta la parte que se gasta: de una botella de aceite, la cucharada.

        Es lo contrario de compra_para(). Para saber si un plato sale caro no vale
        cargarle la botella entera, que da para otros sesenta.
        """
        if self.precio is None:
            return None
        if not cantidad or normalize_unit(unidad) in SIN_CANTIDAD:
            return 0.0
        envases = self._envases(cantidad, unidad, nombre)
        if envases is None:
            # Sin forma de medirlo: nada si es un chorrito de vinagre y, si no, uno
            # como mucho, igual que en la lista de la compra.
            envases = 0 if es_basico(nombre or self.nombre) else min(cantidad, 1)
        return float(self.precio) * envases

    def compra_para(self, cantidad, unidad, nombre=''):
        """
        Cuántos envases hay que comprar para esa cantidad y lo que cuestan.

        Antes se cobraba la parte proporcional: 10 céntimos por la cucharada de
        aceite. Pero en la tienda se paga la botella, y el total de la lista no
        se parecía al del tique.

        Devuelve None (y no cero) si no se sabe el precio.
        """
        if self.precio is None:
            return None

        envases = self._envases(cantidad, unidad, nombre)
        # El margen evita que 0,3 / 0,1 = 3,0000000000000004 sean cuatro.
        paquetes = 1 if envases is None else max(1, math.ceil(envases - 1e-6))
        return Compra(paquetes, round(float(self.precio) * paquetes, 2), envases is not None)

    def __str__(self):
        return f"{self.nombre} ({self.get_proveedor_display()})"


class EtiquetaNutricional(models.Model):
    """
    Lo que dice la etiqueta de un producto, según Open Food Facts (ver etiquetas.py).

    Va aparte del producto porque el catálogo se actualiza entero y esto no: cada uno
    se busca una vez. `valores` vacío es que se buscó y no está.
    """
    producto = models.OneToOneField(Producto, on_delete=models.CASCADE, related_name='etiqueta')
    ean = models.CharField(max_length=20, blank=True, verbose_name="Código de barras")
    valores = models.JSONField(null=True, blank=True, verbose_name="Valores por 100 g")
    consultada = models.DateTimeField()

    def __str__(self):
        return f"{self.producto}: {'con' if self.valores else 'sin'} valores"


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
