import { PRINCIPALES } from '../../utils/franjas.js';

/** Para comparar y buscar: sin mayúsculas ni acentos. */
export const liso = (texto) => (texto ?? '').toLowerCase().normalize('NFD').replace(/\p{M}/gu, '');

/** ¿Lo buscado aparece en el nombre o en algún ingrediente? */
export const encaja = (receta, busqueda) => {
    const q = liso(busqueda.trim());
    return !q || liso(receta.name).includes(q) || receta.ingredients.some(i => liso(i.ingredient_name).includes(q));
};

/**
 * Lo que desentona una receta en una comida del día: 0 encaja, 1 no se sabe y 2
 * es que siempre se ha tomado en otro momento. Para comer y cenar vale casi todo;
 * para desayunar hay que haberlo desayunado antes.
 */
const desentona = (usos, franja) => {
    const sinUsar = !usos || Object.keys(usos).length === 0;
    if (PRINCIPALES.includes(franja)) return sinUsar || PRINCIPALES.some(f => usos[f]) ? 0 : 2;
    if (sinUsar) return 1;
    return usos[franja] ? 0 : 2;
};

/** Antes lo que ya se puede hacer, y antes aún si gasta algo que corre prisa. */
const segunElAlmacen = (info) => {
    const seTiene = info?.missing.length === 0;
    return [seTiene ? 0 : 1, seTiene && info.soon.length ? 0 : 1];
};

/**
 * Las recetas en el orden en que conviene ofrecerlas para una comida: lo que pega
 * a esa hora, lo que aún no está esta semana, lo que se puede hacer con lo que hay
 * en casa, lo más habitual, las favoritas y lo que hace más que no se come.
 */
export const ordenarParaFranja = (recetas, { franja, historial, estaSemana, sugerencias = {} }) => {
    const puntos = (receta) => {
        const { slots, last } = historial[receta.id] ?? {};
        return [
            desentona(slots, franja),
            // El desayuno se repite; repetir la cena, no tanto.
            franja !== 'BREAKFAST' && estaSemana.has(receta.id) ? 1 : 0,
            ...segunElAlmacen(sugerencias[receta.id]),
            slots?.[franja] ? 0 : 1,
            receta.is_favorite ? 0 : 1,
            last ?? '',
        ];
    };
    return recetas
        .map(receta => ({ receta, p: puntos(receta) }))
        .sort((a, b) => {
            for (let i = 0; i < a.p.length; i++) {
                if (a.p[i] !== b.p[i]) return a.p[i] < b.p[i] ? -1 : 1;
            }
            return a.receta.name.localeCompare(b.receta.name, 'es');
        })
        .map(({ receta }) => receta);
};
