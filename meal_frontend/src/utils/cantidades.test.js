import { test } from 'node:test';
import assert from 'node:assert/strict';
import { cantidadTexto, escribirIngrediente, leerIngrediente, leerIngredientes } from './cantidades.js';

const casos = [
    ['400 g de garbanzos', 'Garbanzos', 400, 'gramos'],
    ['400g garbanzos', 'Garbanzos', 400, 'gramos'],
    ['1,5 kg de patatas', 'Patatas', 1.5, 'kilogramos'],
    ['0.5 l de leche', 'Leche', 0.5, 'litros'],
    ['2 huevos', 'Huevos', 2, 'unidades'],
    ['1/2 cebolla', 'Cebolla', 0.5, 'unidades'],
    ['1 1/2 tazas de harina', 'Harina', 1.5, 'taza'],
    ['½ limón', 'Limón', 0.5, 'unidades'],
    ['1½ limones', 'Limones', 1.5, 'unidades'],
    ['media cebolla', 'Cebolla', 0.5, 'unidades'],
    ['un pimiento rojo', 'Pimiento rojo', 1, 'unidades'],
    ['2 cucharadas de aceite de oliva', 'Aceite de oliva', 2, 'cucharada'],
    ['1 cdta. de comino', 'Comino', 1, 'cucharadita'],
    ['3 dientes de ajo', 'Ajo', 3, 'diente'],
    ['Sal', 'Sal', 0, 'al gusto'],
    ['sal al gusto', 'Sal', 0, 'al gusto'],
    ['- 200 g de arroz', 'Arroz', 200, 'gramos'],
    ['• Pimienta (al gusto)', 'Pimienta', 0, 'al gusto'],
    // Una unidad suelta es el nombre de algo, no una medida.
    ['2 latas', 'Latas', 2, 'unidades'],
    ['1 lata de atún', 'Atún', 1, 'lata'],
    // Empieza por letra de unidad pero no lo es.
    ['2 lechugas', 'Lechugas', 2, 'unidades'],
    ['100 g de dátiles', 'Dátiles', 100, 'gramos'],
    ['unas aceitunas', 'Unas aceitunas', 0, 'al gusto'],
];

for (const [texto, name, quantity, unit] of casos) {
    test(`lee "${texto}"`, () => assert.deepEqual(leerIngrediente(texto), { name, quantity, unit }));
}

test('lo que no nombra nada se ignora', () => {
    assert.deepEqual(leerIngredientes('\n  \n-\n200 g\n1/0\n400'), []);
});

test('escribir y volver a leer no cambia nada', () => {
    const ingredientes = [
        { name: 'Queso Grana Padano', quantity: 50, unit: 'gramos' },
        { name: 'Arroz', quantity: 1200, unit: 'gramos' },
        { name: 'Huevos', quantity: 2, unit: 'unidades' },
        { name: 'Aceite', quantity: 2, unit: 'cucharada' },
        { name: 'Ajo', quantity: 1, unit: 'diente' },
        { name: 'Sal', quantity: 0, unit: 'al gusto' },
        { name: 'Leche', quantity: 0.5, unit: 'litros' },
    ];
    for (const original of ingredientes) {
        const leido = leerIngrediente(escribirIngrediente(original));
        assert.equal(leido.name, original.name);
        // 1.200 gramos vuelven como 1,2 kg: es la misma cantidad.
        const factor = leido.unit === 'kilogramos' && original.unit === 'gramos' ? 1000 : 1;
        assert.equal(leido.quantity * factor, original.quantity);
        if (factor === 1) assert.equal(leido.unit, original.unit);
    }
});

test('las cantidades se leen bien', () => {
    assert.equal(cantidadTexto(1250, 'gramos'), '1,25 kg');
    assert.equal(cantidadTexto(300, 'gramos'), '300 g');
    assert.equal(cantidadTexto(1, 'unidades'), '1 unidad');
    assert.equal(cantidadTexto(2, 'cucharada'), '2 cucharadas');
    assert.equal(cantidadTexto(0.5, 'cucharadita'), '0,5 cucharadita');
    assert.equal(cantidadTexto(0, 'gramos'), 'al gusto');
});
