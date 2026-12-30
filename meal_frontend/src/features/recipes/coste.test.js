import { test } from 'node:test';
import assert from 'node:assert/strict';
import { costeDelPlato, porPersona, sumarCoste } from './coste.js';

const sinDuros = (texto) => texto.replace(/\u00a0/g, ' ');
const linea = (coste, actualizado_en = '2026-08-12') => ({ coste, producto: coste == null ? null : { actualizado_en } });

test('avisa de que falta algún precio, y sin saberlo no dice nada', () => {
    assert.equal(sinDuros(porPersona({ por_persona: 1.7, sin_precio: [], kcal: 638 })), '1,70 € · 640 kcal/persona');
    assert.equal(sinDuros(porPersona({ por_persona: 1.7, sin_precio: ['Pesto'], kcal: null })), 'desde 1,70 €/persona');
    assert.equal(porPersona({ por_persona: null, sin_precio: ['Pesto'], kcal: null }), '');
    assert.equal(porPersona(undefined), '');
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
