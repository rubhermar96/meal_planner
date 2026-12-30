import { useState } from 'react';
import { parseISO } from 'date-fns';
import { Link } from 'react-router-dom';
import { Segmentos } from '../../../components/Segmentos';
import { FRANJAS } from '../../../utils/franjas';
import { haceCuanto } from '../../../utils/fechas';
import { useAuth } from '../../auth/hooks/useAuth';
import { loQueFalta } from '../../pantry/textos';
import { costePorPersona } from '../../recipes/coste';
import { encaja, liso, ordenarParaFranja } from '../../recipes/orden';
import { momento, nombreDelPlan } from '../hooks/useMenu';

/**
 * Qué se come: una receta, lo que sobre de otro día, algo escrito sin más o fuera.
 * `onElegir` recibe lo que hay que guardar en el plan.
 */
export const ElegirPlato = ({ franja, onFranja, recetas, historial, sugerencias, costes, estaSemana, sobras, personas, onElegir }) => {
    const { user } = useAuth();
    const [texto, setTexto] = useState('');
    const [guardando, setGuardando] = useState(false);

    const elegir = async (comida) => {
        setGuardando(true);
        await onElegir(comida);
        setGuardando(false);
    };

    const escrito = texto.trim();
    const libre = escrito.charAt(0).toUpperCase() + escrito.slice(1);
    const opciones = ordenarParaFranja(
        (recetas ?? []).filter(r => encaja(r, texto)), { franja, historial, estaSemana, sugerencias }
    );
    const sobrasQueEncajan = sobras.filter(p => liso(`sobras de ${nombreDelPlan(p)}`).includes(liso(escrito)));
    const yaExiste = opciones.some(r => liso(r.name) === liso(escrito));

    const detalle = (receta) => [
        receta.prep_minutes && `${receta.prep_minutes} min`,
        receta.owner_name !== user.username && `de ${receta.owner_name}`,
        estaSemana.has(receta.id) ? 'ya está esta semana' : haceCuanto(historial[receta.id]?.last),
        costePorPersona(costes[receta.id]),
        loQueFalta(sugerencias[receta.id]),
    ].filter(Boolean).join(' · ');

    return (
        <form
            onSubmit={(e) => {
                e.preventDefault();
                if (opciones.length === 1) elegir({ meal: opciones[0].id });
                else if (escrito) elegir({ custom_name: libre });
            }}
        >
            <fieldset disabled={guardando}>
                <Segmentos etiqueta="Comida del día" opciones={FRANJAS} valor={franja} onCambiar={onFranja} />

                <div className="mt-3 flex gap-2">
                    <label className="min-w-0 flex-1">
                        <span className="sr-only">Buscar una receta o escribir otra cosa</span>
                        <input
                            type="search"
                            value={texto}
                            onChange={e => setTexto(e.target.value)}
                            placeholder="Buscar o escribir"
                            maxLength={200}
                            autoComplete="off"
                            className="campo"
                        />
                    </label>
                    <button
                        type="button"
                        onClick={() => elegir({ is_eating_out: true, custom_name: 'Fuera de casa' })}
                        className="boton min-h-11 px-3.5 text-[15px] whitespace-nowrap"
                    >
                        Fuera de casa
                    </button>
                </div>

                {escrito && !yaExiste && (
                    <button type="button" onClick={() => elegir({ custom_name: libre })} className="boton mt-2.5 w-full">
                        <span className="min-w-0 break-words">Añadir «{libre}» sin receta</span>
                    </button>
                )}

                {sobrasQueEncajan.length > 0 && (
                    <>
                        <h3 className="rotulo pt-4">Sobras</h3>
                        <ul className="divide-y border-b">
                            {sobrasQueEncajan.map(p => (
                                <li key={p.id}>
                                    <button type="button" onClick={() => elegir({ leftover_of: p.id })} className="block min-h-14 w-full py-2 text-left">
                                        <span className="block leading-5 font-medium break-words">{nombreDelPlan(p)}</span>
                                        <span className="nota block">
                                            {momento(parseISO(p.date), p.meal_slot)} · {p.cooked ? 'ya está hecho' : `se cocinará para ${p.cook_servings + personas}`}
                                        </span>
                                    </button>
                                </li>
                            ))}
                        </ul>
                        {opciones.length > 0 && <h3 className="rotulo pt-4">Recetas</h3>}
                    </>
                )}

                {recetas === null ? (
                    <p className="nota py-6" role="status">Cargando recetas…</p>
                ) : (
                    <ul className="mt-1.5 divide-y">
                        {opciones.map(receta => (
                            <li key={receta.id}>
                                <button
                                    type="button"
                                    onClick={() => elegir({ meal: receta.id })}
                                    className="flex min-h-14 w-full items-center gap-3 py-2 text-left"
                                >
                                    <span className="min-w-0 flex-1">
                                        <span className="block leading-5 font-medium break-words">{receta.name}</span>
                                        <span className="nota block">{detalle(receta)}</span>
                                    </span>
                                    {receta.image && (
                                        <img src={receta.image} alt="" loading="lazy" className="size-10 rounded-md object-cover" />
                                    )}
                                </button>
                            </li>
                        ))}
                    </ul>
                )}

                {recetas?.length === 0 && (
                    <p className="nota py-4">
                        Todavía no hay recetas. Escribe el nombre de un plato y añádelo tal cual,
                        o <Link to="/recipes/new" className="enlace text-tinta">guarda la primera receta</Link>.
                    </p>
                )}
            </fieldset>
        </form>
    );
};
