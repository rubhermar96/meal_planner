from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from django.db import transaction
from .models import DailyPlan, ShoppingList, ShoppingListItem
from .serializers import (
    DailyPlanSerializer,
    ShoppingListSerializer,
    ShoppingListItemSerializer,
)


class DailyPlanViewSet(viewsets.ModelViewSet):
    queryset = DailyPlan.objects.all()
    serializer_class = DailyPlanSerializer

    def get_queryset(self):
        # meal_details serializa la receta entera con sus ingredientes, así que
        # sin el prefetch cada plan de la semana disparaba varias consultas.
        queryset = super().get_queryset().prefetch_related('meal__ingredients__ingredient')
        # Filtro de seguridad: Solo mis grupos
        queryset = queryset.filter(group__members=self.request.user)

        # Filtro específico si el frontend manda ?group=5
        group_id = self.request.query_params.get('group')
        if group_id:
            queryset = queryset.filter(group_id=group_id)

        start_date = self.request.query_params.get('start_date')
        end_date = self.request.query_params.get('end_date')
        if start_date and end_date:
            queryset = queryset.filter(date__range=[start_date, end_date])
        return queryset

class ShoppingListViewSet(viewsets.ModelViewSet):
    queryset = ShoppingList.objects.all()
    serializer_class = ShoppingListSerializer

    def get_queryset(self):
        # Sin este filtro el viewset devolvía (y dejaba borrar) las listas de
        # todos los grupos de la plataforma.
        queryset = (
            super().get_queryset()
            .filter(group__members=self.request.user)
            .prefetch_related('items')
        )

        # Filtros para que el frontend pueda recuperar la lista ya generada de
        # un rango en vez de crear una nueva cada vez que se abre la página.
        parametros = self.request.query_params
        if parametros.get('group'):
            queryset = queryset.filter(group_id=parametros['group'])
        if parametros.get('start_date'):
            queryset = queryset.filter(start_date=parametros['start_date'])
        if parametros.get('end_date'):
            queryset = queryset.filter(end_date=parametros['end_date'])

        return queryset.order_by('-created_at')

    @action(detail=False, methods=['post'])
    def generate(self, request):
        # El grupo es obligatorio y el serializer comprueba que sea uno de los
        # del usuario. Antes se asumía group=2 cuando no venía, así que un
        # usuario sin grupo activo acababa generando la lista de otra persona.
        serializer = self.get_serializer(data=request.data)

        # Validamos (DRF comprueba fechas correctas, tipos, pertenencia al grupo...)
        serializer.is_valid(raise_exception=True)

        # Guardamos (Esto dispara el método .create() del serializer con la lógica)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ShoppingListItemViewSet(viewsets.ModelViewSet):
    """
    Items sueltos de la lista de la compra.

    Existe para que marcar un producto como comprado se guarde en el servidor:
    antes el tachado vivía solo en el estado de React y se perdía al recargar.
    También permite añadir productos que no vienen de ninguna receta.
    """
    queryset = ShoppingListItem.objects.all()
    serializer_class = ShoppingListItemSerializer

    def get_queryset(self):
        return super().get_queryset().filter(
            shopping_list__group__members=self.request.user
        )

    def perform_create(self, serializer):
        # Todo lo que se crea por esta vía es manual, así que sobrevive a las
        # regeneraciones de la lista.
        serializer.save(is_custom=True)
