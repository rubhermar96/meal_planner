import { ChevronRightIcon } from '@heroicons/react/24/outline';
import { diaYMes } from '../../../utils/fechas';
import { euros } from '../../shopping_list/resumen';
import { sumarCoste } from '../coste';

/** Lo que cuesta cocinar una receta y, al abrirlo, de dónde sale. */
export const CosteReceta = ({ desglose, personas, onCambiar }) => {
    const { lineas, total, porPersona, completo, seSabe, preciosDel } = sumarCoste(desglose, personas);
    if (lineas.length === 0) return null;

    return (
        <details className="group border-t">
            <summary className="flex min-h-12 list-none items-center gap-2 py-2 font-medium [&::-webkit-details-marker]:hidden">
                <span className="min-w-0 flex-1">
                    {seSabe ? `${completo ? 'Cuesta unos' : 'Cuesta más de'} ${euros(total)}` : 'Coste: faltan precios'}
                    {seSabe && <span className="nota block font-normal">{euros(porPersona)} por persona</span>}
                </span>
                <ChevronRightIcon className="size-5 shrink-0 text-apagado transition-transform group-open:rotate-90" />
            </summary>
            <ul className="divide-y">
                {lineas.map(l => (
                    <li key={l.id}>
                        <button type="button" onClick={() => onCambiar(l.id)} className="flex min-h-[54px] w-full items-center gap-3 py-1.5 text-left">
                            <span className="min-w-0 flex-1">
                                <span className="block leading-5 break-words">{l.nombre}</span>
                                <span className="nota block break-words">{l.producto?.nombre ?? 'Elegir producto'}</span>
                            </span>
                            <span className="text-[15px] whitespace-nowrap tabular-nums">{l.coste == null ? '—' : euros(l.coste)}</span>
                        </button>
                    </li>
                ))}
            </ul>
            <p className="nota border-t py-2.5">
                Solo la parte que se gasta de cada envase{preciosDel && `, con precios de Mercadona del ${diaYMes(preciosDel)}`}.
            </p>
        </details>
    );
};
