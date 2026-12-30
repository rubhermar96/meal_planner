"""
Pruebas de los precios.

Ninguna sale a internet: el catálogo de Mercadona no es una API pública ni
estable, así que depender de ella en los tests sería atarlos a que un servicio
ajeno esté disponible y no haya cambiado el formato. Se simula la respuesta.
"""

from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.management import CommandError, call_command
from django.db import connection
from django.test import SimpleTestCase, override_settings
from django.test.utils import CaptureQueriesContext
from rest_framework import status
from rest_framework.test import APITestCase

from recipes.models import Ingredient, Meal, RecipeIngredient
from users.models import PlanningGroup
from . import catalogo, etiquetas, nutricion
from .models import EquivalenciaIngrediente, EtiquetaNutricional, Producto, Proveedor, TipoProducto
from .proveedores import ErrorDeProveedor, ProveedorMercadona
from .servicio import emparejar, guardar_producto, sincronizar_catalogo, vincular_ingredientes_con_tipos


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


class CompraTests(APITestCase):
    """En la tienda se pagan envases enteros, no la parte proporcional."""

    def _producto(self, **datos):
        base = dict(proveedor=Proveedor.MERCADONA, id_externo='1', nombre='Pechuga de pollo',
                    envase='Bandeja', tamano=0.6, precio=Decimal('4.60'), unidad_referencia='kg')
        return Producto(**{**base, **datos})

    def test_se_paga_el_envase_entero(self):
        self.assertEqual(self._producto().compra_para(200, 'gramos'), (1, 4.60, True))

    def test_se_compran_los_envases_que_hagan_falta(self):
        self.assertEqual(self._producto().compra_para(1.3, 'kilogramos'), (3, 13.80, True))

    def test_la_cantidad_justa_no_pide_uno_de_mas(self):
        # 0,3 / 0,1 da 3,0000000000000004 en coma flotante.
        self.assertEqual(self._producto(tamano=0.1).compra_para(300, 'gramos').paquetes, 3)

    def test_si_no_se_puede_convertir_se_supone_que_basta_con_uno(self):
        # Nadie sabe cuánto pesa "una unidad" de harina.
        harina = self._producto(nombre='Harina de trigo')
        for cantidad, unidad in [(3, 'unidades'), (0, 'al gusto'), (2, 'chorritos')]:
            with self.subTest(unidad=unidad):
                self.assertEqual(harina.compra_para(cantidad, unidad), (1, 4.60, False))

    def test_de_una_malla_de_kilo_salen_varias_cebollas(self):
        malla = self._producto(nombre='Cebollas', envase='Malla', tamano=1.0)
        self.assertEqual(malla.compra_para(4, 'unidades'), (1, 4.60, True))     # 600 g
        self.assertEqual(malla.compra_para(10, 'unidades'), (2, 9.20, True))    # 1,5 kg

    def test_los_envases_se_cuentan_aunque_no_se_sepa_lo_que_pesan(self):
        bote = self._producto(nombre='Garbanzo cocido', envase='Bote', tamano=0.4)
        self.assertEqual(bote.compra_para(2, 'bote', 'Garbanzos'), (2, 9.20, True))
        atun = self._producto(nombre='Atún', envase='Pack-3', tamano=0.24, unidades_pack=3)
        self.assertEqual(atun.compra_para(2, 'lata').paquetes, 1)
        self.assertEqual(atun.compra_para(2, 'paquete').paquetes, 2)

    def test_usar_un_poco_cuesta_un_poco(self):
        aceite = self._producto(nombre='Aceite de oliva', envase='Botella', tamano=1, unidad_referencia='l')
        self.assertAlmostEqual(aceite.coste_de_usar(2, 'cucharada'), 4.60 * 0.03)
        self.assertEqual(aceite.coste_de_usar(0, 'al gusto'), 0)
        self.assertEqual(aceite.coste_de_usar(1, 'chorrito', 'Aceite'), 0)
        self.assertAlmostEqual(self._producto(tamano=1).coste_de_usar(4, 'unidades', 'Cebolla'), 4.60 * 0.6)
        self.assertIsNone(self._producto(precio=None).coste_de_usar(200, 'gramos'))
        # Sin forma de medirlo, uno como mucho: igual que en la lista.
        self.assertEqual(self._producto(nombre='Pizza').coste_de_usar(3, 'unidades'), 4.60)

    def test_cuatro_de_bacon_son_cuatro_lonchas(self):
        tipo = TipoProducto.objects.create(proveedor='MERCADONA', id_externo='b', nombre='Bacón',
                                           ruta='Charcutería y quesos > Bacón y salchichas')
        bacon = self._producto(nombre='Bacón cintas', envase='', tamano=0.26, unidades_pack=2, tipo=tipo)
        self.assertEqual(bacon.compra_para(4, 'unidades', 'Bacon').paquetes, 1)
        self.assertEqual(bacon.lo_que_trae(1, 'unidades'), (260, 'gramos'))

    def test_lo_que_entra_en_casa_es_el_envase_entero(self):
        self.assertEqual(self._producto().lo_que_trae(2), (1200, 'gramos'))
        huevos = self._producto(unidad_referencia='dc', tamano=12)
        self.assertEqual(huevos.lo_que_trae(1), (12, 'unidades'))
        yogures = self._producto(tamano=0.72, unidades_pack=6, envase='Pack-6')
        self.assertEqual(yogures.lo_que_trae(1, 'unidades'), (6, 'unidades'))
        self.assertEqual(yogures.lo_que_trae(1, 'gramos'), (720, 'gramos'))

    def test_lo_pedido_por_peso_entra_por_peso(self):
        # Seis patatas de 220 g dan para 1.300 g. Apuntadas como "6 unidades" se
        # contaban a 180 g y la lista volvía a pedir patatas recién compradas.
        fruta = TipoProducto.objects.create(proveedor='MERCADONA', id_externo='p1', nombre='Patata', ruta='Fruta y verdura > Patata')
        patata = self._producto(nombre='Patata', envase='Pieza', tamano=0.22, tipo=fruta)
        self.assertEqual(patata.compra_para(1300, 'gramos').paquetes, 6)
        self.assertEqual(patata.lo_que_trae(6, 'gramos'), (1320, 'gramos'))
        self.assertEqual(patata.lo_que_trae(6, 'unidades'), (6, 'unidades'))
        self.assertEqual(patata.lo_que_trae(6), (6, 'unidades'))        # Del ticket

    def test_sin_precio_no_se_inventa_un_cero(self):
        self.assertIsNone(self._producto(precio=None).compra_para(200, 'gramos'))

    def test_las_unidades_de_un_pack_se_cuentan(self):
        huevos = self._producto(unidad_referencia='dc', tamano=12, envase='Paquete')
        self.assertEqual(huevos.compra_para(15, 'unidades').paquetes, 2)
        yogures = self._producto(tamano=0.72, unidades_pack=6, envase='Pack-6')
        self.assertEqual(yogures.compra_para(7, 'unidades').paquetes, 2)

    def test_solo_la_fruta_y_la_verdura_se_cuentan_por_piezas(self):
        def pieza(ruta):
            tipo = TipoProducto.objects.create(
                proveedor=Proveedor.MERCADONA, id_externo=ruta, nombre='X', ruta=ruta)
            return self._producto(nombre='Bacón', tamano=0.24, envase='Pieza', tipo=tipo)

        self.assertEqual(pieza('Fruta y verdura > Fruta').compra_para(2, 'unidades').paquetes, 2)
        # "4 unidades" de bacon son lonchas, no cuatro piezas de 270 g.
        self.assertEqual(pieza('Charcutería y quesos > Bacón').compra_para(4, 'unidades').paquetes, 1)

    def test_la_presentacion_se_lee_bien(self):
        casos = [
            (dict(envase='Paquete', tamano=1.0), 'Paquete de 1 kg'),
            (dict(envase='Tarro', tamano=0.57), 'Tarro de 570 g'),
            (dict(envase='Botella', tamano=1.5, unidad_referencia='l'), 'Botella de 1,5 l'),
            (dict(envase='Paquete', tamano=12, unidad_referencia='dc'), 'Paquete de 12 unidades'),
            (dict(envase='Pack-6', tamano=0.72, unidades_pack=6), 'Pack de 6, 720 g'),
            (dict(envase='Bote', tamano=0.025, unidad_referencia='100 g'), 'Bote de 25 g'),
            (dict(envase='Pieza', tamano=1.0, unidad_referencia='ud'), 'Pieza'),
            (dict(envase='', tamano=1.55), '1,55 kg'),
            (dict(envase='', tamano=None), 'Unidad'),
        ]
        for datos, esperado in casos:
            with self.subTest(esperado=esperado):
                self.assertEqual(self._producto(**datos).presentacion, esperado)


class CatalogoTests(APITestCase):
    """Qué productos se ofrecen para cada ingrediente."""

    def setUp(self):
        def tipo(id_externo, nombre, ruta):
            return TipoProducto.objects.create(
                proveedor=Proveedor.MERCADONA, id_externo=id_externo, nombre=nombre, ruta=ruta)

        verdura = tipo('1', 'Tomate', 'Fruta y verdura > Verdura')
        salsa = tipo('2', 'Kétchup', 'Aceite, especias y salsas > Mayonesa, ketchup y mostaza')
        gazpacho = tipo('3', 'Gazpacho y salmorejo', 'Conservas, caldos y cremas > Gazpacho y cremas')
        sal = tipo('4', 'Sal', 'Aceite, especias y salsas > Aceite, vinagre y sal')
        aceite = tipo('5', 'Aceite de oliva', 'Aceite, especias y salsas > Aceite, vinagre y sal')
        carne = tipo('6', 'Callos', 'Carne > Vacuno')
        papel = tipo('7', 'Papel de cocina', 'Limpieza y hogar > Papel higiénico y celulosa')

        for i, (nombre, de, precio, tamano, unidad) in enumerate([
            ('Tomates', verdura, '4.20', 2, 'kg'),
            ('Tomate pera', verdura, '2.24', 1, 'kg'),
            ('Kétchup de tomate Hacendado', salsa, '1.00', 0.5, 'kg'),
            ('Gazpacho con tomate y sal', gazpacho, '1.10', 1, 'l'),
            ('Sal fina Hacendado', sal, '0.40', 1, 'kg'),
            ('Aceite de oliva 0,4º Hacendado', aceite, '17.75', 5, 'l'),
            ('Aceite de oliva 1º Hacendado', aceite, '3.80', 1, 'l'),
            ('Callos preparados de ternera Rogusa', carne, '4.10', 0.5, 'kg'),
            ('Papel de cocina Bosque Verde', papel, '2.00', 4, 'ud'),
        ]):
            Producto.objects.create(
                proveedor=Proveedor.MERCADONA, id_externo=str(i), nombre=nombre, tipo=de,
                precio=Decimal(precio), tamano=tamano, unidad_referencia=unidad)

    def _nombre(self, *args):
        producto = catalogo.sugerir(*args)
        return producto.nombre if producto else None

    def test_la_sal_es_sal_y_no_gazpacho(self):
        # Antes se comparaban trozos de texto y "sal" encajaba en "salmorejo".
        self.assertEqual(self._nombre('sal', 'DESPENSA'), 'Sal fina Hacendado')

    def test_el_tomate_es_tomate_aunque_se_escriba_en_plural(self):
        self.assertIn(self._nombre('TOMATES', 'VERDURA'), ['Tomates', 'Tomate pera'])

    def test_se_propone_el_envase_que_sale_a_cuenta_para_lo_que_se_necesita(self):
        self.assertEqual(self._nombre('aceite de oliva', 'DESPENSA', 50, 'mililitros'),
                         'Aceite de oliva 1º Hacendado')
        self.assertEqual(self._nombre('aceite de oliva', 'DESPENSA', 5, 'litros'),
                         'Aceite de oliva 0,4º Hacendado')

    def test_no_se_proponen_huevos_cocidos_ni_aceite_en_spray(self):
        huevos = TipoProducto.objects.create(proveedor='MERCADONA', id_externo='h', nombre='Huevos',
                                             ruta='Huevos, leche y mantequilla > Huevos')
        aceite = TipoProducto.objects.get(nombre='Aceite de oliva')
        for i, nombre, tipo, precio, envase in [
            ('h1', 'Huevos cocidos', huevos, '1.00', 'Paquete'), ('h2', 'Huevos grandes L', huevos, '2.00', 'Paquete'),
            ('a1', 'Aceite de oliva suave', aceite, '1.00', 'Spray'),
        ]:
            Producto.objects.create(proveedor='MERCADONA', id_externo=i, nombre=nombre, tipo=tipo, envase=envase,
                                    precio=Decimal(precio), tamano=1, unidad_referencia='ud' if i[0] == 'h' else 'l')
        self.assertEqual(self._nombre('huevos', 'LACTEOS', 3, 'unidades'), 'Huevos grandes L')
        self.assertEqual(self._nombre('huevos cocidos', 'LACTEOS', 3, 'unidades'), 'Huevos cocidos')
        self.assertEqual(self._nombre('aceite de oliva', 'DESPENSA', 50, 'mililitros'), 'Aceite de oliva 1º Hacendado')

    def test_lo_recordado_se_olvida_si_cambia_el_catalogo(self):
        self.assertIn(self._nombre('tomate', 'VERDURA'), ['Tomates', 'Tomate pera'])
        Producto.objects.filter(nombre__startswith='Tomate').delete()
        self.assertIsNone(self._nombre('tomate', 'VERDURA'))

    def test_si_nada_se_parece_lo_bastante_no_se_propone_nada(self):
        self.assertIsNone(self._nombre('ternera', 'CARNE'))
        self.assertIsNone(self._nombre('unicornio', 'OTROS'))

    def test_a_falta_del_producto_exacto_se_ofrecen_los_parecidos_para_elegir(self):
        self.assertIsNone(self._nombre('tomate kumato', 'VERDURA'))
        nombres = [p.nombre for p, _ in catalogo.candidatos('tomate kumato', 'VERDURA')]
        self.assertIn('Tomate pera', nombres)

    def test_lo_que_no_se_come_solo_se_propone_si_se_pide(self):
        self.assertEqual(self._nombre('papel de cocina', 'OTROS'), 'Papel de cocina Bosque Verde')

    def test_la_busqueda_ignora_acentos_y_admite_palabras_a_medias(self):
        nombres = [p.nombre for p in catalogo.buscar('ketch tom')]
        self.assertEqual(nombres, ['Kétchup de tomate Hacendado'])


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


class ProductosRetiradosTests(APITestCase):
    """Lo que ya no se vende deja de proponerse, pero no se borra."""

    def _producto(self, id_externo, nombre):
        return {'proveedor': Proveedor.MERCADONA, 'id_externo': id_externo, 'nombre': nombre,
                'precio': 1.0, 'tamano': 1.0, 'unidad_referencia': 'kg'}

    def _sincronizar(self, *secciones):
        categorias = [{'id': 1, 'name': 'Arroz', 'categories': [
            {'id': i, 'name': f'S{i}'} for i in range(len(secciones))]}]

        def productos(_, id_categoria):
            if secciones[id_categoria] is None:
                raise ErrorDeProveedor('no responde')
            return [dict(p) for p in secciones[id_categoria]]

        with patch.object(ProveedorMercadona, 'categorias', return_value=categorias), \
             patch.object(ProveedorMercadona, 'productos_de_categoria', autospec=True, side_effect=productos):
            return sincronizar_catalogo(registrar=lambda *_: None)

    def test_se_retira_lo_que_desaparece_y_vuelve_si_vuelve(self):
        redondo, bomba = self._producto('1', 'Arroz redondo'), self._producto('2', 'Arroz bomba')
        self._sincronizar([redondo, bomba])
        self.assertEqual(self._sincronizar([redondo])['retirados'], 1)
        self.assertEqual([p.nombre for p, _ in catalogo.candidatos('arroz')], ['Arroz redondo'])
        self.assertEqual(Producto.objects.count(), 2)
        self._sincronizar([redondo, bomba])
        self.assertEqual(len(catalogo.candidatos('arroz')), 2)

    def test_si_falla_una_seccion_no_se_retira_nada_y_la_orden_avisa(self):
        self._sincronizar([self._producto('1', 'Arroz')], [self._producto('2', 'Pan')])
        resumen = self._sincronizar([self._producto('1', 'Arroz')], None)
        self.assertEqual((resumen['retirados'], resumen['fallidas']), (0, 1))
        with patch('precios.management.commands.actualizar_precios.sincronizar_catalogo', return_value=resumen), \
             self.assertRaises(CommandError):
            call_command('actualizar_precios', stdout=StringIO())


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


@override_settings(SECURE_SSL_REDIRECT=False)
class TiposDeProductoTests(APITestCase):
    """El tercer nivel del árbol del supermercado hace de ingrediente genérico."""

    def setUp(self):
        self.usuario = User.objects.create_user('yo', 'yo@correo.com', 'ClaveSegura123')
        self.client.force_authenticate(user=self.usuario)

        self.arroz = TipoProducto.objects.create(
            proveedor=Proveedor.MERCADONA, id_externo='118', nombre='Arroz',
            ruta='Arroz, legumbres y pasta > Arroz',
        )
        self.caro = Producto.objects.create(
            proveedor=Proveedor.MERCADONA, id_externo='1', nombre='Arroz Albufera',
            tipo=self.arroz, precio=Decimal('2.95'),
            precio_referencia=Decimal('2.95'), unidad_referencia='kg',
        )
        self.barato = Producto.objects.create(
            proveedor=Proveedor.MERCADONA, id_externo='2', nombre='Arroz redondo',
            tipo=self.arroz, precio=Decimal('1.20'),
            precio_referencia=Decimal('1.20'), unidad_referencia='kg',
        )
        Producto.objects.create(
            proveedor=Proveedor.MERCADONA, id_externo='3', nombre='Lentejas', tipo=None,
        )

    def test_los_candidatos_de_un_tipo_salen_del_mas_barato_al_mas_caro(self):
        respuesta = self.client.get(f'/api/precios/buscar/?tipo={self.arroz.id}')
        nombres = [p['nombre'] for p in resultados(respuesta)]
        self.assertEqual(nombres, ['Arroz redondo', 'Arroz Albufera'])

    def test_el_listado_de_tipos_se_puede_filtrar(self):
        respuesta = self.client.get('/api/precios/tipos/?q=arr')
        datos = respuesta.json()['results']
        self.assertEqual(len(datos), 1)
        self.assertEqual(datos[0]['nombre'], 'Arroz')
        self.assertEqual(datos[0]['numero_productos'], 2)

    @patch.object(ProveedorMercadona, 'productos_de_categoria')
    @patch.object(ProveedorMercadona, 'categorias')
    def test_la_sincronizacion_crea_los_tipos_y_asigna_los_productos(self, categorias, productos):
        categorias.return_value = [
            {'id': 13, 'name': 'Arroz, legumbres y pasta',
             'categories': [{'id': 118, 'name': 'Arroz'}]},
        ]
        datos = ProveedorMercadona._traducir(RESPUESTA_MERCADONA, tipo={'id': 500, 'name': 'Arroz'})
        productos.return_value = [datos]

        resumen = sincronizar_catalogo(registrar=lambda *_: None)
        self.assertEqual(resumen['tipos'], 1)

        tipo = TipoProducto.objects.get(id_externo='500')
        self.assertEqual(tipo.nombre, 'Arroz')
        self.assertEqual(tipo.ruta, 'Arroz, legumbres y pasta > Arroz')
        self.assertEqual(Producto.objects.get(id_externo='4240').tipo, tipo)

    def test_se_guardan_los_datos_extra_del_listado(self):
        datos = ProveedorMercadona._traducir({
            'id': 5044, 'display_name': 'Arroz redondo Hacendado',
            'packaging': 'Paquete', 'thumbnail': 'https://x/foto.jpg',
            'share_url': 'https://tienda.mercadona.es/product/5044/arroz',
            'price_instructions': {
                'unit_price': '1.20', 'bulk_price': '1.20', 'reference_format': 'kg',
                'unit_size': 1.0, 'is_pack': False, 'total_units': None,
                'previous_unit_price': '1.35', 'price_decreased': True,
            },
        })
        self.assertEqual(datos['envase'], 'Paquete')
        self.assertEqual(datos['miniatura'], 'https://x/foto.jpg')
        self.assertEqual(datos['tamano'], 1.0)
        self.assertEqual(datos['precio_anterior'], 1.35)
        self.assertTrue(datos['precio_bajado'])

    def test_los_ingredientes_se_vinculan_al_tipo_por_nombre(self):
        propio = Ingredient.objects.create(name='Arroz bomba', user=self.usuario)
        sin_tipo = Ingredient.objects.create(name='Azafrán', user=self.usuario)

        vinculados = vincular_ingredientes_con_tipos()
        self.assertGreaterEqual(vinculados, 1)

        propio.refresh_from_db()
        sin_tipo.refresh_from_db()
        self.assertEqual(propio.tipo_producto, self.arroz)
        self.assertIsNone(sin_tipo.tipo_producto)

    def test_una_eleccion_hecha_a_mano_no_se_pisa(self):
        otro = TipoProducto.objects.create(
            proveedor=Proveedor.MERCADONA, id_externo='999', nombre='Legumbres',
        )
        ingrediente = Ingredient.objects.create(
            name='Arroz integral', user=self.usuario, tipo_producto=otro
        )

        vincular_ingredientes_con_tipos()
        ingrediente.refresh_from_db()
        self.assertEqual(ingrediente.tipo_producto, otro)


@override_settings(SECURE_SSL_REDIRECT=False)
class CasaConPaella(APITestCase):
    """Una receta de arroz y pollo, con sus productos en el catálogo."""

    def setUp(self):
        self.yo = User.objects.create_user('yo', 'yo@correo.com', 'ClaveSegura123')
        self.otro = User.objects.create_user('otro', 'otro@correo.com', 'ClaveSegura123')
        self.casa = PlanningGroup.objects.create(name='Casa')
        self.casa.members.add(self.yo)
        self.arroz = self._producto('1', 'Arroz redondo', '1.00', 1)
        self.bomba = self._producto('2', 'Arroz bomba', '4.00', 1)
        self._producto('3', 'Pollo', '6.00', 1)
        self.receta = self._receta(self.yo, 'Paella', 4, ('Arroz', 400, 'gramos'), ('Pollo', 500, 'gramos'),
                                   ('Agua', 1, 'litros'), ('Sal', 0, 'al gusto'))
        self.client.force_authenticate(user=self.yo)

    def _producto(self, id_externo, nombre, precio, tamano):
        return Producto.objects.create(proveedor=Proveedor.MERCADONA, id_externo=id_externo, nombre=nombre,
                                       precio=Decimal(precio), tamano=tamano, unidad_referencia='kg')

    def _receta(self, usuario, nombre, raciones, *ingredientes):
        receta = Meal.objects.create(name=nombre, user=usuario, base_servings=raciones)
        for nombre, cantidad, unidad in ingredientes:
            ingrediente, _ = Ingredient.objects.get_or_create(name=nombre, user=usuario)
            RecipeIngredient.objects.create(meal=receta, ingredient=ingrediente, quantity=cantidad, unit=unidad)
        return receta

    def _costes(self, grupo=None):
        return self.client.get(f'/api/precios/recetas/?group={(grupo or self.casa).id}')


class CosteDeRecetasTests(CasaConPaella):
    def test_cuenta_la_parte_que_se_gasta_por_persona(self):
        # 0,40 de arroz y 3 de pollo entre cuatro. Ni el agua ni la sal.
        # (400 g de arroz × 352 + 500 de pollo × 173) / 4
        self.assertEqual(self._costes().json(), {
            str(self.receta.id): {'por_persona': 0.85, 'sin_precio': [], 'kcal': 568}})

    def test_lo_que_no_se_sabe_se_dice_y_si_es_mucho_no_se_da_cifra(self):
        una = self._receta(self.yo, 'Una', 1, ('Arroz', 100, 'gramos'), ('Pollo', 100, 'gramos'), ('Unicornio', 1, 'unidades'))
        media = self._receta(self.yo, 'Media', 1, ('Arroz', 100, 'gramos'), ('Unicornio', 1, 'unidades'))
        self._receta(self.yo, 'Nada', 1, ('Sal', 0, 'al gusto'))
        costes = self._costes().json()
        self.assertEqual(costes[str(una.id)], {'por_persona': 0.7, 'sin_precio': ['Unicornio'], 'kcal': 525})
        self.assertEqual(costes[str(media.id)], {'por_persona': None, 'sin_precio': ['Unicornio'], 'kcal': None})
        self.assertEqual(len(costes), 3)

    def test_el_desglose_dice_el_producto_y_se_puede_cambiar(self):
        ruta = f'/api/precios/recetas/{self.receta.id}/?group={self.casa.id}'
        datos = self.client.get(ruta).json()
        self.assertEqual([(l['nombre'], l['coste'], l['producto']['nombre'], l['sugerido']) for l in datos['lineas']],
                         [('Arroz', 0.4, 'Arroz redondo', True), ('Pollo', 3.0, 'Pollo', True)])

        linea = datos['lineas'][0]['id']
        opciones = self.client.get(f'/api/precios/ingredientes/{linea}/productos/').json()['results']
        self.assertEqual([(p['nombre'], p['coste']) for p in opciones], [('Arroz redondo', 0.4), ('Arroz bomba', 1.6)])
        self.assertEqual(self.client.post(f'/api/precios/ingredientes/{linea}/elegir/', {
            'group': self.casa.id, 'producto': self.bomba.id}, format='json').status_code, 200)
        arroz = self.client.get(ruta).json()['lineas'][0]
        self.assertEqual((arroz['coste'], arroz['producto']['nombre'], arroz['sugerido']), (1.6, 'Arroz bomba', False))

    def test_elegir_para_un_ingrediente_de_todos_no_se_lo_cambia_a_los_demas(self):
        comun = Ingredient.objects.create(name='Harina', user=None)
        linea = RecipeIngredient.objects.create(meal=self.receta, ingredient=comun, quantity=100, unit='gramos')
        self.client.post(f'/api/precios/ingredientes/{linea.id}/elegir/', {
            'group': self.casa.id, 'producto': self.bomba.id}, format='json')
        self.assertFalse(comun.equivalencias.exists())
        ultima = self.client.get(f'/api/precios/recetas/{self.receta.id}/?group={self.casa.id}').json()['lineas'][-1]
        self.assertEqual(ultima['producto']['nombre'], 'Arroz bomba')

    def test_no_se_ven_las_recetas_ni_los_precios_de_otros(self):
        ajena = self._receta(self.otro, 'Secreta', 1, ('Arroz', 100, 'gramos'))
        suya = PlanningGroup.objects.create(name='Suya')
        linea = ajena.ingredients.get().id
        self.assertEqual(self._costes(suya).status_code, 400)
        self.assertNotIn(str(ajena.id), self._costes().json())
        for ruta in (f'recetas/{ajena.id}/?group={self.casa.id}', f'ingredientes/{linea}/productos/'):
            self.assertEqual(self.client.get(f'/api/precios/{ruta}').status_code, 404)
        self.assertEqual(self.client.post(f'/api/precios/ingredientes/{linea}/elegir/', {
            'group': self.casa.id, 'producto': self.bomba.id}, format='json').status_code, 404)
        self.client.logout()
        self.assertEqual(self._costes().status_code, 401)

    def test_no_hace_mas_consultas_cuantas_mas_recetas_hay(self):
        def consultas():
            with CaptureQueriesContext(connection) as contexto:
                self._costes()
            return len(contexto)

        self._costes()
        pocas = consultas()
        for i in range(5):
            self._receta(self.yo, f'R{i}', 2, ('Arroz', 400, 'gramos'), ('Pollo', 500, 'gramos'))
        self.assertEqual(consultas(), pocas)


class TablaDeAlimentosTests(SimpleTestCase):
    """Qué fila de la tabla le toca a cada nombre."""

    def _nombre(self, texto):
        alimento = nutricion.en_la_tabla(texto)
        return alimento and alimento.nombre

    def test_el_mas_concreto_y_por_lo_primero_que_se_lee(self):
        for texto, esperado in {
            'Arroz redondo Hacendado': 'arroz', 'Arroz integral largo Hacendado': 'arroz integral',
            'Atún claro en aceite de oliva Hacendado': 'atun aceite oliva', 'Tomate frito con aceite de oliva': 'tomate frito',
            'Filetes de pechuga de pollo': 'pechuga pollo', 'Lomo de bacalao': 'lomo bacalao', 'Lomo de cerdo': 'lomo cerdo',
            'Garbanzo cocido Hacendado': 'garbanzo cocido', 'Mantequilla sin sal añadida': 'mantequilla',
            'Yogur natural 0% azúcares': 'yogur natural', 'TOMATES': 'tomate', 'Unicornio': None, '': None,
        }.items():
            with self.subTest(texto=texto):
                self.assertEqual(self._nombre(texto), esperado)

    def test_lo_que_no_se_sabe_no_se_confunde_con_otra_cosa(self):
        for texto in ('Batido sabor fresa', 'Bebida láctea natural 0% azúcares', 'Empanadillas de atún', 'Ensalada de pasta'):
            with self.subTest(texto=texto):
                self.assertIsNone(self._nombre(texto))

    def test_la_tabla_es_creible(self):
        filas = {a.nombre: a.valores for de_una in nutricion._tabla().values() for a in de_una if a.valores['kcal'] is not None}
        self.assertGreater(len(filas), 800)
        for nombre, v in filas.items():
            with self.subTest(nombre):
                self.assertTrue(0 <= v['kcal'] <= 905)
                self.assertLessEqual(v['proteinas'] + v['hidratos'] + v['grasas'], 105)


class NutricionTests(CasaConPaella):
    """Calorías y nutrientes, con los mismos productos que el coste."""

    ETIQUETA = {'product_name': 'Arroz redondo', 'brands': 'Hacendado', 'nutriments': {
        'energy-kcal_100g': 349, 'proteins_100g': '7.0', 'carbohydrates_100g': 78, 'fat_100g': 0.7, 'saturated-fat_100g': 0.2}}

    def _desglose(self):
        return self.client.get(f'/api/precios/recetas/{self.receta.id}/?group={self.casa.id}').json()

    def _buscar(self, etiqueta, ean='8402001000001'):
        """Busca los valores exactos con esa respuesta de los otros servicios."""
        with patch.object(ProveedorMercadona, 'codigo_de_barras', return_value=ean) as codigo, \
             patch('precios.etiquetas._pedir', side_effect=etiqueta if callable(etiqueta) else lambda _: etiqueta):
            respuesta = self.client.post(f'/api/precios/recetas/{self.receta.id}/buscar_etiquetas/',
                                         {'group': self.casa.id}, format='json')
        self.assertEqual(respuesta.status_code, 200, respuesta.content)
        return respuesta.json()['encontrados'], codigo.call_count

    def test_el_desglose_trae_lo_que_aporta_cada_cosa(self):
        datos = self._desglose()
        arroz, pollo = (l['nutricion'] for l in datos['lineas'])
        self.assertEqual((arroz['valores']['kcal'], arroz['exacto']), (1408, False))
        self.assertAlmostEqual(pollo['valores']['grasas'], 5 * nutricion.en_la_tabla('Pollo').valores['grasas'])
        self.assertTrue(datos['por_buscar'])

    def test_el_aceite_de_freir_no_se_come_entero(self):
        def kcal(mililitros):
            receta = self._receta(self.yo, f'Tortilla {mililitros}', 2, ('Aceite de oliva', mililitros, 'mililitros'))
            datos = self.client.get(f'/api/precios/recetas/{receta.id}/?group={self.casa.id}').json()
            return datos['lineas'][0]['nutricion']['valores']['kcal']

        self.assertAlmostEqual(kcal(30), 30 * 0.92 * 9)
        self.assertAlmostEqual(kcal(60), 60 * 0.92 * 9)
        self.assertAlmostEqual(kcal(500), 60 * 0.92 * 9)

    def test_otro_producto_da_otros_valores(self):
        integral = self._producto('9', 'Arroz integral', '2.00', 1)
        antes = self._desglose()['lineas'][0]['nutricion']['valores']['fibra']
        emparejar(Ingredient.objects.get(name='Arroz', user=self.yo), integral)
        self.assertGreater(self._desglose()['lineas'][0]['nutricion']['valores']['fibra'], antes)

    def test_el_valor_exacto_manda_y_se_busca_una_sola_vez(self):
        self.assertEqual(self._buscar(self.ETIQUETA), (1, 2))      # El pollo no se llama "arroz"
        datos = self._desglose()
        self.assertEqual((datos['lineas'][0]['nutricion']['valores']['kcal'], datos['lineas'][0]['nutricion']['exacto']), (1396, True))
        self.assertEqual((datos['lineas'][1]['nutricion']['exacto'], datos['por_buscar']), (False, False))
        self.assertEqual(self._buscar(self.ETIQUETA), (0, 0))

    def test_lo_que_no_trae_la_etiqueta_sale_de_la_tabla(self):
        self._buscar(self.ETIQUETA)         # Sin fibra ni azúcares
        valores = self._desglose()['lineas'][0]['nutricion']['valores']
        tabla = nutricion.en_la_tabla('Arroz redondo').valores
        self.assertAlmostEqual(valores['fibra'], 4 * tabla['fibra'])
        self.assertAlmostEqual(valores['grasas'], 4 * 0.7)

    def test_si_el_otro_servicio_no_responde_se_deja_para_luego(self):
        def caido(_):
            raise ErrorDeProveedor('no responde')
        self.assertEqual(self._buscar(caido), (0, 1))
        self.assertFalse(EtiquetaNutricional.objects.exists())
        self.assertTrue(self._desglose()['por_buscar'])

    def test_no_se_fia_de_etiquetas_raras(self):
        def con(**cambios):
            return {**self.ETIQUETA, 'nutriments': {**self.ETIQUETA['nutriments'], **cambios}}
        malas = {
            'en kilojulios': con(**{'energy-kcal_100g': 1460}), 'coma mal puesta': con(proteins_100g=70),
            'negativo': con(fat_100g=-1), 'incompleta': con(fat_100g=None), 'no cuadra': con(**{'energy-kcal_100g': 120}),
        }
        for nombre, etiqueta in malas.items():
            with self.subTest(nombre):
                self.assertIsNone(etiquetas._valores(etiqueta))
        self.assertIsNotNone(etiquetas._valores(self.ETIQUETA))

    def test_un_codigo_interno_de_otra_tienda_no_vale(self):
        self.assertFalse(etiquetas._es_el_mismo(self.arroz, '2105100037241', {'product_name': 'Arroz', 'brands': 'Otra'}))
        self.assertTrue(etiquetas._es_el_mismo(self.arroz, '2105100037241', {'product_name': 'Arroz', 'brands': 'Mercadona'}))
        self.assertFalse(etiquetas._es_el_mismo(self.arroz, '8402001000001', {'product_name': 'Galletas Hacendado', 'brands': 'Hacendado'}))

    def test_actualizar_el_catalogo_no_borra_las_etiquetas(self):
        self._buscar(self.ETIQUETA)
        guardar_producto({'proveedor': Proveedor.MERCADONA, 'id_externo': '1', 'nombre': 'Arroz redondo', 'precio': 1.1,
                          'tamano': 1, 'unidad_referencia': 'kg'})
        self.assertEqual(etiquetas.exactos([self.arroz])[self.arroz.id]['kcal'], 349)

    def test_no_se_buscan_las_de_una_receta_ajena(self):
        ajena = self._receta(self.otro, 'Secreta', 1, ('Arroz', 100, 'gramos'))
        respuesta = self.client.post(f'/api/precios/recetas/{ajena.id}/buscar_etiquetas/', {'group': self.casa.id}, format='json')
        self.assertEqual(respuesta.status_code, 404)
