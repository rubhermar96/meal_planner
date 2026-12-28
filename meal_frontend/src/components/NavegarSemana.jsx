import { ChevronLeftIcon, ChevronRightIcon } from '@heroicons/react/24/outline';
import { useSemana } from '../hooks/useSemana';

export const NavegarSemana = () => {
    const { anterior, siguiente, irAHoy, esActual } = useSemana();

    return (
        <>
            {!esActual && (
                <button type="button" onClick={irAHoy} className="min-h-11 rounded-lg px-2.5 text-sm font-medium hover:bg-relleno">
                    Hoy
                </button>
            )}
            <button type="button" onClick={anterior} aria-label="Semana anterior" className="boton-icono">
                <ChevronLeftIcon className="size-[22px]" />
            </button>
            <button type="button" onClick={siguiente} aria-label="Semana siguiente" className="boton-icono">
                <ChevronRightIcon className="size-[22px]" />
            </button>
        </>
    );
};
