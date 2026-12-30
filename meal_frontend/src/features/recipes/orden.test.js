import { test } from 'node:test';
import assert from 'node:assert/strict';
import { encaja, ordenarParaFranja } from './orden.js';

const receta = (id, name, extra = {}) => ({ id, name, ingredients: [], ...extra });

test('para cada comida se ofrece primero lo habitual a esa hora', () => {
    const recetas = [receta(1, 'Tostadas'), receta(2, 'Lentejas'), receta(3, 'Nueva'), receta(4, 'Tortilla')];
    const historial = {
        1: { slots: { BREAKFAST: 5 }, last: '2026-12-01' },
        2: { slots: { LUNCH: 2 }, last: '2026-12-01' },
        4: { slots: { DINNER: 2 }, last: '2026-12-10' },
    };
    const orden = (franja, estaSemana = new Set()) =>
        ordenarParaFranja(recetas, { franja, historial, estaSemana }).map(r => r.id);

    assert.deepEqual(orden('BREAKFAST'), [1, 3, 2, 4]);
    assert.deepEqual(orden('DINNER'), [4, 3, 2, 1]);
    assert.deepEqual(orden('LUNCH'), [2, 3, 4, 1]);
    // Lo que ya está esta semana va después, pero antes que un desayuno.
    assert.deepEqual(orden('DINNER', new Set([4])), [3, 2, 4, 1]);
});

test('lo que ya está esta semana baja, salvo en el desayuno', () => {
    const recetas = [receta(1, 'A'), receta(2, 'B')];
    const con = (franja) => ordenarParaFranja(recetas, { franja, historial: {}, estaSemana: new Set([1]) }).map(r => r.id);
    assert.deepEqual(con('DINNER'), [2, 1]);
    assert.deepEqual(con('BREAKFAST'), [1, 2]);
});

test('a igualdad, favoritas primero y luego lo que hace más que no se come', () => {
    const recetas = [receta(1, 'A'), receta(2, 'B'), receta(3, 'C', { is_favorite: true })];
    const historial = {
        1: { slots: { LUNCH: 1 }, last: '2026-12-20' },
        2: { slots: { LUNCH: 1 }, last: '2026-11-01' },
        3: { slots: { LUNCH: 1 }, last: '2026-12-28' },
    };
    assert.deepEqual(
        ordenarParaFranja(recetas, { franja: 'LUNCH', historial, estaSemana: new Set() }).map(r => r.id), [3, 2, 1]);
});

test('lo que se puede hacer con lo que hay en casa va antes', () => {
    const recetas = [receta(1, 'A'), receta(2, 'B'), receta(3, 'C'), receta(4, 'D', { is_favorite: true })];
    const sugerencias = {
        1: { missing: ['x'], soon: ['y'] }, 2: { missing: [], soon: [] }, 3: { missing: [], soon: ['y'] },
    };
    assert.deepEqual(
        ordenarParaFranja(recetas, { franja: 'DINNER', historial: {}, estaSemana: new Set(), sugerencias }).map(r => r.id),
        [3, 2, 4, 1]);
});

test('se busca por nombre o ingrediente, sin acentos', () => {
    const crema = receta(1, 'Crema de calabacín', { ingredients: [{ ingredient_name: 'Puré de patata' }] });
    for (const q of ['CALABACIN', 'pure', '  ', 'calabacín']) assert.ok(encaja(crema, q), q);
    assert.ok(!encaja(crema, 'pollo'));
});
