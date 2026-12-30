import { test } from 'node:test';
import assert from 'node:assert/strict';
import { detalleDeLinea, leerEuros, leerGasto, repartir, saldo } from './resumen.js';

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

test('lo gastado es lo que se pagó, no lo que cuesta hoy', () => {
    const partes = repartir([
        item({ coste: 2, pagado: 1.8, is_purchased: true }),
        item({ coste: 5, pagado: 0, is_purchased: true }),       // Lo cubre un ticket
        item({ coste: 3, pagado: null, is_purchased: true }),    // Tachado ahora mismo, sin cobertura
        item({ coste: 4, pagado: null }),
    ], { otros: 30 });
    assert.deepEqual([partes.gastado, partes.porComprar, partes.total], [34.8, 4, 38.8]);
});

test('de una semana pasada no se suma lo que se quedó sin comprar', () => {
    const partes = repartir([item({ coste: 4 }), item({ coste: 2, pagado: 2, is_purchased: true })], { pasada: true });
    assert.deepEqual([partes.gastado, partes.porComprar, partes.total], [2, 0, 2]);
});

const sinDuros = (texto) => texto.replace(/\u00a0/g, ' ');

test('dice cuánto queda del presupuesto o cuánto se ha pasado', () => {
    assert.equal(saldo(10, null), null);
    assert.equal(saldo(10, 0), null);
    assert.deepEqual([saldo(66.4, 80).pasado, sinDuros(saldo(66.4, 80).texto)], [false, 'quedan 13,60 € de 80 €']);
    assert.deepEqual([saldo(86.4, 80.5).pasado, sinDuros(saldo(86.4, 80.5).texto)], [true, '5,90 € por encima de 80,50 €']);
    assert.equal(sinDuros(saldo(79.9, 80).texto), 'quedan 0,10 € de 80 €');
    assert.equal(saldo(80.00000001, 80).pasado, false);
});

test('lee euros como se escriben', () => {
    for (const [texto, esperado] of [['80', 80], ['43,2', 43.2], [' 43.20 € ', 43.2], ['5 euros', 5], ['', null], ['abc', null], ['1,234', null], ['-5', null]]) {
        assert.equal(leerEuros(texto), esperado, texto);
    }
});

test('lee un gasto con el sitio delante o detrás', () => {
    for (const [texto, amount, concepto] of [
        ['12,50 frutería', 12.5, 'Frutería'], ['frutería 12,50', 12.5, 'Frutería'], ['12,50€ en Carrefour', 12.5, 'Carrefour'],
        ['8', 8, ''], ['2 barras de pan 1,20', 1.2, '2 barras de pan'], ['Aldi 20', 20, 'Aldi'], ['15 euros de pescado', 15, 'Pescado'],
    ]) assert.deepEqual(leerGasto(texto), { amount, concepto }, texto);
    for (const texto of ['frutería', '', '0 pan', '€']) assert.equal(leerGasto(texto), null, texto);
});
