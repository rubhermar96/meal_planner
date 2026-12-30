import { beforeEach, test } from 'node:test';
import assert from 'node:assert/strict';
import { aplicar, crearCola, esProvisional } from './cola.js';
import { borrarCopias, guardarCopia, leerCopia, ponerEnCopias } from './copias.js';

const memoria = () => {
    const datos = new Map();
    return {
        get length() { return datos.size; },
        key: (i) => [...datos.keys()][i] ?? null,
        getItem: (k) => datos.get(k) ?? null,
        setItem: (k, v) => datos.set(k, String(v)),
        removeItem: (k) => datos.delete(k),
    };
};
const sinRed = () => Object.assign(new Error('Network Error'), { request: {} });
const rechazo = (status) => Object.assign(new Error('no'), { response: { status } });

let storage;
let enviados;
let servidor;      // Qué hace el servidor con cada envío
const abrir = () => crearCola({
    storage, clave: 'c', enviar: async (a) => { enviados.push(a); return servidor(a); },
});

beforeEach(() => {
    storage = memoria();
    enviados = [];
    servidor = (a) => ({ id: a.tipo === 'crear' ? 77 : a.itemId });
});

test('sin cobertura se guarda en el móvil y sobrevive a cerrar la aplicación', async () => {
    servidor = () => { throw sinRed(); };
    const cola = abrir();
    cola.cambiar(1, { is_purchased: true });
    assert.equal(await cola.vaciar(), false);

    const otroDia = abrir();
    assert.deepEqual(otroDia.leer().map(a => [a.itemId, a.cambio]), [[1, { is_purchased: true }]]);
    servidor = () => ({ id: 1 });
    assert.equal(await otroDia.vaciar(), true);
    assert.deepEqual(otroDia.leer(), []);
    assert.equal(storage.length, 0);
});

test('tachar y destachar lo mismo se queda en lo último', async () => {
    const cola = abrir();
    cola.cambiar(1, { is_purchased: true });
    cola.cambiar(2, { is_purchased: true });
    cola.cambiar(1, { is_purchased: false });
    await cola.vaciar();
    assert.deepEqual(enviados.map(a => [a.itemId, a.cambio.is_purchased]), [[2, true], [1, false]]);
});

test('lo que cambia mientras se está mandando no se pierde', async () => {
    const cola = abrir();
    let seguir;
    servidor = () => new Promise(r => { seguir = () => r({ id: 1 }); });
    cola.cambiar(1, { is_purchased: true });
    const vaciando = cola.vaciar();
    await Promise.resolve();
    cola.cambiar(1, { is_purchased: false });
    seguir();
    await new Promise(r => setTimeout(r));
    seguir();
    await vaciando;
    assert.deepEqual(enviados.map(a => a.cambio.is_purchased), [true, false]);
    assert.deepEqual(cola.leer(), []);
});

test('lo añadido sin cobertura se puede tachar antes de que exista en el servidor', async () => {
    const cola = abrir();
    const id = cola.crear({ name: 'Hielo', quantity: 1, unit: 'unidades' });
    cola.cambiar(id, { is_purchased: true });
    assert.ok(esProvisional(id));
    assert.deepEqual(aplicar([], cola.leer()).map(i => [i.name, i.is_purchased]), [['Hielo', true]]);

    await cola.vaciar();
    assert.deepEqual(enviados.map(a => [a.tipo, a.itemId]), [['crear', id], ['cambiar', 77]]);
});

test('si se corta al guardarlo, se reintenta con el mismo identificador', async () => {
    const cola = abrir();
    cola.crear({ name: 'Hielo' });
    servidor = () => { throw sinRed(); };
    await cola.vaciar();
    servidor = () => ({ id: 77 });
    await cola.vaciar();
    assert.equal(enviados.length, 2);
    assert.equal(enviados[0].datos.client_id, enviados[1].datos.client_id);
});

test('lo que el servidor rechaza no atasca lo demás, y se avisa', async () => {
    const cola = abrir();
    const rechazadas = [];
    cola.escuchar({ alRechazar: (a) => rechazadas.push(a.itemId) });
    servidor = (a) => { if (a.itemId === 1) throw rechazo(404); return { id: a.itemId }; };
    cola.cambiar(1, { is_purchased: true });
    cola.cambiar(2, { is_purchased: true });
    assert.equal(await cola.vaciar(), true);
    assert.deepEqual(rechazadas, [1]);
    assert.deepEqual(cola.leer(), []);
});

test('un servidor caído no es un rechazo: se espera', async () => {
    const cola = abrir();
    for (const codigo of [500, 503, 429, 401]) {
        servidor = () => { throw rechazo(codigo); };
        cola.cambiar(1, { is_purchased: true });
        assert.equal(await cola.vaciar(), false, String(codigo));
        assert.equal(cola.leer().length, 1);
    }
});

test('lo pendiente se ve encima de la lista guardada', () => {
    const lista = [{ id: 1, name: 'Arroz', is_purchased: false }, { id: 2, name: 'Sal', is_purchased: false }];
    const cola = abrir();
    cola.cambiar(2, { is_purchased: true });
    cola.cambiar(99, { is_purchased: true });      // De otra semana
    assert.deepEqual(aplicar(lista, cola.leer()).map(i => i.is_purchased), [false, true]);
    assert.equal(lista[1].is_purchased, false);
});

test('se conservan las últimas listas y se borran al cerrar sesión', () => {
    let hora = 0;
    const ahora = Date.now;
    Date.now = () => ++hora;
    for (const inicio of ['s1', 's2', 's3', 's4', 's5']) guardarCopia(storage, 'yo', 8, inicio, { id: inicio });
    Date.now = ahora;
    assert.equal(leerCopia(storage, 'yo', 8, 's1'), null);
    assert.deepEqual(leerCopia(storage, 'yo', 8, 's5').lista, { id: 's5' });
    assert.equal(leerCopia(storage, 'otra', 8, 's5'), null);

    storage.setItem('compra_pendiente_yo', '[]');
    borrarCopias(storage);
    assert.equal(leerCopia(storage, 'yo', 8, 's5'), null);
    assert.equal(storage.getItem('compra_pendiente_yo'), '[]');
});

test('lo que se manda desde otra pantalla queda también en la copia', () => {
    guardarCopia(storage, 'yo', 8, 's1', { id: 5, items: [{ id: 1, is_purchased: false }] });
    guardarCopia(storage, 'otra', 8, 's1', { id: 5, items: [{ id: 1, is_purchased: false }] });
    ponerEnCopias(storage, 'yo', { id: 1, shopping_list: 5, is_purchased: true });
    ponerEnCopias(storage, 'yo', { id: 2, shopping_list: 5, is_purchased: false }, true);
    ponerEnCopias(storage, 'yo', { id: 3, shopping_list: 6 }, true);      // De otra semana
    assert.deepEqual(leerCopia(storage, 'yo', 8, 's1').lista.items.map(i => [i.id, i.is_purchased]), [[1, true], [2, false]]);
    assert.equal(leerCopia(storage, 'otra', 8, 's1').lista.items[0].is_purchased, false);
});
