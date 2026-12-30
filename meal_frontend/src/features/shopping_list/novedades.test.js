import { test } from 'node:test';
import assert from 'node:assert/strict';
import { comparar } from './novedades.js';

const linea = (id, extra) => ({ id, is_purchased: false, at_home: false, ...extra });

test('distingue lo que ha cogido otra persona de lo que ha añadido', () => {
    const antes = [linea(1), linea(2), linea(3, { is_purchased: true }), linea(4, { at_home: true }), linea(5)];
    const despues = [linea(1), linea(2, { is_purchased: true }), linea(3, { is_purchased: true }), linea(4), linea(6), linea(7, { at_home: true })];
    assert.deepEqual(comparar(antes, despues), { cogidos: [2], nuevos: [4, 6] });
});

test('lo que ya he tachado yo no es una novedad', () => {
    const mia = [linea(1, { is_purchased: true })];
    assert.deepEqual(comparar(mia, mia), { cogidos: [], nuevos: [] });
});

test('si otra persona lo devuelve, vuelve a hacer falta', () => {
    assert.deepEqual(comparar([linea(1, { is_purchased: true })], [linea(1)]), { cogidos: [], nuevos: [1] });
});
