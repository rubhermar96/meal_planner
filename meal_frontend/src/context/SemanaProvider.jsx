import { useMemo, useState } from 'react';
import { addWeeks } from 'date-fns';
import { diasDeLaSemana, iso, lunesDe, rango } from '../utils/fechas';
import { SemanaContext } from './semana-context';

/**
 * La semana que se está mirando, compartida entre el menú y la compra: al pasar
 * de una pestaña a otra se sigue en la misma.
 */
export const SemanaProvider = ({ children }) => {
    const [lunes, setLunes] = useState(() => lunesDe(new Date()));

    const valor = useMemo(() => {
        const dias = diasDeLaSemana(lunes);
        const estaSemana = iso(lunesDe(new Date()));
        return {
            dias,
            inicio: iso(dias[0]),
            fin: iso(dias[6]),
            rango: rango(dias[0], dias[6]),
            esActual: iso(lunes) === estaSemana,
            esPasada: iso(lunes) < estaSemana,
            anterior: () => setLunes(previo => addWeeks(previo, -1)),
            siguiente: () => setLunes(previo => addWeeks(previo, 1)),
            irAHoy: () => setLunes(lunesDe(new Date())),
        };
    }, [lunes]);

    return <SemanaContext.Provider value={valor}>{children}</SemanaContext.Provider>;
};
