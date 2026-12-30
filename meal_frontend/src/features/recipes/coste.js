import { euros } from '../shopping_list/resumen.js';

/** "1,70 €/persona", o "desde 1,70 €/persona" si falta algún precio. Vacío si no se sabe. */
export const costePorPersona = (info) => info?.por_persona == null ? ''
    : `${info.sin_precio.length ? 'desde ' : ''}${euros(info.por_persona)}/persona`;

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

/** De la más barata a la más cara. Las que tienen precios sin saber van detrás. */
export const masBaratas = (recetas, costes) => {
    const puesto = ({ id }) => {
        const info = costes[id];
        return info?.por_persona == null ? [2, 0] : [info.sin_precio.length ? 1 : 0, info.por_persona];
    };
    return recetas
        .map(receta => ({ receta, p: puesto(receta) }))
        .sort((a, b) => a.p[0] - b.p[0] || a.p[1] - b.p[1] || a.receta.name.localeCompare(b.receta.name, 'es'))
        .map(({ receta }) => receta);
};
