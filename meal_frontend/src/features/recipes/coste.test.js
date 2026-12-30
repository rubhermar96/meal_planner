import { test } from 'node:test';
import assert from 'node:assert/strict';
import { costeDelPlato, costePorPersona, masBaratas, sumarCoste } from './coste.js';

const sinDuros = (texto) => texto.replace(/\u00a0/g, ' ');
const linea = (coste, actualizado_en = '2026-08-12') => ({ coste, producto: coste == null ? null : { actualizado_en } });

test('avisa de que falta algún precio, y sin saberlo no dice nada', () => {
    assert.equal(sinDuros(costePorPersona({ por_persona: 1.7, sin_precio: [] })), '1,70 €/persona');
    assert.equal(sinDuros(costePorPersona({ por_persona: 1.7, sin_precio: ['Pesto'] })), 'desde 1,70 €/persona');
    assert.equal(costePorPersona({ por_persona: null, sin_precio: ['Pesto'] }), '');
    assert.equal(costePorPersona(undefined), '');
    assert.equal(sinDuros(costeDelPlato({ por_persona: 1.7, sin_precio: [] }, 3)), 'unos 5,10 €');
});

test('el desglose se ajusta a las personas', () => {
    const { total, porPersona, completo, lineas } = sumarCoste({ raciones: 2, lineas: [linea(1), linea(3)] }, 6);
    assert.deepEqual([total, porPersona, completo, lineas[1].coste], [12, 2, true, 9]);
});

test('con la mitad de los precios sin saber no se da una cifra', () => {
    assert.equal(sumarCoste({ raciones: 2, lineas: [linea(1), linea(null)] }, 2).seSabe, false);
    const casi = sumarCoste({ raciones: 2, lineas: [linea(1), linea(1, '2026-01-01'), linea(null)] }, 2);
    assert.deepEqual([casi.seSabe, casi.completo, casi.preciosDel], [true, false, '2026-01-01']);
});

test('las más baratas primero, y al final las que no se saben', () => {
    const recetas = [['a', 1], ['b', 2], ['c', 3], ['d', 4]].map(([name, id]) => ({ name, id }));
    const costes = { 1: { por_persona: 3, sin_precio: [] }, 2: { por_persona: 0.5, sin_precio: ['X'] }, 4: { por_persona: 1, sin_precio: [] } };
    assert.equal(masBaratas(recetas, costes).map(r => r.name).join(''), 'dabc');
});
