from datetime import date, timedelta

from django.conf import settings

from rest_framework import generics, viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from precios.catalogo import buscar as buscar_en_catalogo, candidatos
from precios.models import Producto
from precios.servicio import recordar_producto
from recipes.servicio import obtener_ingrediente
from users.models import PlanningGroup
from . import semana
from .models import DailyPlan, ShoppingList, ShoppingListItem
from .serializers import (
    DailyPlanSerializer,
    ListaCompartidaSerializer,
    ShoppingListSerializer,
    ShoppingListItemSerializer,
    resumen_de_producto,
)


def _fecha(datos, campo):
    """La fecha de ese campo, o un 400 que diga cuál falta o está mal."""
    try:
        return date.fromisoformat(datos[campo])
    except (KeyError, TypeError, ValueError):
        raise ValidationError({"error": f"Indica {campo} con formato AAAA-MM-DD."})


class DailyPlanViewSet(viewsets.ModelViewSet):
    queryset = DailyPlan.objects.all()
    serializer_class = DailyPlanSerializer

    def get_queryset(self):
        # meal_details serializa la receta entera con sus ingredientes, así que
        # sin el prefetch cada plan de la semana disparaba varias consultas.
        queryset = (
            super().get_queryset()
            .select_related('meal__user')
            .prefetch_related('meal__ingredients__ingredient', 'meal__favorited_by')
        )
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

    def _grupo(self, datos):
        try:
            grupo = PlanningGroup.objects.filter(
                pk=datos.get('group'), members=self.request.user
            ).first()
        except (TypeError, ValueError):
            grupo = None
        if grupo is None:
            raise ValidationError({"group": ["Selecciona un grupo al que pertenezcas."]})
        return grupo

    def _creados(self, planes):
        """
        Los ID van aparte para poder deshacerlo de una vez (ver undo): quien
        completa la semana sin querer no tiene que ir quitando plato a plato.
        """
        return Response({"creados": len(planes), "ids": [p.id for p in planes]},
                        status=status.HTTP_201_CREATED)

    @action(detail=False, methods=['get'])
    def history(self, request):
        """Cuándo se comió cada receta por última vez y a qué horas se suele tomar."""
        return Response(semana.historial(self._grupo(request.query_params)))

    @action(detail=False, methods=['post'])
    def fill_week(self, request):
        """Completa las comidas y cenas que faltan en una semana."""
        grupo = self._grupo(request.data)
        return self._creados(semana.completar(grupo, _fecha(request.data, 'start_date')))

    @action(detail=True, methods=['post'])
    def repeat(self, request, pk=None):
        """Repite este plato en los días libres de su semana."""
        return self._creados(semana.repetir(self.get_object()))

    @action(detail=True, methods=['post'])
    def move(self, request, pk=None):
        """Mueve un plato; si el destino está ocupado, los intercambia."""
        plan = self.get_object()
        franja = request.data.get('meal_slot', plan.meal_slot)
        if franja not in dict(DailyPlan.SLOT_CHOICES):
            raise ValidationError({"meal_slot": ["Esa comida no existe."]})

        desplazados = semana.mover(plan, _fecha(request.data, 'date'), franja)
        return Response({
            "plan": self.get_serializer(plan).data,
            "intercambiado_con": [d.meal.name if d.meal else d.custom_name for d in desplazados],
        })

    @action(detail=False, methods=['post'])
    def undo(self, request):
        """Quita de una vez los platos que añadió una acción en bloque."""
        ids = request.data.get('ids')
        if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
            raise ValidationError({"ids": ["Tiene que ser una lista de identificadores."]})
        borrados, _ = self.get_queryset().filter(pk__in=ids).delete()
        return Response({"borrados": borrados})

    @action(detail=False, methods=['post'])
    def copy_week(self, request):
        """
        Copia la planificación de una semana a otra.

        Planificar cada semana desde cero, casilla a casilla, era el mayor coste
        de uso de la aplicación: en la práctica se repiten muchos platos.
        """
        grupo = self._grupo(request.data)
        origen = _fecha(request.data, 'source_start')
        destino = _fecha(request.data, 'target_start')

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
            "ids": [p.id for p in nuevos],
            "omitidos": originales.count() - len(nuevos),
        }, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def duplicate(self, request, pk=None):
        """Copia una comida a otro día (y opcionalmente a otra franja)."""
        original = self.get_object()

        fecha = _fecha(request.data, 'date')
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
            .select_related('group')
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


    @action(detail=True, methods=['post'])
    def share(self, request, pk=None):
        """Genera (o reutiliza) el enlace público de la lista."""
        lista = self.get_object()
        token = lista.compartir()
        return Response({
            "share_token": str(token),
            "url": f"{settings.FRONTEND_URL.rstrip('/')}/compra/{token}",
        })

    @action(detail=True, methods=['post'])
    def unshare(self, request, pk=None):
        """Revoca el enlace: quien lo tuviera deja de ver la lista."""
        lista = self.get_object()
        lista.dejar_de_compartir()
        return Response({"status": "El enlace ya no funciona"})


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
        # puestas al día de la lista.
        #
        # Se da de alta como ingrediente para que tenga pasillo y para que el
        # producto que se elija se recuerde: antes lo añadido a mano se quedaba
        # siempre sin precio.
        ingrediente = obtener_ingrediente(self.request.user, serializer.validated_data['name'])
        serializer.save(is_custom=True, category=ingrediente.category)

    @action(detail=True, methods=['get'])
    def productos(self, request, pk=None):
        """
        Qué se puede comprar para esta línea, y cuánto costaría.

        Sin ?q= propone los que encajan con el ingrediente; con ?q= busca en todo
        el catálogo.
        """
        item = self.get_object()
        texto = (request.query_params.get('q') or '').strip()
        if texto:
            productos = buscar_en_catalogo(texto)
        else:
            productos = [p for p, _ in candidatos(item.name, item.category, item.quantity, item.unit)]

        resultado = []
        for producto in productos:
            compra = producto.compra_para(item.quantity, item.unit)
            resultado.append({
                **resumen_de_producto(producto),
                'paquetes': compra.paquetes if compra else None,
                'coste': compra.coste if compra else None,
            })
        return Response({
            'results': resultado,
            'catalogo_vacio': not resultado and not Producto.objects.exists(),
        })

    @action(detail=True, methods=['post'])
    def elegir(self, request, pk=None):
        """
        Fija el producto de esta línea. Con `recordar`, además pasa a ser el
        habitual del grupo; sin él, solo cambia esta lista.
        """
        item = self.get_object()
        try:
            producto = Producto.objects.filter(pk=request.data.get('producto')).first()
        except (TypeError, ValueError):
            producto = None
        if producto is None:
            raise ValidationError({"producto": ["Ese producto ya no está en el catálogo."]})

        item.producto_elegido = producto
        item.save(update_fields=['producto_elegido'])
        if request.data.get('recordar'):
            recordar_producto(item.shopping_list.group, item.name, producto)

        return Response(self.get_serializer(item).data)


class ListaCompartidaView(generics.RetrieveAPIView):
    """
    Lista de la compra en modo público, para quien va al supermercado sin tener
    cuenta. Solo lectura y sin datos del grupo ni de sus miembros.
    """
    permission_classes = [AllowAny]
    # Sin esto, quien tuviera una sesión caducada en el navegador recibía un 401
    # en vez de la lista.
    authentication_classes = []
    serializer_class = ListaCompartidaSerializer
    lookup_field = 'share_token'
    lookup_url_kwarg = 'token'

    def get_queryset(self):
        # share_token nulo significa "no compartida": esas no se sirven.
        return ShoppingList.objects.filter(share_token__isnull=False).prefetch_related('items')
