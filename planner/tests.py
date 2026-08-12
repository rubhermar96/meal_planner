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
from rest_framework.test import APIClient, APITestCase

from recipes.models import Ingredient, Meal, RecipeIngredient
from users.models import PlanningGroup
from .models import DailyPlan, PantryItem, ShoppingList, ShoppingListItem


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


class DespensaTests(BaseDatosDePrueba):
    """Lo que ya hay en casa se descuenta de la lista de la compra."""

    def setUp(self):
        super().setUp()
        DailyPlan.objects.create(
            group=self.mi_grupo, date='2026-01-02', meal=self.mi_receta,
            meal_slot='LUNCH', target_servings=6,   # 100 g base 2 -> 300 g
        )

    def _generar(self):
        return self.client.post('/api/shopping-lists/generate/', {
            'start_date': '2026-01-01', 'end_date': '2026-01-07', 'group': self.mi_grupo.id,
        }, format='json')

    def _guardar_en_despensa(self, cantidad, unidad='gramos', nombre='Garbanzos'):
        return self.client.post('/api/pantry/', {
            'group': self.mi_grupo.id, 'name': nombre, 'quantity': cantidad, 'unit': unidad,
        }, format='json')

    def test_se_resta_lo_que_ya_hay_en_casa(self):
        self._guardar_en_despensa(100)
        items = self._generar().json()['items']
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]['quantity'], 200)   # 300 - 100

    def test_si_hay_de_sobra_el_producto_no_aparece(self):
        self._guardar_en_despensa(500)
        self.assertEqual(self._generar().json()['items'], [])

    def test_la_despensa_usa_unidades_equivalentes(self):
        self._guardar_en_despensa(100, unidad='gr')
        items = self._generar().json()['items']
        self.assertEqual(items[0]['quantity'], 200)

    def test_una_unidad_distinta_no_se_descuenta(self):
        # 2 kilos no se restan de 300 gramos: convertir unidades es otra historia.
        self._guardar_en_despensa(2, unidad='kilogramos')
        self.assertEqual(self._generar().json()['items'][0]['quantity'], 300)

    def test_anyadir_dos_veces_actualiza_en_vez_de_duplicar(self):
        self._guardar_en_despensa(100)
        respuesta = self._guardar_en_despensa(250)
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(PantryItem.objects.filter(group=self.mi_grupo).count(), 1)
        self.assertEqual(PantryItem.objects.get().quantity, 250)

    def test_no_se_ve_la_despensa_de_otro_grupo(self):
        PantryItem.objects.create(group=self.grupo_ajeno, name='Secreto', quantity=1, unit='')
        self.assertEqual(resultados(self.client.get('/api/pantry/')), [])

    def test_no_se_puede_guardar_en_la_despensa_de_otro_grupo(self):
        respuesta = self.client.post('/api/pantry/', {
            'group': self.grupo_ajeno.id, 'name': 'Colado', 'quantity': 1, 'unit': 'unidades',
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)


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
                                 ('Cosa rara', 'OTROS')]:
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
    """De dónde sale el precio de cada línea y con qué prioridad."""

    def setUp(self):
        super().setUp()
        from precios.models import Producto, Proveedor
        from precios.servicio import emparejar
        from decimal import Decimal

        self.barato = Producto.objects.create(
            proveedor=Proveedor.MERCADONA, id_externo='1', nombre='Garbanzos baratos',
            precio_referencia=Decimal('2.00'), unidad_referencia='kg',
        )
        self.caro = Producto.objects.create(
            proveedor=Proveedor.MERCADONA, id_externo='2', nombre='Garbanzos buenos',
            precio_referencia=Decimal('6.00'), unidad_referencia='kg',
        )
        emparejar(self.ingrediente, self.barato)   # preferido del ingrediente

        DailyPlan.objects.create(
            group=self.mi_grupo, date='2026-01-02', meal=self.mi_receta,
            meal_slot='LUNCH', target_servings=2,   # 100 g
        )
        self.lista = self.client.post('/api/shopping-lists/generate/', {
            'start_date': '2026-01-01', 'end_date': '2026-01-07', 'group': self.mi_grupo.id,
        }, format='json').json()

    def _releer(self):
        return self.client.get(f'/api/shopping-lists/{self.lista["id"]}/').json()

    def test_sin_eleccion_se_usa_el_preferido_del_ingrediente(self):
        item = self._releer()['items'][0]
        self.assertEqual(item['producto']['nombre'], 'Garbanzos baratos')
        self.assertEqual(item['coste'], 0.2)   # 100 g a 2 €/kg

    def test_la_eleccion_de_esta_lista_manda_sobre_el_preferido(self):
        item_id = self.lista['items'][0]['id']
        respuesta = self.client.patch(
            f'/api/shopping-list-items/{item_id}/',
            {'producto_elegido': self.caro.id}, format='json',
        )
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)

        item = self._releer()['items'][0]
        self.assertEqual(item['producto']['nombre'], 'Garbanzos buenos')
        self.assertEqual(item['coste'], 0.6)   # 100 g a 6 €/kg

    def test_el_total_usa_la_misma_prioridad(self):
        item_id = self.lista['items'][0]['id']
        self.client.patch(f'/api/shopping-list-items/{item_id}/',
                          {'producto_elegido': self.caro.id}, format='json')
        self.assertEqual(self._releer()['coste_estimado']['total'], 0.6)

    def test_la_linea_expone_su_tipo_generico_para_ofrecer_candidatos(self):
        from precios.models import TipoProducto
        tipo = TipoProducto.objects.create(
            proveedor='MERCADONA', id_externo='121', nombre='Legumbres',
        )
        self.ingrediente.tipo_producto = tipo
        self.ingrediente.save(update_fields=['tipo_producto'])

        item = self._releer()['items'][0]
        self.assertEqual(item['tipo']['nombre'], 'Legumbres')
