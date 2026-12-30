from rest_framework import viewsets, permissions, mixins
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework import generics
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q
from rest_framework.permissions import AllowAny
from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from meal_backend.parametros import entero
from .serializers import (
    RegisterSerializer,
    UserSerializer,
    CambiarContrasenyaSerializer,
    RenovarSesionSerializer,
    PlanningGroupSerializer,
    GroupInvitationSerializer,
    PasswordResetRequestSerializer,
    PasswordResetConfirmSerializer,
)
from .models import PlanningGroup, GroupInvitation

class TokenObtenerView(TokenObtainPairView):
    """Login con su propio límite de intentos (ver DEFAULT_THROTTLE_RATES)."""
    throttle_scope = 'login'


class TokenRenovarView(TokenRefreshView):
    serializer_class = RenovarSesionSerializer


class RegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    permission_classes = (AllowAny,) # Permitir que cualquiera se registre sin estar logueado
    serializer_class = RegisterSerializer
    throttle_scope = 'register'

class UserViewSet(viewsets.GenericViewSet):
    """
    Deliberadamente NO es un ModelViewSet: solo se expone /api/users/me/.
    Con un ModelViewSet el router publicaba list/retrieve/update/destroy sobre
    User.objects.all(), lo que permitía a cualquier usuario autenticado listar
    los emails de todos, cambiar sus datos o borrar sus cuentas.
    """
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = None      # Lo ponen las acciones que piden la contraseña

    def get_queryset(self):
        return User.objects.filter(pk=self.request.user.pk)

    # Esta función permite acceder a /api/users/me/
    @action(detail=False, methods=['get', 'patch'])
    def me(self, request):
        user = request.user
        if request.method == 'GET':
            serializer = self.get_serializer(user)
            return Response(serializer.data)
        
        elif request.method == 'PATCH':
            serializer = self.get_serializer(user, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                return Response(serializer.data)
            return Response(serializer.errors, status=400)

    @action(detail=False, methods=['post'], throttle_scope='login')
    def change_password(self, request):
        """
        Cambia la contraseña. Las demás sesiones se cierran, así que se devuelven
        tokens nuevos para no echar a quien la está cambiando.
        """
        datos = CambiarContrasenyaSerializer(data=request.data, context=self.get_serializer_context())
        datos.is_valid(raise_exception=True)
        request.user.set_password(datos.validated_data['new_password'])
        request.user.save(update_fields=['password'])
        token = RefreshToken.for_user(request.user)
        return Response({'access': str(token.access_token), 'refresh': str(token)})

    @action(detail=False, methods=['post'], throttle_scope='login')
    def delete_account(self, request):
        """
        Borra la cuenta y sus recetas. Las casas compartidas siguen para los
        demás; las que se quedarían vacías se borran.
        """
        if not request.user.check_password(str(request.data.get('password') or '')):
            return Response({"password": ["La contraseña no es correcta."]}, status=400)

        with transaction.atomic():
            grupos = list(request.user.planning_groups.all())
            request.user.delete()
            for grupo in grupos:
                if not grupo.members.exists():
                    grupo.delete()
        return Response(status=204)


class PlanningGroupViewSet(viewsets.ModelViewSet):
    serializer_class = PlanningGroupSerializer
    permission_classes = [permissions.IsAuthenticated]
    # Sin DELETE: cualquier miembro podía borrar la casa entera, con el menú y las
    # listas de los demás. Se sale con leave, que la borra solo si queda vacía.
    http_method_names = ['get', 'post', 'patch', 'head', 'options']

    def get_queryset(self):
        # Solo mostrar los grupos a los que pertenece el usuario
        return self.request.user.planning_groups.order_by('id').prefetch_related('members')

    def perform_create(self, serializer):
        # Al crear un grupo, el creador se añade automáticamente
        group = serializer.save()
        group.members.add(self.request.user)

    @action(detail=True, methods=['post'])
    def invite(self, request, pk=None):
        """
        Invitar a un usuario al grupo por nombre de usuario o email.

        Crea una invitación pendiente: la persona decide si entra. Antes se la
        añadía directamente y se le mostraba "Invitación enviada", que no era
        lo que pasaba.
        """
        group = self.get_object()
        username_or_email = str(request.data.get('username') or '').strip()

        if not username_or_email:
            return Response({"error": "Debes indicar un usuario"}, status=400)

        # Buscamos por username O email
        user_to_invite = User.objects.filter(
            Q(username__iexact=username_or_email) | Q(email__iexact=username_or_email)
        ).first()

        if user_to_invite is None:
            return Response({"error": "No hay ninguna cuenta con ese usuario o correo. Pídele que se registre y vuelve a invitar."}, status=404)

        if group.members.filter(pk=user_to_invite.pk).exists():
            return Response({"error": "Esa persona ya está en el grupo"}, status=400)

        invitacion, creada = GroupInvitation.objects.get_or_create(
            group=group,
            invited_user=user_to_invite,
            status=GroupInvitation.PENDIENTE,
            defaults={'invited_by': request.user},
        )

        if not creada:
            return Response({"error": "Esa persona ya tiene una invitación pendiente"}, status=400)

        return Response(
            {"status": f"Invitación enviada a {user_to_invite.username}",
             "invitation": GroupInvitationSerializer(invitacion).data},
            status=201,
        )

    @action(detail=True, methods=['post'])
    def leave(self, request, pk=None):
        """Salir del grupo. Si era el último miembro, el grupo se elimina."""
        group = self.get_object()
        group.members.remove(request.user)

        if not group.members.exists():
            # Un grupo sin miembros es inalcanzable para siempre: se borra junto
            # con sus planes y listas en lugar de quedar como datos huérfanos.
            group.delete()
            return Response({"status": "Has salido del grupo y se ha eliminado por quedarse vacío"})

        return Response({"status": "Has salido del grupo"})

    @action(detail=True, methods=['post'])
    def remove_member(self, request, pk=None):
        """Quitar a otro miembro del grupo."""
        group = self.get_object()
        user_id = entero(request.data, 'user_id', obligatorio=True)

        member = group.members.filter(pk=user_id).first()
        if member is None:
            return Response({"error": "Esa persona no está en el grupo"}, status=404)

        if member == request.user:
            return Response({"error": "Para salir tú, usa la opción de salir del grupo"}, status=400)

        group.members.remove(member)
        return Response({"status": f"{member.username} ya no está en el grupo"})


class GroupInvitationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """
    Invitaciones que ha recibido el usuario. Solo se listan y se responden:
    crearlas es cosa de /api/groups/<id>/invite/.
    """
    serializer_class = GroupInvitationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return (
            GroupInvitation.objects
            .filter(invited_user=self.request.user, status=GroupInvitation.PENDIENTE)
            .select_related('group', 'invited_by')
        )

    @action(detail=True, methods=['post'])
    def accept(self, request, pk=None):
        invitacion = self.get_object()
        invitacion.aceptar()
        return Response({"status": f"Te has unido a {invitacion.group.name}",
                         "group": PlanningGroupSerializer(invitacion.group).data})

    @action(detail=True, methods=['post'])
    def reject(self, request, pk=None):
        invitacion = self.get_object()
        invitacion.rechazar()
        return Response({"status": "Invitación rechazada"})

class PasswordResetRequestView(generics.GenericAPIView):
    """
    Envía por correo un enlace para restablecer la contraseña.

    Responde siempre lo mismo exista o no la cuenta: si dijéramos "ese email no
    está registrado" estaríamos regalando una forma de averiguar quién tiene
    cuenta en la plataforma.
    """
    permission_classes = (AllowAny,)
    serializer_class = PasswordResetRequestSerializer
    throttle_scope = 'password_reset'

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data['email']
        user = User.objects.filter(email__iexact=email).first()

        if user is not None:
            enlace = '{}/reset-password/{}/{}'.format(
                settings.FRONTEND_URL.rstrip('/'),
                urlsafe_base64_encode(force_bytes(user.pk)),
                default_token_generator.make_token(user),
            )
            send_mail(
                subject='Restablecer tu contraseña de MealPlanner',
                message=(
                    f"Hola {user.username}:\n\n"
                    "Has pedido restablecer tu contraseña. Abre este enlace:\n\n"
                    f"{enlace}\n\n"
                    "Si no has sido tú, puedes ignorar este correo: tu contraseña "
                    "no cambiará.\n"
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=False,
            )

        return Response(
            {"status": "Si ese correo tiene una cuenta, recibirás un enlace en unos minutos."}
        )


class PasswordResetConfirmView(generics.GenericAPIView):
    """Fija la nueva contraseña a partir del enlace recibido."""
    permission_classes = (AllowAny,)
    serializer_class = PasswordResetConfirmSerializer
    throttle_scope = 'password_reset'

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({"status": "Contraseña actualizada. Ya puedes iniciar sesión."})
