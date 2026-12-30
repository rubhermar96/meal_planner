"""
Pruebas de regresión del planificador y de las listas de la compra.

Cubren:
  1. ShoppingListViewSet no filtraba nada: se leían y borraban listas ajenas.
  2. /shopping-lists/generate/ asumía group=2 cuando el frontend no mandaba grupo.
  3. DailyPlan aceptaba cualquier ID de grupo o de receta al escribir.
"""

from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from precios.models import Producto, Proveedor, TipoProducto
from precios.servicio import emparejar
from recipes.models import Ingredient, Meal, RecipeIngredient
from users.models import PlanningGroup
from . import almacen, ticket
from .models import DailyPlan, Gasto, NombreDeTicket, PantryItem, ShoppingList, ShoppingListItem, Ticket


def resultados(respuesta):
    """Extrae los elementos de una respuesta de listado paginada."""
    return respuesta.json()['results']



@override_settings(SECURE_SSL_REDIRECT=False)
class BaseDatosDePrueba(APITestCase):
    # Las pruebas pasan todas en esta fecha: lo que está por cocinar y lo que ya
    # se da por comido depende del día que sea.
    HOY = date(2026, 1, 1)

    def setUp(self):
        self.es_dia(self.HOY)
        self.yo = User.objects.create_user('yo', 'yo@correo.com', 'ClaveSegura123')
        self.otro = User.objects.create_user('otro', 'otro@correo.com', 'ClaveSegura123')

        self.mi_grupo = PlanningGroup.objects.create(name='Mi casa')
        self.mi_grupo.members.add(self.yo)

        self.grupo_ajeno = PlanningGroup.objects.create(name='Casa ajena')
        self.grupo_ajeno.members.add(self.otro)

        self.mi_receta = Meal.objects.create(name='Mi receta', user=self.yo, base_servings=2)
        self.receta_ajena = Meal.objects.create(name='Receta ajena', user=self.otro, base_servings=2)

        self.ingrediente = Ingredient.objects.create(name='Garbanzos', user=self.yo)
        RecipeIngredient.objects.create(
            meal=self.mi_receta, ingredient=self.ingrediente, quantity=100, unit='gramos'
        )

        self.client.force_authenticate(user=self.yo)

    def es_dia(self, dia):
        parche = patch('django.utils.timezone.localdate', return_value=dia)
        parche.start()
        self.addCleanup(parche.stop)


class DailyPlanApiTests(BaseDatosDePrueba):
    def test_no_se_puede_planificar_en_el_grupo_de_otro(self):
        respuesta = self.client.post('/api/plans/', {
            'date': '2026-03-01',
            'group': self.grupo_ajeno.id,
            'meal': self.mi_receta.id,
            'meal_slot': 'LUNCH',
            'target_servings': 4,
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('group', respuesta.json())
        self.assertFalse(DailyPlan.objects.filter(group=self.grupo_ajeno).exists())

    def test_no_se_puede_planificar_con_la_receta_de_otro(self):
        respuesta = self.client.post('/api/plans/', {
            'date': '2026-03-01',
            'group': self.mi_grupo.id,
            'meal': self.receta_ajena.id,
            'meal_slot': 'LUNCH',
            'target_servings': 4,
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('meal', respuesta.json())

    def test_planificar_en_mi_grupo_funciona(self):
        respuesta = self.client.post('/api/plans/', {
            'date': '2026-03-01',
            'group': self.mi_grupo.id,
            'meal': self.mi_receta.id,
            'meal_slot': 'LUNCH',
            'target_servings': 4,
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)
        self.assertEqual(DailyPlan.objects.filter(group=self.mi_grupo).count(), 1)

    def test_solo_se_leen_los_planes_de_mis_grupos(self):
        DailyPlan.objects.create(
            group=self.grupo_ajeno, date='2026-03-01', meal=self.receta_ajena, meal_slot='LUNCH'
        )
        mio = DailyPlan.objects.create(
            group=self.mi_grupo, date='2026-03-01', meal=self.mi_receta, meal_slot='LUNCH'
        )
        respuesta = self.client.get('/api/plans/')
        self.assertEqual([p['id'] for p in resultados(respuesta)], [mio.id])

    def test_no_se_puede_borrar_el_plan_de_otro_grupo(self):
        ajeno = DailyPlan.objects.create(
            group=self.grupo_ajeno, date='2026-03-01', meal=self.receta_ajena, meal_slot='LUNCH'
        )
        respuesta = self.client.delete(f'/api/plans/{ajeno.id}/')
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(DailyPlan.objects.filter(pk=ajeno.pk).exists())


class ShoppingListApiTests(BaseDatosDePrueba):
    def test_solo_se_listan_las_listas_de_mis_grupos(self):
        ShoppingList.objects.create(
            group=self.grupo_ajeno, start_date='2026-01-01', end_date='2026-01-07'
        )
        mia = ShoppingList.objects.create(
            group=self.mi_grupo, start_date='2026-01-01', end_date='2026-01-07'
        )
        respuesta = self.client.get('/api/shopping-lists/')
        self.assertEqual([l['id'] for l in resultados(respuesta)], [mia.id])

    def test_no_se_puede_borrar_la_lista_de_otro_grupo(self):
        ajena = ShoppingList.objects.create(
            group=self.grupo_ajeno, start_date='2026-01-01', end_date='2026-01-07'
        )
        respuesta = self.client.delete(f'/api/shopping-lists/{ajena.id}/')
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(ShoppingList.objects.filter(pk=ajena.pk).exists())

    def test_generar_sin_grupo_da_error_en_vez_de_usar_el_grupo_2(self):
        respuesta = self.client.post('/api/shopping-lists/generate/', {
            'start_date': '2026-01-01',
            'end_date': '2026-01-07',
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('group', respuesta.json())
        self.assertFalse(ShoppingList.objects.exists())

    def test_generar_para_un_grupo_ajeno_da_error(self):
        respuesta = self.client.post('/api/shopping-lists/generate/', {
            'start_date': '2026-01-01',
            'end_date': '2026-01-07',
            'group': self.grupo_ajeno.id,
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(ShoppingList.objects.exists())

    def test_generar_para_mi_grupo_calcula_las_cantidades(self):
        # 100 g para 2 raciones base, planificado para 6 raciones -> 300 g
        DailyPlan.objects.create(
            group=self.mi_grupo, date='2026-01-02', meal=self.mi_receta,
            meal_slot='LUNCH', target_servings=6,
        )
        respuesta = self.client.post('/api/shopping-lists/generate/', {
            'start_date': '2026-01-01',
            'end_date': '2026-01-07',
            'group': self.mi_grupo.id,
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)
        items = respuesta.json()['items']
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]['name'], 'Garbanzos')
        self.assertEqual(items[0]['quantity'], 300)

    def test_fecha_final_anterior_a_la_inicial_da_error(self):
        respuesta = self.client.post('/api/shopping-lists/generate/', {
            'start_date': '2026-01-07',
            'end_date': '2026-01-01',
            'group': self.mi_grupo.id,
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_las_unidades_equivalentes_se_suman_en_una_sola_linea(self):
        # Dos recetas con la misma unidad escrita distinto ("gr" y "gramos")
        otra = Meal.objects.create(name='Otra receta', user=self.yo, base_servings=2)
        RecipeIngredient.objects.create(
            meal=otra, ingredient=self.ingrediente, quantity=50, unit='gr'
        )
        for receta in (self.mi_receta, otra):
            DailyPlan.objects.create(
                group=self.mi_grupo, date='2026-01-02', meal=receta,
                meal_slot='LUNCH', target_servings=2,
            )

        respuesta = self.client.post('/api/shopping-lists/generate/', {
            'start_date': '2026-01-01', 'end_date': '2026-01-07', 'group': self.mi_grupo.id,
        }, format='json')
        items = respuesta.json()['items']
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]['unit'], 'gramos')
        self.assertEqual(items[0]['quantity'], 150)


class ModelosTests(BaseDatosDePrueba):
    def test_el_texto_de_un_plan_sin_receta_no_revienta(self):
        # Las comidas fuera de casa no tienen receta: el admin daba error 500.
        plan = DailyPlan.objects.create(
            group=self.mi_grupo, date='2026-01-02', meal=None,
            meal_slot='DINNER', is_eating_out=True, custom_name='Pizzería',
        )
        self.assertIn('Pizzería', str(plan))

    def test_el_texto_de_un_plan_con_receta_usa_su_nombre(self):
        plan = DailyPlan.objects.create(
            group=self.mi_grupo, date='2026-01-02', meal=self.mi_receta, meal_slot='LUNCH',
        )
        self.assertIn('Mi receta', str(plan))


class ShoppingListItemTests(BaseDatosDePrueba):
    def setUp(self):
        super().setUp()
        DailyPlan.objects.create(
            group=self.mi_grupo, date='2026-01-02', meal=self.mi_receta,
            meal_slot='LUNCH', target_servings=2,
        )
        self.lista = self._generar()

    def _generar(self):
        respuesta = self.client.post('/api/shopping-lists/generate/', {
            'start_date': '2026-01-01', 'end_date': '2026-01-07', 'group': self.mi_grupo.id,
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)
        return respuesta.json()

    def test_marcar_comprado_se_guarda_en_el_servidor(self):
        item_id = self.lista['items'][0]['id']
        respuesta = self.client.patch(
            f'/api/shopping-list-items/{item_id}/', {'is_purchased': True}, format='json'
        )
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)

        # Se recupera del servidor, no del estado local del navegador
        recargada = self.client.get(f'/api/shopping-lists/{self.lista["id"]}/').json()
        self.assertTrue(recargada['items'][0]['is_purchased'])

    def test_no_se_pueden_tocar_los_items_de_otro_grupo(self):
        lista_ajena = ShoppingList.objects.create(
            group=self.grupo_ajeno, start_date='2026-01-01', end_date='2026-01-07'
        )
        item_ajeno = ShoppingListItem.objects.create(
            shopping_list=lista_ajena, name='Secreto', quantity=1, unit='unidades'
        )
        respuesta = self.client.patch(
            f'/api/shopping-list-items/{item_ajeno.id}/', {'is_purchased': True}, format='json'
        )
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)

    def test_se_pueden_anyadir_productos_a_mano(self):
        respuesta = self.client.post('/api/shopping-list-items/', {
            'shopping_list': self.lista['id'],
            'name': 'Papel higiénico',
            'quantity': 2,
            'unit': 'unidades',
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)
        self.assertTrue(respuesta.json()['is_custom'])

    def test_reintentar_lo_apuntado_sin_cobertura_no_lo_duplica(self):
        datos = {'shopping_list': self.lista['id'], 'name': 'Hielo', 'quantity': 1, 'unit': 'unidades',
                 'client_id': '8b0f6c2e-3f0b-4b0e-9d0a-2f6d1c1f7a11'}
        primera = self.client.post('/api/shopping-list-items/', datos, format='json')
        segunda = self.client.post('/api/shopping-list-items/', datos, format='json')
        self.assertEqual((primera.status_code, segunda.status_code), (201, 200))
        self.assertEqual(primera.json()['id'], segunda.json()['id'])
        self.assertEqual(ShoppingListItem.objects.filter(name='Hielo').count(), 1)
        self.assertEqual(self.client.post('/api/shopping-list-items/', {**datos, 'client_id': 'x'}, format='json').status_code, 400)

    def test_no_se_puede_anyadir_a_la_lista_de_otro_grupo(self):
        lista_ajena = ShoppingList.objects.create(
            group=self.grupo_ajeno, start_date='2026-02-01', end_date='2026-02-07'
        )
        respuesta = self.client.post('/api/shopping-list-items/', {
            'shopping_list': lista_ajena.id, 'name': 'Colado', 'quantity': 1, 'unit': 'unidades',
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_regenerar_no_crea_una_lista_nueva(self):
        self._generar()
        self._generar()
        self.assertEqual(ShoppingList.objects.filter(group=self.mi_grupo).count(), 1)

    def test_regenerar_conserva_lo_ya_tachado(self):
        item_id = self.lista['items'][0]['id']
        self.client.patch(
            f'/api/shopping-list-items/{item_id}/', {'is_purchased': True}, format='json'
        )
        regenerada = self._generar()
        self.assertTrue(regenerada['items'][0]['is_purchased'])

    def test_regenerar_conserva_los_productos_anyadidos_a_mano(self):
        self.client.post('/api/shopping-list-items/', {
            'shopping_list': self.lista['id'], 'name': 'Papel higiénico',
            'quantity': 2, 'unit': 'unidades',
        }, format='json')

        regenerada = self._generar()
        nombres = [i['name'] for i in regenerada['items']]
        self.assertIn('Papel higiénico', nombres)
        self.assertIn('Garbanzos', nombres)

    def test_se_puede_recuperar_la_lista_de_un_rango_ya_generado(self):
        respuesta = self.client.get(
            f'/api/shopping-lists/?group={self.mi_grupo.id}'
            '&start_date=2026-01-01&end_date=2026-01-07'
        )
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual([l['id'] for l in resultados(respuesta)], [self.lista['id']])


class CopiarSemanaTests(BaseDatosDePrueba):
    """Planificar cada semana desde cero era el mayor coste de uso."""

    def setUp(self):
        super().setUp()
        # Semana del 5 al 11 de enero de 2026 (lunes a domingo)
        DailyPlan.objects.create(
            group=self.mi_grupo, date='2026-01-05', meal=self.mi_receta,
            meal_slot='LUNCH', target_servings=4,
        )
        DailyPlan.objects.create(
            group=self.mi_grupo, date='2026-01-07', meal=None, meal_slot='DINNER',
            is_eating_out=True, custom_name='Pizzería',
        )

    def _copiar(self, origen='2026-01-05', destino='2026-01-12', grupo=None):
        return self.client.post('/api/plans/copy_week/', {
            'group': grupo if grupo is not None else self.mi_grupo.id,
            'source_start': origen,
            'target_start': destino,
        }, format='json')

    def test_copia_la_semana_entera_manteniendo_el_dia(self):
        respuesta = self._copiar()
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)
        self.assertEqual(respuesta.json()['copiados'], 2)

        # El lunes sigue siendo lunes: +7 días exactos
        copiado = DailyPlan.objects.get(group=self.mi_grupo, date='2026-01-12')
        self.assertEqual(copiado.meal, self.mi_receta)
        self.assertEqual(copiado.target_servings, 4)

    def test_se_conservan_las_comidas_fuera_de_casa(self):
        self._copiar()
        fuera = DailyPlan.objects.get(group=self.mi_grupo, date='2026-01-14')
        self.assertTrue(fuera.is_eating_out)
        self.assertEqual(fuera.custom_name, 'Pizzería')
        self.assertIsNone(fuera.meal)

    def test_copiar_dos_veces_no_duplica(self):
        self._copiar()
        segunda = self._copiar()
        self.assertEqual(segunda.json()['copiados'], 0)
        self.assertEqual(segunda.json()['omitidos'], 2)
        self.assertEqual(DailyPlan.objects.filter(group=self.mi_grupo).count(), 4)

    def test_no_se_puede_copiar_en_el_grupo_de_otro(self):
        respuesta = self._copiar(grupo=self.grupo_ajeno.id)
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(DailyPlan.objects.filter(group=self.grupo_ajeno).exists())

    def test_una_fecha_mal_escrita_da_error_claro(self):
        respuesta = self._copiar(origen='cinco de enero')
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('AAAA-MM-DD', respuesta.json()['error'])

    def test_no_se_copia_una_semana_sobre_si_misma(self):
        respuesta = self._copiar(destino='2026-01-05')
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)


class DuplicarComidaTests(BaseDatosDePrueba):
    def setUp(self):
        super().setUp()
        self.plan = DailyPlan.objects.create(
            group=self.mi_grupo, date='2026-01-05', meal=self.mi_receta,
            meal_slot='LUNCH', target_servings=3,
        )

    def test_se_duplica_a_otro_dia(self):
        respuesta = self.client.post(
            f'/api/plans/{self.plan.id}/duplicate/', {'date': '2026-01-08'}, format='json'
        )
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)

        copia = DailyPlan.objects.get(date='2026-01-08')
        self.assertEqual(copia.meal, self.mi_receta)
        self.assertEqual(copia.target_servings, 3)
        self.assertEqual(copia.meal_slot, 'LUNCH')

    def test_se_puede_cambiar_de_franja(self):
        self.client.post(
            f'/api/plans/{self.plan.id}/duplicate/',
            {'date': '2026-01-08', 'meal_slot': 'DINNER'}, format='json'
        )
        self.assertEqual(DailyPlan.objects.get(date='2026-01-08').meal_slot, 'DINNER')

    def test_no_se_puede_duplicar_el_plan_de_otro_grupo(self):
        ajeno = DailyPlan.objects.create(
            group=self.grupo_ajeno, date='2026-01-05', meal=self.receta_ajena, meal_slot='LUNCH',
        )
        respuesta = self.client.post(
            f'/api/plans/{ajeno.id}/duplicate/', {'date': '2026-01-08'}, format='json'
        )
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)


class CompraAlDiaTests(BaseDatosDePrueba):
    """La lista se recalcula al abrirla sin perder lo que ha marcado la gente."""

    def setUp(self):
        super().setUp()
        self.plan = self._planificar(self.mi_receta, 6)   # 100 g para 2 -> 300 g

    def _planificar(self, receta, personas, dia='2026-01-02'):
        return DailyPlan.objects.create(
            group=self.mi_grupo, date=dia, meal=receta, meal_slot='LUNCH', target_servings=personas)

    def _receta(self, *ingredientes):
        receta = Meal.objects.create(name='Otra', user=self.yo, base_servings=2)
        for nombre, cantidad, unidad in ingredientes:
            ingrediente, _ = Ingredient.objects.get_or_create(name=nombre, user=self.yo)
            RecipeIngredient.objects.create(
                meal=receta, ingredient=ingrediente, quantity=cantidad, unit=unidad)
        return receta

    def _abrir(self):
        respuesta = self.client.post('/api/shopping-lists/generate/', {
            'start_date': '2026-01-01', 'end_date': '2026-01-07', 'group': self.mi_grupo.id,
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)
        return {i['name']: i for i in respuesta.json()['items']}

    def _marcar(self, item, **datos):
        respuesta = self.client.patch(f"/api/shopping-list-items/{item['id']}/", datos, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK, respuesta.content)
        return respuesta.json()

    def test_las_lineas_se_ajustan_en_vez_de_rehacerse(self):
        antes = self._abrir()['Garbanzos']
        self.plan.target_servings = 4
        self.plan.save()
        despues = self._abrir()['Garbanzos']
        self.assertEqual(despues['id'], antes['id'])
        self.assertEqual(despues['quantity'], 200)

    def test_si_el_plato_se_quita_sus_ingredientes_tambien(self):
        self._abrir()
        self.plan.delete()
        self.assertEqual(self._abrir(), {})

    def test_lo_que_ya_hay_en_casa_se_recuerda_y_no_suma(self):
        self._marcar(self._abrir()['Garbanzos'], at_home=True)
        self.assertTrue(self._abrir()['Garbanzos']['at_home'])

    def test_los_kilos_y_los_gramos_van_juntos(self):
        self._planificar(self._receta(('Garbanzos', 0.5, 'kilogramos')), 2)
        item = self._abrir()['Garbanzos']
        self.assertEqual((item['quantity'], item['unit']), (800, 'gramos'))

    def test_el_singular_y_las_mayusculas_no_crean_otra_linea(self):
        companyera = self.otro
        self.mi_grupo.members.add(companyera)
        suyo = Ingredient.objects.create(name='garbanzo', user=companyera)
        receta = Meal.objects.create(name='La suya', user=companyera, base_servings=2)
        RecipeIngredient.objects.create(meal=receta, ingredient=suyo, quantity=50, unit='gramos')
        self._planificar(receta, 2)
        items = self._abrir()
        self.assertEqual(len(items), 1)
        self.assertEqual(next(iter(items.values()))['quantity'], 350)

    def test_lo_que_no_se_puede_sumar_va_en_la_misma_linea(self):
        self._planificar(self._receta(
            ('Garbanzos', 2, 'cucharada'),     # 30 g: esto sí se puede sumar
            ('Garbanzos', 2, 'lata'),
            ('Garbanzos', 0, 'al gusto'),
        ), 2)
        items = self._abrir()
        self.assertEqual(len(items), 1)
        self.assertEqual(items['Garbanzos']['quantity'], 330)
        self.assertEqual(items['Garbanzos']['extra_quantity'], '2 latas')

    def test_al_gusto_aparece_sin_cantidad(self):
        self._planificar(self._receta(('Sal', 0, 'al gusto')), 2)
        self.assertEqual(self._abrir()['Sal']['unit'], 'al gusto')

    def test_no_se_admiten_cantidades_negativas(self):
        item = self._abrir()['Garbanzos']
        respuesta = self.client.patch(
            f"/api/shopping-list-items/{item['id']}/", {'quantity': -1}, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_lo_comprado_sigue_comprado_si_con_ello_basta(self):
        Producto.objects.create(
            proveedor=Proveedor.MERCADONA, id_externo='1', nombre='Garbanzos', envase='Paquete',
            tamano=1, unidad_referencia='kg', precio=Decimal('2.00'))
        self._marcar(self._abrir()['Garbanzos'], is_purchased=True)

        self._planificar(self.mi_receta, 6, '2026-01-03')      # 600 g: llega con el kilo
        self.assertTrue(self._abrir()['Garbanzos']['is_purchased'])

        self._planificar(self.mi_receta, 12, '2026-01-04')     # 1,2 kg: ya no llega
        self.assertFalse(self._abrir()['Garbanzos']['is_purchased'])


class CategoriasTests(BaseDatosDePrueba):
    def test_la_lista_lleva_el_pasillo_de_cada_producto(self):
        pollo = Ingredient.objects.create(name='Pollo', user=self.yo)
        receta = Meal.objects.create(name='Pollo al horno', user=self.yo, base_servings=2)
        RecipeIngredient.objects.create(meal=receta, ingredient=pollo, quantity=1, unit='kilogramos')
        DailyPlan.objects.create(
            group=self.mi_grupo, date='2026-01-02', meal=receta, meal_slot='LUNCH', target_servings=2,
        )
        items = self.client.post('/api/shopping-lists/generate/', {
            'start_date': '2026-01-01', 'end_date': '2026-01-07', 'group': self.mi_grupo.id,
        }, format='json').json()['items']

        self.assertEqual(items[0]['category'], 'CARNE')

    def test_se_adivina_el_pasillo_al_crear_un_ingrediente(self):
        for nombre, esperado in [('Lechuga', 'VERDURA'), ('Merluza fresca', 'PESCADO'),
                                 ('Leche entera', 'LACTEOS'), ('Arroz bomba', 'DESPENSA'),
                                 ('Cosa rara', 'OTROS'), ('Chocolate', 'DESPENSA'),
                                 ('Panceta', 'CARNE'), ('Caldo de pollo', 'DESPENSA'),
                                 ('Guisantes congelados', 'CONGELADOS')]:
            with self.subTest(nombre=nombre):
                creado = self.client.post('/api/ingredients/', {'name': nombre}, format='json')
                self.assertEqual(creado.json()['category'], esperado)

    def test_el_pasillo_elegido_a_mano_no_se_pisa(self):
        ingrediente = Ingredient.objects.create(name='Lechuga', user=self.yo, category='CONGELADOS')
        self.assertEqual(ingrediente.category, 'CONGELADOS')


class ListaCompartidaTests(BaseDatosDePrueba):
    def setUp(self):
        super().setUp()
        self.lista = ShoppingList.objects.create(
            group=self.mi_grupo, start_date='2026-01-01', end_date='2026-01-07'
        )
        ShoppingListItem.objects.create(
            shopping_list=self.lista, name='Garbanzos', quantity=300, unit='gramos'
        )

    def test_sin_compartir_el_enlace_no_existe(self):
        anonimo = APIClient()
        import uuid as _uuid
        respuesta = anonimo.get(f'/api/shared-list/{_uuid.uuid4()}/')
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)

    def test_compartir_devuelve_un_enlace_que_funciona_sin_cuenta(self):
        compartir = self.client.post(f'/api/shopping-lists/{self.lista.id}/share/')
        self.assertEqual(compartir.status_code, status.HTTP_200_OK)
        token = compartir.json()['share_token']

        anonimo = APIClient()
        publica = anonimo.get(f'/api/shared-list/{token}/')
        self.assertEqual(publica.status_code, status.HTTP_200_OK)
        self.assertEqual(publica.json()['items'][0]['name'], 'Garbanzos')

    def test_la_version_publica_no_revela_el_grupo(self):
        token = self.client.post(f'/api/shopping-lists/{self.lista.id}/share/').json()['share_token']
        datos = APIClient().get(f'/api/shared-list/{token}/').json()
        self.assertNotIn('group', datos)
        self.assertNotIn('Mi casa', str(datos))

    def test_la_version_publica_no_ensenya_lo_que_ya_hay_en_casa(self):
        ShoppingListItem.objects.create(shopping_list=self.lista, name='Sal', at_home=True)
        token = self.client.post(f'/api/shopping-lists/{self.lista.id}/share/').json()['share_token']
        datos = APIClient().get(f'/api/shared-list/{token}/').json()
        self.assertEqual([i['name'] for i in datos['items']], ['Garbanzos'])

    def test_revocar_el_enlace_lo_invalida(self):
        token = self.client.post(f'/api/shopping-lists/{self.lista.id}/share/').json()['share_token']
        self.client.post(f'/api/shopping-lists/{self.lista.id}/unshare/')

        respuesta = APIClient().get(f'/api/shared-list/{token}/')
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)

    def test_no_se_puede_compartir_la_lista_de_otro_grupo(self):
        ajena = ShoppingList.objects.create(
            group=self.grupo_ajeno, start_date='2026-02-01', end_date='2026-02-07'
        )
        respuesta = self.client.post(f'/api/shopping-lists/{ajena.id}/share/')
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)


class PrecioDeLaListaTests(BaseDatosDePrueba):
    """De dónde sale el producto de cada línea y con qué prioridad."""

    def setUp(self):
        super().setUp()

        def producto(id_externo, nombre, precio):
            return Producto.objects.create(
                proveedor=Proveedor.MERCADONA, id_externo=id_externo, nombre=nombre, envase='Paquete',
                tamano=0.5, precio=Decimal(precio), unidad_referencia='kg')

        self.barato = producto('1', 'Garbanzos', '1.00')
        self.caro = producto('2', 'Garbanzos pedrosillano', '3.00')

        DailyPlan.objects.create(
            group=self.mi_grupo, date='2026-01-02', meal=self.mi_receta,
            meal_slot='LUNCH', target_servings=12,   # 600 g: dos paquetes
        )

    def _abrir(self, desde='2026-01-01', hasta='2026-01-07'):
        return self.client.post('/api/shopping-lists/generate/', {
            'start_date': desde, 'end_date': hasta, 'group': self.mi_grupo.id,
        }, format='json').json()

    def _elegir(self, item, producto, recordar):
        respuesta = self.client.post(f"/api/shopping-list-items/{item['id']}/elegir/",
                                     {'producto': producto.id, 'recordar': recordar}, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK, respuesta.content)
        return respuesta.json()

    def test_de_entrada_se_sugiere_un_producto_y_se_dice_que_es_sugerencia(self):
        item = self._abrir()['items'][0]
        self.assertEqual(item['producto']['nombre'], 'Garbanzos')
        self.assertEqual(item['producto']['presentacion'], 'Paquete de 500 g')
        self.assertEqual((item['paquetes'], item['coste']), (2, 2.0))
        self.assertTrue(item['sugerido'])

    def test_el_habitual_del_ingrediente_manda_sobre_la_sugerencia(self):
        emparejar(self.ingrediente, self.caro)
        item = self._abrir()['items'][0]
        self.assertEqual(item['producto']['nombre'], 'Garbanzos pedrosillano')
        self.assertFalse(item['sugerido'])

    def test_elegir_solo_para_esta_lista_no_cambia_las_demas(self):
        DailyPlan.objects.create(group=self.mi_grupo, date='2026-01-09', meal=self.mi_receta,
                                 meal_slot='LUNCH', target_servings=2)
        elegido = self._elegir(self._abrir()['items'][0], self.caro, recordar=False)
        self.assertEqual(elegido['coste'], 6.0)

        # Sobrevive a volver a abrir la lista...
        self.assertEqual(self._abrir()['items'][0]['producto']['id'], self.caro.id)
        # ...y la semana siguiente sigue con la suya.
        otra = self._abrir('2026-01-08', '2026-01-14')['items'][0]
        self.assertEqual(otra['producto']['id'], self.barato.id)

    def test_recordar_lo_deja_para_todo_el_grupo(self):
        self.mi_grupo.members.add(self.otro)
        suyo = Ingredient.objects.create(name='garbanzo', user=self.otro)
        self._elegir(self._abrir()['items'][0], self.caro, recordar=True)
        for ingrediente in (self.ingrediente, suyo):
            self.assertEqual(ingrediente.equivalencias.get().producto, self.caro)

    def test_lo_que_compra_otro_grupo_no_afecta_al_mio(self):
        ajeno = Ingredient.objects.create(name='Garbanzos', user=self.otro)
        emparejar(ajeno, self.caro)
        self.assertEqual(self._abrir()['items'][0]['producto']['id'], self.barato.id)

    def test_decir_que_ya_hay_en_casa_no_es_un_gasto(self):
        item = self._abrir()['items'][0]
        self.client.patch(f"/api/shopping-list-items/{item['id']}/", {'at_home': True}, format='json')
        lista = self._abrir()
        self.assertTrue(lista['items'][0]['at_home'])
        self.assertEqual(lista['otros_gastos'], 0)

    def test_abrir_la_lista_no_hace_mas_consultas_cuantas_mas_lineas_hay(self):
        def consultas():
            with CaptureQueriesContext(connection) as contexto:
                self._abrir()
            return len(contexto)

        def anyadir(n):
            for i in range(n):
                RecipeIngredient.objects.create(
                    meal=self.mi_receta, quantity=100, unit='gramos',
                    ingredient=Ingredient.objects.create(name=f'Cosa {len(self._abrir()["items"])}', user=self.yo))
            for item in self._abrir()['items']:
                self._elegir(item, self.caro, recordar=True)

        anyadir(1)
        pocas = consultas()
        anyadir(6)
        self.assertEqual(consultas(), pocas)

    def test_los_candidatos_dicen_cuanto_costaria_lo_que_hace_falta(self):
        item = self._abrir()['items'][0]
        datos = self.client.get(f"/api/shopping-list-items/{item['id']}/productos/").json()
        self.assertEqual([(p['nombre'], p['paquetes'], p['coste']) for p in datos['results']],
                         [('Garbanzos', 2, 2.0), ('Garbanzos pedrosillano', 2, 6.0)])

    def test_se_puede_buscar_cualquier_otro_producto(self):
        item = self._abrir()['items'][0]
        datos = self.client.get(f"/api/shopping-list-items/{item['id']}/productos/?q=pedros").json()
        self.assertEqual([p['nombre'] for p in datos['results']], ['Garbanzos pedrosillano'])

    def test_no_se_elige_en_la_lista_de_otro_grupo(self):
        ajena = ShoppingList.objects.create(
            group=self.grupo_ajeno, start_date='2026-01-01', end_date='2026-01-07')
        item = ShoppingListItem.objects.create(shopping_list=ajena, name='Garbanzos')
        for ruta, metodo in [('elegir', self.client.post), ('productos', self.client.get)]:
            with self.subTest(ruta=ruta):
                respuesta = metodo(f'/api/shopping-list-items/{item.id}/{ruta}/', {'producto': self.caro.id})
                self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)

    def test_un_producto_que_no_existe_da_un_error_claro(self):
        item = self._abrir()['items'][0]
        for valor in (99999, 'x', None):
            with self.subTest(valor=valor):
                respuesta = self.client.post(f"/api/shopping-list-items/{item['id']}/elegir/",
                                             {'producto': valor}, format='json')
                self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_lo_anyadido_a_mano_tambien_tiene_precio_y_se_recuerda(self):
        lista = self._abrir()
        nuevo = self.client.post('/api/shopping-list-items/', {
            'shopping_list': lista['id'], 'name': 'garbanzos pedrosillano', 'quantity': 1,
            'unit': 'unidades'}, format='json').json()
        self.assertEqual(nuevo['producto']['id'], self.caro.id)
        self.assertTrue(Ingredient.objects.filter(user=self.yo, name='Garbanzos pedrosillano').exists())


class MenuTests(BaseDatosDePrueba):
    """Lo que se puede hacer con los platos de la semana."""

    LUNES = HOY = date(2026, 1, 5)

    def _plan(self, dia=0, franja='LUNCH', **datos):
        base = dict(group=self.mi_grupo, date=self.LUNES + timedelta(days=dia), meal_slot=franja,
                    meal=self.mi_receta, target_servings=2)
        return DailyPlan.objects.create(**{**base, **datos})

    def _crear(self, **datos):
        return self.client.post('/api/plans/', {
            'date': '2026-01-05', 'group': self.mi_grupo.id, 'meal_slot': 'BREAKFAST',
            'target_servings': 2, **datos}, format='json')

    # -- Sin receta
    def test_se_puede_apuntar_algo_sin_receta(self):
        respuesta = self._crear(custom_name='Café con leche')
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)
        self.assertFalse(respuesta.json()['is_eating_out'])

    def test_sin_receta_ni_nombre_no_se_guarda(self):
        for datos in ({}, {'custom_name': '   '}):
            with self.subTest(datos=datos):
                self.assertEqual(self._crear(**datos).status_code, status.HTTP_400_BAD_REQUEST)

    def test_comer_fuera_no_obliga_a_decir_donde(self):
        self.assertEqual(self._crear(is_eating_out=True).json()['custom_name'], 'Fuera de casa')

    def test_cero_personas_no_vale(self):
        self.assertEqual(self._crear(custom_name='Té', target_servings=0).status_code,
                         status.HTTP_400_BAD_REQUEST)

    # -- Recetas del grupo
    def test_se_puede_planificar_la_receta_de_alguien_del_grupo(self):
        self.mi_grupo.members.add(self.otro)
        self.assertEqual(self._crear(meal=self.receta_ajena.id).status_code, status.HTTP_201_CREATED)

    def test_pero_no_en_un_grupo_donde_no_esta(self):
        self.mi_grupo.members.add(self.otro)
        solo_mio = PlanningGroup.objects.create(name='Solo mío')
        solo_mio.members.add(self.yo)
        respuesta = self._crear(meal=self.receta_ajena.id, group=solo_mio.id)
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_borrar_la_receta_no_vacia_el_menu(self):
        plan = self._plan()
        self.client.delete(f'/api/meals/{self.mi_receta.id}/')
        plan.refresh_from_db()
        self.assertIsNone(plan.meal)
        self.assertEqual(plan.custom_name, 'Mi receta')

    # -- Mover
    def _mover(self, plan, dia, franja='LUNCH'):
        return self.client.post(f'/api/plans/{plan.id}/move/', {
            'date': (self.LUNES + timedelta(days=dia)).isoformat(), 'meal_slot': franja}, format='json')

    def test_mover_a_un_hueco_libre(self):
        plan = self._plan()
        respuesta = self._mover(plan, 3, 'DINNER')
        self.assertEqual(respuesta.json()['intercambiado_con'], [])
        plan.refresh_from_db()
        self.assertEqual((plan.date, plan.meal_slot), (date(2026, 1, 8), 'DINNER'))

    def test_mover_a_un_sitio_ocupado_los_intercambia(self):
        plan = self._plan()
        otro = self._plan(3, meal=None, custom_name='Pizza')
        self.assertEqual(self._mover(plan, 3).json()['intercambiado_con'], ['Pizza'])
        otro.refresh_from_db()
        self.assertEqual((otro.date, otro.meal_slot), (self.LUNES, 'LUNCH'))

    def test_mover_con_datos_malos_da_400(self):
        plan = self._plan()
        for datos in ({'date': 'ayer'}, {}, {'date': '2026-01-08', 'meal_slot': 'MERIENDA'}):
            with self.subTest(datos=datos):
                respuesta = self.client.post(f'/api/plans/{plan.id}/move/', datos, format='json')
                self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    # -- Repetir
    def test_repetir_rellena_solo_los_dias_libres_y_por_venir(self):
        plan = self._plan(franja='BREAKFAST')
        self._plan(2, 'BREAKFAST', meal=None, custom_name='Tostadas')
        self.es_dia(self.LUNES + timedelta(days=1))
        respuesta = self.client.post(f'/api/plans/{plan.id}/repeat/')
        self.assertEqual(respuesta.json()['creados'], 5)   # 7 menos lunes (pasado) y miércoles

    # -- Completar
    def _completar(self):
        return self.client.post('/api/plans/fill_week/', {
            'group': self.mi_grupo.id, 'start_date': '2026-01-05'}, format='json')

    def _recetas(self, n):
        return [Meal.objects.create(name=f'Plato {i}', user=self.yo) for i in range(n)]

    def test_completar_rellena_comidas_y_cenas_sin_pisar_nada(self):
        self._recetas(15)
        plan = self._plan(1, 'DINNER', meal=None, custom_name='Cumpleaños')
        self.mi_grupo.default_servings = 5
        self.mi_grupo.save()
        self.assertEqual(self._completar().json()['creados'], 13)

        nuevos = DailyPlan.objects.filter(group=self.mi_grupo).exclude(pk=plan.pk)
        self.assertEqual({p.meal_slot for p in nuevos}, {'LUNCH', 'DINNER'})
        self.assertEqual({p.target_servings for p in nuevos}, {5})
        # Hay de sobra para no repetir
        self.assertEqual(len({p.meal_id for p in nuevos}), 13)

    def test_completar_empieza_por_lo_que_hace_mas_que_no_se_come(self):
        self._plan(-1, franja='LUNCH')                      # Mi receta, ayer
        antigua, = self._recetas(1)
        self._plan(-30, franja='LUNCH', meal=antigua)
        self._completar()
        primera = DailyPlan.objects.get(group=self.mi_grupo, date=self.LUNES, meal_slot='LUNCH')
        self.assertEqual(primera.meal, antigua)

    def test_completar_no_pone_el_desayuno_para_cenar(self):
        tostadas, cena = self._recetas(2)
        self._plan(-3, franja='BREAKFAST', meal=tostadas)
        self._completar()
        self.assertFalse(DailyPlan.objects.filter(date__gte=self.LUNES, meal=tostadas).exists())

    def test_si_hay_que_repetir_se_repite_lo_mas_lejano(self):
        self._recetas(3)
        self._completar()
        platos = [p.meal_id for p in DailyPlan.objects.filter(group=self.mi_grupo).order_by('id')]
        self.assertEqual(len(platos), 14)
        # Con cuatro recetas, entre un plato y su repetición van siempre los demás.
        for i in range(len(platos) - 3):
            self.assertEqual(len(set(platos[i:i + 4])), 4)

    def test_completar_sin_recetas_no_falla(self):
        Meal.objects.filter(user=self.yo).delete()
        self.assertEqual(self._completar().json()['creados'], 0)

    def test_deshacer_quita_lo_que_se_acaba_de_poner(self):
        ajeno = DailyPlan.objects.create(group=self.grupo_ajeno, date=self.LUNES, custom_name='Suyo')
        ids = self._completar().json()['ids']
        respuesta = self.client.post('/api/plans/undo/', {'ids': ids + [ajeno.id]}, format='json')
        self.assertEqual(respuesta.json()['borrados'], len(ids))
        self.assertTrue(DailyPlan.objects.filter(pk=ajeno.pk).exists())

    def test_deshacer_con_datos_malos_da_400(self):
        for ids in (None, 'todo', ['x']):
            with self.subTest(ids=ids):
                self.assertEqual(self.client.post('/api/plans/undo/', {'ids': ids}, format='json').status_code,
                                 status.HTTP_400_BAD_REQUEST)

    # -- Historial
    def test_el_historial_dice_cuando_y_a_que_hora(self):
        self._plan(-10)
        self._plan(-2, 'DINNER')
        self._plan(3)                                       # Aún no ha llegado: no es "la última vez"
        datos = self.client.get(f'/api/plans/history/?group={self.mi_grupo.id}').json()
        self.assertEqual(datos[str(self.mi_receta.id)],
                         {'last': '2026-01-03', 'slots': {'LUNCH': 2, 'DINNER': 1}})

    def test_no_se_ve_el_historial_de_otro_grupo(self):
        for grupo in (self.grupo_ajeno.id, 'x', ''):
            with self.subTest(grupo=grupo):
                respuesta = self.client.get(f'/api/plans/history/?group={grupo}')
                self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)


class CasaConGarbanzos(BaseDatosDePrueba):
    """Atajos para planificar, comprar y cocinar lo mismo que hace la aplicación."""

    HOY = date(2026, 1, 5)      # Lunes

    def setUp(self):
        super().setUp()
        self.garbanzos = Producto.objects.create(
            proveedor=Proveedor.MERCADONA, id_externo='1', nombre='Garbanzos', envase='Paquete',
            tamano=1, unidad_referencia='kg', precio=Decimal('2.00'))

    def _plan(self, dia=0, personas=6, receta=None):      # 6 personas: 300 g
        return DailyPlan.objects.create(
            group=self.mi_grupo, date=self.HOY + timedelta(days=dia), meal=receta or self.mi_receta,
            meal_slot='LUNCH', target_servings=personas)

    def _receta(self, nombre, *ingredientes):
        receta = Meal.objects.create(name=nombre, user=self.yo, base_servings=2)
        for cual, cantidad, unidad in ingredientes:
            ingrediente, _ = Ingredient.objects.get_or_create(name=cual, user=self.yo)
            RecipeIngredient.objects.create(meal=receta, ingredient=ingrediente, quantity=cantidad, unit=unidad)
        return receta

    def _lista(self, semana=0):
        lunes = date(2026, 1, 5) + timedelta(weeks=semana)
        respuesta = self.client.post('/api/shopping-lists/generate/', {
            'start_date': lunes, 'end_date': lunes + timedelta(days=6), 'group': self.mi_grupo.id,
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED, respuesta.content)
        return {i['name']: i for i in respuesta.json()['items']}

    def _marcar(self, item, **datos):
        respuesta = self.client.patch(f"/api/shopping-list-items/{item['id']}/", datos, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK, respuesta.content)

    def _anyadir(self, nombre, cantidad=None, unidad='', **datos):
        respuesta = self.client.post('/api/pantry/', {
            'group': self.mi_grupo.id, 'name': nombre, 'quantity': cantidad, 'unit': unidad, **datos,
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED, respuesta.content)
        return respuesta.json()

    def _en_casa(self):
        respuesta = self.client.get(f'/api/pantry/?group={self.mi_grupo.id}')
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK, respuesta.content)
        return {i['name']: (i['quantity'], i['unit']) for i in resultados(respuesta)}

    def _cocinar(self, plan, hecho=True):
        respuesta = self.client.post(f'/api/plans/{plan.id}/cook/', {'cooked': hecho}, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK, respuesta.content)
        return respuesta.json()


class AlmacenTests(CasaConGarbanzos):
    """Lo que hay en casa entra al comprar y sale al cocinar."""

    # -- Entra al comprar
    def test_al_tachar_entra_el_paquete_entero(self):
        self._plan()
        self._marcar(self._lista()['Garbanzos'], is_purchased=True)
        self.assertEqual(self._en_casa(), {'Garbanzos': (1000, 'gramos')})
        # Y sigue en la lista como comprado, no como "ya en casa".
        item = self._lista()['Garbanzos']
        self.assertEqual((item['is_purchased'], item['at_home']), (True, False))

    def test_al_destachar_sale_solo_lo_que_entro(self):
        self._anyadir('Garbanzos', 100, 'gramos')
        self._plan()
        item = self._lista()['Garbanzos']
        self.assertEqual(item['quantity'], 200)      # 300 menos lo que hay
        self._marcar(item, is_purchased=True)
        self.assertEqual(self._en_casa(), {'Garbanzos': (1100, 'gramos')})
        self._marcar(item, is_purchased=False)
        self.assertEqual(self._en_casa(), {'Garbanzos': (100, 'gramos')})

    def test_tachar_dos_veces_no_lo_mete_dos_veces(self):
        self._plan()
        item = self._lista()['Garbanzos']
        self._marcar(item, is_purchased=True)
        self._marcar(item, is_purchased=True)
        self.assertEqual(self._en_casa(), {'Garbanzos': (1000, 'gramos')})

    def test_ya_lo_tengo_apunta_lo_justo_y_se_puede_deshacer(self):
        self._plan()
        item = self._lista()['Garbanzos']
        self._marcar(item, at_home=True)
        self.assertEqual(self._en_casa(), {'Garbanzos': (300, 'gramos')})
        self.assertTrue(self._lista()['Garbanzos']['at_home'])
        self._marcar(item, at_home=False)
        self.assertEqual(self._en_casa(), {})
        self.assertFalse(self._lista()['Garbanzos']['at_home'])

    def test_lo_anyadido_a_mano_a_la_lista_tambien_entra(self):
        self._plan()
        self._lista()
        lista = ShoppingList.objects.get()
        nuevo = self.client.post('/api/shopping-list-items/', {
            'shopping_list': lista.id, 'name': 'Servilletas', 'quantity': 2, 'unit': 'unidades'}, format='json').json()
        self._marcar(nuevo, is_purchased=True)
        self.assertEqual(self._en_casa()['Servilletas'], (2, 'unidades'))

    # -- La lista cuenta con lo que hay
    def test_lo_que_ya_hay_no_se_vuelve_a_comprar(self):
        self._anyadir('garbanzo', 2, 'kilogramos')
        self._plan()
        self.assertTrue(self._lista()['Garbanzos']['at_home'])

    def test_lo_de_esta_semana_no_se_cuenta_dos_veces_para_la_siguiente(self):
        self._anyadir('Garbanzos', 400, 'gramos')
        self._plan(dia=3)           # Gasta 300
        self._plan(dia=9)           # Otros 300, con 100 que quedan
        self.assertTrue(self._lista()['Garbanzos']['at_home'])
        self.assertEqual(self._lista(semana=1)['Garbanzos']['quantity'], 200)

    def test_hace_falta_corrige_un_almacen_equivocado(self):
        self._anyadir('Garbanzos', 1, 'kilogramos')
        self._plan()
        self._marcar(self._lista()['Garbanzos'], at_home=False)
        self.assertEqual(self._en_casa(), {})
        self.assertEqual(self._lista()['Garbanzos']['quantity'], 300)

    def test_lo_que_ya_se_ha_comido_no_se_compra_pero_lo_comprado_se_ve(self):
        self._plan()
        self._plan(dia=1, receta=self._receta('Otra', ('Arroz', 100, 'gramos')), personas=2)
        self._marcar(self._lista()['Garbanzos'], is_purchased=True)
        self.es_dia(self.HOY + timedelta(days=2))
        self.assertEqual({n: i['is_purchased'] for n, i in self._lista().items()}, {'Garbanzos': True})

    def test_una_semana_pasada_se_queda_como_estaba(self):
        self._plan()
        antes = self._lista()
        self.es_dia(self.HOY + timedelta(days=20))
        self.assertEqual(self._lista(), antes)

    # -- Sale al cocinar
    def test_cocinar_descuenta_y_deshacer_lo_devuelve(self):
        self._anyadir('Garbanzos', 1, 'kilogramos', use_by='2026-02-01')
        plan = self._plan()
        self.assertEqual(self._cocinar(plan)['consumed'][0]['quantity'], 300)
        self.assertEqual(self._en_casa(), {'Garbanzos': (700, 'gramos')})
        self._cocinar(plan)         # Otra vez no descuenta más
        self.assertEqual(self._en_casa(), {'Garbanzos': (700, 'gramos')})
        self._cocinar(plan, None)
        self.assertEqual(self._en_casa(), {'Garbanzos': (1000, 'gramos')})

    def test_si_se_acaba_desaparece_y_al_deshacer_vuelve_igual(self):
        self._anyadir('Garbanzos', 305, 'gramos', bought_on='2026-01-02', use_by='2026-02-01')
        plan = self._plan()
        self._cocinar(plan)
        self.assertEqual(self._en_casa(), {})       # 5 g no son nada
        self._cocinar(plan, None)
        item = PantryItem.objects.get()
        self.assertEqual((item.quantity, item.bought_on, item.use_by),
                         (305, date(2026, 1, 2), date(2026, 2, 1)))

    def test_las_piezas_se_descuentan_del_peso(self):
        self._anyadir('Cebolla', 1, 'kilogramos')
        self._cocinar(self._plan(receta=self._receta('Sopa', ('Cebolla', 2, 'unidades')), personas=2))
        self.assertEqual(self._en_casa(), {'Cebolla': (700, 'gramos')})

    def test_los_dias_pasados_se_dan_por_cocinados(self):
        self._anyadir('Garbanzos', 1, 'kilogramos')
        ayer, hoy = self._plan(dia=-1), self._plan(dia=0)
        self.assertEqual(self._en_casa(), {'Garbanzos': (700, 'gramos')})
        ayer.refresh_from_db(), hoy.refresh_from_db()
        self.assertEqual((ayer.cooked, hoy.cooked), (True, None))
        # Si al final no se hizo, se dice y no se vuelve a descontar.
        self._cocinar(ayer, False)
        self.assertEqual(self._en_casa(), {'Garbanzos': (1000, 'gramos')})
        self.assertEqual(self._en_casa(), {'Garbanzos': (1000, 'gramos')})

    def test_quitar_o_cambiar_un_plato_cocinado_devuelve_lo_gastado(self):
        self._anyadir('Garbanzos', 1, 'kilogramos')
        plan = self._plan()
        self._cocinar(plan)
        self.client.patch(f'/api/plans/{plan.id}/', {'target_servings': 2}, format='json')
        self.assertEqual(self._en_casa(), {'Garbanzos': (1000, 'gramos')})
        self._cocinar(plan)
        self.assertEqual(self._en_casa(), {'Garbanzos': (900, 'gramos')})
        self.client.post(f'/api/plans/{plan.id}/move/', {'date': '2026-01-08'}, format='json')
        self.assertEqual(self._en_casa(), {'Garbanzos': (1000, 'gramos')})
        self._cocinar(plan)
        self.client.delete(f'/api/plans/{plan.id}/')
        self.assertEqual(self._en_casa(), {'Garbanzos': (1000, 'gramos')})

    def test_no_se_cocina_el_plan_de_otro_grupo(self):
        ajeno = DailyPlan.objects.create(group=self.grupo_ajeno, date=self.HOY, meal=self.receta_ajena)
        self.assertEqual(self.client.post(f'/api/plans/{ajeno.id}/cook/', {'cooked': True}, format='json').status_code,
                         status.HTTP_404_NOT_FOUND)

    # -- Básicos
    def test_de_un_basico_solo_se_sabe_si_hay(self):
        con_sal = self._receta('Con sal', ('Sal', 5, 'gramos'))
        self._plan(receta=con_sal)
        self._marcar(self._lista()['Sal'], at_home=True)
        item = PantryItem.objects.get()
        self.assertEqual((item.is_staple, item.available, item.quantity), (True, True, None))
        # Cocinar no la gasta
        self._cocinar(self._plan(receta=con_sal))
        self.assertTrue(self._lista()['Sal']['at_home'])

    def test_un_basico_que_se_acaba_vuelve_solo_a_la_lista(self):
        sal = self._anyadir('Sal')
        self.client.patch(f"/api/pantry/{sal['id']}/", {'available': False}, format='json')
        item = self._lista()['Sal']
        self.assertFalse(item['at_home'])
        self._marcar(item, is_purchased=True)
        self.assertTrue(PantryItem.objects.get().available)
        self._marcar(item, is_purchased=False)
        self.assertFalse(PantryItem.objects.get().available)

    def test_se_acabo_algo_que_no_es_basico(self):
        item = self._anyadir('Pollo', 300, 'gramos')
        self.client.patch(f"/api/pantry/{item['id']}/", {'available': False}, format='json')
        self.assertEqual(self._en_casa(), {})

    # -- A mano
    def test_anyadir_lo_mismo_suma_aunque_cambie_el_nombre_o_la_unidad(self):
        self._anyadir('Arroz', 500, 'gramos')
        self._anyadir('arroces', 1, 'kilogramos')
        self.assertEqual(self._en_casa(), {'Arroz': (1500, 'gramos')})

    def test_no_se_admiten_datos_imposibles(self):
        for datos in ({'name': ' '}, {'name': 'Pan', 'quantity': -1}, {'name': 'Pan', 'group': self.grupo_ajeno.id}):
            with self.subTest(datos=datos):
                respuesta = self.client.post('/api/pantry/', {'group': self.mi_grupo.id, **datos}, format='json')
                self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_no_se_puede_dejar_dos_lineas_con_el_mismo_nombre(self):
        self._anyadir('Arroz', 1, 'kilogramos')
        otro = self._anyadir('Pasta', 1, 'kilogramos')
        respuesta = self.client.patch(f"/api/pantry/{otro['id']}/", {'name': 'ARROZ'}, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_no_se_ve_ni_se_toca_el_almacen_de_otro_grupo(self):
        ajeno = PantryItem.objects.create(group=self.grupo_ajeno, name='Trufa', quantity=1, unit='gramos')
        self.assertEqual(self.client.get(f'/api/pantry/?group={self.grupo_ajeno.id}').status_code,
                         status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.client.get('/api/pantry/').status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.client.delete(f'/api/pantry/{ajeno.id}/').status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.get(f'/api/pantry/suggestions/?group={self.grupo_ajeno.id}').status_code,
                         status.HTTP_400_BAD_REQUEST)

    # -- Gastar pronto
    def test_avisa_de_lo_que_corre_prisa(self):
        def prisa(nombre, dias, **datos):
            creado = self._anyadir(nombre, 300, 'gramos', bought_on=(self.HOY - timedelta(days=dias)).isoformat(), **datos)
            return creado['corre_prisa']

        self.assertTrue(prisa('Merluza', 0))
        self.assertFalse(prisa('Calabacín', 1))
        self.assertTrue(prisa('Brócoli', 5))
        self.assertFalse(prisa('Patatas', 10))
        self.assertFalse(prisa('Arroz', 300))
        self.assertTrue(prisa('Mermelada', 0, use_by='2026-01-06'))

    def test_lo_congelado_no_corre_prisa_aunque_sea_pescado(self):
        tipo = TipoProducto.objects.create(proveedor=Proveedor.MERCADONA, id_externo='1', nombre='Merluza',
                                           ruta='Congelados > Pescado')
        Producto.objects.create(proveedor=Proveedor.MERCADONA, id_externo='2', nombre='Merluza', tipo=tipo,
                                envase='Paquete', tamano=0.4, unidad_referencia='kg', precio=Decimal('4'))
        self._plan(receta=self._receta('Al horno', ('Merluza', 300, 'gramos')), personas=2)
        self._marcar(self._lista()['Merluza'], is_purchased=True)
        item = PantryItem.objects.get()
        self.assertEqual((item.category, almacen.corre_prisa(item)), ('CONGELADOS', False))

    # -- Sugerencias
    def _sugerencias(self):
        return self.client.get(f'/api/pantry/suggestions/?group={self.mi_grupo.id}').json()

    def test_dice_que_se_puede_hacer_ya_y_que_falta(self):
        tortilla = self._receta('Tortilla', ('Huevos', 4, 'unidades'), ('Patatas', 500, 'gramos'),
                                ('Aceite de oliva', 100, 'mililitros'), ('Perejil', 0, 'al gusto'))
        self._anyadir('Huevos', 12, 'unidades')
        self._anyadir('Patatas', 3, 'unidades')         # Unos 540 g
        datos = self._sugerencias()
        # El aceite no consta y el perejil es al gusto: no se dice que falten.
        self.assertEqual(datos[str(tortilla.id)], {'missing': [], 'soon': []})
        self.assertEqual(datos[str(self.mi_receta.id)]['missing'], ['Garbanzos'])

    def test_con_el_almacen_vacio_no_dice_nada(self):
        self.assertEqual(self._sugerencias(), {})

    def test_un_basico_agotado_si_falta(self):
        receta = self._receta('Frito', ('Aceite', 200, 'mililitros'))
        aceite = self._anyadir('Aceite')
        self.client.patch(f"/api/pantry/{aceite['id']}/", {'available': False}, format='json')
        self.assertEqual(self._sugerencias()[str(receta.id)]['missing'], ['Aceite'])

    def test_lo_ya_planificado_no_esta_libre(self):
        self._anyadir('Garbanzos', 350, 'gramos')
        self.assertEqual(self._sugerencias()[str(self.mi_receta.id)]['missing'], [])
        self._plan(dia=2)
        self.assertEqual(self._sugerencias()[str(self.mi_receta.id)]['missing'], ['Garbanzos'])

    def test_senyala_lo_que_ayudaria_a_gastar(self):
        crema = self._receta('Crema', ('Calabacín', 300, 'gramos'))
        self._anyadir('Calabacín', 600, 'gramos', bought_on='2025-12-30')
        self.assertEqual(self._sugerencias()[str(crema.id)]['soon'], ['Calabacín'])

    def test_completar_la_semana_empieza_por_lo_que_hay_en_casa(self):
        self._receta('Imposible', ('Bogavante', 1, 'kilogramos'))
        crema = self._receta('Crema', ('Calabacín', 300, 'gramos'))
        self._anyadir('Calabacín', 300, 'gramos', bought_on='2025-12-30')
        self.client.post('/api/plans/fill_week/', {'group': self.mi_grupo.id, 'start_date': '2026-01-05'}, format='json')
        self.assertEqual(DailyPlan.objects.get(date=self.HOY, meal_slot='LUNCH').meal, crema)

    def test_las_sugerencias_no_hacen_mas_consultas_cuantas_mas_recetas_hay(self):
        def consultas():
            with CaptureQueriesContext(connection) as contexto:
                self._sugerencias()
            return len(contexto)

        self._anyadir('Garbanzos', 1, 'kilogramos')
        pocas = consultas()
        for i in range(8):
            self._receta(f'R{i}', (f'Cosa {i}', 1, 'gramos'))
        self.assertEqual(consultas(), pocas)


# Con la forma exacta de un ticket digital de 2026, pero inventado.
TICKET = """
             MERCADONA, S.A.   A-46103834
                    CL INVENTADA, 1
             05/01/2026 19:32       OP: 0000000
        FACTURA SIMPLIFICADA: 0000-000-000000

Cnt. Descripción                          P. Unit      Importe
  1  GARBANZO M.COCIDO                                    0,85
  2  LECHE SEMI                             0,88          1,76
  1  24 HUEVOS FRESCOS                                    4,75
  1  PAN CENTENO 51 %                                     1,47
  1  COLG. TRIPLE ACCION                                  1,95
    PESCADO
       LUBINA
         0,762 kg                     8,25 €/kg           6,29
  1  CALABACIN VERDE
         1,310 kg                     1,25 €/kg           1,64
  1  PARKING                                              0,00
         ENTRADA  19:01       SALIDA  19:32
                                           TOTAL (€)     18,71
                              TARJETA BANCARIA           18,71
    IVA       BASE IMP. (€)     CUOTA (€)      TOTAL (€)
    4%             4,47            0,18            4,65
"""


class TicketTests(BaseDatosDePrueba):
    HOY = date(2026, 1, 6)

    def setUp(self):
        super().setUp()

        def producto(id_externo, nombre, ruta, tipo, precio, tamano, unidad='kg', referencia=None):
            Producto.objects.create(
                proveedor=Proveedor.MERCADONA, id_externo=id_externo, nombre=nombre, envase='Paquete',
                tipo=TipoProducto.objects.create(proveedor=Proveedor.MERCADONA, id_externo=id_externo,
                                                 nombre=tipo, ruta=ruta),
                precio=Decimal(precio), precio_referencia=referencia, tamano=tamano, unidad_referencia=unidad)

        producto('1', 'Garbanzo cocido Hacendado', 'Arroz, legumbres y pasta > Legumbres', 'Garbanzos', '0.85', 0.4)
        producto('2', 'Leche semidesnatada Hacendado', 'Huevos, leche y mantequilla > Leche', 'Leche', '0.88', 1, 'l')
        producto('3', 'Dentífrico Triple Acción Colgate', 'Cuidado facial y corporal > Higiene bucal', 'Dentífrico',
                 '1.95', 0.1, '100 ml')
        producto('4', 'Calabacín verde', 'Fruta y verdura > Verdura', 'Calabacín', '0.50', 0.4, 'kg', Decimal('1.25'))
        Ingredient.objects.create(name='Huevo', user=self.yo)

    def _leido(self):
        return ticket.leer(TICKET)

    def _subir(self, contenido=b'%PDF', texto=TICKET, **datos):
        fichero = SimpleUploadedFile('ticket.pdf', contenido, content_type='application/pdf')
        with patch('planner.ticket.texto_del_pdf', return_value=texto):
            return self.client.post('/api/pantry/ticket/', {'group': self.mi_grupo.id, 'file': fichero, **datos})

    def _guardar(self, leido, **cambios):
        lineas = [{**l, **cambios.get(l['texto'], {})} for l in leido['lineas']]
        return self.client.post('/api/pantry/save_ticket/', {
            'group': self.mi_grupo.id, 'fecha': leido['fecha'], 'total': leido['total'],
            'huella': leido['huella'], 'lineas': lineas}, format='json')

    def test_lee_las_lineas_de_todas_las_formas(self):
        leido = self._leido()
        self.assertEqual((leido.fecha, leido.total, leido.cuadra), (date(2026, 1, 5), 18.71, True))
        self.assertEqual([tuple(l) for l in leido.lineas], [
            ('GARBANZO M.COCIDO', 1, None, 0.85, 0.85),
            ('LECHE SEMI', 2, None, 0.88, 1.76),
            ('24 HUEVOS FRESCOS', 1, None, 4.75, 4.75),
            ('PAN CENTENO 51 %', 1, None, 1.47, 1.47),
            ('COLG. TRIPLE ACCION', 1, None, 1.95, 1.95),
            ('LUBINA', 1, 0.762, 8.25, 6.29),
            ('CALABACIN VERDE', 1, 1.31, 1.25, 1.64),
        ])

    def test_si_no_suma_lo_que_pone_se_avisa(self):
        self.assertFalse(ticket.leer(TICKET.replace('18,71', '20,00')).cuadra)

    def test_lo_que_no_es_un_ticket_se_dice_claro(self):
        for texto in ('', 'Factura de la luz', TICKET.replace('Descripción', 'Concepto'), TICKET.split('  1  GARB')[0]):
            with self.subTest(texto=texto[:20]), self.assertRaises(ticket.TicketIlegible):
                ticket.leer(texto)
        with self.assertRaises(ticket.TicketIlegible):
            ticket.texto_del_pdf(b'esto no es un pdf')

    def test_reconoce_cada_cosa_y_la_llama_como_en_las_recetas(self):
        lineas = {l['texto']: l for l in self._subir().json()['lineas']}
        self.assertEqual({t: (l['name'], l['quantity'], l['unit'], l['incluir']) for t, l in lineas.items()}, {
            'GARBANZO M.COCIDO': ('Garbanzos', 400, 'gramos', True),
            'LECHE SEMI': ('Leche semidesnatada', 2000, 'mililitros', True),
            '24 HUEVOS FRESCOS': ('Huevo', 24, 'unidades', True),
            'PAN CENTENO 51 %': ('Pan centeno 51 %', 1, 'unidades', True),
            'COLG. TRIPLE ACCION': ('Dentífrico Triple Acción Colgate', 100, 'mililitros', False),
            'LUBINA': ('Lubina', 762, 'gramos', True),
            'CALABACIN VERDE': ('Calabacín verde', 1310, 'gramos', True),
        })

    def test_leerlo_no_guarda_nada_hasta_revisarlo(self):
        self._subir()
        self.assertFalse(PantryItem.objects.exists() or Ticket.objects.exists())

    def test_al_guardarlo_entra_en_casa_con_la_fecha_de_la_compra(self):
        respuesta = self._guardar(self._subir().json())
        self.assertEqual(respuesta.json(), {'guardados': 6, 'ya_estaban': 0})
        lubina = PantryItem.objects.get(name='Lubina')
        self.assertEqual((lubina.quantity, lubina.bought_on), (762, date(2026, 1, 5)))
        self.assertTrue(self._subir().json()['repetido'])

    def test_aprende_de_lo_que_se_corrige(self):
        self._guardar(self._subir().json(), **{
            'LUBINA': {'name': 'Pescado blanco'}, 'PAN CENTENO 51 %': {'incluir': False}})
        otra = {l['texto']: l for l in self._subir().json()['lineas']}
        self.assertEqual(otra['LUBINA']['name'], 'Pescado blanco')
        self.assertFalse(otra['PAN CENTENO 51 %']['incluir'])
        self.assertEqual(NombreDeTicket.objects.filter(group=self.mi_grupo).count(), 7)

    def test_no_repite_lo_tachado_en_la_lista_y_tacha_lo_que_faltaba(self):
        DailyPlan.objects.create(group=self.mi_grupo, date='2026-01-07', meal=self.mi_receta, target_servings=2)
        lista = self.client.post('/api/shopping-lists/generate/', {
            'start_date': '2026-01-05', 'end_date': '2026-01-11', 'group': self.mi_grupo.id}, format='json').json()
        leche = self.client.post('/api/shopping-list-items/', {
            'shopping_list': lista['id'], 'name': 'Leche semidesnatada', 'quantity': 2, 'unit': 'litros'}, format='json').json()
        self.client.patch(f"/api/shopping-list-items/{leche['id']}/", {'is_purchased': True}, format='json')

        leido = self._subir().json()
        self.assertEqual([l['texto'] for l in leido['lineas'] if l['ya_estaba']], ['LECHE SEMI'])
        self.assertEqual(self._guardar(leido).json(), {'guardados': 5, 'ya_estaban': 1})
        self.assertEqual(PantryItem.objects.get(clave='leche semidesnatada').quantity, 2000)
        self.assertTrue(ShoppingListItem.objects.get(name='Garbanzos').is_purchased)

    def test_no_se_mete_en_el_almacen_de_otro_grupo(self):
        self.assertEqual(self._subir(group=self.grupo_ajeno.id).status_code, status.HTTP_400_BAD_REQUEST)
        leido = self._subir().json()
        respuesta = self.client.post('/api/pantry/save_ticket/', {**leido, 'group': self.grupo_ajeno.id}, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_un_fichero_que_no_vale_da_un_mensaje_que_se_entiende(self):
        respuesta = self.client.post('/api/pantry/ticket/', {
            'group': self.mi_grupo.id, 'file': SimpleUploadedFile('foto.pdf', b'hola')})
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('PDF', respuesta.json()['error'])
        self.assertIn('Falta', self.client.post('/api/pantry/ticket/', {'group': self.mi_grupo.id}).json()['error'])


class SobrasTests(CasaConGarbanzos):
    """Cocinar una vez y comer varias."""

    def _sobras(self, plan, dia, franja='LUNCH', personas=6, **datos):
        return self.client.post('/api/plans/', {
            'group': self.mi_grupo.id, 'date': self.HOY + timedelta(days=dia), 'meal_slot': franja,
            'target_servings': personas, 'leftover_of': plan.id, **datos}, format='json')

    def _semana(self, semana=0):
        lunes = self.HOY + timedelta(weeks=semana)
        respuesta = self.client.get(
            f'/api/plans/?group={self.mi_grupo.id}&start_date={lunes}&end_date={lunes + timedelta(days=6)}')
        return {p['id']: p for p in resultados(respuesta)}

    def _pide(self, semana=0):
        """Gramos de garbanzos en la lista (50 por persona)."""
        lista = self._lista(semana)
        return lista['Garbanzos']['quantity'] if lista else 0

    def test_se_compra_y_se_cocina_para_todos_los_dias(self):
        plan = self._plan(0)
        self.assertEqual(self._pide(), 300)
        sobras = self._sobras(plan, 2, personas=4).json()
        self.assertEqual((sobras['meal'], sobras['cook_servings'], sobras['leftover_from']['id']), (self.mi_receta.id, 0, plan.id))
        self.assertEqual(self._pide(), 500)

        cocinado = self._semana()[plan.id]
        self.assertEqual((cocinado['target_servings'], cocinado['cook_servings']), (6, 10))
        self.assertEqual([s['id'] for s in cocinado['leftovers']], [sobras['id']])

        self._anyadir('Garbanzos', 1, 'kg')
        self.assertEqual(self._cocinar(plan)['consumed'][0]['quantity'], 500)
        self.es_dia(self.HOY + timedelta(days=3))
        self.assertEqual(self._en_casa(), {'Garbanzos': (500, 'gramos')})      # El miércoles no gasta más
        self.assertTrue(self._semana()[sobras['id']]['cooked'])

    def test_si_ya_estaba_hecho_no_se_gasta_ni_se_compra_mas(self):
        self._anyadir('Garbanzos', 300, 'g')
        plan = self._plan(0)
        self._cocinar(plan)
        self._sobras(plan, 1)
        self.assertEqual((self._en_casa(), self._pide()), ({}, 0))

    def test_cambiar_las_raciones_de_las_sobras_cambia_la_compra(self):
        plan = self._plan(0)
        sobras = self._sobras(plan, 1).json()
        self.client.patch(f"/api/plans/{sobras['id']}/", {'target_servings': 2}, format='json')
        self.assertEqual(self._pide(), 400)
        self.client.delete(f"/api/plans/{sobras['id']}/")
        self.assertEqual((self._pide(), self._semana()[plan.id]['cook_servings']), (300, 6))

    def test_las_sobras_del_domingo_se_compran_esa_semana(self):
        plan = self._plan(6)
        sobras = self._sobras(plan, 7).json()
        self.assertEqual((self._pide(), self._pide(1)), (600, 0))
        self.assertEqual(self._semana(1)[sobras['id']]['leftover_from']['date'], '2026-01-11')

    def test_si_se_quita_el_primero_se_cocina_el_siguiente_y_se_puede_deshacer(self):
        plan = self._plan(0)
        sobras = self._sobras(plan, 2, personas=4).json()
        batch = self._semana()[plan.id]['batch']
        self.client.delete(f'/api/plans/{plan.id}/')
        self.assertEqual(self._semana()[sobras['id']]['cook_servings'], 4)
        self.assertEqual(self._pide(), 200)

        # Deshacer: se vuelve a crear con la tanda que tenía.
        otra = self.client.post('/api/plans/', {
            'group': self.mi_grupo.id, 'date': self.HOY, 'meal': self.mi_receta.id, 'meal_slot': 'LUNCH',
            'target_servings': 6, 'batch': batch}, format='json').json()
        self.assertEqual((otra['cook_servings'], self._pide()), (10, 500))

    def test_si_al_final_no_se_hizo_se_cocina_el_siguiente(self):
        self._anyadir('Garbanzos', 1, 'kg')
        plan = self._plan(0)
        sobras = self._sobras(plan, 2).json()
        self._cocinar(plan)
        self._cocinar(plan, False)
        self.assertEqual(self._semana()[sobras['id']]['cook_servings'], 6)
        self.assertEqual(self._en_casa()['Garbanzos'][0], 1000)
        self.assertEqual(self._semana()[plan.id]['leftovers'], [])
        # Y si al final sí, vuelve a contar para los dos días.
        self._cocinar(plan)
        self.assertEqual(self._en_casa()['Garbanzos'][0], 400)

    def test_si_se_cambia_el_orden_se_cocina_el_que_queda_primero(self):
        plan = self._plan(1)
        sobras = self._sobras(plan, 3, personas=2).json()
        self.client.post(f'/api/plans/{plan.id}/move/', {'date': '2026-01-09', 'meal_slot': 'LUNCH'}, format='json')
        semana = self._semana()
        self.assertEqual((semana[sobras['id']]['cook_servings'], semana[plan.id]['cook_servings']), (8, 0))
        self.assertEqual(self._pide(), 400)

    def test_lo_ya_cocinado_no_se_cocina_dos_veces_aunque_se_muevan_las_sobras_delante(self):
        self._anyadir('Garbanzos', 2, 'kg')
        plan = self._plan(1)
        sobras = self._sobras(plan, 2).json()
        self._cocinar(plan)
        self.client.post(f"/api/plans/{sobras['id']}/move/", {'date': '2026-01-05', 'meal_slot': 'DINNER'}, format='json')
        self.es_dia(self.HOY + timedelta(days=4))
        self.assertEqual(self._en_casa()['Garbanzos'][0], 1400)

    def test_si_un_dia_se_cambia_de_plato_deja_la_tanda(self):
        otra = self._receta('Arroz', ('Arroz', 100, 'gramos'))
        plan = self._plan(0)
        sobras = self._sobras(plan, 2).json()
        batch = self._semana()[plan.id]['batch']
        ruta = f'/api/plans/{plan.id}/'
        cambiado = self.client.patch(ruta, {'meal': otra.id, 'custom_name': None, 'is_eating_out': False}, format='json').json()
        self.assertIsNone(cambiado['batch'])
        self.assertEqual((self._semana()[sobras['id']]['cook_servings'], self._pide()), (6, 300))
        # Con otro plato la tanda no cuela; con el suyo, sí.
        self.assertIsNone(self.client.patch(ruta, {'batch': batch}, format='json').json()['batch'])
        self.client.patch(ruta, {'meal': self.mi_receta.id, 'batch': batch}, format='json')
        self.assertEqual((self._semana()[plan.id]['cook_servings'], self._pide()), (12, 600))

    def test_se_puede_cocinar_aparte(self):
        plan = self._plan(0)
        sobras = self._sobras(plan, 2).json()
        self.client.patch(f"/api/plans/{sobras['id']}/", {'batch': None}, format='json')
        self.assertEqual([p['cook_servings'] for p in self._semana().values()], [6, 6])
        self.assertEqual(self._pide(), 600)

    def test_un_plato_que_ya_estaba_puede_pasar_a_ser_sobras_de_otro(self):
        plan = self._plan(0)
        otro = self._plan(1, receta=self._receta('Arroz', ('Arroz', 100, 'gramos')))
        datos = self.client.patch(f'/api/plans/{otro.id}/', {
            'meal': None, 'custom_name': None, 'is_eating_out': False, 'leftover_of': plan.id}, format='json').json()
        self.assertEqual((datos['meal'], datos['leftover_from']['id']), (self.mi_receta.id, plan.id))
        self.assertEqual(list(self._lista()), ['Garbanzos'])

    def test_tambien_sin_receta(self):
        plan = DailyPlan.objects.create(group=self.mi_grupo, date=self.HOY, custom_name='Cocido de la abuela', meal_slot='LUNCH')
        datos = self._sobras(plan, 1).json()
        self.assertEqual((datos['custom_name'], datos['leftover_from']['id']), ('Cocido de la abuela', plan.id))

    def test_las_sobras_van_despues_y_una_sola_vez(self):
        plan = self._plan(2)
        for dia, franja in ((1, 'DINNER'), (2, 'BREAKFAST'), (2, 'LUNCH')):
            with self.subTest(dia=dia, franja=franja):
                self.assertEqual(self._sobras(plan, dia, franja).status_code, 400)
        primera = self._sobras(plan, 2, 'DINNER').json()
        self.assertEqual(self._sobras(plan, 2, 'DINNER').status_code, 400)
        # Las sobras de unas sobras son del mismo guiso, que se cocinó el primer día.
        self.assertEqual(self._sobras(DailyPlan.objects.get(pk=primera['id']), 3).json()['leftover_from']['id'], plan.id)
        self.assertEqual(self._semana()[plan.id]['cook_servings'], 18)

    def test_no_se_ponen_sobras_de_otra_casa_ni_se_mezclan_tandas(self):
        ajeno = DailyPlan.objects.create(
            group=self.grupo_ajeno, date=self.HOY, meal=self.receta_ajena, meal_slot='LUNCH', batch=uuid4())
        self.assertEqual(self._sobras(ajeno, 1).status_code, 400)
        mio = self._plan(0)
        self.client.patch(f'/api/plans/{mio.id}/', {'batch': str(ajeno.batch)}, format='json')
        mio.refresh_from_db()
        self.assertIsNone(mio.batch)
        for valor in ('x', 99999, None):
            with self.subTest(valor=valor):
                self.assertEqual(self._sobras(mio, 1, leftover_of=valor).status_code, 400)

    def test_copiar_la_semana_copia_tambien_las_sobras(self):
        self._sobras(self._plan(0), 2)
        self.client.post('/api/plans/copy_week/', {
            'group': self.mi_grupo.id, 'source_start': '2026-01-05', 'target_start': '2026-01-12'}, format='json')
        copia = self._semana(1).values()
        self.assertEqual(sorted(p['cook_servings'] for p in copia), [0, 12])
        self.assertNotEqual({p['batch'] for p in copia}, {p['batch'] for p in self._semana().values()})
        self.assertEqual((self._pide(), self._pide(1)), (600, 600))

    def test_ver_la_semana_no_hace_mas_consultas_cuantas_mas_sobras_hay(self):
        def consultas():
            with CaptureQueriesContext(connection) as contexto:
                self._semana()
            return len(contexto)

        self._sobras(self._plan(0), 1)
        pocas = consultas()
        for dia in (2, 4):
            self._sobras(self._plan(dia), dia + 1)
        self.assertEqual(consultas(), pocas)


class ListaEnVivoTests(CasaConGarbanzos):
    """Dos personas con la misma lista abierta."""

    def setUp(self):
        super().setUp()
        self.otro.first_name = 'Marta'
        self.otro.save()
        self.mi_grupo.members.add(self.otro)
        self.suyo = APIClient()
        self.suyo.force_authenticate(user=self.otro)
        self.plan = self._plan(2)

    def _abrir(self, cliente=None):
        return (cliente or self.client).post('/api/shopping-lists/generate/', {
            'start_date': '2026-01-05', 'end_date': '2026-01-11', 'group': self.mi_grupo.id}, format='json').json()

    def _novedades(self, lista):
        """La lista nueva, o None si no ha cambiado nada."""
        respuesta = self.client.get(f"/api/shopping-lists/{lista['id']}/novedades/?huella={lista['huella']}")
        self.assertIn(respuesta.status_code, (200, 204), respuesta.content)
        return respuesta.json() if respuesta.status_code == 200 else None

    def _en_calma(self):
        """La lista abierta y sin nada pendiente de contar."""
        lista = self._abrir()
        for _ in range(3):
            nueva = self._novedades(lista)
            if nueva is None:
                return lista
            lista = nueva
        self.fail('La lista no deja de cambiar sola')

    def test_si_no_cambia_nada_no_contesta_nada(self):
        lista = self._en_calma()
        self._abrir(self.suyo)                     # Que otra persona la abra no es un cambio
        self.assertIsNone(self._novedades(lista))

    def test_se_entera_de_cualquier_cambio_que_afecte_a_la_lista(self):
        def tachar():
            item = self._abrir(self.suyo)['items'][0]
            self.suyo.patch(f"/api/shopping-list-items/{item['id']}/", {'is_purchased': True}, format='json')

        def anyadir():
            self.suyo.post('/api/shopping-list-items/', {
                'shopping_list': self._abrir()['id'], 'name': 'Hielo', 'quantity': 1, 'unit': 'unidades'}, format='json')

        def elegir():
            item = self._abrir(self.suyo)['items'][0]
            self.suyo.post(f"/api/shopping-list-items/{item['id']}/elegir/", {'producto': self.garbanzos.id}, format='json')

        def receta():
            self.client.patch(f'/api/meals/{self.mi_receta.id}/', {
                'ingredients': [{'name': 'Lentejas', 'quantity': 100, 'unit': 'gramos'}]}, format='json')

        cambios = {
            'tachar': tachar, 'añadir': anyadir, 'elegir producto': elegir, 'editar la receta': receta,
            'otro plato': lambda: self._plan(3),
            'más personas': lambda: self.suyo.patch(f'/api/plans/{self.plan.id}/', {'target_servings': 9}, format='json'),
            'sobras para la otra semana': lambda: self.suyo.post('/api/plans/', {
                'group': self.mi_grupo.id, 'date': '2026-01-12', 'meal_slot': 'LUNCH', 'target_servings': 4,
                'leftover_of': self.plan.id}, format='json'),
            'el almacén': lambda: self._anyadir('Garbanzos', 100, 'g'),
            'un gasto': lambda: self.suyo.post('/api/gastos/', {
                'group': self.mi_grupo.id, 'week': '2026-01-05', 'amount': 5}, format='json'),
        }
        for nombre, cambiar in cambios.items():
            with self.subTest(nombre):
                lista = self._en_calma()
                cambiar()
                nueva = self._novedades(lista)
                self.assertIsNotNone(nueva)
                sin_huella = lambda l: {**l, 'huella': None}
                self.assertEqual(sin_huella(nueva), sin_huella(self._abrir()))
                self._en_calma()

    def test_dice_quien_lo_ha_cogido_y_solo_si_no_he_sido_yo(self):
        item = self._abrir()['items'][0]
        ruta = f"/api/shopping-list-items/{item['id']}/"
        self.assertIsNone(self.suyo.patch(ruta, {'is_purchased': True}, format='json').json()['comprado_por'])
        self.assertEqual(self._abrir()['items'][0]['comprado_por'], 'Marta')
        # Tacharlo yo después no me lo apunta a mí.
        self.client.patch(ruta, {'is_purchased': True}, format='json')
        self.assertEqual(self._abrir()['items'][0]['comprado_por'], 'Marta')
        self.client.patch(ruta, {'is_purchased': False}, format='json')
        self.assertIsNone(ShoppingListItem.objects.get(pk=item['id']).purchased_by)

    def test_si_hay_que_volver_a_por_mas_ya_no_lo_tiene_nadie(self):
        item = self._abrir()['items'][0]
        self.suyo.patch(f"/api/shopping-list-items/{item['id']}/", {'is_purchased': True}, format='json')
        self._plan(3, personas=40)
        self.assertEqual([(i['is_purchased'], i['comprado_por']) for i in self._abrir()['items']], [(False, None)])
        self.assertIsNone(ShoppingListItem.objects.get(pk=item['id']).purchased_by)

    def test_tachar_a_la_vez_lo_compra_una_sola_vez(self):
        # Las dos peticiones leyeron la línea antes de que ninguna la guardase.
        item = self._abrir()['items'][0]
        for valor, gastos_esperados, en_casa in ((True, 1, {'Garbanzos': (1000, 'gramos')}), (False, 0, {})):
            viejas = [ShoppingListItem.objects.get(pk=item['id']) for _ in range(2)]
            for vieja, cliente in zip(viejas, (self.client, self.suyo)):
                with patch('planner.views.ShoppingListItemViewSet.get_object', return_value=vieja):
                    respuesta = cliente.patch(f"/api/shopping-list-items/{item['id']}/", {'is_purchased': valor}, format='json')
                self.assertEqual(respuesta.status_code, 200)
            with self.subTest(valor=valor):
                self.assertEqual((Gasto.objects.count(), self._en_casa()), (gastos_esperados, en_casa))

    def test_tachar_algo_que_acaban_de_quitar_no_revienta(self):
        item = ShoppingListItem.objects.get(pk=self._abrir()['items'][0]['id'])
        ShoppingListItem.objects.all().delete()
        with patch('planner.views.ShoppingListItemViewSet.get_object', return_value=item):
            respuesta = self.client.patch(f'/api/shopping-list-items/{item.pk}/', {'is_purchased': True}, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)

    def test_marcar_un_plato_a_la_vez_lo_gasta_una_sola_vez(self):
        self._anyadir('Garbanzos', 1, 'kg')
        for hecho, quedan in ((True, 700), (False, 1000)):
            for vieja in [DailyPlan.objects.get(pk=self.plan.pk) for _ in range(2)]:
                with patch('planner.views.DailyPlanViewSet.get_object', return_value=vieja):
                    self._cocinar(self.plan, hecho)
            with self.subTest(hecho=hecho):
                self.assertEqual(self._en_casa()['Garbanzos'][0], quedan)

    def test_no_se_ven_las_novedades_de_otra_casa(self):
        ajena = ShoppingList.objects.create(group=self.grupo_ajeno, start_date='2026-01-05', end_date='2026-01-11')
        self.assertEqual(self.client.get(f'/api/shopping-lists/{ajena.id}/novedades/').status_code, 404)

    def test_el_enlace_compartido_tambien_se_entera_pero_sin_nombres(self):
        lista = self._abrir()
        ruta = f"/api/shared-list/{self.client.post(f'/api/shopping-lists/{lista['id']}/share/').json()['share_token']}/"
        fuera = APIClient()
        publica = fuera.get(ruta).json()
        self.assertEqual(fuera.get(f"{ruta}?huella={publica['huella']}").status_code, 204)
        self.suyo.patch(f"/api/shopping-list-items/{lista['items'][0]['id']}/", {'is_purchased': True}, format='json')
        nueva = fuera.get(f"{ruta}?huella={publica['huella']}")
        self.assertEqual((nueva.status_code, nueva.json()['items'][0]['is_purchased']), (200, True))
        self.assertNotContains(nueva, 'Marta')

    def test_preguntar_cuesta_poco_y_siempre_lo_mismo(self):
        def consultas(lista):
            with CaptureQueriesContext(connection) as contexto:
                self.assertIsNone(self._novedades(lista))
            return len(contexto)

        pocas = consultas(self._en_calma())
        for dia in range(3, 7):
            self._plan(dia, receta=self._receta(f'R{dia}', (f'Cosa {dia}', 1, 'unidades')))
        self.assertEqual(consultas(self._en_calma()), pocas)
        self.assertLessEqual(pocas, 7)


class GastosTests(BaseDatosDePrueba):
    """Lo gastado en la compra de cada semana."""
    HOY = date(2026, 1, 5)        # Lunes
    SEMANA = '2026-01-05'

    def setUp(self):
        super().setUp()
        self.producto = Producto.objects.create(
            proveedor=Proveedor.MERCADONA, id_externo='1', nombre='Garbanzos', envase='Paquete',
            tamano=0.5, precio=Decimal('1.00'), unidad_referencia='kg')
        self._plan('2026-01-07')

    def _plan(self, dia, personas=12):          # 12 personas: 600 g, dos paquetes
        return DailyPlan.objects.create(
            group=self.mi_grupo, date=dia, meal=self.mi_receta, target_servings=personas)

    def _lista(self, desde=SEMANA):
        fin = date.fromisoformat(desde) + timedelta(days=6)
        return self.client.post('/api/shopping-lists/generate/', {
            'start_date': desde, 'end_date': fin.isoformat(), 'group': self.mi_grupo.id}, format='json').json()

    def _tachar(self, item, valor=True):
        return self.client.patch(
            f"/api/shopping-list-items/{item['id']}/", {'is_purchased': valor}, format='json').json()

    def _gastos(self, semana=SEMANA):
        respuesta = self.client.get(f'/api/gastos/?group={self.mi_grupo.id}&week={semana}')
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK, respuesta.content)
        return respuesta.json()

    def _apuntar(self, cantidad, **datos):
        return self.client.post('/api/gastos/', {
            'group': self.mi_grupo.id, 'week': self.SEMANA, 'amount': cantidad, **datos}, format='json')

    def _total(self, lista):
        """Como lo suma el móvil: lo pagado, lo que queda por comprar y lo demás."""
        return lista['otros_gastos'] + sum(
            i['pagado'] if i['is_purchased'] else i['coste'] for i in lista['items'] if not i['at_home'])

    def _ticket(self, total='30.00', fecha='2026-01-05', nombre='Garbanzos', huella='a'):
        return self.client.post('/api/pantry/save_ticket/', {
            'group': self.mi_grupo.id, 'fecha': fecha, 'total': total, 'huella': huella * 64,
            'lineas': [{'texto': 'GARBANZO', 'name': nombre, 'category': 'DESPENSA', 'quantity': 1000,
                        'unit': 'gramos', 'incluir': True}]}, format='json')

    def test_tachar_lo_apunta_y_destachar_lo_quita(self):
        item = self._lista()['items'][0]
        self.assertIsNone(item['pagado'])
        self.assertEqual(self._tachar(item)['pagado'], 2.0)
        self.assertEqual(self._gastos()['tachado'], {'total': 2.0, 'productos': 1})
        self.assertIsNone(self._tachar(item, False)['pagado'])
        self.assertFalse(Gasto.objects.exists())

    def test_lo_pagado_no_cambia_aunque_suba_el_precio(self):
        self._tachar(self._lista()['items'][0])
        self.producto.precio = Decimal('9.00')
        self.producto.save()
        self.assertEqual(self._lista()['items'][0]['pagado'], 2.0)

    def test_si_hay_que_volver_a_por_mas_lo_ya_pagado_se_conserva(self):
        self._tachar(self._lista()['items'][0])        # Un kilo
        self._plan('2026-01-08', personas=20)          # Otro kilo: faltan 600 g
        lista = self._lista()
        self.assertFalse(lista['items'][0]['is_purchased'])
        self.assertEqual(lista['otros_gastos'], 2.0)
        self.assertEqual(self._total(lista), 4.0)
        # Faltaba justo lo mismo que antes: se quedaba tachado y no se volvía a pedir.
        self.assertEqual(lista['items'][0]['quantity'], 600)
        # Y tachar y destachar lo nuevo no toca lo de antes.
        self._tachar(lista['items'][0])
        self._tachar(lista['items'][0], False)
        self.assertEqual(self._lista()['otros_gastos'], 2.0)

    def test_comprar_antes_lo_de_la_semana_que_viene_cuenta_para_ella(self):
        self._plan('2026-01-14', personas=40)
        self._tachar(self._lista()['items'][0])
        siguiente = self._lista('2026-01-12')['items'][0]
        pagado = self._tachar(siguiente)['pagado']
        self.assertEqual(self._gastos()['tachado']['total'], 2.0)
        self.assertEqual(self._gastos('2026-01-12')['tachado']['total'], pagado)
        self.assertEqual(self._total(self._lista('2026-01-12')), pagado)

    def test_poner_lo_que_se_ha_pagado_sustituye_a_lo_calculado(self):
        self._tachar(self._lista()['items'][0])
        self.assertEqual(self._apuntar('2.35', sustituye=True).status_code, status.HTTP_201_CREATED)
        gastos = self._gastos()
        self.assertEqual(gastos['tachado'], {'total': 0, 'productos': 0})
        self.assertEqual([(g['concepto'], g['amount'], g['sustituye']) for g in gastos['apuntados']], [('Compra', 2.35, True)])
        self.assertEqual(self._total(self._lista()), 2.35)

        # Al quitarlo vuelve lo calculado.
        self.client.delete(f"/api/gastos/{gastos['apuntados'][0]['id']}/")
        self.assertEqual(self._total(self._lista()), 2.0)

    def test_otra_compra_se_suma(self):
        self._tachar(self._lista()['items'][0])
        self._apuntar('12.50', concepto=' Frutería ')
        gastos = self._gastos()
        self.assertEqual((gastos['tachado']['total'], gastos['apuntados'][0]['concepto']), (2.0, 'Frutería'))
        self.assertEqual(self._total(self._lista()), 14.5)

    def test_el_ticket_manda_sobre_lo_tachado_ese_dia(self):
        self._tachar(self._lista()['items'][0])
        # Con otro nombre: aunque no se reconozca, es la misma compra.
        self.assertEqual(self._ticket(nombre='Legumbre rara').status_code, status.HTTP_201_CREATED)
        gastos = self._gastos()
        self.assertEqual(gastos['tachado']['total'], 0)
        self.assertEqual([(g['concepto'], g['amount'], g['se_puede_quitar']) for g in gastos['apuntados']],
                         [('Ticket de Mercadona', 30.0, False)])
        self.assertEqual(self._total(self._lista()), 30.0)

        self._ticket(nombre='Legumbre rara')           # El mismo otra vez no suma
        self.assertEqual(self._total(self._lista()), 30.0)

    def test_el_ticket_tambien_manda_sobre_lo_que_se_puso_a_mano_como_pagado(self):
        self._tachar(self._lista()['items'][0])
        self._apuntar('29.00', sustituye=True)
        self._apuntar('5.00', concepto='Panadería')
        self._ticket()
        self.assertEqual(sum(g['amount'] for g in self._gastos()['apuntados']), 35.0)

    def test_el_ticket_no_borra_lo_comprado_otro_dia(self):
        self._tachar(self._lista()['items'][0])
        self.es_dia(date(2026, 1, 9))
        self._ticket(fecha='2026-01-09', nombre='Leche')
        self.assertEqual((self._gastos()['tachado']['total'], self._gastos()['apuntados'][0]['amount']), (2.0, 30.0))

    def test_el_ticket_del_sabado_es_de_la_semana_que_se_ha_tachado(self):
        self._plan('2026-01-14', personas=40)
        self.es_dia(date(2026, 1, 10))
        self._tachar(self._lista('2026-01-12')['items'][0])
        antes = PantryItem.objects.get(name='Garbanzos').quantity
        self._ticket(fecha='2026-01-10')
        self.assertEqual(self._gastos()['apuntados'], [])
        self.assertEqual(self._total(self._lista('2026-01-12')), 30.0)
        # Y no entra dos veces en casa.
        self.assertEqual(PantryItem.objects.get(name='Garbanzos').quantity, antes)

    def test_se_ven_las_semanas_anteriores(self):
        for semana, cantidad in [('2025-12-22', '40'), ('2025-12-29', '50'), ('2025-12-31', '1')]:
            self._apuntar(cantidad, week=semana)
        self.assertEqual(self._gastos()['anteriores'], [
            {'week': '2025-12-29', 'total': 51.0}, {'week': '2025-12-22', 'total': 40.0}])

    def test_no_se_ven_ni_se_tocan_los_de_otra_casa(self):
        ajeno = Gasto.objects.create(group=self.grupo_ajeno, origen=Gasto.MANUAL, concepto='X', amount=5,
                                     date=self.HOY, week=self.HOY)
        self.assertEqual(self.client.delete(f'/api/gastos/{ajeno.id}/').status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.get(f'/api/gastos/?group={self.grupo_ajeno.id}&week={self.SEMANA}').status_code, 400)
        self.assertEqual(self._apuntar('5', group=self.grupo_ajeno.id).status_code, 400)

    def test_los_datos_absurdos_se_rechazan(self):
        for datos in ({'amount': '-1'}, {'amount': '0'}, {'amount': 'x'}, {'amount': '1e9'}, {'amount': 'NaN'},
                      {'week': '9999-12-31'}, {'week': 'ayer'}):
            with self.subTest(datos=datos):
                self.assertEqual(self._apuntar(datos.get('amount', '5'), **datos).status_code, 400)
        self.assertEqual(self.client.delete('/api/gastos/x/').status_code, 400)
        self.assertEqual(self.client.get(f'/api/gastos/?group={self.mi_grupo.id}').status_code, 400)

    def test_el_enlace_compartido_no_ensenya_lo_que_se_gasta(self):
        lista = self._lista()
        self._tachar(lista['items'][0])
        ficha = self.client.post(f"/api/shopping-lists/{lista['id']}/share/").json()['share_token']
        publica = self.client.get(f'/api/shared-list/{ficha}/').json()
        self.assertNotIn('otros_gastos', publica)
        self.assertNotIn('pagado', publica['items'][0])


class DatosAbsurdosTests(BaseDatosDePrueba):
    """Lo que está mal escrito da un 400 que lo explica, no un error interno."""

    def test_en_las_consultas(self):
        for ruta in ('plans/?group=x', 'plans/?start_date=ayer&end_date=hoy', 'shopping-lists/?group=x',
                     'shopping-lists/?start_date=x', 'pantry/?group=x', 'precios/buscar/?tipo=x',
                     f'plans/?group={10 ** 30}'):
            with self.subTest(ruta=ruta):
                self.assertEqual(self.client.get(f'/api/{ruta}').status_code, status.HTTP_400_BAD_REQUEST)

    def test_en_las_acciones(self):
        g = self.mi_grupo.id
        for ruta, datos in [
            (f'groups/{g}/remove_member/', {'user_id': 'x'}),
            ('plans/copy_week/', {'group': g, 'source_start': 5, 'target_start': None}),
            ('plans/fill_week/', {'group': g, 'start_date': '9999-12-31'}),
            ('plans/undo/', {'ids': [10 ** 30]}),
            ('shopping-lists/generate/', {'group': g, 'start_date': '0001-01-01', 'end_date': '9999-12-31'}),
        ]:
            with self.subTest(ruta=ruta):
                self.assertEqual(self.client.post(f'/api/{ruta}', datos, format='json').status_code,
                                 status.HTTP_400_BAD_REQUEST)
        self.assertFalse(ShoppingList.objects.exists())
        self.assertEqual(self.client.post(f'/api/groups/{g}/invite/', {'username': ['a']}, format='json').status_code,
                         status.HTTP_404_NOT_FOUND)


class PasilloTests(BaseDatosDePrueba):
    def test_corregir_el_pasillo_vale_para_las_proximas_listas(self):
        for dia in ('2026-01-02', '2026-01-09'):
            DailyPlan.objects.create(group=self.mi_grupo, date=dia, meal=self.mi_receta, target_servings=2)

        def lista(desde, hasta):
            return self.client.post('/api/shopping-lists/generate/', {
                'start_date': desde, 'end_date': hasta, 'group': self.mi_grupo.id}, format='json').json()['items'][0]

        item = lista('2026-01-01', '2026-01-07')
        self.assertNotEqual(item['category'], 'CONGELADOS')
        self.client.patch(f"/api/shopping-list-items/{item['id']}/", {'category': 'CONGELADOS'}, format='json')
        self.assertEqual(lista('2026-01-01', '2026-01-07')['category'], 'CONGELADOS')
        self.assertEqual(lista('2026-01-08', '2026-01-14')['category'], 'CONGELADOS')
