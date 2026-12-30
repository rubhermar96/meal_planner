import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ChevronRightIcon } from '@heroicons/react/24/outline';
import { Hoja } from '../../../components/Hoja';
import { useEsEscritorio } from '../../../hooks/useEsEscritorio';
import { costePorPersona } from '../coste';
import { Ingredientes } from './Ingredientes';
import { PlanificarReceta } from './PlanificarReceta';

/** Vistazo rápido a una receta desde el listado, y ponerla en la semana. */
export const FichaReceta = ({ receta, personas, franjaHabitual, faltan, coste, onCerrar, onAnyadida }) => {
    const esEscritorio = useEsEscritorio();
    const [franja, setFranja] = useState(franjaHabitual ?? 'LUNCH');

    return (
        <Hoja
            titulo={receta.name}
            sub={[receta.prep_minutes && `${receta.prep_minutes} min`, costePorPersona(coste), `ingredientes para ${personas}`].filter(Boolean).join(' · ')}
            onCerrar={onCerrar}
        >
            <Ingredientes receta={receta} personas={personas} faltan={faltan} />
            <Link
                to={`/recipes/${receta.id}?personas=${personas}`}
                className="flex min-h-12 items-center justify-between border-t font-medium"
            >
                Ver receta completa
                <ChevronRightIcon className="size-5 text-apagado" />
            </Link>
            <div className="mt-4">
                <PlanificarReceta
                    receta={receta}
                    personas={personas}
                    franja={franja}
                    onFranja={setFranja}
                    // En el móvil la hoja taparía el aviso con el "Deshacer".
                    onAnyadida={() => { onAnyadida?.(); if (!esEscritorio) onCerrar(); }}
                />
            </div>
        </Hoja>
    );
};
