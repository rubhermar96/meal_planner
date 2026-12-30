import { test } from 'node:test';
import assert from 'node:assert/strict';
import { gramosTexto, kcalTexto, sumarNutricion } from './nutricion.js';

const linea = (nombre, valores, exacto = false) => ({ nombre, nutricion: valores && { valores, exacto } });

test('suma lo que come cada persona', () => {
    const { kcal, nutrientes, sinDatos, exactos, seSabe } = sumarNutricion({ raciones: 2, lineas: [
        linea('Arroz', { kcal: 700, hidratos: 160, proteinas: 14, grasas: 2, azucares: null }, true),
        linea('Pollo', { kcal: 330, hidratos: 0, proteinas: 70, grasas: 5, azucares: 0 }),
        linea('Unicornio', null),
    ] });
    assert.deepEqual([kcal, sinDatos, exactos, seSabe], [515, ['Unicornio'], 1, true]);
    assert.deepEqual(nutrientes.map(n => [n.clave, n.gramos]), [
        ['grasas', 3.5], ['saturadas', 0], ['hidratos', 80], ['azucares', 0], ['fibra', 0], ['proteinas', 42],
    ]);
});

test('con la mitad sin saber no se da una cifra', () => {
    assert.equal(sumarNutricion({ raciones: 1, lineas: [linea('A', { kcal: 1 }), linea('B', null)] }).seSabe, false);
});

test('redondea, que es una estimación', () => {
    assert.deepEqual([kcalTexto(766.3), kcalTexto(4), gramosTexto(33.4), gramosTexto(4.26), gramosTexto(0)], ['770 kcal', '0 kcal', '33 g', '4,3 g', '0 g']);
});
