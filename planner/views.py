from datetime import date, timedelta

from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response

from users.models import PlanningGroup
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

    @action(detail=False, methods=['post'])
    def copy_week(self, request):
        """
        Copia la planificación de una semana a otra.

        Planificar cada semana desde cero, casilla a casilla, era el mayor coste
        de uso de la aplicación: en la práctica se repiten muchos platos.
        """
        grupo = PlanningGroup.objects.filter(
            pk=request.data.get('group'), members=request.user
        ).first()
        if grupo is None:
            return Response({"group": ["Selecciona un grupo al que pertenezcas."]}, status=400)

        try:
            origen = date.fromisoformat(request.data['source_start'])
            destino = date.fromisoformat(request.data['target_start'])
        except (KeyError, TypeError, ValueError):
            return Response(
                {"error": "Indica source_start y target_start con formato AAAA-MM-DD."},
                status=400,
            )

        if origen == destino:
            return Response({"error": "El origen y el destino son la misma semana."}, status=400)

        desplazamiento = destino - origen
        originales = DailyPlan.objects.filter(
            group=grupo, date__range=[origen, origen + timedelta(days=6)]
        )

        # Lo que ya hay en la semana destino, para no duplicar si se pulsa dos veces.
        existentes = {
            (p.date, p.meal_slot, p.meal_id, p.custom_name)
            for p in DailyPlan.objects.filter(
                group=grupo, date__range=[destino, destino + timedelta(days=6)]
            )
        }

        nuevos = []
        for plan in originales:
            fecha = plan.date + desplazamiento
            if (fecha, plan.meal_slot, plan.meal_id, plan.custom_name) in existentes:
                continue
            nuevos.append(DailyPlan(
                group=grupo,
                date=fecha,
                meal=plan.meal,
                meal_slot=plan.meal_slot,
                target_servings=plan.target_servings,
                is_eating_out=plan.is_eating_out,
                custom_name=plan.custom_name,
            ))

        DailyPlan.objects.bulk_create(nuevos)

        return Response({
            "copiados": len(nuevos),
            "omitidos": originales.count() - len(nuevos),
        }, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def duplicate(self, request, pk=None):
        """Copia una comida a otro día (y opcionalmente a otra franja)."""
        original = self.get_object()

        try:
            fecha = date.fromisoformat(request.data['date'])
        except (KeyError, TypeError, ValueError):
            return Response({"error": "Indica la fecha con formato AAAA-MM-DD."}, status=400)

        franja = request.data.get('meal_slot', original.meal_slot)

        copia = DailyPlan.objects.create(
            group=original.group,
            date=fecha,
            meal=original.meal,
            meal_slot=franja,
            target_servings=original.target_servings,
            is_eating_out=original.is_eating_out,
            custom_name=original.custom_name,
        )
        serializer = self.get_serializer(copia)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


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
