import { ChevronRightIcon } from '@heroicons/react/24/outline';
import { enumerar } from '../../pantry/textos';
import { gramosTexto, kcalTexto, sumarNutricion } from '../nutricion';

const Fuente = ({ href, children }) => <a href={href} target="_blank" rel="noreferrer" className="enlace">{children}</a>;

/** Lo que aporta una ración y, al abrirlo, el detalle y de dónde sale. */
export const NutricionReceta = ({ desglose }) => {
    const { kcal, nutrientes, sinDatos, exactos, seSabe } = sumarNutricion(desglose);
    if (desglose.lineas.length === 0) return null;
    const de = (clave) => gramosTexto(nutrientes.find(n => n.clave === clave).gramos);

    return (
        <details className="group border-t">
            <summary className="flex min-h-12 list-none items-center gap-2 py-2 font-medium [&::-webkit-details-marker]:hidden">
                <span className="min-w-0 flex-1">
                    {seSabe ? `${sinDatos.length ? 'Más de' : 'Unas'} ${kcalTexto(kcal)} por persona` : 'Calorías: faltan datos'}
                    {seSabe && (
                        <span className="nota block font-normal">
                            {de('proteinas')} de proteínas, {de('hidratos')} de hidratos y {de('grasas')} de grasas
                        </span>
                    )}
                </span>
                <ChevronRightIcon className="size-5 shrink-0 text-apagado transition-transform group-open:rotate-90" />
            </summary>
            {seSabe && (
                <dl>
                    {nutrientes.map(n => (
                        <div key={n.clave} className={`flex justify-between gap-3 py-1.5 ${n.dentro ? 'pl-4 text-apagado' : 'border-t'}`}>
                            <dt>{n.nombre}</dt>
                            <dd className="tabular-nums">{gramosTexto(n.gramos)}</dd>
                        </div>
                    ))}
                </dl>
            )}
            <p className="nota border-t py-2.5">
                {sinDatos.length > 0 && `Sin datos de ${enumerar(sinDatos)}. `}
                Es una estimación. No cuenta la sal al gusto, y de aceite, dos cucharadas por persona como mucho. Valores de{' '}
                <Fuente href="https://ciqual.anses.fr/">Ciqual 2020</Fuente>
                {exactos > 0 && (
                    <> y, en {exactos === 1 ? 'un ingrediente' : `${exactos} ingredientes`}, de la etiqueta del producto según{' '}
                        <Fuente href="https://es.openfoodfacts.org/">Open Food Facts</Fuente></>
                )}.
            </p>
        </details>
    );
};
