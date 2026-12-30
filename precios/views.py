from django.db.models import Q
from rest_framework import mixins, viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from meal_backend.parametros import entero
from recipes.models import Ingredient
from .models import EquivalenciaIngrediente, Producto, Proveedor, TipoProducto
from .serializers import EquivalenciaSerializer, ProductoSerializer, TipoProductoSerializer
from .catalogo import buscar as buscar_en_catalogo
from .servicio import emparejar


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def buscar(request):
    """
    Busca productos en el catálogo guardado.

    No consulta al supermercado en directo: eso lo hace la orden periódica
    actualizar_precios. Si el catálogo está vacío se dice explícitamente, en
    lugar de devolver una lista vacía que parece "no hay resultados".
    """
    texto = request.query_params.get('q', '')
    proveedor = request.query_params.get('proveedor', Proveedor.MERCADONA)
    tipo = entero(request.query_params, 'tipo')

    if tipo is not None:
        # Todos los productos de un tipo genérico ("Arroz"), del más barato por
        # unidad de referencia al más caro: es el orden en que se decide.
        productos = (
            Producto.objects
            .filter(tipo_id=tipo, proveedor=proveedor)
            .order_by('precio_referencia', 'nombre')
        )
    else:
        productos = buscar_en_catalogo(texto)

    return Response({
        'catalogo_vacio': not Producto.objects.filter(proveedor=proveedor).exists(),
        'results': ProductoSerializer(productos, many=True).data,
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def tipos(request):
    """
    Tipos genéricos de producto ("Arroz", "Tomate frito"), que salen del árbol
    del supermercado. Sirven para no atar un ingrediente a una marca concreta.
    """
    texto = (request.query_params.get('q') or '').strip()
    consulta = TipoProducto.objects.all()
    if texto:
        consulta = consulta.filter(nombre__icontains=texto)

    return Response({'results': TipoProductoSerializer(consulta[:50], many=True).data})


class EquivalenciaViewSet(mixins.ListModelMixin,
                          mixins.CreateModelMixin,
                          mixins.DestroyModelMixin,
                          viewsets.GenericViewSet):
    """
    Qué producto del supermercado corresponde a cada ingrediente.

    Solo se ven y se tocan las de los ingredientes propios o globales: los de
    otros usuarios no son asunto nuestro.
    """
    serializer_class = EquivalenciaSerializer
    permission_classes = [IsAuthenticated]

    def _ingredientes_permitidos(self):
        return Ingredient.objects.filter(
            Q(user=self.request.user) | Q(user__isnull=True)
        )

    def get_queryset(self):
        return (
            EquivalenciaIngrediente.objects
            .filter(ingrediente__in=self._ingredientes_permitidos())
            .select_related('producto', 'ingrediente')
            .order_by('id')
        )

    def perform_create(self, serializer):
        # emparejar() sustituye la equivalencia anterior del mismo proveedor,
        # para que un ingrediente no acabe con dos productos de la misma cadena.
        serializer.instance = emparejar(
            serializer.validated_data['ingrediente'],
            serializer.validated_data['producto'],
        )
