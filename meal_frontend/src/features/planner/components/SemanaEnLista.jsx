import { useState } from 'react';
import { ChevronDownIcon, PlusIcon } from '@heroicons/react/24/outline';
import { FRANJAS, franja } from '../../../utils/franjas';
import { diaCorto, diaLargo, iso } from '../../../utils/fechas';
import { nombreDelPlan } from '../hooks/useMenu';
import { notaDeTanda } from '../sobras';
import { Hecho } from './Hecho';

/**
 * La semana en el móvil: los siete días seguidos.
 *
 * Cada día enseña solo lo que tiene. Los huecos vacíos ocupaban media pantalla y
 * no dejaban ver más que un día a la vez. Se empieza por hoy: lo que ya ha pasado
 * está a un toque.
 */
export const SemanaEnLista = ({ dias, planes, personasHabituales, onAbrir, onAnyadir }) => {
    const hoy = iso(new Date());
    const [verPasados, setVerPasados] = useState(false);
    const quedan = dias.filter(dia => iso(dia) >= hoy);
    // Solo en la semana de hoy: una pasada se abre para verla entera.
    const pasados = quedan.length > 0 && !verPasados ? dias.length - quedan.length : 0;

    const lista = (pasados ? quedan : dias).map(dia => {
        const fecha = iso(dia);
        const esHoy = fecha === hoy;
        const suyos = FRANJAS.flatMap(f => planes.filter(p => p.date === fecha && p.meal_slot === f.clave));

        return (
            <section key={fecha} aria-label={diaLargo(dia)} className="flex border-t py-1.5">
                <div className="w-[42px] shrink-0 pt-[5px]">
                    <p className={`text-[13px] leading-4 ${esHoy ? 'text-acento' : 'text-apagado'}`}>
                        {esHoy ? 'Hoy' : diaCorto(dia)}
                    </p>
                    <p className={`text-[19px] leading-[23px] font-semibold tabular-nums ${esHoy ? 'text-acento' : ''}`}>
                        {dia.getDate()}
                    </p>
                </div>

                <div className="min-w-0 flex-1">
                    {suyos.map(plan => (
                        <button
                            key={plan.id}
                            type="button"
                            onClick={() => onAbrir(plan)}
                            className="flex min-h-11 w-full items-center py-1 text-left"
                        >
                            <span className="w-[74px] shrink-0 text-sm text-apagado">{franja(plan.meal_slot).nombre}</span>
                            <span className={`min-w-0 flex-1 break-words ${plan.cooked ? 'text-apagado' : 'font-medium'}`}>
                                {nombreDelPlan(plan)}
                                {plan.cooked && <Hecho />}
                                {notaDeTanda(plan) && <span className="nota block font-normal">{notaDeTanda(plan)}</span>}
                            </span>
                            {plan.meal && plan.target_servings !== personasHabituales && (
                                <span className="pl-1.5 text-[13px] whitespace-nowrap text-apagado">
                                    {plan.target_servings} pers.
                                </span>
                            )}
                        </button>
                    ))}
                    {suyos.length === 0 && (
                        <button type="button" onClick={() => onAnyadir(dia)} className="min-h-11 w-full text-left text-apagado">
                            Sin planificar
                        </button>
                    )}
                </div>

                <button
                    type="button"
                    onClick={() => onAnyadir(dia)}
                    aria-label={`Añadir al ${diaLargo(dia)}`}
                    className="boton-icono -mr-2.5 text-apagado"
                >
                    <PlusIcon className="size-5" />
                </button>
            </section>
        );
    });

    return (
        <>
            {pasados > 0 && (
                <button type="button" onClick={() => setVerPasados(true)} className="flex min-h-11 w-full items-center gap-1.5 border-t text-left text-[15px] text-apagado">
                    {pasados === 1 ? 'Ver ayer' : 'Ver los días anteriores'}
                    <ChevronDownIcon className="size-4" />
                </button>
            )}
            {lista}
        </>
    );
};
