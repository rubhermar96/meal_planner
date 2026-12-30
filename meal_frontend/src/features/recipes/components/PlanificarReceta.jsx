import { useCallback, useEffect, useState } from 'react';
import api, { pedirTodo } from '../../../api/axios';
import { NavegarSemana } from '../../../components/NavegarSemana';
import { Segmentos } from '../../../components/Segmentos';
import { useSemana } from '../../../hooks/useSemana';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';
import { iso } from '../../../utils/fechas';
import { FRANJAS } from '../../../utils/franjas';
import { useAuth } from '../../auth/hooks/useAuth';
import { ElegirDia } from '../../planner/components/ElegirDia';
import { momento } from '../../planner/hooks/useMenu';

/** Poner una receta en un día libre de la semana. Los ocupados y los pasados salen tachados. */
export const PlanificarReceta = ({ receta, personas, franja, onFranja, onAnyadida }) => {
    const { activeGroup } = useAuth();
    const { dias, inicio, fin, rango } = useSemana();
    const toast = useToast();
    const [planes, setPlanes] = useState([]);
    const grupoId = activeGroup?.id;

    const cargar = useCallback(async () => {
        if (!grupoId) return;
        try {
            setPlanes(await pedirTodo('plans/', { group: grupoId, start_date: inicio, end_date: fin }));
        } catch {
            // Sin saber qué está ocupado se puede añadir igual: habrá dos platos.
        }
    }, [grupoId, inicio, fin]);

    useEffect(() => {
        let vigente = true;
        (async () => { if (vigente) await cargar(); })();
        return () => { vigente = false; };
    }, [cargar]);

    if (!grupoId) return null;

    const anyadir = async (fecha, dia) => {
        try {
            const { data } = await api.post('plans/', {
                group: grupoId, date: fecha, meal_slot: franja, meal: receta.id, target_servings: personas,
            });
            setPlanes(previos => [...previos, data]);
            toast.hecho(`${receta.name} · ${momento(dia, franja)}`, async () => {
                await api.delete(`plans/${data.id}/`);
                await cargar();
            });
            onAnyadida?.();
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se ha podido añadir'));
        }
    };

    const hoy = iso(new Date());
    const ocupados = new Set([
        ...planes.filter(p => p.meal_slot === franja).map(p => p.date),
        ...dias.map(iso).filter(fecha => fecha < hoy),
    ]);

    return (
        <>
            <div className="mb-1 flex min-h-11 items-center">
                <p className="flex-1">{rango}</p>
                <div className="-mr-2.5 flex items-center"><NavegarSemana /></div>
            </div>
            <Segmentos etiqueta="Comida del día" opciones={FRANJAS} valor={franja} onCambiar={onFranja} />
            <ElegirDia dias={dias} ocupados={ocupados} verbo="Añadir al" onElegir={anyadir} />
        </>
    );
};
