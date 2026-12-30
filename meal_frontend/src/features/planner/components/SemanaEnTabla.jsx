import { PlusIcon } from '@heroicons/react/24/outline';
import { FRANJAS } from '../../../utils/franjas';
import { diaCorto, diaLargo, iso } from '../../../utils/fechas';
import { nombreDelPlan } from '../hooks/useMenu';
import { notaDeTanda } from '../sobras';
import { Hecho } from './Hecho';

const CONTORNO = 'shadow-[inset_0_0_0_1.5px_var(--tinta)]';
const COLUMNAS = 'grid grid-cols-[80px_repeat(7,minmax(0,1fr))]';

/** La semana en el ordenador: días en columnas y comidas en filas. */
export const SemanaEnTabla = ({ dias, planes, personasHabituales, abierto, onAbrir, onAnyadir }) => {
    const hoy = iso(new Date());

    return (
        // -mx y px: que el recorte del desplazamiento no se coma los contornos.
        <div className="-mx-1 overflow-x-auto px-1 pb-1">
            <div className="min-w-[640px]">
                <div className={COLUMNAS}>
                    <span />
                    {dias.map(dia => {
                        const esHoy = iso(dia) === hoy;
                        return (
                            <h2 key={iso(dia)} className={`px-2.5 pb-3 font-normal ${esHoy ? 'text-acento' : ''}`}>
                                <span className={`text-sm ${esHoy ? '' : 'text-apagado'}`}>{esHoy ? 'Hoy' : diaCorto(dia)}</span>{' '}
                                <span className="font-semibold tabular-nums">{dia.getDate()}</span>
                            </h2>
                        );
                    })}
                </div>

                {FRANJAS.map(({ clave, nombre }) => (
                    <div key={clave} className={`${COLUMNAS} border-t`}>
                        <span className="pt-[15px] text-sm leading-5 text-apagado">{nombre}</span>
                        {dias.map(dia => {
                            const fecha = iso(dia);
                            const suyos = planes.filter(p => p.date === fecha && p.meal_slot === clave);
                            const marcado = abierto?.fecha === fecha && abierto.franja === clave;
                            return (
                                <div key={fecha} className={`group flex min-h-28 flex-col ${fecha === hoy ? 'bg-relleno' : ''}`}>
                                    {suyos.map(plan => (
                                        <button
                                            key={plan.id}
                                            type="button"
                                            onClick={() => onAbrir(plan)}
                                            aria-label={[`${nombre} del ${diaLargo(dia)}: ${nombreDelPlan(plan)}`, notaDeTanda(plan)].filter(Boolean).join(', ')}
                                            className={`flex flex-1 flex-col gap-0.5 rounded-md px-2.5 py-3.5 text-left text-[15px] leading-5 font-medium hover:bg-linea/60 ${abierto?.plan === plan.id ? CONTORNO : ''}`}
                                        >
                                            <span className={`max-w-full break-words hyphens-auto ${plan.cooked ? 'font-normal text-apagado' : ''}`}>
                                                {nombreDelPlan(plan)}
                                                {plan.cooked && <Hecho />}
                                            </span>
                                            {notaDeTanda(plan) && <span className="text-[13px] font-normal text-apagado">{notaDeTanda(plan)}</span>}
                                            {plan.meal && plan.target_servings !== personasHabituales && (
                                                <span className="text-[13px] font-normal text-apagado">{plan.target_servings} pers.</span>
                                            )}
                                        </button>
                                    ))}
                                    {suyos.length === 0 && (
                                        <button
                                            type="button"
                                            onClick={() => onAnyadir(dia, clave)}
                                            aria-label={`Añadir ${nombre.toLowerCase()} del ${diaLargo(dia)}`}
                                            className={`flex flex-1 items-start rounded-md px-2 py-3.5 text-tenue hover:bg-linea/60 hover:text-tinta ${marcado ? CONTORNO : ''}`}
                                        >
                                            <PlusIcon className="size-5" />
                                        </button>
                                    )}
                                </div>
                            );
                        })}
                    </div>
                ))}
            </div>
        </div>
    );
};
