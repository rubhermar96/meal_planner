"""
Pruebas de regresión de recetas, ingredientes y del proxy de media.

Cubren tres fallos concretos:
  1. /api/media-proxy/ servía cualquier fichero del servidor (../.env, ../db.sqlite3).
  2. Los ingredientes globales los podía renombrar o borrar cualquier usuario.
  3. import_recipe clonaba la receta privada de cualquiera con solo saber su ID.
"""

import shutil
import tempfile
from pathlib import Path

from django.contrib.auth.models import User
from django.db import connection
from django.test import SimpleTestCase, override_settings
from django.test.utils import CaptureQueriesContext
from rest_framework import status
from rest_framework.test import APITestCase

from users.models import PlanningGroup
from .medidas import a_gramos, convertir, duracion, es_basico
from .models import Ingredient, Meal, RecipeIngredient


def resultados(respuesta):
    """Extrae los elementos de una respuesta de listado paginada."""
    return respuesta.json()['results']



@override_settings(SECURE_SSL_REDIRECT=False)
class MediaProxyTests(APITestCase):
    def setUp(self):
        # <tmp>/media es MEDIA_ROOT; el "secreto" vive fuera, como el .env real.
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

        self.media_root = self.tmp / 'media'
        (self.media_root / 'meals').mkdir(parents=True)
        (self.media_root / 'meals' / 'foto.jpg').write_bytes(b'contenido-de-imagen')

        (self.tmp / 'secreto.env').write_text('SECRET_KEY=no-deberia-verse')
        # Mismo fichero con extensión permitida: comprueba que lo que corta el
        # acceso es la contención de la ruta, no solo el filtro de extensión.
        (self.tmp / 'secreto.jpg').write_bytes(b'tampoco-deberia-verse')

    def _get(self, ruta):
        with override_settings(MEDIA_ROOT=str(self.media_root)):
            return self.client.get(f'/api/media-proxy/{ruta}')

    def test_sirve_una_imagen_legitima(self):
        respuesta = self._get('meals/foto.jpg')
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(b''.join(respuesta.streaming_content), b'contenido-de-imagen')

    def test_no_sale_del_directorio_de_media(self):
        for ruta in ['../secreto.env', '../secreto.jpg', 'meals/../../secreto.jpg',
                     '..%2Fsecreto.jpg', '../../../../etc/passwd']:
            with self.subTest(ruta=ruta):
                self.assertEqual(self._get(ruta).status_code, status.HTTP_404_NOT_FOUND)

    def test_solo_sirve_imagenes(self):
        (self.media_root / 'notas.txt').write_text('texto')
        self.assertEqual(self._get('notas.txt').status_code, status.HTTP_404_NOT_FOUND)

    def test_fichero_inexistente_devuelve_404(self):
        self.assertEqual(self._get('meals/no-existe.jpg').status_code, status.HTTP_404_NOT_FOUND)


@override_settings(SECURE_SSL_REDIRECT=False)
class IngredienteApiTests(APITestCase):
    def setUp(self):
        self.duenyo = User.objects.create_user('duenyo', 'duenyo@correo.com', 'ClaveSegura123')
        self.otro = User.objects.create_user('otro', 'otro@correo.com', 'ClaveSegura123')

        self.global_ing = Ingredient.objects.create(name='Sal', user=None)
        self.propio = Ingredient.objects.create(name='Tomate', user=self.otro)
        self.ajeno = Ingredient.objects.create(name='Pimentón', user=self.duenyo)

        self.client.force_authenticate(user=self.otro)

    def test_el_listado_incluye_globales_y_propios_pero_no_ajenos(self):
        respuesta = self.client.get('/api/ingredients/')
        nombres = {i['name'] for i in resultados(respuesta)}
        self.assertEqual(nombres, {'Sal', 'Tomate'})

    def test_no_se_puede_renombrar_un_ingrediente_global(self):
        respuesta = self.client.patch(
            f'/api/ingredients/{self.global_ing.id}/', {'name': 'HACKEADO'}, format='json'
        )
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)
        self.global_ing.refresh_from_db()
        self.assertEqual(self.global_ing.name, 'Sal')

    def test_no_se_puede_borrar_un_ingrediente_global(self):
        respuesta = self.client.delete(f'/api/ingredients/{self.global_ing.id}/')
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(Ingredient.objects.filter(pk=self.global_ing.pk).exists())

    def test_no_se_puede_modificar_el_ingrediente_de_otro_usuario(self):
        respuesta = self.client.patch(
            f'/api/ingredients/{self.ajeno.id}/', {'name': 'HACKEADO'}, format='json'
        )
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)

    def test_si_se_puede_modificar_el_propio(self):
        respuesta = self.client.patch(
            f'/api/ingredients/{self.propio.id}/', {'name': 'Tomate pera'}, format='json'
        )
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.propio.refresh_from_db()
        self.assertEqual(self.propio.name, 'Tomate pera')

    def test_al_crear_se_asigna_al_usuario_actual(self):
        respuesta = self.client.post('/api/ingredients/', {'name': 'Comino'}, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Ingredient.objects.get(name='Comino').user, self.otro)

    def test_crear_uno_equivalente_devuelve_el_existente_sin_duplicar(self):
        # El selector del formulario los crea al vuelo: "tomate" no debe
        # convertirse en un segundo ingrediente distinto de "Tomate".
        for variante in ['tomate', 'TOMATE', '  Tomate  ']:
            with self.subTest(variante=variante):
                respuesta = self.client.post(
                    '/api/ingredients/', {'name': variante}, format='json'
                )
                self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)
                self.assertEqual(respuesta.json()['id'], self.propio.id)

        self.assertEqual(Ingredient.objects.filter(user=self.otro).count(), 1)

    def test_no_se_duplica_uno_global(self):
        respuesta = self.client.post('/api/ingredients/', {'name': 'sal'}, format='json')
        self.assertEqual(respuesta.json()['id'], self.global_ing.id)
        self.assertEqual(Ingredient.objects.filter(name__iexact='sal').count(), 1)


@override_settings(SECURE_SSL_REDIRECT=False)
class UnidadesTests(APITestCase):
    def test_se_guardan_siempre_en_forma_canonica(self):
        usuario = User.objects.create_user('cocinero', 'c@correo.com', 'ClaveSegura123')
        ingrediente = Ingredient.objects.create(name='Harina', user=usuario)
        receta = Meal.objects.create(name='Bizcocho', user=usuario, base_servings=4)

        for escrito, esperado in [('gr', 'gramos'), ('KG', 'kilogramos'), ('ml', 'mililitros'),
                                  ('uds', 'unidades'), ('cda', 'cucharada'), ('cups', 'taza')]:
            with self.subTest(escrito=escrito):
                fila = RecipeIngredient.objects.create(
                    meal=receta, ingredient=ingrediente, quantity=1, unit=escrito
                )
                self.assertEqual(fila.unit, esperado)

    def test_una_unidad_desconocida_se_respeta(self):
        usuario = User.objects.create_user('cocinero', 'c@correo.com', 'ClaveSegura123')
        ingrediente = Ingredient.objects.create(name='Azafrán', user=usuario)
        receta = Meal.objects.create(name='Paella', user=usuario, base_servings=4)
        fila = RecipeIngredient.objects.create(
            meal=receta, ingredient=ingrediente, quantity=1, unit='hebras'
        )
        self.assertEqual(fila.unit, 'hebras')


@override_settings(SECURE_SSL_REDIRECT=False)
class MealApiTests(APITestCase):
    def setUp(self):
        self.duenyo = User.objects.create_user('duenyo', 'duenyo@correo.com', 'ClaveSegura123')
        self.extranyo = User.objects.create_user('extranyo', 'extranyo@correo.com', 'ClaveSegura123')

        ingrediente = Ingredient.objects.create(name='Lentejas', user=self.duenyo)
        self.receta = Meal.objects.create(name='Lentejas de la abuela', user=self.duenyo, base_servings=4)
        RecipeIngredient.objects.create(
            meal=self.receta, ingredient=ingrediente, quantity=400, unit='gramos'
        )

    def test_no_se_ven_las_recetas_de_otros(self):
        self.client.force_authenticate(user=self.extranyo)
        self.assertEqual(resultados(self.client.get('/api/meals/')), [])
        self.assertEqual(
            self.client.get(f'/api/meals/{self.receta.id}/').status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_no_se_importa_una_receta_de_alguien_sin_grupo_comun(self):
        self.client.force_authenticate(user=self.extranyo)
        respuesta = self.client.post(f'/api/meals/{self.receta.id}/import_recipe/')
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)
        self.assertFalse(Meal.objects.filter(user=self.extranyo).exists())

    def test_si_se_importa_una_receta_de_un_companyero_de_grupo(self):
        grupo = PlanningGroup.objects.create(name='Piso compartido')
        grupo.members.add(self.duenyo, self.extranyo)

        self.client.force_authenticate(user=self.extranyo)
        respuesta = self.client.post(f'/api/meals/{self.receta.id}/import_recipe/')
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)

        copia = Meal.objects.get(user=self.extranyo, source_meal=self.receta)
        self.assertEqual(copia.name, 'Lentejas de la abuela')
        # El ingrediente privado del otro usuario se clona, no se comparte.
        ingrediente_copia = copia.ingredients.get().ingredient
        self.assertEqual(ingrediente_copia.user, self.extranyo)

    def test_importar_dos_veces_no_duplica(self):
        grupo = PlanningGroup.objects.create(name='Piso compartido')
        grupo.members.add(self.duenyo, self.extranyo)

        self.client.force_authenticate(user=self.extranyo)
        self.client.post(f'/api/meals/{self.receta.id}/import_recipe/')
        self.client.post(f'/api/meals/{self.receta.id}/import_recipe/')
        self.assertEqual(Meal.objects.filter(user=self.extranyo).count(), 1)

    def test_al_crear_una_receta_se_asigna_al_usuario_actual(self):
        self.client.force_authenticate(user=self.extranyo)
        ingrediente = Ingredient.objects.create(name='Arroz', user=None)
        respuesta = self.client.post('/api/meals/', {
            'name': 'Arroz blanco',
            'base_servings': 2,
            'instructions': 'Hervir',
            'ingredients': [{'ingredient': ingrediente.id, 'quantity': 200, 'unit': 'gramos'}],
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Meal.objects.get(name='Arroz blanco').user, self.extranyo)


@override_settings(SECURE_SSL_REDIRECT=False)
class RecetasDelGrupoTests(APITestCase):
    def setUp(self):
        self.yo = User.objects.create_user('yo', 'yo@correo.com', 'ClaveSegura123')
        self.companyero = User.objects.create_user('companyero', 'c@correo.com', 'ClaveSegura123')
        self.extranyo = User.objects.create_user('extranyo', 'e@correo.com', 'ClaveSegura123')

        grupo = PlanningGroup.objects.create(name='Piso compartido')
        grupo.members.add(self.yo, self.companyero)

        self.mi_receta = Meal.objects.create(name='Mi tortilla', user=self.yo, base_servings=2)
        self.suya = Meal.objects.create(name='Su lasaña', user=self.companyero, base_servings=4)
        self.ajena = Meal.objects.create(name='Receta de fuera', user=self.extranyo, base_servings=2)

        self.client.force_authenticate(user=self.yo)

    def test_el_listado_incluye_las_recetas_de_mi_grupo(self):
        nombres = {m['name'] for m in resultados(self.client.get('/api/meals/'))}
        self.assertEqual(nombres, {'Mi tortilla', 'Su lasaña'})

    def test_scope_mine_devuelve_solo_las_mias(self):
        nombres = {m['name'] for m in resultados(self.client.get('/api/meals/?scope=mine'))}
        self.assertEqual(nombres, {'Mi tortilla'})

    def test_no_se_ven_las_recetas_de_quien_no_comparte_grupo(self):
        respuesta = self.client.get(f'/api/meals/{self.ajena.id}/')
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)

    def test_se_ve_el_detalle_de_la_receta_de_un_companyero(self):
        respuesta = self.client.get(f'/api/meals/{self.suya.id}/')
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(respuesta.json()['owner_name'], 'companyero')

    def test_ver_una_receta_del_grupo_no_permite_editarla(self):
        respuesta = self.client.patch(
            f'/api/meals/{self.suya.id}/', {'name': 'Se la cambio'}, format='json'
        )
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)
        self.suya.refresh_from_db()
        self.assertEqual(self.suya.name, 'Su lasaña')

    def test_ver_una_receta_del_grupo_no_permite_borrarla(self):
        respuesta = self.client.delete(f'/api/meals/{self.suya.id}/')
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(Meal.objects.filter(pk=self.suya.pk).exists())


@override_settings(SECURE_SSL_REDIRECT=False)
class ImagenDeRecetaTests(APITestCase):
    """La foto se podía cambiar pero no quitar."""

    # PNG de 1x1 píxel
    PNG_BASE64 = (
        'data:image/png;base64,'
        'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='
    )

    def setUp(self):
        self.usuario = User.objects.create_user('cocinero', 'c@correo.com', 'ClaveSegura123')
        self.ingrediente = Ingredient.objects.create(name='Harina', user=self.usuario)
        self.client.force_authenticate(user=self.usuario)

        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _crear_con_foto(self):
        with override_settings(MEDIA_ROOT=str(self.tmp)):
            respuesta = self.client.post('/api/meals/', {
                'name': 'Bizcocho', 'base_servings': 4, 'instructions': 'Hornear',
                'image': self.PNG_BASE64,
                'ingredients': [{'ingredient': self.ingrediente.id, 'quantity': 200, 'unit': 'gramos'}],
            }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)
        self.assertTrue(respuesta.json()['image'])
        return respuesta.json()['id']

    def _payload(self, **extra):
        datos = {
            'name': 'Bizcocho', 'base_servings': 4, 'instructions': 'Hornear',
            'ingredients': [{'ingredient': self.ingrediente.id, 'quantity': 200, 'unit': 'gramos'}],
        }
        datos.update(extra)
        return datos

    def test_editar_sin_mandar_imagen_conserva_la_que_habia(self):
        meal_id = self._crear_con_foto()
        with override_settings(MEDIA_ROOT=str(self.tmp)):
            respuesta = self.client.put(f'/api/meals/{meal_id}/', self._payload(), format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertTrue(Meal.objects.get(pk=meal_id).image)

    def test_mandar_imagen_nula_la_quita(self):
        meal_id = self._crear_con_foto()
        with override_settings(MEDIA_ROOT=str(self.tmp)):
            respuesta = self.client.put(
                f'/api/meals/{meal_id}/', self._payload(image=None), format='json'
            )
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertFalse(Meal.objects.get(pk=meal_id).image)


@override_settings(SECURE_SSL_REDIRECT=False)
class FavoritasTests(APITestCase):
    def setUp(self):
        self.yo = User.objects.create_user('yo', 'yo@correo.com', 'ClaveSegura123')
        self.companyero = User.objects.create_user('companyero', 'c@correo.com', 'ClaveSegura123')

        grupo = PlanningGroup.objects.create(name='Piso')
        grupo.members.add(self.yo, self.companyero)

        self.mia = Meal.objects.create(name='Mi tortilla', user=self.yo, base_servings=2)
        self.suya = Meal.objects.create(name='Su lasaña', user=self.companyero, base_servings=4)

        self.client.force_authenticate(user=self.yo)

    def test_marcar_y_desmarcar(self):
        marcar = self.client.post(f'/api/meals/{self.mia.id}/toggle_favorite/')
        self.assertTrue(marcar.json()['is_favorite'])
        self.assertTrue(self.mia.favorited_by.filter(pk=self.yo.pk).exists())

        desmarcar = self.client.post(f'/api/meals/{self.mia.id}/toggle_favorite/')
        self.assertFalse(desmarcar.json()['is_favorite'])
        self.assertFalse(self.mia.favorited_by.exists())

    def test_se_puede_marcar_la_receta_de_un_companyero(self):
        respuesta = self.client.post(f'/api/meals/{self.suya.id}/toggle_favorite/')
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertTrue(self.suya.favorited_by.filter(pk=self.yo.pk).exists())

    def test_el_filtro_de_favoritas(self):
        self.client.post(f'/api/meals/{self.suya.id}/toggle_favorite/')
        nombres = {m['name'] for m in resultados(self.client.get('/api/meals/?scope=favorites'))}
        self.assertEqual(nombres, {'Su lasaña'})

    def test_las_favoritas_son_de_cada_uno(self):
        self.client.post(f'/api/meals/{self.mia.id}/toggle_favorite/')

        self.client.force_authenticate(user=self.companyero)
        self.assertEqual(resultados(self.client.get('/api/meals/?scope=favorites')), [])
        detalle = self.client.get(f'/api/meals/{self.mia.id}/').json()
        self.assertFalse(detalle['is_favorite'])


@override_settings(SECURE_SSL_REDIRECT=False)
class RecetaEscritaAManoTests(APITestCase):
    """El formulario manda los ingredientes por su nombre, no por su ID."""

    def setUp(self):
        self.yo = User.objects.create_user('yo', 'yo@correo.com', 'ClaveSegura123')
        self.otro = User.objects.create_user('otro', 'otro@correo.com', 'ClaveSegura123')
        self.client.force_authenticate(user=self.yo)

    def _guardar(self, *ingredientes, **datos):
        return self.client.post('/api/meals/', {
            'name': 'Potaje', 'base_servings': 4, 'ingredients': list(ingredientes), **datos,
        }, format='json')

    def test_se_crean_los_ingredientes_que_no_existen(self):
        Ingredient.objects.create(name='Huevo', user=self.yo)
        respuesta = self._guardar(
            {'name': 'garbanzos', 'quantity': 400, 'unit': 'g'},
            {'name': 'Huevos', 'quantity': 2, 'unit': 'ud'},
            {'name': 'Sal', 'quantity': 0, 'unit': 'al gusto'},
            prep_minutes=30,
        )
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED, respuesta.content)
        datos = respuesta.json()
        self.assertEqual(datos['prep_minutes'], 30)
        self.assertEqual(
            [(i['ingredient_name'], i['quantity'], i['unit']) for i in datos['ingredients']],
            [('Garbanzos', 400, 'gramos'), ('Huevo', 2, 'unidades'), ('Sal', 0, 'al gusto')],
        )

    def test_al_editar_se_devuelven_los_ingredientes_nuevos(self):
        receta = self._guardar({'name': 'Garbanzos', 'quantity': 400, 'unit': 'g'}).json()
        editada = self.client.patch(f"/api/meals/{receta['id']}/", {
            'ingredients': [{'name': 'Lentejas', 'quantity': 300, 'unit': 'g'}],
        }, format='json').json()
        self.assertEqual([i['ingredient_name'] for i in editada['ingredients']], ['Lentejas'])

    def test_no_se_puede_usar_el_ingrediente_de_otra_persona(self):
        secreto = Ingredient.objects.create(name='Secreto', user=self.otro)
        respuesta = self._guardar({'ingredient': secreto.id, 'quantity': 1, 'unit': 'g'})
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertNotIn('Secreto', respuesta.content.decode())

    def test_los_datos_imposibles_se_rechazan_y_no_dejan_media_receta(self):
        for ingrediente in ({'quantity': 1, 'unit': 'g'}, {'name': ' ', 'quantity': 1, 'unit': 'g'},
                            {'name': 'Sal', 'quantity': -1, 'unit': 'g'}):
            with self.subTest(ingrediente=ingrediente):
                self.assertEqual(self._guardar(ingrediente).status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self._guardar(base_servings=0).status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Meal.objects.exists())

    def test_el_listado_no_hace_mas_consultas_cuantas_mas_recetas_hay(self):
        grupo = PlanningGroup.objects.create(name='Casa')
        grupo.members.add(self.yo, self.otro)

        def consultas():
            with CaptureQueriesContext(connection) as contexto:
                self.client.get('/api/meals/')
            return len(contexto)

        Meal.objects.create(name='A', user=self.otro)
        pocas = consultas()
        for i in range(10):
            Meal.objects.create(name=f'B{i}', user=self.otro)
        self.assertEqual(consultas(), pocas)


class MedidasTests(SimpleTestCase):
    def test_los_gramos_que_se_comen(self):
        for nombre, cantidad, unidad, esperado in [
            ('Arroz', 200, 'gramos', 200), ('Patatas', 1, 'kilogramos', 900), ('Huevos', 2, 'unidades', 105.6),
            ('Plátano', 1, 'unidades', 97.5), ('Aceite de oliva', 1, 'cucharada', 13.8), ('Aceite de oliva', 10, 'gramos', 10),
            ('Gambas', 100, 'gramos', 60), ('Gambas peladas', 100, 'gramos', 100),
        ]:
            with self.subTest(nombre=nombre, unidad=unidad):
                self.assertAlmostEqual(a_gramos(nombre, cantidad, unidad), esperado)
        self.assertIsNone(a_gramos('Atún', 2, 'lata'))
        self.assertIsNone(a_gramos('Pizza', 1, 'unidades'))

    """De las medidas de cocina a algo que se pueda comparar."""

    def test_conversiones(self):
        casos = [
            ('Cebolla', 2, 'unidades', 'gramos', 300),
            ('cebollas', 450, 'gramos', 'unidades', 3),
            ('Leche', 1, 'vaso', 'mililitros', 200),
            ('Harina', 2, 'cucharada', 'gramos', 30),
            ('Ajo', 3, 'diente', 'gramos', 15),
            ('Arroz', 1, 'kg', 'g', 1000),
            ('Harina', 1, 'unidades', 'gramos', None),
            ('Zumo de limón', 1, 'unidades', 'gramos', None),
            ('Sal', 1, 'chorrito', 'gramos', None),
        ]
        for nombre, cantidad, de, a, esperado in casos:
            with self.subTest(nombre=nombre, de=de):
                self.assertEqual(convertir(nombre, cantidad, de, a), esperado)

    def test_basicos(self):
        for nombre, esperado in [('Sal', True), ('Aceite de oliva', True), ('Pimienta negra', True),
                                 ('Salmón', False), ('Pimiento', False), ('Caldo con sal', False)]:
            with self.subTest(nombre=nombre):
                self.assertEqual(es_basico(nombre), esperado)

    def test_duracion(self):
        self.assertEqual(duracion('Patatas', 'VERDURA'), 30)
        self.assertEqual(duracion('Lechuga', 'VERDURA'), 7)
        self.assertIsNone(duracion('Lentejas', 'DESPENSA'))
