import { useEffect, useState } from 'react';
import { ArchiveBoxArrowDownIcon } from '@heroicons/react/24/outline';
import { pedirTodo } from '../../../api/axios';
import { Segmentos } from '../../../components/Segmentos';
import { iso } from '../../../utils/fechas';
import { FRANJAS } from '../../../utils/franjas';
import { diasParaSobras, diasSinHueco } from '../sobras';
import { ElegirDia } from './ElegirDia';

/** Cocinar de más y comer lo que sobre otro día. `onPoner` recibe la fecha y la comida. */
export const PonerSobras = ({ plan, onPoner }) => {
    const [abierto, setAbierto] = useState(false);
    const [slot, setSlot] = useState(plan.meal_slot);
    // Pueden caer en la semana siguiente, así que lo que hay esos días se pide aparte.
    const [planes, setPlanes] = useState([]);
    const dias = diasParaSobras(plan);
    const [desde, hasta] = [iso(dias[0]), iso(dias[6])];

    useEffect(() => {
        if (!abierto) return;
        let vigente = true;
        pedirTodo('plans/', { group: plan.group, start_date: desde, end_date: hasta })
            .then(datos => { if (vigente) setPlanes(datos); })
            .catch(() => { /* Sin saber qué está ocupado se puede añadir igual: habrá dos platos. */ });
        return () => { vigente = false; };
    }, [abierto, desde, hasta, plan]);

    return (
        <>
            <button
                type="button"
                aria-expanded={abierto}
                onClick={() => setAbierto(!abierto)}
                className="flex min-h-12 w-full items-center justify-between gap-3 text-left font-medium"
            >
                <span>
                    {plan.cooked ? 'Ha sobrado' : 'Cocinar de más'}
                    <span className="nota block font-normal">
                        {plan.cooked ? 'Ponerlo otro día, sin comprar nada' : 'Y comer las sobras otro día'}
                    </span>
                </span>
                <ArchiveBoxArrowDownIcon className="size-5 shrink-0 text-apagado" />
            </button>
            {abierto && (
                <div className="mb-3">
                    <Segmentos etiqueta="Cuándo comer las sobras" opciones={FRANJAS} valor={slot} onCambiar={setSlot} />
                    <ElegirDia dias={dias} ocupados={diasSinHueco(plan, slot, dias, planes)} verbo="Comer las sobras el" onElegir={(fecha) => onPoner(fecha, slot)} />
                    <p className="nota mt-2">En la nevera aguantan unos 3 días. Para más tarde, mejor congelarlas.</p>
                </div>
            )}
        </>
    );
};
