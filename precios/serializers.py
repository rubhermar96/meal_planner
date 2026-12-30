from django.db.models import Q
from rest_framework import serializers

from .models import EquivalenciaIngrediente, Producto, TipoProducto


def resumen_de_producto(producto):
    """Lo justo para enseñarlo en una fila."""
    return {
        'id': producto.id,
        'nombre': producto.nombre,
        'presentacion': producto.presentacion,
        'miniatura': producto.miniatura,
        'precio': producto.precio,
        'precio_referencia': producto.precio_referencia,
        'unidad_referencia': producto.unidad_referencia,
        'actualizado_en': producto.actualizado_en,
    }


class TipoProductoSerializer(serializers.ModelSerializer):
    numero_productos = serializers.IntegerField(source='productos.count', read_only=True)

    class Meta:
        model = TipoProducto
        fields = ['id', 'nombre', 'ruta', 'numero_productos']
        read_only_fields = fields


class ProductoSerializer(serializers.ModelSerializer):
    tipo_nombre = serializers.ReadOnlyField(source='tipo.nombre')
    presentacion = serializers.ReadOnlyField()

    class Meta:
        model = Producto
        fields = ['id', 'proveedor', 'id_externo', 'nombre', 'marca', 'formato',
                  'envase', 'presentacion', 'tamano', 'es_pack', 'unidades_pack', 'miniatura',
                  'url_ficha', 'precio', 'precio_referencia', 'unidad_referencia',
                  'precio_anterior', 'precio_bajado', 'tipo', 'tipo_nombre',
                  'actualizado_en']
        read_only_fields = fields


class EquivalenciaSerializer(serializers.ModelSerializer):
    producto_detalle = ProductoSerializer(source='producto', read_only=True)
    ingrediente_nombre = serializers.ReadOnlyField(source='ingrediente.name')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Solo se pueden emparejar los ingredientes propios o los globales.
        # Va aquí y no en la vista porque con many=True la vista devuelve un
        # ListSerializer, que no tiene .fields.
        user = getattr(self.context.get('request'), 'user', None)
        campo = self.fields.get('ingrediente')
        if campo is None or getattr(campo, 'queryset', None) is None:
            return

        if user is None or not user.is_authenticated:
            campo.queryset = campo.queryset.none()
        else:
            campo.queryset = campo.queryset.filter(Q(user=user) | Q(user__isnull=True))

    class Meta:
        model = EquivalenciaIngrediente
        fields = ['id', 'ingrediente', 'ingrediente_nombre', 'producto',
                  'producto_detalle', 'creada_en']
        read_only_fields = ['creada_en']
