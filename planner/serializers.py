from decimal import Decimal
from uuid import uuid4

from django.db import transaction
from rest_framework import serializers
from .compra import elegir_productos, huella_publica, sincronizar_lista
from . import almacen, gastos, tandas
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

    # Con esto se ponen las sobras de otro plato: toma de él lo que se come.
    leftover_of = serializers.PrimaryKeyRelatedField(
        queryset=DailyPlan.objects.all(), write_only=True, required=False)
    # De qué plato son sobras, o qué sobras deja este.
    leftover_from = serializers.SerializerMethodField()
    leftovers = serializers.SerializerMethodField()
    # Para cuántos se cocina ese día, sobras incluidas. Cero si no se cocina.
    cook_servings = serializers.SerializerMethodField()

    user_scoped_fields = {
        'leftover_of': lambda qs, user: qs.filter(group__members=user),
        'group': lambda qs, user: qs.filter(members=user),
        # Las mías y las de quienes comparten grupo conmigo: si se ven en el
        # recetario, también se pueden poner en el menú.
        'meal': lambda qs, user: qs.filter(
            Q(user=user) | Q(user__planning_groups__members=user)
        ).distinct(),
    }

    class Meta:
        model = DailyPlan
        fields = ['id', 'date', 'group', 'meal', 'meal_details', 'target_servings', 'meal_slot', 'is_eating_out', 'custom_name', 'cooked',
                  'batch', 'leftover_of', 'leftover_from', 'leftovers', 'cook_servings']
        read_only_fields = ['cooked']   # Tiene su propia acción: mueve el almacén
        extra_kwargs = {
            'meal': {'required': False, 'allow_null': True}
        }

    def _tandas(self, obj):
        """Las de todo el listado de una vez, no plato a plato."""
        cache = self.context.setdefault('_tandas', {})
        if obj.batch and obj.batch not in cache:
            listado = self.parent.instance if isinstance(self.parent, serializers.ListSerializer) else [obj]
            cache.update(tandas.tandas_de(listado))
        return cache

    @staticmethod
    def _cuando(plato):
        return {'id': plato.id, 'date': plato.date, 'meal_slot': plato.meal_slot}

    def get_leftover_from(self, obj):
        origen = tandas.de_que_sobra(obj, self._tandas(obj))
        return self._cuando(origen) if origen else None

    def get_leftovers(self, obj):
        tanda = self._tandas(obj).get(obj.batch)
        cocina = tanda and tanda.cocina and tanda.cocina.pk == obj.pk
        return [self._cuando(p) for p in tanda.sobras] if cocina else []

    def get_cook_servings(self, obj):
        return tandas.raciones_a_cocinar(obj, self._tandas(obj))

    def _poner_sobras(self, data, origen, valor):
        """Lo que se come, y la tanda, salen del plato original."""
        if origen.group_id != getattr(valor('group'), 'pk', None) or origen.pk == getattr(self.instance, 'pk', None):
            raise serializers.ValidationError({'leftover_of': ["Ese plato no está en este menú."]})
        tanda = tandas.tandas_de([origen]).get(origen.batch)
        cocina = tanda and tanda.cocina or origen
        cuando = tandas.momento(valor('date'), valor('meal_slot') or 'LUNCH')
        if cuando <= tandas.momento(cocina.date, cocina.meal_slot):
            raise serializers.ValidationError({'leftover_of': ["Las sobras tienen que ser para después de cocinarlo."]})
        if tanda and any(tandas.momento(p.date, p.meal_slot) == cuando for p in tanda.platos if p.pk != getattr(self.instance, 'pk', None)):
            raise serializers.ValidationError({'leftover_of': ["Ya están puestas ahí."]})
        data.update(meal=origen.meal, custom_name=origen.custom_name, is_eating_out=origen.is_eating_out)
        data['batch'] = origen.batch or uuid4()

    def _tanda_que_valga(self, grupo, batch, plato):
        """
        Al deshacer se vuelve a mandar la tanda que tenía. Solo vale si sigue
        habiendo algo de ella y es el mismo plato.
        """
        otros = DailyPlan.objects.filter(group=grupo, batch=batch).exclude(pk=getattr(self.instance, 'pk', None))
        platos = {(p.meal_id, p.custom_name or '') for p in otros}
        return batch if platos == {plato} else None

    def validate(self, data):
        def valor(campo):
            return data.get(campo, getattr(self.instance, campo, None))

        origen = data.pop('leftover_of', None)
        if origen is not None:
            self._poner_sobras(data, origen, valor)
        self._origen = origen

        meal, group = valor('meal'), valor('group')
        nombre = (valor('custom_name') or '').strip()

        if valor('is_eating_out') and not nombre:
            data['custom_name'] = nombre = 'Fuera de casa'

        # Un café con leche no necesita receta: basta con el nombre.
        if not meal and not nombre:
            raise serializers.ValidationError("Elige una receta o escribe qué vais a comer.")

        if origen is None and data.get('batch'):
            data['batch'] = self._tanda_que_valga(group, data['batch'], (getattr(meal, 'pk', None), nombre))

        # Las sobras de algo que ya está en el menú valen aunque su autor se haya ido.
        if origen is None and meal and group and meal.user_id != self.context['request'].user.id:
            if not group.members.filter(pk=meal.user_id).exists():
                raise serializers.ValidationError(
                    {'meal': ["Esa receta es de alguien que no está en este grupo."]}
                )

        return data

    # Si cambia algo de esto, lo que se descontó del almacén ya no vale.
    CAMBIAN_LO_COCINADO = ('meal', 'target_servings', 'date', 'batch')
    LO_QUE_SE_COME = ('meal', 'custom_name', 'is_eating_out')

    def _estrenar_tanda(self, datos):
        """Hasta que alguien pone sus sobras, un plato no tiene tanda."""
        origen = self._origen
        if origen is None or origen.batch is not None:
            return
        if not DailyPlan.objects.filter(pk=origen.pk, batch__isnull=True).update(batch=datos['batch']):
            # Otra persona acaba de poner unas: se comparte la suya.
            origen.refresh_from_db(fields=['batch'])
            datos['batch'] = origen.batch

    @transaction.atomic
    def create(self, validated_data):
        self._estrenar_tanda(validated_data)
        return super().create(validated_data)

    @transaction.atomic
    def update(self, instance, validated_data):
        self._estrenar_tanda(validated_data)
        if 'batch' not in validated_data and any(
            c in validated_data and validated_data[c] != getattr(instance, c) for c in self.LO_QUE_SE_COME
        ):
            validated_data['batch'] = None      # Ya es otro plato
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
    comprado_por = serializers.SerializerMethodField()

    user_scoped_fields = {
        'shopping_list': lambda qs, user: qs.filter(group__members=user),
    }

    class Meta:
        model = ShoppingListItem
        fields = ['id', 'shopping_list', 'name', 'quantity', 'unit', 'extra_quantity',
                  'is_purchased', 'at_home', 'is_custom', 'category', 'coste', 'paquetes',
                  'producto', 'producto_elegido', 'sugerido', 'pagado', 'comprado_por', 'client_id']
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

    def get_comprado_por(self, obj):
        """Quién lo ha cogido, si no es quien lo pregunta."""
        quien = obj.purchased_by
        if not obj.is_purchased or quien is None or quien == self.context['request'].user:
            return None
        return quien.first_name or quien.username

    def get_producto(self, obj):
        eleccion = self._eleccion(obj)
        return resumen_de_producto(eleccion.producto) if eleccion else None


class ShoppingListSerializer(UserScopedRelationsMixin, serializers.ModelSerializer):
    items = serializers.SerializerMethodField()
    otros_gastos = serializers.SerializerMethodField()
    # Con esto se pregunta después si ha cambiado algo (ver novedades).
    huella = serializers.SerializerMethodField()

    # Estos campos ya existen en el modelo, así que DRF los usará para validar
    # que vengan en el JSON (start_date, end_date, group).

    user_scoped_fields = {'group': lambda qs, user: qs.filter(members=user)}

    class Meta:
        model = ShoppingList
        fields = ['id', 'start_date', 'end_date', 'group', 'items', 'created_at',
                  'otros_gastos', 'huella']
        read_only_fields = ['items', 'created_at'] # Items se generan solos

    def get_items(self, obj):
        # Productos y gastos de toda la lista de una vez, no uno por línea.
        items = list(obj.items.select_related('producto_elegido__tipo', 'purchased_by'))
        contexto = dict(
            self.context, elecciones=elegir_productos(items, obj.group), pagado=gastos.pagado_por_linea(items),
        )
        return ShoppingListItemSerializer(items, many=True, context=contexto).data

    def get_huella(self, obj):
        return getattr(obj, 'huella', None)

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
    huella = serializers.SerializerMethodField()
    items = serializers.SerializerMethodField()

    def get_huella(self, obj):
        # Va delante de `items`: si algo cambia entre medias, se notará la próxima vez.
        return huella_publica(obj)

    def get_items(self, obj):
        # Lo que ya hay en casa no le interesa a quien va a comprar.
        pendientes = [i for i in obj.items.select_related('producto_elegido__tipo', 'purchased_by') if not i.at_home]
        contexto = dict(self.context, elecciones=elegir_productos(pendientes, obj.group))
        return [
            {k: v for k, v in item.items() if k in self.CAMPOS_PUBLICOS}
            for item in ShoppingListItemSerializer(pendientes, many=True, context=contexto).data
        ]

    CAMPOS_PUBLICOS = {'id', 'name', 'quantity', 'unit', 'extra_quantity', 'is_purchased',
                       'category', 'coste', 'paquetes', 'producto'}

    class Meta:
        model = ShoppingList
        fields = ['start_date', 'end_date', 'huella', 'items']
        read_only_fields = fields
