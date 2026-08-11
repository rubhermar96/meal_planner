"""
Pruebas de regresión de autorización sobre /api/users/.

Antes UserViewSet era un ModelViewSet sobre User.objects.all(), así que
cualquier usuario autenticado podía listar los emails de todos, cambiar los
datos de otra cuenta o borrarla.
"""

from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from .models import PlanningGroup, GroupInvitation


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

    def test_ya_no_existe_add_member(self):
        # La ruta antigua metía a la persona en el grupo sin preguntarle.
        grupo = PlanningGroup.objects.create(name='Mi grupo')
        grupo.members.add(self.atacante)
        respuesta = self.client.post(
            f'/api/groups/{grupo.id}/add_member/', {'username': 'victima'}, format='json'
        )
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(grupo.members.filter(pk=self.victima.pk).exists())

    def test_los_grupos_solo_se_ven_si_eres_miembro(self):
        grupo_ajeno = PlanningGroup.objects.create(name='Familia de victima')
        grupo_ajeno.members.add(self.victima)

        listado = self.client.get('/api/groups/')
        self.assertEqual(listado.status_code, status.HTTP_200_OK)
        self.assertEqual(resultados(listado), [])

        detalle = self.client.get(f'/api/groups/{grupo_ajeno.id}/')
        self.assertEqual(detalle.status_code, status.HTTP_404_NOT_FOUND)


@override_settings(SECURE_SSL_REDIRECT=False)
class InvitacionesTests(APITestCase):
    def setUp(self):
        self.anfitrion = User.objects.create_user('anfitrion', 'a@correo.com', 'ClaveSegura123')
        self.invitado = User.objects.create_user('invitado', 'i@correo.com', 'ClaveSegura123')
        self.extranyo = User.objects.create_user('extranyo', 'e@correo.com', 'ClaveSegura123')

        self.grupo = PlanningGroup.objects.create(name='Piso compartido')
        self.grupo.members.add(self.anfitrion)

        self.client.force_authenticate(user=self.anfitrion)

    def _invitar(self, quien='invitado'):
        return self.client.post(
            f'/api/groups/{self.grupo.id}/invite/', {'username': quien}, format='json'
        )

    def test_invitar_no_mete_a_nadie_en_el_grupo_todavia(self):
        respuesta = self._invitar()
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)
        self.assertFalse(self.grupo.members.filter(pk=self.invitado.pk).exists())
        self.assertEqual(
            GroupInvitation.objects.get().status, GroupInvitation.PENDIENTE
        )

    def test_se_puede_invitar_por_email(self):
        respuesta = self._invitar('i@correo.com')
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)

    def test_no_se_puede_invitar_a_un_grupo_ajeno(self):
        self.client.force_authenticate(user=self.extranyo)
        respuesta = self._invitar()
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(GroupInvitation.objects.exists())

    def test_no_se_acumulan_invitaciones_pendientes(self):
        self._invitar()
        respuesta = self._invitar()
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(GroupInvitation.objects.count(), 1)

    def test_no_se_invita_a_quien_ya_es_miembro(self):
        self.grupo.members.add(self.invitado)
        respuesta = self._invitar()
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_a_usuario_inexistente_da_404(self):
        respuesta = self._invitar('nadie')
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)

    def test_solo_veo_mis_invitaciones_pendientes(self):
        self._invitar()
        # El anfitrión no ve la invitación que ha enviado, la ve el invitado
        self.assertEqual(resultados(self.client.get('/api/invitations/')), [])

        self.client.force_authenticate(user=self.invitado)
        mias = resultados(self.client.get('/api/invitations/'))
        self.assertEqual(len(mias), 1)
        self.assertEqual(mias[0]['group_name'], 'Piso compartido')
        self.assertEqual(mias[0]['invited_by_name'], 'anfitrion')

    def test_aceptar_entra_en_el_grupo(self):
        self._invitar()
        invitacion = GroupInvitation.objects.get()

        self.client.force_authenticate(user=self.invitado)
        respuesta = self.client.post(f'/api/invitations/{invitacion.id}/accept/')
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)

        self.assertTrue(self.grupo.members.filter(pk=self.invitado.pk).exists())
        invitacion.refresh_from_db()
        self.assertEqual(invitacion.status, GroupInvitation.ACEPTADA)
        # Ya respondida, desaparece de las pendientes
        self.assertEqual(resultados(self.client.get('/api/invitations/')), [])

    def test_rechazar_no_entra_en_el_grupo(self):
        self._invitar()
        invitacion = GroupInvitation.objects.get()

        self.client.force_authenticate(user=self.invitado)
        self.client.post(f'/api/invitations/{invitacion.id}/reject/')

        self.assertFalse(self.grupo.members.filter(pk=self.invitado.pk).exists())
        invitacion.refresh_from_db()
        self.assertEqual(invitacion.status, GroupInvitation.RECHAZADA)

    def test_nadie_puede_aceptar_la_invitacion_de_otro(self):
        self._invitar()
        invitacion = GroupInvitation.objects.get()

        self.client.force_authenticate(user=self.extranyo)
        respuesta = self.client.post(f'/api/invitations/{invitacion.id}/accept/')
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(self.grupo.members.filter(pk=self.extranyo.pk).exists())

    def test_tras_rechazar_se_puede_volver_a_invitar(self):
        self._invitar()
        GroupInvitation.objects.get().rechazar()
        respuesta = self._invitar()
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)


@override_settings(SECURE_SSL_REDIRECT=False)
class SalirDelGrupoTests(APITestCase):
    def setUp(self):
        self.yo = User.objects.create_user('yo', 'yo@correo.com', 'ClaveSegura123')
        self.companyero = User.objects.create_user('companyero', 'c@correo.com', 'ClaveSegura123')

        self.grupo = PlanningGroup.objects.create(name='Piso compartido')
        self.grupo.members.add(self.yo, self.companyero)

        self.client.force_authenticate(user=self.yo)

    def test_salir_del_grupo(self):
        respuesta = self.client.post(f'/api/groups/{self.grupo.id}/leave/')
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertFalse(self.grupo.members.filter(pk=self.yo.pk).exists())
        # El grupo sigue existiendo porque queda alguien dentro
        self.assertTrue(PlanningGroup.objects.filter(pk=self.grupo.pk).exists())

    def test_si_sale_el_ultimo_miembro_el_grupo_se_elimina(self):
        self.grupo.members.remove(self.companyero)
        self.client.post(f'/api/groups/{self.grupo.id}/leave/')
        self.assertFalse(PlanningGroup.objects.filter(pk=self.grupo.pk).exists())

    def test_quitar_a_otro_miembro(self):
        respuesta = self.client.post(
            f'/api/groups/{self.grupo.id}/remove_member/',
            {'user_id': self.companyero.id}, format='json'
        )
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertFalse(self.grupo.members.filter(pk=self.companyero.pk).exists())

    def test_no_se_puede_tocar_un_grupo_del_que_no_soy_miembro(self):
        ajeno = PlanningGroup.objects.create(name='Casa ajena')
        ajeno.members.add(self.companyero)
        for ruta in ['leave', 'remove_member']:
            with self.subTest(ruta=ruta):
                respuesta = self.client.post(f'/api/groups/{ajeno.id}/{ruta}/', {}, format='json')
                self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(ajeno.members.filter(pk=self.companyero.pk).exists())


@override_settings(SECURE_SSL_REDIRECT=False)
class RegistroTests(APITestCase):
    def test_al_registrarse_se_crea_un_grupo_personal(self):
        # Sin grupo, el planificador y la lista de la compra no funcionan y el
        # recién llegado no tiene forma de saber por qué.
        respuesta = self.client.post('/api/register/', {
            'username': 'nuevo', 'email': 'nuevo@correo.com', 'password': 'ClaveSegura123',
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)

        usuario = User.objects.get(username='nuevo')
        self.assertEqual(usuario.planning_groups.count(), 1)

    def test_no_se_admite_una_contrasenya_debil(self):
        respuesta = self.client.post('/api/register/', {
            'username': 'flojo', 'email': 'flojo@correo.com', 'password': '1234',
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('password', respuesta.json())
        self.assertFalse(User.objects.filter(username='flojo').exists())

    def test_si_la_contrasenya_falla_no_queda_ningun_grupo_suelto(self):
        grupos_antes = PlanningGroup.objects.count()
        self.client.post('/api/register/', {
            'username': 'flojo', 'email': 'flojo@correo.com', 'password': '1234',
        }, format='json')
        self.assertEqual(PlanningGroup.objects.count(), grupos_antes)


@override_settings(SECURE_SSL_REDIRECT=False)
class RecuperarContrasenyaTests(APITestCase):
    def setUp(self):
        self.usuario = User.objects.create_user(
            'olvidadizo', 'olvidadizo@correo.com', 'ClaveAntigua123'
        )
        mail.outbox.clear()
        # El límite de peticiones se guarda en la caché, que sobrevive de un
        # test a otro dentro del mismo proceso.
        cache.clear()

    def _enlace_del_correo(self):
        self.assertEqual(len(mail.outbox), 1)
        cuerpo = mail.outbox[0].body
        uid, token = cuerpo.split('/reset-password/')[1].split('\n')[0].split('/')
        return uid, token

    def test_se_envia_un_correo_con_el_enlace(self):
        respuesta = self.client.post(
            '/api/password-reset/', {'email': 'olvidadizo@correo.com'}, format='json'
        )
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('reset-password', mail.outbox[0].body)

    def test_un_email_desconocido_responde_igual_y_no_manda_nada(self):
        # Responder distinto revelaría quién tiene cuenta en la plataforma.
        conocido = self.client.post(
            '/api/password-reset/', {'email': 'olvidadizo@correo.com'}, format='json'
        )
        mail.outbox.clear()
        desconocido = self.client.post(
            '/api/password-reset/', {'email': 'nadie@correo.com'}, format='json'
        )
        self.assertEqual(desconocido.status_code, conocido.status_code)
        self.assertEqual(desconocido.json(), conocido.json())
        self.assertEqual(len(mail.outbox), 0)

    def test_el_enlace_permite_cambiar_la_contrasenya(self):
        self.client.post('/api/password-reset/', {'email': 'olvidadizo@correo.com'}, format='json')
        uid, token = self._enlace_del_correo()

        respuesta = self.client.post('/api/password-reset/confirm/', {
            'uid': uid, 'token': token, 'new_password': 'ClaveNueva456',
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)

        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password('ClaveNueva456'))

    def test_el_enlace_solo_sirve_una_vez(self):
        self.client.post('/api/password-reset/', {'email': 'olvidadizo@correo.com'}, format='json')
        uid, token = self._enlace_del_correo()
        datos = {'uid': uid, 'token': token, 'new_password': 'ClaveNueva456'}

        self.client.post('/api/password-reset/confirm/', datos, format='json')
        segundo = self.client.post('/api/password-reset/confirm/', datos, format='json')
        self.assertEqual(segundo.status_code, status.HTTP_400_BAD_REQUEST)

    def test_un_token_manipulado_no_cuela(self):
        self.client.post('/api/password-reset/', {'email': 'olvidadizo@correo.com'}, format='json')
        uid, _ = self._enlace_del_correo()

        respuesta = self.client.post('/api/password-reset/confirm/', {
            'uid': uid, 'token': 'inventado-123', 'new_password': 'ClaveNueva456',
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password('ClaveAntigua123'))

    def test_no_se_acepta_una_contrasenya_nueva_debil(self):
        self.client.post('/api/password-reset/', {'email': 'olvidadizo@correo.com'}, format='json')
        uid, token = self._enlace_del_correo()

        respuesta = self.client.post('/api/password-reset/confirm/', {
            'uid': uid, 'token': token, 'new_password': '1234',
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)


@override_settings(SECURE_SSL_REDIRECT=False)
class LimiteDeIntentosTests(APITestCase):
    """El login y el restablecimiento tienen freno contra la fuerza bruta."""

    def setUp(self):
        User.objects.create_user('victima', 'victima@correo.com', 'ClaveSegura123')
        cache.clear()

    def test_el_login_corta_tras_varios_intentos_fallidos(self):
        codigos = [
            self.client.post(
                '/api/token/', {'username': 'victima', 'password': 'mal'}, format='json'
            ).status_code
            for _ in range(15)
        ]
        self.assertIn(status.HTTP_429_TOO_MANY_REQUESTS, codigos)

    def test_el_restablecimiento_tambien_esta_limitado(self):
        codigos = [
            self.client.post(
                '/api/password-reset/', {'email': 'victima@correo.com'}, format='json'
            ).status_code
            for _ in range(10)
        ]
        self.assertIn(status.HTTP_429_TOO_MANY_REQUESTS, codigos)
