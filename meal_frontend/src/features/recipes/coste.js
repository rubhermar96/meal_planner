import { euros } from '../shopping_list/resumen.js';
import { kcalTexto } from './nutricion.js';

/**
 * Lo que cuesta y alimenta una ración, para las listas: "1,70 € · 640 kcal/persona".
 * Con "desde" si falta algún precio, y sin lo que no se sepa.
 */
export const porPersona = (info) => {
    const partes = [
        info?.por_persona != null && `${info.sin_precio.length ? 'desde ' : ''}${euros(info.por_persona)}`,
        info?.kcal != null && kcalTexto(info.kcal),
    ].filter(Boolean);
    return partes.length ? `${partes.join(' · ')}/persona` : '';
};

/** Lo que cuesta un plato para todos: "unos 3,40 €". */
export const costeDelPlato = (info, personas) => info?.por_persona == null ? ''
    : `${info.sin_precio.length ? 'desde' : 'unos'} ${euros(info.por_persona * personas)}`;

/** El desglose de una receta, para esas personas. */
export const sumarCoste = ({ lineas, raciones }, personas) => {
    const proporcion = personas / Math.max(raciones, 1);
    const suyas = lineas.map(l => ({ ...l, coste: l.coste == null ? null : l.coste * proporcion }));
    const conPrecio = suyas.filter(l => l.coste != null);
    const total = conPrecio.reduce((suma, l) => suma + l.coste, 0);
    const fechas = conPrecio.map(l => l.producto.actualizado_en).filter(Boolean).sort();
    return {
        lineas: suyas,
        total,
        porPersona: total / Math.max(personas, 1),
        completo: conPrecio.length === suyas.length,
        // Con la mitad o más sin saber, la cifra engaña más que ayuda (igual en coste.py).
        seSabe: (suyas.length - conPrecio.length) * 2 < suyas.length,
        preciosDel: fechas[0] ?? null,
    };
};
