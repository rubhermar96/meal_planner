import { cantidadTexto } from '../../utils/cantidades.js';

const formato = new Intl.NumberFormat('es-ES', { style: 'currency', currency: 'EUR' });
export const euros = (n) => formato.format(n);

const sinCentimos = new Intl.NumberFormat('es-ES', { style: 'currency', currency: 'EUR', maximumFractionDigits: 0 });
/** Un presupuesto redondo se lee mejor sin decimales: "80 €". */
const redondo = (n) => (Number.isInteger(n) ? sinCentimos.format(n) : euros(n));

/** "43,20 €" -> 43.2. Null si no es una cantidad. */
export const leerEuros = (texto) => {
    const m = texto.trim().match(/^(\d{1,5})(?:[.,](\d{1,2}))?\s*(?:€|euros?)?$/i);
    return m ? Number(`${m[1]}.${m[2] ?? 0}`) : null;
};

const CANTIDAD = '\\d+(?:[.,]\\d+)?\\s*(?:€|euros?)?';
const DELANTE = new RegExp(`^(${CANTIDAD})(?:\\s+(?:de |en )?(.*))?$`, 'i');
const DETRAS = new RegExp(`^(.*\\S)\\s+(${CANTIDAD})$`, 'i');
const esPrecio = (texto) => /[.,€]|euro/i.test(texto);

/** "12,50 frutería" o "frutería 12,50" -> { amount: 12.5, concepto: 'Frutería' }. */
export const leerGasto = (texto) => {
    const limpio = texto.trim();
    const [, antes, despues = ''] = limpio.match(DELANTE) ?? [];
    const [, nombre, final] = limpio.match(DETRAS) ?? [];
    // En "2 barras de pan 1,20" el precio es el del final.
    const [cantidad, concepto] = !antes || (final && esPrecio(final) && !esPrecio(antes)) ? [final, nombre] : [antes, despues];
    const amount = cantidad && leerEuros(cantidad);
    return amount ? { amount, concepto: concepto.charAt(0).toUpperCase() + concepto.slice(1, 100) } : null;
};

/** Cómo va el gasto respecto al presupuesto, o null si no hay. */
export const saldo = (total, presupuesto) => {
    if (!presupuesto) return null;
    // En céntimos: 80 − 79,9 no son 0,0999999.
    const queda = Math.round((presupuesto - total) * 100) / 100;
    return {
        pasado: queda < 0,
        texto: queda < 0 ? `${euros(-queda)} por encima de ${redondo(presupuesto)}` : `quedan ${euros(queda)} de ${redondo(presupuesto)}`,
    };
};

/** "300 g y 2 cucharadas" */
export const necesita = (item) =>
    [cantidadTexto(item.quantity, item.unit), item.extra_quantity].filter(Boolean).join(' y ');

/** Lo que se lee debajo del nombre: cuántos envases de qué, o la cantidad si no hay producto. */
export const detalleDeLinea = (item) => {
    if (!item.producto) return item.is_custom && item.unit === 'unidades' && item.quantity === 1 ? 'Añadido a mano' : necesita(item);
    const cuantos = item.paquetes > 1 ? `${item.paquetes} × ` : '';
    return `${cuantos}${item.producto.presentacion} · ${item.producto.nombre}`;
};

/**
 * Separa la lista en lo que falta, lo comprado y lo que ya hay en casa, y suma.
 *
 * `otros` es lo gastado que no sale en la lista (un ticket, la frutería). De una
 * semana `pasada` solo cuenta lo gastado: lo que quedó sin comprar, ahí se quedó.
 */
export const repartir = (items, { otros = 0, pasada = false } = {}) => {
    const enLista = items.filter(i => !i.at_home);
    const pendientes = enLista.filter(i => !i.is_purchased);
    const comprados = enLista.filter(i => i.is_purchased);
    const sumar = (lista, valor) => lista.reduce((suma, i) => suma + (valor(i) ?? 0), 0);
    // Lo recién tachado sin cobertura aún no tiene apuntado lo que se pagó.
    const gastado = otros + sumar(comprados, i => i.pagado ?? i.coste);
    const porComprar = pasada ? 0 : sumar(pendientes, i => i.coste);
    const conPrecio = enLista.filter(i => i.coste != null);
    // La fecha más antigua: un precio de hace meses no debe quedar tapado por otros de ayer.
    const fechas = conPrecio.map(i => i.producto?.actualizado_en).filter(Boolean).sort();
    return {
        enLista, pendientes, comprados, gastado, porComprar, pasada,
        enCasa: items.filter(i => i.at_home),
        total: gastado + porComprar,
        sinPrecio: enLista.length - conPrecio.length,
        preciosDel: fechas[0] ?? null,
    };
};
