"""
Pruebas de los precios.

Ninguna sale a internet: el catálogo de Mercadona no es una API pública ni
estable, así que depender de ella en los tests sería atarlos a que un servicio
ajeno esté disponible y no haya cambiado el formato. Se simula la respuesta.
"""

from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from recipes.models import Ingredient
from .models import EquivalenciaIngrediente, Producto, Proveedor
from .proveedores import ErrorDeProveedor, ProveedorMercadona
from .servicio import emparejar, sincronizar_catalogo


def resultados(respuesta):
    return respuesta.json()['results']


# Respuesta recortada, con la forma real que devuelve Mercadona.
RESPUESTA_MERCADONA = {
    'id': 4240,
    'display_name': 'Aceite de oliva 0,4º Hacendado',
    'brand': 'Hacendado',
    'price_instructions': {
        'unit_price': '3.80',
        'unit_name': 'Botella 1 L',
        'bulk_price': '3.80',
        'reference_format': 'L',
    },
}


class TraduccionTests(APITestCase):
    def test_del_formato_de_mercadona_al_nuestro(self):
        datos = ProveedorMercadona._traducir(RESPUESTA_MERCADONA)
        self.assertEqual(datos['id_externo'], '4240')
        self.assertEqual(datos['nombre'], 'Aceite de oliva 0,4º Hacendado')
        self.assertEqual(datos['marca'], 'Hacendado')
        self.assertEqual(datos['precio'], 3.80)
        self.assertEqual(datos['precio_referencia'], 3.80)
        self.assertEqual(datos['unidad_referencia'], 'l')

    def test_un_producto_sin_precio_no_revienta(self):
        datos = ProveedorMercadona._traducir({'id': 1, 'display_name': 'X',
                                              'price_instructions': {}})
        self.assertIsNone(datos['precio'])
        self.assertIsNone(datos['precio_referencia'])

    def test_un_producto_sin_datos_de_precio_no_revienta(self):
        datos = ProveedorMercadona._traducir({'id': 2, 'display_name': 'Y'})
        self.assertIsNone(datos['precio'])


class CosteTests(APITestCase):
    def setUp(self):
        self.producto = Producto.objects.create(
            proveedor=Proveedor.MERCADONA, id_externo='1', nombre='Pechuga de pollo',
            precio=Decimal('5.50'), precio_referencia=Decimal('6.90'),
            unidad_referencia='kg',
        )

    def test_calcula_el_coste_de_una_cantidad(self):
        # 200 g a 6,90 €/kg = 1,38 €
        self.assertEqual(self.producto.coste_de(200, 'gramos'), 1.38)

    def test_acepta_unidades_equivalentes(self):
        self.assertEqual(self.producto.coste_de(200, 'gr'), 1.38)

    def test_en_la_misma_unidad_de_referencia(self):
        self.assertEqual(self.producto.coste_de(2, 'kilogramos'), 13.80)

    def test_una_unidad_de_otra_magnitud_no_da_precio(self):
        # No se puede pasar de litros a kilos sin saber la densidad.
        self.assertIsNone(self.producto.coste_de(1, 'litros'))

    def test_las_medidas_de_cocina_no_dan_precio(self):
        # Una cucharada pesa cosas distintas según el ingrediente: mejor decir
        # que no se sabe que inventar un número.
        for unidad in ['cucharada', 'pizca', 'taza']:
            with self.subTest(unidad=unidad):
                self.assertIsNone(self.producto.coste_de(2, unidad))

    def test_sin_precio_de_referencia_no_hay_coste(self):
        sin_precio = Producto.objects.create(
            proveedor=Proveedor.MERCADONA, id_externo='2', nombre='Misterio',
        )
        self.assertIsNone(sin_precio.coste_de(200, 'gramos'))


@override_settings(SECURE_SSL_REDIRECT=False)
class SincronizacionTests(APITestCase):
    @patch.object(ProveedorMercadona, 'productos_de_categoria')
    @patch.object(ProveedorMercadona, 'categorias')
    def test_vuelca_el_catalogo_y_luego_lo_actualiza(self, categorias, productos):
        categorias.return_value = [{'id': 1, 'name': 'Aceites', 'categories': [{'id': 11, 'name': 'Oliva'}]}]
        productos.return_value = [ProveedorMercadona._traducir(RESPUESTA_MERCADONA)]

        primera = sincronizar_catalogo(registrar=lambda *_: None)
        self.assertEqual(primera['creados'], 1)
        self.assertEqual(Producto.objects.count(), 1)

        # La segunda pasada actualiza en lugar de duplicar
        segunda = sincronizar_catalogo(registrar=lambda *_: None)
        self.assertEqual(segunda['creados'], 0)
        self.assertEqual(segunda['actualizados'], 1)
        self.assertEqual(Producto.objects.count(), 1)

    @patch.object(ProveedorMercadona, 'productos_de_categoria')
    @patch.object(ProveedorMercadona, 'categorias')
    def test_una_categoria_que_falla_no_tira_la_actualizacion(self, categorias, productos):
        categorias.return_value = [
            {'id': 1, 'name': 'Rota', 'categories': [{'id': 11, 'name': 'Rota'}]},
            {'id': 2, 'name': 'Buena', 'categories': [{'id': 22, 'name': 'Buena'}]},
        ]
        productos.side_effect = [
            ErrorDeProveedor('vaya'),
            [ProveedorMercadona._traducir(RESPUESTA_MERCADONA)],
        ]

        resumen = sincronizar_catalogo(registrar=lambda *_: None)
        self.assertEqual(resumen['creados'], 1)


@override_settings(SECURE_SSL_REDIRECT=False)
class ApiPreciosTests(APITestCase):
    def setUp(self):
        self.yo = User.objects.create_user('yo', 'yo@correo.com', 'ClaveSegura123')
        self.otro = User.objects.create_user('otro', 'otro@correo.com', 'ClaveSegura123')

        self.pollo = Ingredient.objects.create(name='Pollo', user=self.yo)
        self.ajeno = Ingredient.objects.create(name='Trufa', user=self.otro)

        self.producto = Producto.objects.create(
            proveedor=Proveedor.MERCADONA, id_externo='1',
            nombre='Pechuga de pollo fileteada', marca='Hacendado',
            precio=Decimal('5.50'), precio_referencia=Decimal('6.90'), unidad_referencia='kg',
        )
        self.client.force_authenticate(user=self.yo)

    def test_la_busqueda_encuentra_por_nombre(self):
        encontrados = resultados(self.client.get('/api/precios/buscar/?q=pollo'))
        self.assertEqual([p['nombre'] for p in encontrados], ['Pechuga de pollo fileteada'])

    def test_la_busqueda_encuentra_por_marca(self):
        self.assertEqual(len(resultados(self.client.get('/api/precios/buscar/?q=hacendado'))), 1)

    def test_avisa_si_el_catalogo_esta_vacio(self):
        Producto.objects.all().delete()
        respuesta = self.client.get('/api/precios/buscar/?q=pollo')
        self.assertTrue(respuesta.json()['catalogo_vacio'])

    def test_emparejar_un_ingrediente_con_un_producto(self):
        respuesta = self.client.post('/api/equivalencias/', {
            'ingrediente': self.pollo.id, 'producto': self.producto.id,
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)
        self.assertEqual(respuesta.json()['producto_detalle']['nombre'], 'Pechuga de pollo fileteada')

    def test_reemparejar_sustituye_en_vez_de_acumular(self):
        otro_producto = Producto.objects.create(
            proveedor=Proveedor.MERCADONA, id_externo='2', nombre='Pollo entero',
            precio_referencia=Decimal('3.50'), unidad_referencia='kg',
        )
        emparejar(self.pollo, self.producto)
        emparejar(self.pollo, otro_producto)

        self.assertEqual(EquivalenciaIngrediente.objects.filter(ingrediente=self.pollo).count(), 1)
        self.assertEqual(EquivalenciaIngrediente.objects.get().producto, otro_producto)

    def test_no_se_puede_emparejar_el_ingrediente_de_otro(self):
        respuesta = self.client.post('/api/equivalencias/', {
            'ingrediente': self.ajeno.id, 'producto': self.producto.id,
        }, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_no_se_ven_las_equivalencias_de_otros(self):
        emparejar(self.ajeno, self.producto)
        self.assertEqual(resultados(self.client.get('/api/equivalencias/')), [])

    def test_hace_falta_estar_autenticado(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(
            self.client.get('/api/precios/buscar/?q=pollo').status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
