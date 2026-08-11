from django.db.models import Q
from rest_framework import mixins, viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from recipes.models import Ingredient
from .models import EquivalenciaIngrediente, Producto, Proveedor
from .serializers import EquivalenciaSerializer, ProductoSerializer
from .servicio import buscar_productos, emparejar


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

    productos = buscar_productos(texto, proveedor=proveedor)

    return Response({
        'catalogo_vacio': not Producto.objects.filter(proveedor=proveedor).exists(),
        'results': ProductoSerializer(productos, many=True).data,
    })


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
        )

    def perform_create(self, serializer):
        # emparejar() sustituye la equivalencia anterior del mismo proveedor,
        # para que un ingrediente no acabe con dos productos de la misma cadena.
        serializer.instance = emparejar(
            serializer.validated_data['ingrediente'],
            serializer.validated_data['producto'],
        )
