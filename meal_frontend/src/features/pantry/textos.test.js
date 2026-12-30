import { test } from 'node:test';
import assert from 'node:assert/strict';
import { detalleDeExistencia, leerCantidad, loQueFalta, proponer } from './textos.js';

test('dice lo que falta solo cuando ayuda', () => {
    const info = (missing, soon = []) => ({ missing, soon });
    assert.equal(loQueFalta(info([])), 'lo tienes todo');
    assert.equal(loQueFalta(info(['Pesto'])), 'falta pesto');
    assert.equal(loQueFalta(info(['Pesto', 'Ajo'], ['Calabacín'])), 'faltan pesto y ajo · gasta calabacín');
    assert.equal(loQueFalta(info(['A', 'B', 'C'])), '');
    assert.equal(loQueFalta(undefined), '');
});

test('propone lo que se puede hacer ya, y antes lo que evita tirar comida', () => {
    const recetas = [1, 2, 3, 4, 5].map(id => ({ id, name: `R${id}` }));
    const sugerencias = {
        1: { missing: ['x'], soon: [] },
        2: { missing: [], soon: [] },
        3: { missing: [], soon: ['y'] },
        4: { missing: ['a', 'b', 'c'], soon: ['y'] },
        5: { missing: [], soon: ['y', 'z'] },
    };
    assert.deepEqual(proponer(recetas, sugerencias).map(p => p.receta.id), [5, 3, 2, 1]);
    assert.deepEqual(proponer(recetas, sugerencias, new Set([5])).map(p => p.receta.id), [3, 2, 1]);
});

test('el detalle dice cuánto queda y desde cuándo', () => {
    const hoy = new Date(2026, 0, 5);
    assert.equal(detalleDeExistencia({ quantity: 700, unit: 'gramos', bought_on: '2026-01-02' }, hoy), '700 g · comprado hace 3 días');
    assert.equal(detalleDeExistencia({ quantity: null, unit: '', bought_on: null }, hoy), 'Hay');
});

test('entiende las cantidades sueltas', () => {
    assert.deepEqual(leerCantidad('1,5 kg'), { quantity: 1.5, unit: 'kilogramos' });
    assert.deepEqual(leerCantidad('300g'), { quantity: 300, unit: 'gramos' });
    assert.deepEqual(leerCantidad('6'), { quantity: 6, unit: 'unidades' });
    assert.deepEqual(leerCantidad('2 latas'), { quantity: 2, unit: 'lata' });
    assert.deepEqual(leerCantidad('1/2 kg'), { quantity: 0.5, unit: 'kilogramos' });
    for (const nada of ['', 'mucho', '0', 'x']) assert.equal(leerCantidad(nada), null, nada);
});
