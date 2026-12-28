import { test } from 'node:test';
import assert from 'node:assert/strict';
import { pasosDe } from './pasos.js';

test('los pasos salen sin su numeración', () => {
    assert.deepEqual(pasosDe('1. Cortar\n2) Freír\r\n\n- Servir\nPaso 4: Comer'), ['Cortar', 'Freír', 'Servir', 'Comer']);
});

test('una cantidad al principio no es un número de paso', () => {
    assert.deepEqual(pasosDe('200 g de harina al bol\n10 minutos al horno'), ['200 g de harina al bol', '10 minutos al horno']);
    assert.deepEqual(pasosDe('1.5 l de agua'), ['1.5 l de agua']);
    assert.deepEqual(pasosDe(null), []);
});
