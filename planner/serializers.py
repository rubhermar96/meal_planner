from rest_framework import serializers
from .models import DailyPlan, PantryItem, ShoppingList, ShoppingListItem, Meal
from recipes.serializers import MealSerializer
from recipes.categorias import CATEGORIA_POR_DEFECTO, ORDEN
from recipes.units import normalize_unit
from precios.servicio import productos_por_nombre, tipos_por_nombre
from django.db import transaction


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
        'meal': lambda qs, user: qs.filter(user=user),
    }

    class Meta:
        model = DailyPlan
        fields = ['id', 'date', 'group', 'meal', 'meal_details', 'target_servings', 'meal_slot', 'is_eating_out', 'custom_name']
        extra_kwargs = {
            'meal': {'required': False, 'allow_null': True}
        }

    def validate(self, data):
        # Si estamos editando (PATCH/PUT), usamos valores de la instancia si no vienen en data
        if self.instance:
            meal = data.get('meal', self.instance.meal)
            is_eating_out = data.get('is_eating_out', self.instance.is_eating_out)
            custom_name = data.get('custom_name', self.instance.custom_name)
        else:
            meal = data.get('meal')
            is_eating_out = data.get('is_eating_out')
            custom_name = data.get('custom_name')

        # Lógica de validación: O hay receta, O es comer fuera
        if not meal and not is_eating_out:
            raise serializers.ValidationError("Debes seleccionar una receta o indicar que comes fuera.")
        
        # Si es comer fuera, el nombre es obligatorio
        if is_eating_out and not custom_name:
            raise serializers.ValidationError("Si comes fuera, debes indicar el nombre del sitio.")

        return data

class ShoppingListItemSerializer(UserScopedRelationsMixin, serializers.ModelSerializer):
    """
    Se usa anidado (solo lectura) dentro de ShoppingListSerializer y también
    suelto en /api/shopping-list-items/, que es lo que permite marcar un
    producto como comprado o añadir uno a mano.
    """
    # Se rellenan desde ShoppingListSerializer, que resuelve los precios de toda
    # la lista de una vez. Nulo significa "no lo sabemos", no "cero".
    coste = serializers.SerializerMethodField()
    producto = serializers.SerializerMethodField()
    tipo = serializers.SerializerMethodField()

    user_scoped_fields = {
        'shopping_list': lambda qs, user: qs.filter(group__members=user),
    }

    class Meta:
        model = ShoppingListItem
        fields = ['id', 'shopping_list', 'name', 'quantity', 'unit', 'is_purchased',
                  'is_custom', 'category', 'coste', 'producto', 'producto_elegido', 'tipo']
        read_only_fields = ['is_custom']  # Lo decide la vista, no el cliente

    def _producto_de(self, obj):
        """
        Qué producto se usa para esta línea, por orden de prioridad:
          1. el elegido para ESTA lista,
          2. el preferido del ingrediente,
          3. ninguno (la línea se queda sin precio).
        """
        if obj.producto_elegido_id:
            return obj.producto_elegido

        productos = self.context.get('productos_por_nombre') or {}
        return productos.get((obj.name or '').strip().lower())

    def get_tipo(self, obj):
        """Tipo genérico ('Arroz'), para poder ofrecer los candidatos."""
        tipos = self.context.get('tipos_por_nombre') or {}
        tipo = tipos.get((obj.name or '').strip().lower())
        if tipo is None:
            return None
        return {'id': tipo.id, 'nombre': tipo.nombre}

    def get_coste(self, obj):
        producto = self._producto_de(obj)
        if producto is None:
            return None
        return producto.coste_de(obj.quantity, obj.unit)

    def get_producto(self, obj):
        producto = self._producto_de(obj)
        if producto is None:
            return None
        return {
            'id': producto.id,
            'nombre': producto.nombre,
            'miniatura': producto.miniatura,
            'precio': producto.precio,
            'precio_referencia': producto.precio_referencia,
            'unidad_referencia': producto.unidad_referencia,
            'precio_bajado': producto.precio_bajado,
            'actualizado_en': producto.actualizado_en,
        }

class ShoppingListSerializer(UserScopedRelationsMixin, serializers.ModelSerializer):
    items = serializers.SerializerMethodField()
    coste_estimado = serializers.SerializerMethodField()

    # Estos campos ya existen en el modelo, así que DRF los usará para validar
    # que vengan en el JSON (start_date, end_date, group).

    user_scoped_fields = {'group': lambda qs, user: qs.filter(members=user)}

    class Meta:
        model = ShoppingList
        fields = ['id', 'start_date', 'end_date', 'group', 'items', 'created_at',
                  'coste_estimado']
        read_only_fields = ['items', 'created_at'] # Items se generan solos

    def _productos(self, obj):
        """Precios de toda la lista en una sola consulta, no uno por línea."""
        if not hasattr(self, '_cache_productos'):
            nombres = [item.name for item in obj.items.all()]
            self._cache_productos = productos_por_nombre(nombres)
            self._cache_tipos = tipos_por_nombre(nombres)
        return self._cache_productos

    def get_items(self, obj):
        contexto = dict(
            self.context,
            productos_por_nombre=self._productos(obj),
            tipos_por_nombre=self._cache_tipos,
        )
        return ShoppingListItemSerializer(obj.items.all(), many=True, context=contexto).data

    def get_coste_estimado(self, obj):
        """
        Suma de lo que sí sabemos. Se acompaña de cuántas líneas quedan sin
        precio, para que nadie lea el total como si fuera la compra entera.
        """
        productos = self._productos(obj)
        total = 0
        con_precio = sin_precio = 0

        for item in obj.items.all():
            producto = item.producto_elegido or productos.get((item.name or '').strip().lower())
            coste = producto.coste_de(item.quantity, item.unit) if producto else None
            if coste is None:
                sin_precio += 1
            else:
                total += coste
                con_precio += 1

        if con_precio == 0:
            return None

        return {
            'total': round(total, 2),
            'lineas_con_precio': con_precio,
            'lineas_sin_precio': sin_precio,
        }

    def validate(self, data):
        start_date = data.get('start_date', getattr(self.instance, 'start_date', None))
        end_date = data.get('end_date', getattr(self.instance, 'end_date', None))
        if start_date and end_date and end_date < start_date:
            raise serializers.ValidationError(
                "La fecha final no puede ser anterior a la inicial."
            )
        return data

    def create(self, validated_data):
        """
        Genera (o regenera) la lista de un grupo para un rango de fechas.

        Es idempotente a propósito: antes cada clic en "Generar" creaba una
        lista nueva, así que la tabla se llenaba de listas huérfanas y no había
        forma de volver a la anterior. Ahora se reutiliza la del mismo rango y:
          - se respeta lo que ya estaba tachado,
          - se conservan los productos añadidos a mano.
        """
        group = validated_data['group']
        start_date = validated_data['start_date']
        end_date = validated_data['end_date']

        totales = self._calcular_totales(group, start_date, end_date)
        totales = self._descontar_despensa(group, totales)

        with transaction.atomic():
            shopping_list = (
                ShoppingList.objects
                .filter(group=group, start_date=start_date, end_date=end_date)
                .order_by('-created_at')
                .first()
            )
            if shopping_list is None:
                shopping_list = ShoppingList.objects.create(**validated_data)

            generados = shopping_list.items.filter(is_custom=False)
            ya_comprados = {
                (item.name.lower(), item.unit)
                for item in generados
                if item.is_purchased
            }
            generados.delete()

            ShoppingListItem.objects.bulk_create([
                ShoppingListItem(
                    shopping_list=shopping_list,
                    name=nombre,
                    quantity=round(cantidad, 2),
                    unit=unidad,
                    category=categoria,
                    is_purchased=(nombre.lower(), unidad) in ya_comprados,
                )
                # bulk_create no pasa por save(), así que la categoría se fija
                # aquí. El orden de lectura lo decide Meta.ordering; agrupar por
                # pasillo es cosa de quien lo pinta.
                for (nombre, unidad), (cantidad, categoria) in sorted(
                    totales.items(), key=lambda t: (ORDEN.get(t[1][1], 99), t[0][0].lower())
                )
            ])

        return shopping_list

    @staticmethod
    def _calcular_totales(group, start_date, end_date):
        """Suma los ingredientes de los planes del rango, escalados por raciones."""
        plans = DailyPlan.objects.filter(
            group=group,
            date__range=[start_date, end_date],
            is_eating_out=False,
            meal__isnull=False,  # Un plan sin receta no aporta ingredientes
        ).select_related('meal').prefetch_related('meal__ingredients__ingredient')

        totales = {}
        for plan in plans:
            # Cálculo de ratio (Raciones deseadas / Raciones base)
            # Evitamos división por cero si la receta estuviera mal
            base = plan.meal.base_servings if plan.meal.base_servings > 0 else 1
            ratio = plan.target_servings / base

            for recipe_ing in plan.meal.ingredients.all():
                clave = (recipe_ing.ingredient.name, normalize_unit(recipe_ing.unit))
                acumulado, _ = totales.get(clave, (0, CATEGORIA_POR_DEFECTO))
                totales[clave] = (
                    acumulado + recipe_ing.quantity * ratio,
                    recipe_ing.ingredient.category,
                )

        return totales

    @staticmethod
    def _descontar_despensa(group, totales):
        """Resta lo que ya hay en casa; lo que quede a cero desaparece."""
        despensa = {
            (item.name.lower(), item.unit): item.quantity
            for item in PantryItem.objects.filter(group=group)
        }
        if not despensa:
            return totales

        resultado = {}
        for (nombre, unidad), (cantidad, categoria) in totales.items():
            disponible = despensa.get((nombre.lower(), unidad), 0)
            pendiente = round(cantidad - disponible, 2)
            if pendiente > 0:
                resultado[(nombre, unidad)] = (pendiente, categoria)
        return resultado

class PantryItemSerializer(UserScopedRelationsMixin, serializers.ModelSerializer):
    """Lo que el grupo ya tiene en casa."""
    user_scoped_fields = {'group': lambda qs, user: qs.filter(members=user)}

    class Meta:
        model = PantryItem
        fields = ['id', 'group', 'name', 'quantity', 'unit', 'updated_at']
        read_only_fields = ['updated_at']


class ListaCompartidaSerializer(serializers.ModelSerializer):
    """
    Versión pública y de solo lectura, para el enlace que se manda a quien va a
    comprar. No incluye el grupo ni nada que identifique a sus miembros.
    """
    items = ShoppingListItemSerializer(many=True, read_only=True)

    class Meta:
        model = ShoppingList
        fields = ['start_date', 'end_date', 'items']
        read_only_fields = fields
