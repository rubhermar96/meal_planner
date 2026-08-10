"""
Pruebas de regresión del planificador y de las listas de la compra.

Cubren:
  1. ShoppingListViewSet no filtraba nada: se leían y borraban listas ajenas.
  2. /shopping-lists/generate/ asumía group=2 cuando el frontend no mandaba grupo.
  3. DailyPlan aceptaba cualquier ID de grupo o de receta al escribir.
"""

from django.contrib.auth.models import User
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from recipes.models import Ingredient, Meal, RecipeIngredient
from users.models import PlanningGroup
from .models import DailyPlan, ShoppingList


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
        self.assertEqual([p['id'] for p in respuesta.json()], [mio.id])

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
        self.assertEqual([l['id'] for l in respuesta.json()], [mia.id])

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
