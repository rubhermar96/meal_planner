import { useCallback, useEffect, useRef, useState } from 'react';
import api, { pedirTodo } from '../../../api/axios';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';
import { diaLargo } from '../../../utils/fechas';
import { franja } from '../../../utils/franjas';
import { enumerar } from '../../pantry/textos';
import { delDia } from '../sobras';

export const nombreDelPlan = (plan) => plan.meal_details?.name ?? plan.custom_name ?? 'Sin nombre';

/** "Comida del martes" */
export const momento = (dia, slot) => `${franja(slot).nombre} del ${diaLargo(dia)}`;

const loQueSeCome = (plan) => ({
    meal: plan.meal,
    custom_name: plan.custom_name,
    is_eating_out: plan.is_eating_out,
    // Si se cocinaba junto con otros días, para volver con ellos.
    batch: plan.batch,
});

/** Si se quita lo que se iba a cocinar, a quién le toca ahora. */
const yAhora = (plan) => (plan.leftovers.length ? `. Se cocinará ${delDia(plan.leftovers[0].date, plan.date).replace(/^del/, 'el')}` : '');

/**
 * El menú de una semana y todo lo que se puede hacer con él.
 *
 * Cada acción se puede deshacer: es más rápido que preguntar "¿seguro?" cada vez.
 * `version` cambia con el menú, para que la lista de la compra se ponga al día.
 */
export const useMenu = ({ grupoId, inicio, fin }) => {
    const toast = useToast();
    const [planes, setPlanes] = useState([]);
    const [estado, setEstado] = useState('cargando');   // 'cargando' | 'listo' | 'error'
    const [version, setVersion] = useState(0);
    // Si se cambia de semana deprisa, la respuesta que cuenta es la última pedida.
    const ultima = useRef(0);

    const cargar = useCallback(async () => {
        if (!grupoId) return;
        const peticion = ++ultima.current;
        try {
            const datos = await pedirTodo('plans/', { group: grupoId, start_date: inicio, end_date: fin });
            if (peticion !== ultima.current) return;
            setPlanes(datos);
            setEstado('listo');
        } catch (error) {
            if (peticion !== ultima.current) return;
            setEstado('error');
            toast.error(mensajeDeError(error, 'No se ha podido cargar el menú'));
        }
    }, [grupoId, inicio, fin, toast]);

    useEffect(() => {
        // La carga acaba guardando en el estado, que es justo lo que se espera.
        // eslint-disable-next-line react-hooks/set-state-in-effect
        setEstado('cargando');
        setPlanes([]);
        cargar();
    }, [cargar]);

    const actualizar = useCallback(async () => {
        await cargar();
        setVersion(v => v + 1);
    }, [cargar]);

    // Las personas se cambian a golpes de + y −: la pantalla responde al momento
    // y se guarda cuando se para, o antes si se hace otra cosa.
    const pendiente = useRef(null);
    const guardarPendiente = useCallback(async () => {
        if (!pendiente.current) return;
        const { id, personas, temporizador } = pendiente.current;
        pendiente.current = null;
        clearTimeout(temporizador);
        try {
            const { data } = await api.patch(`plans/${id}/`, { target_servings: personas });
            setVersion(v => v + 1);
            // Si hay sobras, cambia también para cuántos se cocina el otro día.
            if (data.batch && !pendiente.current) await cargar();
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se ha podido guardar'));
            cargar();
        }
    }, [cargar, toast]);
    // Al salir de la pantalla no se pierde lo último que se tocó.
    useEffect(() => () => { guardarPendiente(); }, [guardarPendiente]);

    /** Hace algo, refresca y avisa. `accion` devuelve [texto, deshacer]. */
    const hacer = useCallback(async (accion, siFalla) => {
        await guardarPendiente();
        try {
            const [texto, deshacer] = await accion();
            await actualizar();
            if (texto) toast.hecho(texto, deshacer && (async () => { await deshacer(); await actualizar(); }));
            return true;
        } catch (error) {
            toast.error(mensajeDeError(error, siFalla));
            return false;
        }
    }, [actualizar, guardarPendiente, toast]);

    const poner = (dia, fecha, slot, comida, personas) => hacer(async () => {
        const { data } = await api.post('plans/', {
            group: grupoId, date: fecha, meal_slot: slot, target_servings: personas, ...comida,
        });
        const que = data.leftover_from ? `Sobras de ${nombreDelPlan(data)}` : nombreDelPlan(data);
        return [`${que} · ${momento(dia, slot)}`, () => api.delete(`plans/${data.id}/`)];
    }, 'No se ha podido añadir');

    const cambiar = (plan, comida) => hacer(async () => {
        const vacio = { meal: null, custom_name: null, is_eating_out: false };
        const { data } = await api.patch(`plans/${plan.id}/`, { ...vacio, ...comida });
        return [`${nombreDelPlan(data)} en lugar de ${nombreDelPlan(plan)}${yAhora(plan)}`,
            () => api.patch(`plans/${plan.id}/`, loQueSeCome(plan))];
    }, 'No se ha podido cambiar');

    const quitar = (plan) => hacer(async () => {
        await api.delete(`plans/${plan.id}/`);
        return [`${nombreDelPlan(plan)} quitado${yAhora(plan)}`, () => api.post('plans/', {
            group: plan.group, date: plan.date, meal_slot: plan.meal_slot,
            target_servings: plan.target_servings, ...loQueSeCome(plan),
        })];
    }, 'No se ha podido quitar');

    /** Deja de ser sobras: se compra y se cocina ese día. */
    const cocinarAparte = (plan) => hacer(async () => {
        await api.patch(`plans/${plan.id}/`, { batch: null });
        return [`${nombreDelPlan(plan)}: se cocina ese día`, () => api.patch(`plans/${plan.id}/`, { batch: plan.batch })];
    }, 'No se ha podido cambiar');

    const mover = (plan, dia, fecha, slot) => hacer(async () => {
        const { data } = await api.post(`plans/${plan.id}/move/`, { date: fecha, meal_slot: slot });
        const cambio = data.intercambiado_con.length ? `, a cambio de ${data.intercambiado_con.join(' y ')}` : '';
        // Volver a moverlo deshace también el intercambio.
        return [`${nombreDelPlan(plan)} · ${momento(dia, slot)}${cambio}`,
            () => api.post(`plans/${plan.id}/move/`, { date: plan.date, meal_slot: plan.meal_slot })];
    }, 'No se ha podido mover');

    /** Hecho (descuenta del almacén), no hecho (lo devuelve) o pendiente: true, false o null. */
    const cocinar = (plan, hecho) => hacer(async () => {
        const { data } = await api.post(`plans/${plan.id}/cook/`, { cooked: hecho });
        const gastado = data.consumed.map(g => g.name);
        return [
            !hecho ? `${nombreDelPlan(plan)}: no se hizo`
                : gastado.length ? `Gastado del almacén: ${enumerar(gastado)}` : `${nombreDelPlan(plan)}, hecho`,
            () => api.post(`plans/${plan.id}/cook/`, { cooked: plan.cooked }),
        ];
    }, 'No se ha podido guardar');

    const enBloque = (ids) => ids.length > 0 && (() => api.post('plans/undo/', { ids }));

    const repetir = (plan) => hacer(async () => {
        const { data } = await api.post(`plans/${plan.id}/repeat/`);
        const dias = data.creados === 1 ? '1 día más' : `${data.creados} días más`;
        return [data.creados ? `${nombreDelPlan(plan)} en ${dias}` : 'No quedan días libres', enBloque(data.ids)];
    }, 'No se ha podido repetir');

    const completar = () => hacer(async () => {
        const { data } = await api.post('plans/fill_week/', { group: grupoId, start_date: inicio });
        if (!data.creados) return ['Aún no hay recetas de comida o cena con las que completar.'];
        return [data.creados === 1 ? '1 plato añadido' : `${data.creados} platos añadidos`, enBloque(data.ids)];
    }, 'No se ha podido completar la semana');

    const copiarSemana = (desde) => hacer(async () => {
        const { data } = await api.post('plans/copy_week/', {
            group: grupoId, source_start: desde, target_start: inicio,
        });
        if (!data.copiados) return ['La semana anterior está vacía.'];
        return [data.copiados === 1 ? '1 plato copiado' : `${data.copiados} platos copiados`, enBloque(data.ids)];
    }, 'No se ha podido copiar la semana');

    const cambiarPersonas = (plan, personas) => {
        setPlanes(previos => previos.map(p => (p.id === plan.id ? { ...p, target_servings: personas } : p)));
        if (pendiente.current?.id !== plan.id) guardarPendiente();
        clearTimeout(pendiente.current?.temporizador);
        pendiente.current = { id: plan.id, personas, temporizador: setTimeout(guardarPendiente, 500) };
    };

    return {
        planes, estado, version, cargar,
        poner, cambiar, quitar, mover, cocinarAparte, cocinar, repetir, completar, copiarSemana, cambiarPersonas,
    };
};
