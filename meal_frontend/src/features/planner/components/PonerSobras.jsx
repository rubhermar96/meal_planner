import { useState } from 'react';
import { pedirTodo } from '../../../api/axios';
import { Plegable } from '../../../components/Plegable';
import { Segmentos } from '../../../components/Segmentos';
import { iso } from '../../../utils/fechas';
import { FRANJAS } from '../../../utils/franjas';
import { diasParaSobras, diasSinHueco } from '../sobras';
import { ElegirDia } from './ElegirDia';

/** Cocinar de más y comer lo que sobre otro día. `onPoner` recibe la fecha y la comida. */
export const PonerSobras = ({ plan, onPoner }) => {
    const [slot, setSlot] = useState(plan.meal_slot);
    // Pueden caer en la semana siguiente, así que lo que hay esos días se pide aparte.
    const [planes, setPlanes] = useState([]);
    const dias = diasParaSobras(plan);

    const cargar = async () => {
        try {
            setPlanes(await pedirTodo('plans/', { group: plan.group, start_date: iso(dias[0]), end_date: iso(dias[6]) }));
        } catch { /* Sin saber qué está ocupado se puede añadir igual: habrá dos platos. */ }
    };

    return (
        <Plegable
            titulo={plan.cooked ? 'Ha sobrado' : 'Cocinar de más'}
            nota={plan.cooked ? 'Ponerlo otro día, sin comprar nada' : 'Y comer las sobras otro día'}
            alAbrir={cargar}
        >
            <Segmentos etiqueta="Cuándo comer las sobras" opciones={FRANJAS} valor={slot} onCambiar={setSlot} />
            <ElegirDia dias={dias} ocupados={diasSinHueco(plan, slot, dias, planes)} verbo="Comer las sobras el" onElegir={(fecha) => onPoner(fecha, slot)} />
            <p className="nota mt-2">En la nevera aguantan unos 3 días. Para más tarde, mejor congelarlas.</p>
        </Plegable>
    );
};
