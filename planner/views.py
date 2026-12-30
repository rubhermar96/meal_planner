from collections import defaultdict
from datetime import timedelta
from uuid import uuid4

from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404

from rest_framework import generics, viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from meal_backend.parametros import entero, fecha, grupo_de
from precios.catalogo import buscar as buscar_en_catalogo, candidatos
from precios.models import Producto
from precios.serializers import resumen_de_producto
from precios.servicio import recordar_producto
from recipes.servicio import obtener_ingrediente
from recipes.texto import clave
from . import almacen, compra, gastos, semana, ticket
from .models import DailyPlan, Gasto, PantryItem, ShoppingList, ShoppingListItem, Ticket
from .serializers import (
    DailyPlanSerializer,
    GastoSerializer,
    ListaCompartidaSerializer,
    PantryItemSerializer,
    ShoppingListSerializer,
    ShoppingListItemSerializer,
    TicketRevisadoSerializer,
)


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
        parametros = self.request.query_params
        grupo = entero(parametros, 'group')
        if grupo is not None:
            queryset = queryset.filter(group_id=grupo)

        desde = fecha(parametros, 'start_date', obligatorio=False)
        hasta = fecha(parametros, 'end_date', obligatorio=False)
        if desde and hasta:
            queryset = queryset.filter(date__range=[desde, hasta])
        return queryset

    def _grupo(self, datos):
        return grupo_de(self.request, datos)

    def list(self, request, *args, **kwargs):
        # Antes de enseñar la semana, lo de días pasados se da por cocinado.
        if request.query_params.get('group'):
            almacen.poner_al_dia(self._grupo(request.query_params))
        return super().list(request, *args, **kwargs)

    def perform_destroy(self, instance):
        # Si se quita es que no se hizo: lo que se descontó vuelve.
        if instance.consumed:
            almacen.descocinar(instance)
        instance.delete()

    @action(detail=True, methods=['post'])
    def cook(self, request, pk=None):
        """
        Marca un plato como hecho (y descuenta los ingredientes), como no hecho
        (y los devuelve) o como pendiente, con cooked: true, false o null.
        """
        plan = self.get_object()
        hecho = request.data.get('cooked')
        if hecho not in (True, False, None):
            raise ValidationError({"cooked": ["Tiene que ser true, false o null."]})
        if hecho:
            almacen.cocinar(plan)
        else:
            almacen.descocinar(plan, cocinado=hecho)
        return Response({**self.get_serializer(plan).data, 'consumed': plan.consumed})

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
        return self._creados(semana.completar(grupo, fecha(request.data, 'start_date')))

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

        desplazados = semana.mover(plan, fecha(request.data, 'date'), franja)
        return Response({
            "plan": self.get_serializer(plan).data,
            "intercambiado_con": [d.meal.name if d.meal else d.custom_name for d in desplazados],
        })

    @action(detail=False, methods=['post'])
    def undo(self, request):
        """Quita de una vez los platos que añadió una acción en bloque."""
        ids = request.data.get('ids')
        if not isinstance(ids, list) or len(ids) > 100:
            raise ValidationError({"ids": ["Tiene que ser una lista de identificadores."]})
        ids = [entero({'ids': i}, 'ids', obligatorio=True) for i in ids]
        planes = list(self.get_queryset().filter(pk__in=ids))
        for plan in planes:
            self.perform_destroy(plan)
        return Response({"borrados": len(planes)})

    @action(detail=False, methods=['post'])
    def copy_week(self, request):
        """
        Copia la planificación de una semana a otra.

        Planificar cada semana desde cero, casilla a casilla, era el mayor coste
        de uso de la aplicación: en la práctica se repiten muchos platos.
        """
        grupo = self._grupo(request.data)
        origen = fecha(request.data, 'source_start')
        destino = fecha(request.data, 'target_start')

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

        # Lo que se cocinaba junto se sigue cocinando junto, pero en una tanda nueva.
        tandas = defaultdict(uuid4)
        nuevos = []
        for plan in originales:
            dia = plan.date + desplazamiento
            if (dia, plan.meal_slot, plan.meal_id, plan.custom_name) in existentes:
                continue
            nuevos.append(DailyPlan(
                group=grupo,
                date=dia,
                meal=plan.meal,
                meal_slot=plan.meal_slot,
                target_servings=plan.target_servings,
                is_eating_out=plan.is_eating_out,
                custom_name=plan.custom_name,
                batch=tandas[plan.batch] if plan.batch else None,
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

        dia = fecha(request.data, 'date')
        franja = request.data.get('meal_slot', original.meal_slot)

        copia = DailyPlan.objects.create(
            group=original.group,
            date=dia,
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
        filtros = {
            'group_id': entero(parametros, 'group'),
            'start_date': fecha(parametros, 'start_date', obligatorio=False),
            'end_date': fecha(parametros, 'end_date', obligatorio=False),
        }
        queryset = queryset.filter(**{k: v for k, v in filtros.items() if v is not None})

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


    @action(detail=True, methods=['get'])
    def novedades(self, request, pk=None):
        """
        La lista puesta al día si ha cambiado algo desde ?huella=; si no, nada (204).
        La interfaz lo pregunta cada pocos segundos mientras se está mirando.
        """
        lista = self.get_object()
        if request.query_params.get('huella') == compra.huella(lista.group, lista.start_date, lista.end_date):
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(self.get_serializer(
            compra.sincronizar_lista(lista.group, lista.start_date, lista.end_date)).data)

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

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = serializer.validated_data
        if datos.get('client_id'):
            ya = datos['shopping_list'].items.filter(client_id=datos['client_id']).first()
            if ya is not None:
                return Response(self.get_serializer(ya).data)
        self.perform_create(serializer)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def perform_create(self, serializer):
        # Todo lo que se crea por esta vía es manual, así que sobrevive a las
        # puestas al día de la lista.
        #
        # Se da de alta como ingrediente para que tenga pasillo y para que el
        # producto que se elija se recuerde: antes lo añadido a mano se quedaba
        # siempre sin precio.
        ingrediente = obtener_ingrediente(self.request.user, serializer.validated_data['name'])
        serializer.save(is_custom=True, category=ingrediente.category)

    @transaction.atomic
    def perform_update(self, serializer):
        """
        Tachar algo lo mete en el almacén; decir que ya se tiene, también. Y al
        revés cuando se deshace.
        """
        # Dos personas pueden tachar lo mismo a la vez. La segunda espera su turno y
        # vuelve a leer la línea: con la de antes, se compraría dos veces.
        item = serializer.instance
        almacen.bloquear(item.shopping_list.group)
        try:
            item.refresh_from_db()
        except ShoppingListItem.DoesNotExist:
            raise NotFound()

        antes = (item.is_purchased, item.at_home)
        pasillo = item.category
        tachado = serializer.validated_data.get('is_purchased', item.is_purchased)
        quien = {} if tachado == item.is_purchased else {'purchased_by': self.request.user if tachado else None}
        item = serializer.save(**quien)
        if item.category != pasillo:
            compra.cambiar_de_pasillo(item)
        if item.is_purchased and not antes[0]:
            compra.comprar(item)
        elif antes[0] and not item.is_purchased:
            compra.devolver(item)
        elif item.at_home and not antes[1]:
            compra.ya_lo_tengo(item)
        elif antes[1] and not item.at_home:
            compra.devolver(item, de_verdad_no_hay=True)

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
            precio = producto.compra_para(item.quantity, item.unit, item.name)
            resultado.append({
                **resumen_de_producto(producto),
                'paquetes': precio.paquetes if precio else None,
                'coste': precio.coste if precio else None,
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
        producto = Producto.objects.filter(pk=entero(request.data, 'producto')).first()
        if producto is None:
            raise ValidationError({"producto": ["Ese producto ya no está en el catálogo."]})

        item.producto_elegido = producto
        item.save(update_fields=['producto_elegido'])
        if request.data.get('recordar'):
            recordar_producto(item.shopping_list.group, item.name, producto, request.user)

        return Response(self.get_serializer(item).data)


class PantryViewSet(viewsets.ModelViewSet):
    """Lo que hay en casa. Las reglas de qué entra y qué sale están en almacen.py."""
    queryset = PantryItem.objects.all()
    serializer_class = PantryItemSerializer

    def get_queryset(self):
        queryset = super().get_queryset().filter(group__members=self.request.user)
        grupo = entero(self.request.query_params, 'group')
        return queryset if grupo is None else queryset.filter(group_id=grupo)

    def list(self, request, *args, **kwargs):
        almacen.poner_al_dia(grupo_de(request, request.query_params))
        return super().list(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        """Añade; si ya había de eso, lo suma."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = serializer.validated_data
        # Como ingrediente, para que tenga el mismo nombre y pasillo que en las recetas.
        ingrediente = obtener_ingrediente(request.user, datos['name'])
        almacen.guardar(
            datos['group'], ingrediente.name, datos.get('quantity'), datos.get('unit', ''),
            datos.get('category') or ingrediente.category, comprado=datos.get('bought_on'),
            gastar_antes=datos.get('use_by'),
        )
        item = PantryItem.objects.get(group=datos['group'], clave=clave(ingrediente.name))
        return Response(self.get_serializer(item).data, status=status.HTTP_201_CREATED)

    def perform_update(self, serializer):
        item = serializer.save()
        if item.is_staple and item.quantity is not None:
            item.quantity, item.unit, item.use_by = None, '', None
            item.save()
        elif not item.is_staple and not item.available:
            item.delete()      # "Se ha acabado"

    @action(detail=False, methods=['get'])
    def suggestions(self, request):
        """Qué se puede cocinar con lo que hay, y qué falta para lo demás."""
        grupo = grupo_de(request, request.query_params)
        almacen.poner_al_dia(grupo)
        return Response(almacen.sugerencias(grupo))

    @action(detail=False, methods=['post'])
    def ticket(self, request):
        """
        Lee el PDF de un ticket y propone qué es cada línea. No guarda nada: eso
        lo hace save_ticket, cuando alguien lo ha revisado.
        """
        grupo = grupo_de(request, request.data)
        fichero = request.FILES.get('file')
        if fichero is None:
            raise ValidationError({"error": "Falta el PDF del ticket."})
        if fichero.size > ticket.MAXIMO_BYTES:
            raise ValidationError({"error": "Ese fichero es demasiado grande para ser un ticket."})
        try:
            leido = ticket.leer(ticket.texto_del_pdf(fichero.read()))
        except ticket.TicketIlegible as e:
            raise ValidationError({"error": str(e)})

        return Response({
            'fecha': leido.fecha,
            'total': leido.total,
            'cuadra': leido.cuadra,
            'huella': leido.huella,
            'repetido': Ticket.objects.filter(group=grupo, huella=leido.huella).exists(),
            'lineas': ticket.reconocer(leido, grupo),
        })

    @action(detail=False, methods=['post'])
    def save_ticket(self, request):
        """Guarda las líneas ya revisadas de un ticket."""
        grupo = grupo_de(request, request.data)
        datos = TicketRevisadoSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        entradas, repetidas = ticket.guardar(grupo, **datos.validated_data)
        return Response({'guardados': entradas, 'ya_estaban': repetidas}, status=status.HTTP_201_CREATED)


class GastoViewSet(viewsets.GenericViewSet):
    """Lo gastado en la compra de cada semana. Las reglas están en gastos.py."""
    serializer_class = GastoSerializer
    queryset = Gasto.objects.all()

    def get_queryset(self):
        return super().get_queryset().filter(group__members=self.request.user)

    def list(self, request):
        grupo = grupo_de(request, request.query_params)
        return Response(gastos.de_la_semana(grupo, semana.lunes_de(fecha(request.query_params, 'week'))))

    def create(self, request):
        grupo = grupo_de(request, request.data)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        datos = serializer.validated_data
        gasto = gastos.apuntar(grupo, datos['week'], datos['amount'], datos['concepto'].strip(), datos['sustituye'])
        return Response({'id': gasto.id}, status=status.HTTP_201_CREATED)

    def destroy(self, request, pk=None):
        # Lo tachado se quita destachándolo, y un ticket no se puede volver a leer.
        get_object_or_404(self.get_queryset(), pk=entero({'pk': pk}, 'pk'), origen=Gasto.MANUAL).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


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
        return ShoppingList.objects.filter(share_token__isnull=False)

    def retrieve(self, request, *args, **kwargs):
        # Con ?huella= solo contesta si ha cambiado algo.
        if request.query_params.get('huella') == compra.huella_publica(self.get_object()):
            return Response(status=status.HTTP_204_NO_CONTENT)
        return super().retrieve(request, *args, **kwargs)
