"""
Pruebas de regresión de autorización sobre /api/users/.

Antes UserViewSet era un ModelViewSet sobre User.objects.all(), así que
cualquier usuario autenticado podía listar los emails de todos, cambiar los
datos de otra cuenta o borrarla.
"""

import os
import secrets
import subprocess
import sys
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from planner.models import DailyPlan
from recipes.models import Meal
from .models import NOMBRE_INICIAL, PlanningGroup, GroupInvitation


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

    def test_al_unirse_desaparece_la_casa_inicial_si_estaba_vacia(self):
        def unirse(casa):
            GroupInvitation.objects.create(group=self.grupo, invited_user=self.extranyo, invited_by=self.anfitrion).aceptar()
            queda = PlanningGroup.objects.filter(pk=casa.pk).exists()
            self.grupo.members.remove(self.extranyo)
            return queda

        def casa(nombre=NOMBRE_INICIAL):
            nueva = PlanningGroup.objects.create(name=nombre)
            nueva.members.add(self.extranyo)
            return nueva

        self.assertFalse(unirse(casa()))
        self.assertTrue(unirse(casa('La playa')))
        usada = casa()
        DailyPlan.objects.create(group=usada, date='2026-01-01', custom_name='Pizza')
        self.assertTrue(unirse(usada))
        compartida = casa()
        compartida.members.add(self.invitado)
        self.assertTrue(unirse(compartida))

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

    def test_el_presupuesto_se_pone_se_quita_y_no_admite_disparates(self):
        ruta = f'/api/groups/{self.grupo.id}/'
        self.assertEqual(self.client.patch(ruta, {'weekly_budget': 80.5}, format='json').json()['weekly_budget'], '80.50')
        for valor in (0, -5, 'x', 1e9):
            with self.subTest(valor=valor):
                self.assertEqual(self.client.patch(ruta, {'weekly_budget': valor}, format='json').status_code, 400)
        self.assertIsNone(self.client.patch(ruta, {'weekly_budget': None}, format='json').json()['weekly_budget'])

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
class IdentidadTests(APITestCase):
    """Nadie puede hacerse pasar por otra persona al registrarse o al cambiar su cuenta."""

    def setUp(self):
        self.ana = User.objects.create_user('ana', 'ana@correo.com', 'ClaveSegura123')
        self.yo = User.objects.create_user('yo', 'yo@correo.com', 'ClaveSegura123')

    def _registrar(self, username, email):
        return self.client.post('/api/register/', {
            'username': username, 'email': email, 'password': 'ClaveSegura123'}, format='json')

    def test_no_se_registra_un_correo_o_usuario_que_ya_existe_aunque_cambien_las_mayusculas(self):
        for username, email, campo in [('otra', 'ANA@correo.com', 'email'), ('Ana', 'otra@correo.com', 'username')]:
            with self.subTest(campo=campo):
                respuesta = self._registrar(username, email)
                self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn(campo, respuesta.json())

    def test_el_usuario_no_puede_ser_el_correo_de_otra_persona(self):
        # Se invita por usuario o por correo: recibiría lo que es para ella.
        self.assertIn('username', self._registrar('luis@correo.com', 'x@correo.com').json())

    def _cambiar_correo(self, email):
        self.client.force_authenticate(self.yo)
        return self.client.patch('/api/users/me/', {'email': email}, format='json')

    def test_no_se_puede_poner_el_correo_de_otra_persona_ni_quedarse_sin_el(self):
        for email in ('ana@correo.com', 'Ana@Correo.com', '', 'no-es-un-correo'):
            with self.subTest(email=email):
                self.assertEqual(self._cambiar_correo(email).status_code, status.HTTP_400_BAD_REQUEST)
        self.yo.refresh_from_db()
        self.assertEqual(self.yo.email, 'yo@correo.com')

    def test_el_propio_se_puede_volver_a_guardar(self):
        self.assertEqual(self._cambiar_correo('Yo@correo.com').status_code, status.HTTP_200_OK)


@override_settings(SECURE_SSL_REDIRECT=False)
class BorrarGrupoTests(APITestCase):
    def test_un_miembro_no_puede_borrar_la_casa_de_todos(self):
        yo = User.objects.create_user('yo', 'yo@correo.com', 'ClaveSegura123')
        otra = User.objects.create_user('otra', 'otra@correo.com', 'ClaveSegura123')
        grupo = PlanningGroup.objects.create(name='Casa')
        grupo.members.add(yo, otra)
        self.client.force_authenticate(yo)
        self.assertEqual(self.client.delete(f'/api/groups/{grupo.id}/').status_code,
                         status.HTTP_405_METHOD_NOT_ALLOWED)
        self.assertTrue(PlanningGroup.objects.filter(pk=grupo.pk).exists())
        # Cambiarle el nombre sí se puede
        self.assertEqual(self.client.patch(f'/api/groups/{grupo.id}/', {'name': 'Piso'}, format='json').status_code,
                         status.HTTP_200_OK)


@override_settings(SECURE_SSL_REDIRECT=False)
class SesionTests(APITestCase):
    def setUp(self):
        cache.clear()      # El límite de intentos se guarda aquí
        self.yo = User.objects.create_user('yo', 'yo@correo.com', 'ClaveSegura123')
        self.tokens = self._entrar('ClaveSegura123').json()

    def _entrar(self, password):
        return self.client.post('/api/token/', {'username': 'yo', 'password': password}, format='json')

    def _con(self, access):
        return self.client.get('/api/users/me/', HTTP_AUTHORIZATION=f'Bearer {access}').status_code

    def _renovar(self, refresh):
        return self.client.post('/api/token/refresh/', {'refresh': refresh}, format='json')

    def test_la_sesion_se_renueva_y_se_alarga(self):
        nuevos = self._renovar(self.tokens['refresh']).json()
        self.assertEqual(self._con(nuevos['access']), 200)
        # Viene otro de renovar: mientras se use, la sesión no caduca.
        self.assertEqual(self._renovar(nuevos['refresh']).status_code, 200)

    def test_un_token_inventado_o_de_una_cuenta_borrada_no_se_renueva(self):
        self.assertEqual(self._renovar('x.y.z').status_code, 401)
        self.yo.delete()
        self.assertEqual(self._renovar(self.tokens['refresh']).status_code, 401)

    def _cambiar(self, actual, nueva):
        return self.client.post('/api/users/change_password/', {
            'current_password': actual, 'new_password': nueva,
        }, format='json', HTTP_AUTHORIZATION=f"Bearer {self.tokens['access']}")

    def test_cambiar_la_contrasenya_cierra_las_demas_sesiones_pero_no_esta(self):
        respuesta = self._cambiar('ClaveSegura123', 'OtraDistinta456')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(self._con(respuesta.json()['access']), 200)
        self.assertEqual(self._con(self.tokens['access']), 401)
        self.assertEqual(self._renovar(self.tokens['refresh']).status_code, 401)
        self.assertEqual(self._entrar('OtraDistinta456').status_code, 200)

    def test_hace_falta_la_actual_y_que_la_nueva_no_sea_debil(self):
        for actual, nueva, campo in [('mal', 'OtraDistinta456', 'current_password'), ('ClaveSegura123', '1234', 'new_password')]:
            with self.subTest(campo=campo):
                respuesta = self._cambiar(actual, nueva)
                self.assertEqual(respuesta.status_code, 400)
                self.assertIn(campo, respuesta.json())
        self.assertEqual(self._entrar('ClaveSegura123').status_code, 200)

    @patch.dict('rest_framework.throttling.ScopedRateThrottle.THROTTLE_RATES', {'login': '3/min'})
    def test_no_se_puede_ir_probando_la_contrasenya(self):
        cache.clear()
        codigos = [self._cambiar(f'intento{i}', 'OtraDistinta456').status_code for i in range(5)]
        self.assertEqual(codigos, [400, 400, 400, 429, 429])
        # Mirar la cuenta no cuenta como intento
        self.assertEqual(self._con(self.tokens['access']), 200)


@override_settings(SECURE_SSL_REDIRECT=False)
class BorrarCuentaTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.yo = User.objects.create_user('yo', 'yo@correo.com', 'ClaveSegura123')
        self.otra = User.objects.create_user('otra', 'otra@correo.com', 'ClaveSegura123')
        self.compartida = PlanningGroup.objects.create(name='Compartida')
        self.compartida.members.add(self.yo, self.otra)
        self.mia = PlanningGroup.objects.create(name='Solo mía')
        self.mia.members.add(self.yo)
        self.client.force_authenticate(self.yo)

    def _borrar(self, password):
        return self.client.post('/api/users/delete_account/', {'password': password}, format='json')

    def test_sin_la_contrasenya_no_se_borra_nada(self):
        for password in ('mal', '', None):
            with self.subTest(password=password):
                self.assertEqual(self._borrar(password).status_code, 400)
        self.assertTrue(User.objects.filter(username='yo').exists())

    def test_se_borra_lo_mio_y_los_demas_conservan_el_menu(self):
        receta = Meal.objects.create(name='Mi paella', user=self.yo)
        plan = DailyPlan.objects.create(group=self.compartida, date='2026-01-05', meal=receta)
        self.assertEqual(self._borrar('ClaveSegura123').status_code, 204)

        self.assertFalse(User.objects.filter(username='yo').exists())
        self.assertEqual(list(PlanningGroup.objects.all()), [self.compartida])
        plan.refresh_from_db()
        self.assertEqual((plan.meal, plan.custom_name), (None, 'Mi paella'))


class ClaveDelServidorTests(SimpleTestCase):
    """En un servidor, la aplicación no arranca con una clave que alguien pueda conocer."""

    def _arrancar(self, clave, debug='False'):
        entorno = {**os.environ, 'SECRET_KEY': clave, 'DEBUG': debug}
        return subprocess.run(
            [sys.executable, '-c', 'import meal_backend.settings'],
            cwd=settings.BASE_DIR, env=entorno, capture_output=True, text=True,
        )

    def test_rechaza_las_de_ejemplo_y_las_cortas(self):
        for clave in ('django-insecure-' + 'x' * 60, 'corta'):
            with self.subTest(clave=clave[:16]):
                self.assertIn('ImproperlyConfigured', self._arrancar(clave).stderr)

    def test_acepta_una_generada_y_en_desarrollo_cualquiera(self):
        self.assertEqual(self._arrancar(secrets.token_urlsafe(64)).returncode, 0)
        self.assertEqual(self._arrancar('corta', debug='True').returncode, 0)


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
