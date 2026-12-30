import { addDays, differenceInCalendarDays, parseISO } from 'date-fns';
import { diaLargo, diaYMes, iso } from '../../utils/fechas.js';
import { FRANJAS, PRINCIPALES } from '../../utils/franjas.js';

/** Hasta cuántos días después se ofrecen unas sobras: lo que aguantan en la nevera. */
const DIAS_EN_LA_NEVERA = 3;

const orden = (slot) => FRANJAS.findIndex(f => f.clave === slot);

/** ¿Este momento es posterior al de ese plato? */
const esDespues = (fecha, slot, plato) =>
    fecha > plato.date || (fecha === plato.date && orden(slot) > orden(plato.meal_slot));

/** "del lunes", "del mismo día" o "del 28 dic", visto desde otra fecha. */
export const delDia = (fecha, desde) => {
    const dias = Math.abs(differenceInCalendarDays(parseISO(fecha), parseISO(desde)));
    return dias === 0 ? 'del mismo día' : dias < 7 ? `del ${diaLargo(parseISO(fecha))}` : `del ${diaYMes(fecha)}`;
};

/** Lo que se lee debajo de un plato en la semana, si se cocina para más de un día. */
export const notaDeTanda = (plan) => {
    if (plan.leftover_from) return `sobras ${delDia(plan.leftover_from.date, plan.date)}`;
    if (!plan.leftovers?.length) return '';
    // Hecho ya, lo que cuenta es que sobró: puede que no se cocinara de más.
    return plan.cooked ? 'dejó sobras' : `se cocina para ${plan.cook_servings}`;
};

/**
 * De qué se podrían comer las sobras en un hueco: lo cocinado en los días de antes,
 * lo más reciente primero. A comer y a cenar, sobras de comidas y cenas; a desayunar
 * y entre horas, del bizcocho, no de un café con leche.
 */
export const posiblesSobras = (planes, fecha, slot, excepto) => {
    const principal = PRINCIPALES.includes(slot);
    const desde = iso(addDays(parseISO(fecha), -DIAS_EN_LA_NEVERA));
    return planes
        .filter(p => p.id !== excepto && !p.is_eating_out && !p.leftover_from && p.cooked !== false
            && PRINCIPALES.includes(p.meal_slot) === principal && (principal || p.meal)
            && p.date >= desde && esDespues(fecha, slot, p)
            && !p.leftovers.some(s => s.date === fecha && s.meal_slot === slot))
        .sort((a, b) => b.date.localeCompare(a.date) || orden(b.meal_slot) - orden(a.meal_slot));
};

/** Los siete días en los que se pueden poner las sobras de un plato. */
export const diasParaSobras = (plan, hoy = new Date()) => {
    const primero = plan.date > iso(hoy) ? parseISO(plan.date) : parseISO(iso(hoy));
    return Array.from({ length: 7 }, (_, i) => addDays(primero, i));
};

/** Los que no valen: antes de cocinarlo, o con esa comida ya puesta. */
export const diasSinHueco = (plan, slot, dias, planes) => new Set(dias.map(iso).filter(fecha =>
    !esDespues(fecha, slot, plan) || planes.some(p => p.date === fecha && p.meal_slot === slot)));
