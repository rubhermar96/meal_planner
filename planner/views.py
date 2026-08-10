from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from django.db import transaction
from .models import DailyPlan, ShoppingList, ShoppingListItem
from .serializers import DailyPlanSerializer, ShoppingListSerializer # <--- Asegúrate de tener este serializer (lo creamos ahora)


class DailyPlanViewSet(viewsets.ModelViewSet):
    queryset = DailyPlan.objects.all()
    serializer_class = DailyPlanSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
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
        return super().get_queryset().filter(group__members=self.request.user)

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
