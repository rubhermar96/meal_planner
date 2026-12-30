import { Link } from 'react-router-dom';
import { ArrowPathRoundedSquareIcon, ArrowUturnLeftIcon, CheckIcon, ChevronRightIcon, FireIcon } from '@heroicons/react/24/outline';
import { Contador } from '../../../components/Contador';
import { Segmentos } from '../../../components/Segmentos';
import { iso } from '../../../utils/fechas';
import { FRANJAS, franja } from '../../../utils/franjas';
import { enumerar } from '../../pantry/textos';
import { delDia } from '../sobras';
import { ElegirDia } from './ElegirDia';
import { PonerSobras } from './PonerSobras';

const EN_FRASE = { BREAKFAST: 'el desayuno', LUNCH: 'la comida', DINNER: 'la cena', SNACK: 'un rato' };

/** "la cena del mismo día", "la comida del miércoles" */
const queComida = ({ date, meal_slot: slot }, desde) => `${EN_FRASE[slot]} ${delDia(date, desde)}`;

const fila = 'flex min-h-12 w-full items-center justify-between gap-3 text-left font-medium';

/** Un plato que ya está en el menú: para cuántos, cuándo y qué hacer con él. */
export const DetallePlato = ({ plan, dias, onCocinar, onPersonas, onSobras, onCocinarAparte, onMover, onRepetir, onCambiar, onQuitar }) => (
    <>
        {(plan.leftover_from || plan.leftovers.length > 0) && (
            <p className="mb-3 rounded-lg border px-4 py-2.5 text-[15px]">
                {plan.leftover_from
                    ? `Son las sobras ${delDia(plan.leftover_from.date, plan.date)}: no hay que comprar nada.`
                    : `${plan.cooked ? 'Sobró' : `Se cocina para ${plan.cook_servings}: sobra`} para ${enumerar(plan.leftovers.map(s => queComida(s, plan.date)))}.`}
            </p>
        )}
        {plan.meal && (
            <>
                <div className="flex items-center justify-between">
                    <span>Personas</span>
                    <Contador valor={plan.target_servings} onCambiar={onPersonas} />
                </div>
                <Link to={`/recipes/${plan.meal}?personas=${plan.cook_servings || plan.target_servings}`} className={`${fila} mt-2`}>
                    Ver receta
                    <ChevronRightIcon className="size-5 text-apagado" />
                </Link>
                {/* Lo que aún no ha llegado no puede estar hecho */}
                {!plan.leftover_from && plan.date <= iso(new Date()) && (
                    <button type="button" onClick={() => onCocinar(!plan.cooked)} className={fila}>
                        <span>
                            {plan.cooked ? 'Al final no lo hicimos' : 'Ya lo hemos hecho'}
                            <span className="nota block font-normal">
                                {plan.cooked ? 'Devuelve los ingredientes al almacén' : 'Descuenta los ingredientes del almacén'}
                            </span>
                        </span>
                        {plan.cooked
                            ? <ArrowUturnLeftIcon className="size-5 shrink-0 text-apagado" />
                            : <CheckIcon className="size-5 shrink-0 text-apagado" />}
                    </button>
                )}
            </>
        )}

        {plan.leftover_from ? plan.date >= iso(new Date()) && (
            <button type="button" onClick={onCocinarAparte} className={fila}>
                <span>
                    Cocinarlo ese día
                    <span className="nota block font-normal">Dejan de ser sobras y se compra lo que lleve</span>
                </span>
                <FireIcon className="size-5 shrink-0 text-apagado" />
            </button>
        ) : !plan.is_eating_out && plan.cooked !== false && <PonerSobras plan={plan} onPoner={onSobras} />}

        <p className="mt-3 mb-2">Mover a</p>
        <Segmentos
            etiqueta="Comida del día"
            opciones={FRANJAS}
            valor={plan.meal_slot}
            onCambiar={(slot) => onMover(plan.date, slot)}
        />
        <ElegirDia dias={dias} elegido={plan.date} verbo="Mover al" onElegir={(fecha) => onMover(fecha, plan.meal_slot)} />

        {!plan.leftover_from && (
            <button type="button" onClick={onRepetir} className={`${fila} mt-2.5`}>
                Repetir en {franja(plan.meal_slot).repetir}
                <ArrowPathRoundedSquareIcon className="size-5 text-apagado" />
            </button>
        )}

        <div className="mt-2 flex gap-2">
            <button type="button" onClick={onCambiar} className="boton-primario flex-1 px-3">Cambiar plato</button>
            <button type="button" onClick={onQuitar} className="boton flex-1">Quitar</button>
        </div>
    </>
);
