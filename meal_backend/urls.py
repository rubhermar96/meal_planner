from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from recipes.views import MealViewSet, IngredientViewSet, MediaProxyView
from planner.views import (
    DailyPlanViewSet,
    ShoppingListViewSet,
    ShoppingListItemViewSet,
    PantryViewSet,
    GastoViewSet,
    ListaCompartidaView,
)
from precios.views import (
    CosteDeRecetasViewSet,
    EquivalenciaViewSet,
    IngredienteDeRecetaViewSet,
    buscar as buscar_precios,
    tipos as tipos_producto,
)
from users.views import (
    RegisterView,
    UserViewSet,
    PlanningGroupViewSet,
    GroupInvitationViewSet,
    PasswordResetRequestView,
    PasswordResetConfirmView,
    TokenObtenerView,
    TokenRenovarView,
)

# El router crea automáticamente rutas como /meals/, /meals/5/, etc.
router = DefaultRouter()
router.register(r'meals', MealViewSet)
router.register(r'ingredients', IngredientViewSet)
router.register(r'plans', DailyPlanViewSet)
router.register(r'shopping-lists', ShoppingListViewSet)
router.register(r'shopping-list-items', ShoppingListItemViewSet)
router.register(r'pantry', PantryViewSet)
router.register(r'gastos', GastoViewSet)
router.register(r'precios/recetas', CosteDeRecetasViewSet, basename='coste-receta')
router.register(r'precios/ingredientes', IngredienteDeRecetaViewSet, basename='precio-ingrediente')
router.register(r'users', UserViewSet, basename='user')
router.register(r'groups', PlanningGroupViewSet, basename='planninggroup')
router.register(r'invitations', GroupInvitationViewSet, basename='invitation')
router.register(r'equivalencias', EquivalenciaViewSet, basename='equivalencia')

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include(router.urls)), # Todas nuestras rutas empezarán por /api/
    path('api/token/', TokenObtenerView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', TokenRenovarView.as_view(), name='token_refresh'),
    path('api/register/', RegisterView.as_view(), name='register'),
    path('api/password-reset/', PasswordResetRequestView.as_view(), name='password_reset'),
    path('api/password-reset/confirm/', PasswordResetConfirmView.as_view(),
         name='password_reset_confirm'),
    path('api/precios/buscar/', buscar_precios, name='buscar_precios'),
    path('api/precios/tipos/', tipos_producto, name='tipos_producto'),
    path('api/shared-list/<uuid:token>/', ListaCompartidaView.as_view(), name='shared_list'),
    path('api/media-proxy/<path:filepath>', MediaProxyView.as_view(), name='media_proxy'),
]

# En desarrollo las fotos las sirve Django; en el servidor, nginx. static() no
# añade nada si DEBUG está desactivado.
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
