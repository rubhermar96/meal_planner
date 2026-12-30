import { Link } from 'react-router-dom';
import { ArrowPathRoundedSquareIcon, ArrowUturnLeftIcon, CheckIcon, FireIcon } from '@heroicons/react/24/outline';
import { Contador } from '../../../components/Contador';
import { Plegable } from '../../../components/Plegable';
import { Segmentos } from '../../../components/Segmentos';
import { iso } from '../../../utils/fechas';
import { FRANJAS, PRINCIPALES } from '../../../utils/franjas';
import { enumerar } from '../../pantry/textos';
import { delDia } from '../sobras';
import { ElegirDia } from './ElegirDia';
import { PonerSobras } from './PonerSobras';

const EN_FRASE = { BREAKFAST: 'el desayuno', LUNCH: 'la comida', DINNER: 'la cena', SNACK: 'un rato' };

/** "la cena del mismo día", "la comida del miércoles" */
const queComida = ({ date, meal_slot: slot }, desde) => `${EN_FRASE[slot]} ${delDia(date, desde)}`;

const Fila = ({ titulo, nota, Icono, onClick }) => (
    <button type="button" onClick={onClick} className="flex min-h-12 w-full items-center justify-between gap-3 py-1 text-left font-medium">
        <span>
            {titulo}
            {nota && <span className="nota block font-normal">{nota}</span>}
        </span>
        <Icono className="size-5 shrink-0 text-apagado" />
    </button>
);

/**
 * Un plato que ya está en el menú. Lo primero es ver la receta, que es a lo que se
 * entra casi siempre; lo que se hace de vez en cuando va plegado.
 */
export const DetallePlato = ({ plan, dias, onCocinar, onPersonas, onSobras, onCocinarAparte, onMover, onRepetir, onCambiar, onQuitar }) => {
    const hoy = iso(new Date());
    const sonSobras = Boolean(plan.leftover_from);
    const esPrincipal = PRINCIPALES.includes(plan.meal_slot);

    return (
        <>
            {(sonSobras || plan.leftovers.length > 0) && (
                <p className="mb-3 rounded-lg border px-4 py-2.5 text-[15px]">
                    {sonSobras
                        ? `Son las sobras ${delDia(plan.leftover_from.date, plan.date)}: no hay que comprar nada.`
                        : `${plan.cooked ? 'Sobró' : `Se cocina para ${plan.cook_servings}: sobra`} para ${enumerar(plan.leftovers.map(s => queComida(s, plan.date)))}.`}
                </p>
            )}

            {plan.meal && (
                <>
                    <Link to={`/recipes/${plan.meal}?personas=${plan.cook_servings || plan.target_servings}`} className="boton-primario w-full">
                        Ver receta
                    </Link>
                    <div className="mt-3 flex min-h-12 items-center justify-between font-medium">
                        <span>Personas</span>
                        <Contador valor={plan.target_servings} onCambiar={onPersonas} />
                    </div>
                    {/* Lo que aún no ha llegado no puede estar hecho */}
                    {!sonSobras && plan.date <= hoy && (
                        <Fila
                            titulo={plan.cooked ? 'Al final no lo hicimos' : 'Ya lo hemos hecho'}
                            nota={plan.cooked ? 'Devuelve los ingredientes al almacén' : 'Descuenta los ingredientes del almacén'}
                            Icono={plan.cooked ? ArrowUturnLeftIcon : CheckIcon}
                            onClick={() => onCocinar(!plan.cooked)}
                        />
                    )}
                </>
            )}

            <Plegable titulo="Mover a otro día">
                <Segmentos
                    etiqueta="Comida del día"
                    opciones={FRANJAS}
                    valor={plan.meal_slot}
                    onCambiar={(slot) => onMover(plan.date, slot)}
                />
                <ElegirDia
                    dias={dias}
                    elegido={plan.date}
                    ocupados={new Set(dias.map(iso).filter(f => f < hoy && f !== plan.date))}
                    verbo="Mover al"
                    onElegir={(fecha) => onMover(fecha, plan.meal_slot)}
                />
            </Plegable>

            {sonSobras
                ? plan.date >= hoy && <Fila titulo="Cocinarlo ese día" nota="Dejan de ser sobras y se compra lo que lleve" Icono={FireIcon} onClick={onCocinarAparte} />
                : esPrincipal && !plan.is_eating_out && plan.cooked !== false && <PonerSobras plan={plan} onPoner={onSobras} />}

            {/* Lo que se repite cada día es el desayuno; la cena, no. */}
            {!esPrincipal && !sonSobras && <Fila titulo="Repetir toda la semana" Icono={ArrowPathRoundedSquareIcon} onClick={onRepetir} />}

            <div className="mt-2 flex gap-2 *:flex-1">
                <button type="button" onClick={onCambiar} className="boton">Cambiar</button>
                <button type="button" onClick={onQuitar} className="boton">Quitar</button>
            </div>
        </>
    );
};
