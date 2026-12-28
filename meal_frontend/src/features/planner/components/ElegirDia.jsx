import { diaCorto, diaLargo, iso } from '../../../utils/fechas';

/**
 * Los siete días de la semana, para mover o añadir de un toque.
 * Los de `ocupados` no se pueden elegir.
 */
export const ElegirDia = ({ dias, elegido, ocupados, verbo, onElegir }) => (
    <div className="mt-2 flex gap-1">
        {dias.map(dia => {
            const fecha = iso(dia);
            const actual = fecha === elegido;
            return (
                <button
                    key={fecha}
                    type="button"
                    aria-label={`${verbo} ${diaLargo(dia)}`}
                    aria-pressed={elegido ? actual : undefined}
                    disabled={ocupados?.has(fecha)}
                    onClick={() => !actual && onElegir(fecha, dia)}
                    className={`min-h-11 min-w-0 flex-1 rounded-lg border text-sm font-medium transition-colors disabled:text-tenue disabled:line-through ${actual
                        ? 'border-primario bg-primario text-sobre-primario'
                        : 'enabled:hover:bg-relleno'}`}
                >
                    {diaCorto(dia)}
                </button>
            );
        })}
    </div>
);
