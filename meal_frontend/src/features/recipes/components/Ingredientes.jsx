import { cantidadTexto } from '../../../utils/cantidades';

/** Los ingredientes de una receta, para las personas que haga falta. */
export const Ingredientes = ({ receta, personas }) => {
    const proporcion = personas / Math.max(receta.base_servings, 1);

    if (receta.ingredients.length === 0) return <p className="nota py-3">Sin ingredientes apuntados.</p>;

    return (
        <ul className="divide-y">
            {receta.ingredients.map(i => (
                <li key={i.id} className="flex justify-between gap-3 py-2.5">
                    <span className="min-w-0 break-words">{i.ingredient_name}</span>
                    <span className="whitespace-nowrap text-apagado tabular-nums">
                        {cantidadTexto(i.quantity * proporcion, i.unit)}
                    </span>
                </li>
            ))}
        </ul>
    );
};
