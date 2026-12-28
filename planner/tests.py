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

from django.contrib.auth.models import User
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from precios.models import Producto, Proveedor
from precios.servicio import emparejar
from recipes.models import Ingredient, Meal, RecipeIngredient
from users.models import PlanningGroup
from .models import DailyPlan, ShoppingList, ShoppingListItem


def resultados(respuesta):
    """Extrae los elementos de una respuesta de listado paginada."""
    return respuesta.json()['results']



@override_settings(SECURE_SSL_REDIRECT=False)
class BaseDatosDePrueba(APITestCase):
    def setUp(self):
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
        self._planificar(self._receta(('Garbanzos', 2, 'cucharada'), ('Garbanzos', 0, 'al gusto')), 2)
        items = self._abrir()
        self.assertEqual(len(items), 1)
        self.assertEqual(items['Garbanzos']['quantity'], 300)
        self.assertEqual(items['Garbanzos']['extra_quantity'], '2 cucharadas')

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

    def test_el_total_no_cuenta_lo_que_ya_hay_en_casa(self):
        lista = self._abrir()
        self.assertEqual(lista['coste_estimado']['total'], 2.0)
        self.client.patch(f"/api/shopping-list-items/{lista['items'][0]['id']}/",
                          {'at_home': True}, format='json')
        self.assertIsNone(self._abrir()['coste_estimado'])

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

    LUNES = date(2026, 1, 5)

    def setUp(self):
        super().setUp()
        parche = patch('planner.semana.timezone.localdate', return_value=self.LUNES)
        parche.start()
        self.addCleanup(parche.stop)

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
        with patch('planner.semana.timezone.localdate', return_value=self.LUNES + timedelta(days=1)):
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
