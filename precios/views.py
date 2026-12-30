from django.db.models import Q
from rest_framework import mixins, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from meal_backend.parametros import entero, grupo_de
from recipes.models import Ingredient, Meal, RecipeIngredient
from .models import EquivalenciaIngrediente, Producto, Proveedor, TipoProducto
from .serializers import EquivalenciaSerializer, ProductoSerializer, TipoProductoSerializer, resumen_de_producto
from . import coste, etiquetas, nutricion
from .catalogo import buscar as buscar_en_catalogo, candidatos
from .servicio import emparejar, productos_habituales, recordar_producto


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


class CosteDeRecetasViewSet(viewsets.GenericViewSet):
    """
    Lo que cuesta cocinar cada receta, con los productos que compra un grupo
    (?group=). Ver coste.py.
    """
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        # Las mismas que se ven en el recetario.
        usuario = self.request.user
        return (
            Meal.objects.filter(Q(user=usuario) | Q(user__planning_groups__members=usuario))
            .distinct().prefetch_related('ingredients__ingredient')
        )

    def list(self, request):
        grupo = grupo_de(request, request.query_params)
        recetas = list(self.get_queryset())
        gastos = coste.desglose(recetas, productos_habituales(grupo))
        exactos = etiquetas.exactos([g.producto for de_una in gastos.values() for g in de_una if g.producto])
        respuesta = {}
        for receta in recetas:
            resumen = coste.resumen(receta, gastos[receta.id])
            if resumen:
                resumen['kcal'] = nutricion.kcal_por_persona(receta, gastos[receta.id], exactos)
                respuesta[receta.id] = resumen
        return Response(respuesta)

    def retrieve(self, request, pk=None):
        """Ingrediente a ingrediente, para las raciones con las que está escrita."""
        grupo = grupo_de(request, request.query_params)
        receta = self.get_object()
        gastos = coste.desglose([receta], productos_habituales(grupo))[receta.id]
        productos = [g.producto for g in gastos if g.producto]
        exactos = etiquetas.exactos(productos)

        def lo_que_aporta(gasto):
            aporte = nutricion.aporte(gasto, exactos, max(receta.base_servings, 1))
            return aporte and {'valores': aporte.valores, 'exacto': aporte.exacto}

        return Response({
            'raciones': receta.base_servings,
            # Hay productos de los que aún no se ha buscado el valor exacto (ver buscar_etiquetas).
            'por_buscar': bool(etiquetas.sin_mirar(productos)),
            'lineas': [{
                'id': g.linea.id,
                'nombre': g.linea.ingredient.name,
                'cantidad': g.linea.quantity,
                'unidad': g.linea.unit,
                'coste': None if g.coste is None else round(g.coste, 4),
                'producto': resumen_de_producto(g.producto) if g.producto else None,
                'sugerido': g.sugerido,
                'nutricion': lo_que_aporta(g),
            } for g in gastos if g.cuenta],
        })

    @action(detail=True, methods=['post'])
    def buscar_etiquetas(self, request, pk=None):
        """
        Busca el valor exacto de los productos de una receta que aún no se han mirado.
        Va aparte porque consulta a otros servicios y tarda: la receta se enseña ya,
        con la estimación, y se afina cuando esto contesta.
        """
        grupo = grupo_de(request, request.data)
        receta = self.get_object()
        gastos = coste.desglose([receta], productos_habituales(grupo))[receta.id]
        return Response({'encontrados': etiquetas.buscar([g.producto for g in gastos if g.producto])})


class IngredienteDeRecetaViewSet(viewsets.GenericViewSet):
    """Qué producto se usa para un ingrediente de una receta, y cambiarlo."""
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        usuario = self.request.user
        return RecipeIngredient.objects.filter(
            Q(meal__user=usuario) | Q(meal__user__planning_groups__members=usuario)
        ).select_related('ingredient').distinct()

    @action(detail=True, methods=['get'])
    def productos(self, request, pk=None):
        linea = self.get_object()
        nombre, texto = linea.ingredient.name, (request.query_params.get('q') or '').strip()
        if texto:
            productos = buscar_en_catalogo(texto)
        else:
            productos = [p for p, _ in candidatos(nombre, linea.ingredient.category, linea.quantity, linea.unit)]
        return Response({
            'results': [{
                **resumen_de_producto(p),
                'coste': p.coste_de_usar(linea.quantity, linea.unit, nombre),
            } for p in productos],
            'catalogo_vacio': not productos and not Producto.objects.exists(),
        })

    @action(detail=True, methods=['post'])
    def elegir(self, request, pk=None):
        """Pasa a ser el habitual del grupo, también en la lista de la compra."""
        grupo = grupo_de(request, request.data)
        linea = self.get_object()
        producto = Producto.objects.filter(pk=entero(request.data, 'producto')).first()
        if producto is None:
            raise ValidationError({"producto": ["Ese producto ya no está en el catálogo."]})
        recordar_producto(grupo, linea.ingredient.name, producto, request.user)
        return Response({'producto': resumen_de_producto(producto)})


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
