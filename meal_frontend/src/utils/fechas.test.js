import { test } from 'node:test';
import assert from 'node:assert/strict';
import { diaCorto, diasDeLaSemana, haceCuanto, iso, lunesDe, rango } from './fechas.js';

test('la semana empieza en lunes, también en domingo', () => {
    assert.equal(iso(lunesDe(new Date(2027, 0, 3, 0, 30))), '2026-12-28');
    const dias = diasDeLaSemana(lunesDe(new Date(2026, 11, 28)));
    assert.deepEqual([iso(dias[0]), iso(dias[6])], ['2026-12-28', '2027-01-03']);
    assert.equal(dias.map(diaCorto).join(' '), 'lun mar mié jue vie sáb dom');
});

test('el rango solo repite el mes si cambia', () => {
    assert.equal(rango('2026-12-28', '2027-01-03'), '28 dic – 3 ene');
    assert.equal(rango('2027-01-04', '2027-01-10'), '4 – 10 ene');
});

test('hace cuánto', () => {
    const hoy = new Date(2026, 11, 29);
    const esperado = {
        '2026-12-29': 'hoy', '2026-12-28': 'ayer', '2026-12-26': 'hace 3 días', '2026-12-20': 'hace una semana',
        '2026-12-08': 'hace 3 semanas', '2026-11-20': 'hace un mes', '2026-06-01': 'hace 6 meses',
        '2024-01-01': 'hace más de un año', '2026-12-31': '', '': '',
    };
    for (const [fecha, texto] of Object.entries(esperado)) assert.equal(haceCuanto(fecha, hoy), texto, fecha);
});
