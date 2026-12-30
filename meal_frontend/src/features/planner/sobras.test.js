import { test } from 'node:test';
import assert from 'node:assert/strict';
import { iso } from '../../utils/fechas.js';
import { delDia, diasParaSobras, diasSinHueco, notaDeTanda, posiblesSobras } from './sobras.js';

const plan = (id, date, meal_slot, extra) => ({
    id, date, meal_slot, meal: 1, cooked: null, is_eating_out: false, leftover_from: null, leftovers: [], cook_servings: 2, ...extra,
});

test('dice de qué día son las sobras o para cuántos se cocina', () => {
    assert.equal(notaDeTanda(plan(1, '2026-12-30', 'LUNCH')), '');
    assert.equal(notaDeTanda(plan(1, '2026-12-30', 'LUNCH', { leftover_from: { date: '2026-12-28' } })), 'sobras del lunes');
    assert.equal(notaDeTanda(plan(1, '2026-12-28', 'LUNCH', { leftovers: [{}], cook_servings: 4 })), 'se cocina para 4');
    assert.equal(notaDeTanda(plan(1, '2026-12-28', 'LUNCH', { leftovers: [{}], cook_servings: 4, cooked: true })), 'dejó sobras');
    assert.equal(delDia('2026-12-30', '2026-12-30'), 'del mismo día');
    assert.equal(delDia('2026-12-20', '2026-12-30'), 'del 20 dic');
});

test('ofrece lo cocinado en los tres días de antes, lo último primero', () => {
    const planes = [
        plan(1, '2026-12-26', 'LUNCH'),                                          // Demasiado viejo
        plan(2, '2026-12-27', 'LUNCH'),
        plan(3, '2026-12-29', 'DINNER'),
        plan(4, '2026-12-29', 'LUNCH', { is_eating_out: true }),
        plan(5, '2026-12-28', 'LUNCH', { leftover_from: { date: '2026-12-27' } }),
        plan(6, '2026-12-28', 'DINNER', { cooked: false }),
        plan(7, '2026-12-30', 'LUNCH'),                                          // El propio hueco
        plan(8, '2026-12-30', 'DINNER'),                                         // Después
        plan(9, '2026-12-29', 'SNACK'),
        plan(10, '2026-12-28', 'LUNCH', { leftovers: [{ date: '2026-12-30', meal_slot: 'LUNCH' }] }),   // Ya están
    ];
    assert.deepEqual(posiblesSobras(planes, '2026-12-30', 'LUNCH').map(p => p.id), [3, 2]);
    assert.deepEqual(posiblesSobras(planes, '2026-12-30', 'LUNCH', 3).map(p => p.id), [2]);
    assert.deepEqual(posiblesSobras(planes, '2026-12-30', 'DINNER').map(p => p.id), [7, 3, 10, 2]);
});

test('para desayunar, sobras del bizcocho y no del café', () => {
    const planes = [plan(1, '2026-12-29', 'SNACK'), plan(2, '2026-12-29', 'BREAKFAST', { meal: null }), plan(3, '2026-12-29', 'LUNCH')];
    assert.deepEqual(posiblesSobras(planes, '2026-12-30', 'BREAKFAST').map(p => p.id), [1]);
});

test('los días para las sobras empiezan hoy o el día que se cocina', () => {
    const hoy = new Date(2026, 11, 30);
    const dias = diasParaSobras(plan(1, '2027-01-02', 'LUNCH'), hoy).map(iso);
    assert.deepEqual([dias[0], dias[6]], ['2027-01-02', '2027-01-08']);
    assert.equal(iso(diasParaSobras(plan(1, '2026-12-28', 'LUNCH'), hoy)[0]), '2026-12-30');
});

test('no se ponen antes de cocinarlo ni donde ya hay comida', () => {
    const cocido = plan(1, '2027-01-02', 'LUNCH');
    const dias = diasParaSobras(cocido, new Date(2026, 11, 30));
    const planes = [cocido, plan(2, '2027-01-04', 'LUNCH'), plan(3, '2027-01-05', 'DINNER')];
    assert.deepEqual([...diasSinHueco(cocido, 'LUNCH', dias, planes)], ['2027-01-02', '2027-01-04']);
    assert.deepEqual([...diasSinHueco(cocido, 'DINNER', dias, planes)], ['2027-01-05']);
});
