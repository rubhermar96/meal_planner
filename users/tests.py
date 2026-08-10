"""
Pruebas de regresión de autorización sobre /api/users/.

Antes UserViewSet era un ModelViewSet sobre User.objects.all(), así que
cualquier usuario autenticado podía listar los emails de todos, cambiar los
datos de otra cuenta o borrarla.
"""

from django.contrib.auth.models import User
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from .models import PlanningGroup


def resultados(respuesta):
    """Extrae los elementos de una respuesta de listado paginada."""
    return respuesta.json()['results']



@override_settings(SECURE_SSL_REDIRECT=False)
class UserApiTests(APITestCase):
    def setUp(self):
        self.victima = User.objects.create_user('victima', 'victima@correo.com', 'ClaveSegura123')
        self.atacante = User.objects.create_user('atacante', 'atacante@correo.com', 'ClaveSegura123')
        self.client.force_authenticate(user=self.atacante)

    def test_no_existe_listado_de_usuarios(self):
        respuesta = self.client.get('/api/users/')
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)

    def test_no_se_puede_leer_la_ficha_de_otro_usuario(self):
        respuesta = self.client.get(f'/api/users/{self.victima.id}/')
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)

    def test_no_se_puede_cambiar_el_email_de_otro_usuario(self):
        respuesta = self.client.patch(
            f'/api/users/{self.victima.id}/',
            {'email': 'secuestrado@atacante.com'},
            format='json',
        )
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)
        self.victima.refresh_from_db()
        self.assertEqual(self.victima.email, 'victima@correo.com')

    def test_no_se_puede_borrar_la_cuenta_de_otro_usuario(self):
        respuesta = self.client.delete(f'/api/users/{self.victima.id}/')
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(User.objects.filter(pk=self.victima.pk).exists())

    def test_me_devuelve_los_datos_propios(self):
        respuesta = self.client.get('/api/users/me/')
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(respuesta.json()['username'], 'atacante')

    def test_me_permite_actualizar_el_perfil_propio(self):
        respuesta = self.client.patch('/api/users/me/', {'first_name': 'Nuevo'}, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.atacante.refresh_from_db()
        self.assertEqual(self.atacante.first_name, 'Nuevo')

    def test_los_grupos_solo_se_ven_si_eres_miembro(self):
        grupo_ajeno = PlanningGroup.objects.create(name='Familia de victima')
        grupo_ajeno.members.add(self.victima)

        listado = self.client.get('/api/groups/')
        self.assertEqual(listado.status_code, status.HTTP_200_OK)
        self.assertEqual(resultados(listado), [])

        detalle = self.client.get(f'/api/groups/{grupo_ajeno.id}/')
        self.assertEqual(detalle.status_code, status.HTTP_404_NOT_FOUND)
