from decimal import Decimal

from rest_framework import serializers
from .compra import elegir_productos, sincronizar_lista
from . import almacen, gastos
from .models import DailyPlan, PantryItem, ShoppingList, ShoppingListItem
from precios.serializers import resumen_de_producto
from recipes.categorias import CATEGORIAS
from recipes.serializers import MealSerializer
from recipes.texto import clave
from .semana import lunes_de
from django.db.models import Q


class UserScopedRelationsMixin:
    """
    Limita los campos de relación a los objetos del usuario que hace la petición.

    Sin esto, `group` y `meal` aceptaban cualquier ID existente: la lectura
    estaba filtrada, pero la escritura permitía crear planes en el grupo de otro
    usuario o con recetas ajenas.
    """
    # {nombre_del_campo: función(queryset, usuario) -> queryset}
    user_scoped_fields = {}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user = getattr(self.context.get('request'), 'user', None)
        authenticated = user is not None and user.is_authenticated

        for field_name, acotar in self.user_scoped_fields.items():
            field = self.fields.get(field_name)
            if field is None or getattr(field, 'queryset', None) is None:
                continue
            field.queryset = acotar(field.queryset, user) if authenticated else field.queryset.none()


class DailyPlanSerializer(UserScopedRelationsMixin, serializers.ModelSerializer):
    # Al leer, queremos ver todos los datos de la comida (nombre, foto, etc), no solo el ID
    meal_details = MealSerializer(source='meal', read_only=True)

    user_scoped_fields = {
        'group': lambda qs, user: qs.filter(members=user),
        # Las mías y las de quienes comparten grupo conmigo: si se ven en el
        # recetario, también se pueden poner en el menú.
        'meal': lambda qs, user: qs.filter(
            Q(user=user) | Q(user__planning_groups__members=user)
        ).distinct(),
    }

    class Meta:
        model = DailyPlan
        fields = ['id', 'date', 'group', 'meal', 'meal_details', 'target_servings', 'meal_slot', 'is_eating_out', 'custom_name', 'cooked']
        read_only_fields = ['cooked']   # Tiene su propia acción: mueve el almacén
        extra_kwargs = {
            'meal': {'required': False, 'allow_null': True}
        }

    def validate(self, data):
        def valor(campo):
            return data.get(campo, getattr(self.instance, campo, None))

        meal, group = valor('meal'), valor('group')
        nombre = (valor('custom_name') or '').strip()

        if valor('is_eating_out') and not nombre:
            data['custom_name'] = nombre = 'Fuera de casa'

        # Un café con leche no necesita receta: basta con el nombre.
        if not meal and not nombre:
            raise serializers.ValidationError("Elige una receta o escribe qué vais a comer.")

        if meal and group and meal.user_id != self.context['request'].user.id:
            if not group.members.filter(pk=meal.user_id).exists():
                raise serializers.ValidationError(
                    {'meal': ["Esa receta es de alguien que no está en este grupo."]}
                )

        return data

    # Si cambia algo de esto, lo que se descontó del almacén ya no vale.
    CAMBIAN_LO_COCINADO = ('meal', 'target_servings', 'date')

    def update(self, instance, validated_data):
        cambia = any(
            c in validated_data and validated_data[c] != getattr(instance, c)
            for c in self.CAMBIAN_LO_COCINADO
        )
        if cambia and instance.cooked is not None:
            almacen.descocinar(instance)
        return super().update(instance, validated_data)


class ShoppingListItemSerializer(UserScopedRelationsMixin, serializers.ModelSerializer):
    """
    Se usa anidado (solo lectura) dentro de ShoppingListSerializer y también
    suelto en /api/shopping-list-items/, que es lo que permite marcar un
    producto como comprado o añadir uno a mano.
    """
    client_id = serializers.UUIDField(required=False, write_only=True)
    # Nulo significa "no lo sabemos", no "cero".
    coste = serializers.SerializerMethodField()
    paquetes = serializers.SerializerMethodField()
    producto = serializers.SerializerMethodField()
    sugerido = serializers.SerializerMethodField()
    pagado = serializers.SerializerMethodField()

    user_scoped_fields = {
        'shopping_list': lambda qs, user: qs.filter(group__members=user),
    }

    class Meta:
        model = ShoppingListItem
        fields = ['id', 'shopping_list', 'name', 'quantity', 'unit', 'extra_quantity',
                  'is_purchased', 'at_home', 'is_custom', 'category', 'coste', 'paquetes',
                  'producto', 'producto_elegido', 'sugerido', 'pagado', 'client_id']
        # El repetido no es un error: la vista devuelve la línea que ya había.
        validators = []
        # Lo decide la vista, no el cliente
        read_only_fields = ['is_custom', 'extra_quantity', 'producto_elegido']

    def _eleccion(self, obj):
        """
        La lista entera llega ya resuelta en el contexto. Una línea suelta (al
        tacharla, por ejemplo) se resuelve aquí.
        """
        elecciones = self.context.get('elecciones')
        if elecciones is None:
            elecciones = self.context.setdefault('_elecciones_sueltas', {})
            if obj.id not in elecciones:
                elecciones.update(
                    elegir_productos([obj], obj.shopping_list.group) or {obj.id: None}
                )
        return elecciones.get(obj.id)

    def get_coste(self, obj):
        eleccion = self._eleccion(obj)
        return eleccion.compra.coste if eleccion and eleccion.compra else None

    def get_paquetes(self, obj):
        eleccion = self._eleccion(obj)
        return eleccion.compra.paquetes if eleccion and eleccion.compra else None

    def get_sugerido(self, obj):
        eleccion = self._eleccion(obj)
        return bool(eleccion and eleccion.sugerido)

    def get_pagado(self, obj):
        """
        Lo que se apuntó al tacharlo. No tiene por qué ser lo que cuesta hoy, y es
        cero si el gasto ya consta por otro lado (un ticket).
        """
        if not obj.is_purchased:
            return None
        pagado = self.context.get('pagado')
        if pagado is None:
            pagado = gastos.pagado_por_linea([obj])
        return pagado.get(obj.id, 0)

    def get_producto(self, obj):
        eleccion = self._eleccion(obj)
        return resumen_de_producto(eleccion.producto) if eleccion else None


class ShoppingListSerializer(UserScopedRelationsMixin, serializers.ModelSerializer):
    items = serializers.SerializerMethodField()
    otros_gastos = serializers.SerializerMethodField()

    # Estos campos ya existen en el modelo, así que DRF los usará para validar
    # que vengan en el JSON (start_date, end_date, group).

    user_scoped_fields = {'group': lambda qs, user: qs.filter(members=user)}

    class Meta:
        model = ShoppingList
        fields = ['id', 'start_date', 'end_date', 'group', 'items', 'created_at',
                  'otros_gastos']
        read_only_fields = ['items', 'created_at'] # Items se generan solos

    def get_items(self, obj):
        # Productos y gastos de toda la lista de una vez, no uno por línea.
        items = list(obj.items.select_related('producto_elegido__tipo'))
        contexto = dict(
            self.context, elecciones=elegir_productos(items, obj.group), pagado=gastos.pagado_por_linea(items),
        )
        return ShoppingListItemSerializer(items, many=True, context=contexto).data

    def get_otros_gastos(self, obj):
        """
        Lo gastado esa semana aparte de lo que sigue tachado. El total lo suma el
        móvil, que sin cobertura también tiene que saberlo.
        """
        return gastos.fuera_de_la_lista(obj)

    def validate(self, data):
        start_date = data.get('start_date', getattr(self.instance, 'start_date', None))
        end_date = data.get('end_date', getattr(self.instance, 'end_date', None))
        if start_date and end_date and end_date < start_date:
            raise serializers.ValidationError(
                "La fecha final no puede ser anterior a la inicial."
            )
        if start_date and end_date and (
            (end_date - start_date).days > 62 or not 2000 <= start_date.year <= 2100
        ):
            raise serializers.ValidationError("Una lista puede abarcar dos meses como mucho.")
        return data

    def create(self, validated_data):
        """Crea la lista de esos días o, si ya existe, la pone al día."""
        return sincronizar_lista(
            validated_data['group'], validated_data['start_date'], validated_data['end_date']
        )


class PantryItemSerializer(UserScopedRelationsMixin, serializers.ModelSerializer):
    """Algo que hay en casa."""
    # Hasta cuándo conviene gastarlo: lo que se haya dicho o, si no, a ojo.
    gastar_antes = serializers.SerializerMethodField()
    corre_prisa = serializers.SerializerMethodField()

    user_scoped_fields = {'group': lambda qs, user: qs.filter(members=user)}

    class Meta:
        model = PantryItem
        fields = ['id', 'group', 'name', 'category', 'quantity', 'unit', 'is_staple', 'available',
                  'bought_on', 'use_by', 'gastar_antes', 'corre_prisa']

    def get_gastar_antes(self, obj):
        return almacen.gastar_antes_de(obj)

    def get_corre_prisa(self, obj):
        return almacen.corre_prisa(obj)

    def validate_name(self, valor):
        if not clave(valor):
            raise serializers.ValidationError("Escribe qué es.")
        repetido = self.instance and (
            PantryItem.objects.filter(group=self.instance.group, clave=clave(valor))
            .exclude(pk=self.instance.pk).exists()
        )
        if repetido:
            raise serializers.ValidationError("Ya hay otra línea con ese nombre.")
        return valor


class GastoSerializer(serializers.Serializer):
    """Algo que se ha pagado, apuntado a mano."""
    week = serializers.DateField()
    amount = serializers.DecimalField(max_digits=7, decimal_places=2, min_value=Decimal('0.01'))
    concepto = serializers.CharField(max_length=100, required=False, allow_blank=True, default='')
    # Es lo que ha costado de verdad lo tachado en la lista, no otra compra.
    sustituye = serializers.BooleanField(default=False)

    def validate_week(self, valor):
        if not 2000 <= valor.year <= 2100:
            raise serializers.ValidationError("Esa fecha no es válida.")
        return lunes_de(valor)


class LineaDeTicketSerializer(serializers.Serializer):
    """Una línea del ticket, tal como ha quedado después de revisarla."""
    texto = serializers.CharField(max_length=200)
    name = serializers.CharField(max_length=100)
    category = serializers.ChoiceField(choices=CATEGORIAS)
    quantity = serializers.FloatField(min_value=0)
    unit = serializers.CharField(max_length=20)
    incluir = serializers.BooleanField()


class TicketRevisadoSerializer(serializers.Serializer):
    fecha = serializers.DateField()
    total = serializers.DecimalField(max_digits=8, decimal_places=2)
    huella = serializers.RegexField(r'^[0-9a-f]{64}$')
    lineas = LineaDeTicketSerializer(many=True, allow_empty=False, max_length=300)


class ListaCompartidaSerializer(serializers.ModelSerializer):
    """
    Versión pública y de solo lectura, para el enlace que se manda a quien va a
    comprar. No incluye el grupo ni nada que identifique a sus miembros.
    """
    items = serializers.SerializerMethodField()

    def get_items(self, obj):
        # Lo que ya hay en casa no le interesa a quien va a comprar.
        pendientes = [i for i in obj.items.select_related('producto_elegido__tipo') if not i.at_home]
        contexto = dict(self.context, elecciones=elegir_productos(pendientes, obj.group))
        return [
            {k: v for k, v in item.items() if k in self.CAMPOS_PUBLICOS}
            for item in ShoppingListItemSerializer(pendientes, many=True, context=contexto).data
        ]

    CAMPOS_PUBLICOS = {'id', 'name', 'quantity', 'unit', 'extra_quantity', 'is_purchased',
                       'category', 'coste', 'paquetes', 'producto'}

    class Meta:
        model = ShoppingList
        fields = ['start_date', 'end_date', 'items']
        read_only_fields = fields
