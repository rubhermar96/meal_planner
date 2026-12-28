import { test } from 'node:test';
import assert from 'node:assert/strict';
import { detalleDeLinea, repartir } from './resumen.js';

const item = (extra) => ({ name: 'Arroz', quantity: 300, unit: 'gramos', extra_quantity: '', coste: null, producto: null, is_purchased: false, at_home: false, is_custom: false, ...extra });
const producto = { nombre: 'Arroz redondo', presentacion: 'Paquete de 1 kg', actualizado_en: '2026-08-12T00:00:00Z' };

test('el detalle dice qué comprar, o cuánto hace falta si no se sabe', () => {
    assert.equal(detalleDeLinea(item({ producto, paquetes: 1 })), 'Paquete de 1 kg · Arroz redondo');
    assert.equal(detalleDeLinea(item({ producto, paquetes: 2 })), '2 × Paquete de 1 kg · Arroz redondo');
    assert.equal(detalleDeLinea(item({ extra_quantity: '1 taza' })), '300 g y 1 taza');
    assert.equal(detalleDeLinea(item({ is_custom: true, quantity: 1, unit: 'unidades' })), 'Añadido a mano');
});

test('el total no cuenta lo que ya hay en casa, y avisa de lo que no tiene precio', () => {
    const partes = repartir([
        item({ coste: 1.2, producto }),
        item({ coste: 2, producto: { ...producto, actualizado_en: '2026-12-01T00:00:00Z' }, is_purchased: true }),
        item({ coste: 5, producto, at_home: true }),
        item({}),
    ]);
    assert.equal(partes.total, 3.2);
    assert.equal(partes.sinPrecio, 1);
    assert.equal(partes.preciosDel, '2026-08-12T00:00:00Z');
    assert.deepEqual([partes.enLista.length, partes.pendientes.length, partes.comprados.length, partes.enCasa.length], [3, 2, 1, 1]);
});
