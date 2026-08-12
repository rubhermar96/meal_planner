from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.permissions import SAFE_METHODS
from rest_framework.response import Response
from django.db.models import Q
from django.db import transaction
from django.shortcuts import get_object_or_404
from .models import Meal, Ingredient, RecipeIngredient
from .serializers import MealSerializer, IngredientSerializer
from django.http import FileResponse, Http404
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny
from pathlib import Path
from django.conf import settings

class IngredientViewSet(viewsets.ModelViewSet):
    queryset = Ingredient.objects.all()
    serializer_class = IngredientSerializer

    def get_queryset(self):
        user = self.request.user
        if not user.is_authenticated:
            return Ingredient.objects.none()

        if self.request.method in SAFE_METHODS:
            # Globales (user=None) O Míos (user=yo)
            visibles = Ingredient.objects.filter(Q(user__isnull=True) | Q(user=user)).distinct()

            buscado = self.request.query_params.get('search')
            if buscado:
                visibles = visibles.filter(name__icontains=buscado)

            return visibles

        # Para escritura los globales quedan fuera: los comparten todos los
        # usuarios, así que renombrarlos o borrarlos afectaría a la biblioteca
        # y a las recetas de cualquier otra persona.
        return Ingredient.objects.filter(user=user)

    def perform_create(self, serializer):
        nombre = serializer.validated_data['name'].strip()

        # El selector del formulario crea el ingrediente al vuelo, así que es
        # fácil acabar con "Tomate" y "tomate". Si ya existe uno equivalente
        # (propio o global) devolvemos ese en lugar de duplicar.
        existente = Ingredient.objects.filter(
            Q(user=self.request.user) | Q(user__isnull=True),
            name__iexact=nombre,
        ).first()

        if existente is not None:
            serializer.instance = existente
            return

        # Al crear, asignamos al usuario actual
        ingrediente = serializer.save(user=self.request.user, name=nombre)

        # Y lo enlazamos con el tipo genérico del supermercado ("Arroz"), que es
        # lo que luego permite elegir entre los quince arroces concretos.
        # Import local: recipes no debe depender de precios al cargarse.
        from precios.servicio import tipo_para_ingrediente
        tipo = tipo_para_ingrediente(nombre)
        if tipo is not None:
            ingrediente.tipo_producto = tipo
            ingrediente.save(update_fields=['tipo_producto'])


class MealViewSet(viewsets.ModelViewSet):
    queryset = Meal.objects.all()
    serializer_class = MealSerializer

    def _recetas_visibles(self):
        """Las mías y las de quienes comparten grupo conmigo."""
        user = self.request.user
        return (
            Meal.objects
            .filter(Q(user=user) | Q(user__planning_groups__members=user))
            .distinct()
            .prefetch_related('ingredients__ingredient', 'favorited_by')
        )

    def get_queryset(self):
        user = self.request.user
        if not user.is_authenticated:
            return Meal.objects.none()

        # El prefetch evita una consulta por receta (y otra por ingrediente)
        # al serializar la lista completa.
        propias = (
            Meal.objects.filter(user=user)
            .prefetch_related('ingredients__ingredient', 'favorited_by')
        )

        # Editar o borrar sigue estando limitado a las recetas propias: las de
        # los compañeros se ven y se copian, pero no se tocan.
        if self.request.method not in SAFE_METHODS:
            return propias

        scope = self.request.query_params.get('scope')

        # ?scope=mine para la pestaña "Solo mías"
        if scope == 'mine':
            return propias

        visibles = self._recetas_visibles()

        # ?scope=favorites para la pestaña "Favoritas"
        if scope == 'favorites':
            return visibles.filter(favorited_by=user)

        return visibles

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    # --- LA MAGIA: IMPORTAR RECETA ---
    @action(detail=True, methods=['post'])
    def import_recipe(self, request, pk=None):
        """
        Copia una receta (ID=pk) a la biblioteca del usuario actual.

        Solo se pueden importar recetas de usuarios con los que compartes algún
        grupo de planificación. Antes bastaba con acertar un ID para clonar la
        receta privada de cualquier usuario de la plataforma.
        """
        importable = Meal.objects.filter(
            Q(user=request.user) | Q(user__planning_groups__members=request.user)
        ).distinct()
        original_meal = get_object_or_404(importable, pk=pk)

        existing_copy = Meal.objects.filter(user=request.user, source_meal=original_meal).exists()
        if existing_copy:
            return Response({"message": "Ya tienes una copia de esta receta"}, status=200)

        if original_meal.user == request.user:
            return Response({"message": "Esta receta ya es tuya"}, status=200)

        with transaction.atomic():
            # 2. Clonamos la receta (Objeto Meal)
            new_meal = Meal.objects.create(
                name=f"{original_meal.name}",
                base_servings=original_meal.base_servings,
                instructions=original_meal.instructions,
                user=request.user, # ¡Ahora es mía!
                source_meal=original_meal
            )

            # 3. Clonamos los ingredientes
            for recipe_ing in original_meal.ingredients.all():
                original_ingredient = recipe_ing.ingredient

                # LOGICA INTELIGENTE DE INGREDIENTES:
                # Si el ingrediente es global, lo reutilizamos.
                # Si es privado de otro usuario, buscamos si YO ya tengo uno con el mismo nombre.
                # Si no tengo uno igual, creo una copia privada para mí.

                target_ingredient = None

                if original_ingredient.user is None:
                    # Es global, lo usamos directo
                    target_ingredient = original_ingredient
                else:
                    # Es privado. ¿Tengo yo uno igual?
                    my_existing = Ingredient.objects.filter(
                        user=request.user,
                        name__iexact=original_ingredient.name
                    ).first()

                    if my_existing:
                        target_ingredient = my_existing
                    else:
                        # No lo tengo, creo una copia para mí
                        target_ingredient = Ingredient.objects.create(
                            name=original_ingredient.name,
                            user=request.user
                        )

                # Creamos la relación en la tabla intermedia
                RecipeIngredient.objects.create(
                    meal=new_meal,
                    ingredient=target_ingredient,
                    quantity=recipe_ing.quantity,
                    unit=recipe_ing.unit
                )

        return Response({"status": "Receta importada correctamente", "new_id": new_meal.id})

    @action(detail=True, methods=['post'])
    def toggle_favorite(self, request, pk=None):
        """Marca o desmarca la receta como favorita para quien la pide."""
        # No vale get_object(): al ser POST, get_queryset() solo devuelve las
        # propias, y también se pueden marcar las de un compañero de grupo.
        meal = get_object_or_404(self._recetas_visibles(), pk=pk)

        if meal.favorited_by.filter(pk=request.user.pk).exists():
            meal.favorited_by.remove(request.user)
            return Response({"is_favorite": False})

        meal.favorited_by.add(request.user)
        return Response({"is_favorite": True})


class MediaProxyView(APIView):
    """
    Sirve archivos de media a través de Django para evitar problemas de CORS
    cuando se generan PDFs o se consumen desde clientes estrictos.

    Es público (los PDF se generan en el navegador y piden la imagen sin
    cabecera Authorization), así que la ruta se valida a conciencia: se resuelve
    y se comprueba que sigue dentro de MEDIA_ROOT. Sin esa comprobación,
    "../.env" o "../db.sqlite3" salían del directorio y se servían tal cual.
    """
    permission_classes = [AllowAny]

    # Solo imágenes: es lo único que guardamos en media/.
    ALLOWED_SUFFIXES = {'.jpg', '.jpeg', '.png', '.gif', '.webp'}

    def get(self, request, filepath):
        media_root = Path(settings.MEDIA_ROOT).resolve()

        try:
            path = (media_root / filepath).resolve()
            # Lanza ValueError si la ruta resuelta se sale de MEDIA_ROOT.
            path.relative_to(media_root)
        except (ValueError, OSError):
            raise Http404

        if path.suffix.lower() not in self.ALLOWED_SUFFIXES or not path.is_file():
            raise Http404

        return FileResponse(path.open('rb'))
