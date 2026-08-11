/**
 * Pasillos del supermercado.
 *
 * Espejo de recipes/categorias.py. El orden de esta lista es el que se usa para
 * recorrer la tienda, así que la lista de la compra se agrupa siguiéndolo.
 */
export const CATEGORIAS = [
    { value: 'VERDURA', label: 'Frutas y verduras', emoji: '🥬' },
    { value: 'PANADERIA', label: 'Panadería', emoji: '🥖' },
    { value: 'CARNE', label: 'Carnicería', emoji: '🥩' },
    { value: 'PESCADO', label: 'Pescadería', emoji: '🐟' },
    { value: 'LACTEOS', label: 'Lácteos y huevos', emoji: '🥛' },
    { value: 'DESPENSA', label: 'Despensa', emoji: '🥫' },
    { value: 'CONGELADOS', label: 'Congelados', emoji: '🧊' },
    { value: 'BEBIDAS', label: 'Bebidas', emoji: '🥤' },
    { value: 'OTROS', label: 'Otros', emoji: '🛒' },
];

const POR_CLAVE = Object.fromEntries(CATEGORIAS.map(c => [c.value, c]));

export const datosCategoria = (clave) => POR_CLAVE[clave] ?? POR_CLAVE.OTROS;

/**
 * Agrupa los productos por pasillo, en el orden en que se recorre la tienda.
 * Devuelve solo los pasillos que tienen algo.
 */
export const agruparPorCategoria = (items) => {
    const porCategoria = new Map();

    for (const item of items) {
        const clave = POR_CLAVE[item.category] ? item.category : 'OTROS';
        if (!porCategoria.has(clave)) porCategoria.set(clave, []);
        porCategoria.get(clave).push(item);
    }

    return CATEGORIAS
        .filter(c => porCategoria.has(c.value))
        .map(c => ({ ...c, items: porCategoria.get(c.value) }));
};
