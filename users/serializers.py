from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import DjangoUnicodeDecodeError, force_str
from django.utils.http import urlsafe_base64_decode
from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.validators import UniqueValidator
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.utils import get_md5_hash_password
from .models import NOMBRE_INICIAL, PlanningGroup, GroupInvitation

def correo_sin_usar():
    """Ana@correo.com y ana@correo.com son el mismo buzón."""
    return UniqueValidator(
        queryset=User.objects.all(), lookup='iexact', message="Ya hay una cuenta con ese correo.",
    )


class RegisterSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(required=True, max_length=254, validators=[correo_sin_usar()])
    password = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ('username', 'password', 'email', 'first_name', 'last_name')

    def validate_username(self, value):
        # Se invita por usuario o por correo: llamarse como el correo de otra
        # persona serviría para recibir las invitaciones que son para ella.
        if '@' in value:
            raise serializers.ValidationError("El usuario no puede llevar @.")
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("Ya existe un usuario con este nombre.")
        return value

    def validate_password(self, value):
        # Las reglas de AUTH_PASSWORD_VALIDATORS estaban configuradas pero no se
        # aplicaban al registro: se podía crear una cuenta con "1234".
        validate_password(value)
        return value

    def create(self, validated_data):
        with transaction.atomic():
            user = User.objects.create_user(
                username=validated_data['username'],
                email=validated_data['email'],
                password=validated_data['password'],
                first_name=validated_data.get('first_name', ''),
                last_name=validated_data.get('last_name', '')
            )

            # Grupo personal desde el minuto uno: sin él, quien acababa de
            # registrarse aterrizaba en un planificador que no funcionaba hasta
            # descubrir que primero tenía que crearse un grupo a mano.
            grupo = PlanningGroup.objects.create(name=NOMBRE_INICIAL)
            grupo.members.add(user)

        return user

class UserSerializer(serializers.ModelSerializer):
    # El modelo de Django admite correos repetidos o vacíos. Con el de otra
    # persona se recibían sus invitaciones, y sin él no hay forma de recuperar la
    # contraseña.
    email = serializers.EmailField(max_length=254, validators=[correo_sin_usar()])

    class Meta:
        model = User
        fields = ('id', 'username', 'email', 'first_name', 'last_name')
        read_only_fields = ('username',)

class GroupMemberSerializer(serializers.ModelSerializer):
    """Datos mínimos de un miembro, para poder quitarlo del grupo desde el UI."""
    class Meta:
        model = User
        fields = ('id', 'username', 'first_name')


class PlanningGroupSerializer(serializers.ModelSerializer):
    # Mostramos los nombres de los miembros para que sea legible en el JSON
    members_names = serializers.StringRelatedField(many=True, source='members', read_only=True)
    members_detail = GroupMemberSerializer(many=True, source='members', read_only=True)

    class Meta:
        model = PlanningGroup
        fields = ['id', 'name', 'members', 'members_names', 'members_detail',
                  'default_servings', 'weekly_budget', 'created_at']
        read_only_fields = ['members', 'created_at']


class GroupInvitationSerializer(serializers.ModelSerializer):
    group_name = serializers.ReadOnlyField(source='group.name')
    invited_by_name = serializers.ReadOnlyField(source='invited_by.username')
    invited_user_name = serializers.ReadOnlyField(source='invited_user.username')

    class Meta:
        model = GroupInvitation
        fields = ['id', 'group', 'group_name', 'invited_user', 'invited_user_name',
                  'invited_by', 'invited_by_name', 'status', 'created_at']
        read_only_fields = fields

class RenovarSesionSerializer(TokenRefreshSerializer):
    """
    La librería comprueba al usar un token que la contraseña no haya cambiado
    desde que se creó, pero no al renovarlo.
    """
    def validate(self, attrs):
        token = self.token_class(attrs['refresh'])
        user = User.objects.filter(pk=token.payload.get(api_settings.USER_ID_CLAIM)).first()
        vigente = user is not None and token.payload.get(
            api_settings.REVOKE_TOKEN_CLAIM) == get_md5_hash_password(user.password)
        if not vigente:
            raise AuthenticationFailed("La sesión ha caducado. Vuelve a entrar.")
        return super().validate(attrs)


class CambiarContrasenyaSerializer(serializers.Serializer):
    """Pide la actual: con el móvil desbloqueado no basta para quedarse la cuenta."""
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate_current_password(self, value):
        if not self.context['request'].user.check_password(value):
            raise serializers.ValidationError("La contraseña actual no es correcta.")
        return value

    def validate_new_password(self, value):
        validate_password(value, self.context['request'].user)
        return value


class PasswordResetRequestSerializer(serializers.Serializer):
    """Solicitud de restablecimiento: se pide el email de la cuenta."""
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    """
    Confirmación con el enlace recibido por correo.

    uid y token vienen del enlace; el token lo genera Django y caduca solo
    (depende de la fecha del último inicio de sesión y de la contraseña
    actual, así que deja de valer en cuanto se usa).
    """
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True)

    def validate_new_password(self, value):
        validate_password(value)
        return value

    def validate(self, data):
        try:
            user_id = force_str(urlsafe_base64_decode(data['uid']))
            user = User.objects.get(pk=user_id)
        except (User.DoesNotExist, ValueError, TypeError, DjangoUnicodeDecodeError):
            raise serializers.ValidationError(
                "El enlace no es válido. Pide uno nuevo."
            )

        if not default_token_generator.check_token(user, data['token']):
            raise serializers.ValidationError(
                "El enlace ha caducado o ya se ha usado. Pide uno nuevo."
            )

        data['user'] = user
        return data

    def save(self):
        user = self.validated_data['user']
        user.set_password(self.validated_data['new_password'])
        user.save(update_fields=['password'])
        return user
