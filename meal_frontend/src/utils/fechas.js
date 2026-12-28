import { addDays, differenceInCalendarDays, format, parseISO, startOfWeek } from 'date-fns';
import { es } from 'date-fns/locale';

/** Fecha en el formato de la API. Con la hora local: toISOString() daría el día anterior de madrugada. */
export const iso = (fecha) => format(fecha, 'yyyy-MM-dd');

export const lunesDe = (fecha) => startOfWeek(fecha, { weekStartsOn: 1 });

export const diasDeLaSemana = (lunes) => Array.from({ length: 7 }, (_, i) => addDays(lunes, i));

export const diaLargo = (fecha) => format(fecha, 'EEEE', { locale: es });
export const diaCorto = (fecha) => format(fecha, 'EEE', { locale: es });
export const diaYMes = (fecha) => format(typeof fecha === 'string' ? parseISO(fecha) : fecha, 'd MMM', { locale: es });

/** "28 dic – 3 ene", o "4 – 10 ene" si no cambia de mes. */
export const rango = (desde, hasta) => {
    const a = typeof desde === 'string' ? parseISO(desde) : desde;
    const b = typeof hasta === 'string' ? parseISO(hasta) : hasta;
    const mismoMes = a.getMonth() === b.getMonth() && a.getFullYear() === b.getFullYear();
    return `${mismoMes ? format(a, 'd') : diaYMes(a)} – ${diaYMes(b)}`;
};

/** "hoy", "ayer", "hace 3 días", "hace 2 semanas"... Vacío si no consta. */
export const haceCuanto = (fechaIso, hoy = new Date()) => {
    if (!fechaIso) return '';
    const dias = differenceInCalendarDays(hoy, parseISO(fechaIso));
    if (dias < 0) return '';
    if (dias === 0) return 'hoy';
    if (dias === 1) return 'ayer';
    if (dias < 7) return `hace ${dias} días`;
    if (dias < 14) return 'hace una semana';
    if (dias < 31) return `hace ${Math.floor(dias / 7)} semanas`;
    if (dias < 61) return 'hace un mes';
    if (dias < 365) return `hace ${Math.floor(dias / 30.5)} meses`;
    return 'hace más de un año';
};
