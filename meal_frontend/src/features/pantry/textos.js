import { cantidadTexto, leerIngrediente } from '../../utils/cantidades.js';
import { haceCuanto } from '../../utils/fechas.js';

const enMinuscula = (texto) => texto.charAt(0).toLowerCase() + texto.slice(1);

/** "arroz, ajo y sal" */
export const enumerar = (nombres) => {
    const lista = nombres.map(enMinuscula);
    return lista.length < 2 ? lista.join('') : `${lista.slice(0, -1).join(', ')} y ${lista.at(-1)}`;
};

/**
 * Qué dice el almacén de una receta: "Lo tienes todo", "Falta pesto"...
 * Con más de dos cosas no se dice nada: es lo normal y solo sería ruido.
 */
export const loQueFalta = (info) => {
    if (!info) return '';
    const gasta = info.soon.length ? `gasta ${enumerar(info.soon)}` : '';
    const falta = info.missing.length === 0 ? 'lo tienes todo'
        : info.missing.length === 1 ? `falta ${enumerar(info.missing)}`
        : info.missing.length === 2 ? `faltan ${enumerar(info.missing)}`
        : '';
    return [falta, gasta].filter(Boolean).join(' · ');
};

/**
 * Las recetas que merece la pena proponer: a las que les faltan dos cosas como
 * mucho. Primero lo que evita tirar comida y luego lo que se puede hacer ya.
 */
export const proponer = (recetas, sugerencias, estaSemana = new Set()) => recetas
    .map(receta => ({ receta, info: sugerencias[receta.id] }))
    .filter(({ receta, info }) => info && info.missing.length <= 2 && !estaSemana.has(receta.id))
    .sort((a, b) => a.info.missing.length - b.info.missing.length
        || b.info.soon.length - a.info.soon.length
        || a.receta.name.localeCompare(b.receta.name, 'es'));

/** "700 g · comprado hace 3 días" */
export const detalleDeExistencia = (item, hoy = new Date()) => {
    const cuando = haceCuanto(item.bought_on, hoy);
    return [
        item.quantity == null ? '' : cantidadTexto(item.quantity, item.unit),
        cuando && `comprado ${cuando}`,
    ].filter(Boolean).join(' · ') || 'Hay';
};

/** "1,5 kg" -> { quantity: 1500... }. Null si no se entiende. */
export const leerCantidad = (texto) => {
    const escrito = texto.trim();
    // Un número suelto son unidades; "medio kilo" y "2 latas" también valen.
    const leido = leerIngrediente(/^[\d.,/½¼¾\s]+$/.test(escrito) ? `${escrito} unidades de x` : `${escrito} de x`);
    return leido && leido.name === 'X' && leido.quantity > 0 ? { quantity: leido.quantity, unit: leido.unit } : null;
};
