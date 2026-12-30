import { lazy, useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ChevronLeftIcon, PencilIcon, StarIcon } from '@heroicons/react/24/outline';
import { StarIcon as StarSolidIcon } from '@heroicons/react/24/solid';
import api from '../../../api/axios';
import { Aviso } from '../../../components/Aviso';
import { BotonPDF } from '../../../components/BotonPDF';
import { Contador } from '../../../components/Contador';
import { Hoja } from '../../../components/Hoja';
import { Pagina } from '../../../components/Pagina';
import { useEsEscritorio } from '../../../hooks/useEsEscritorio';
import { useToast } from '../../../hooks/useToast';
import { useVolver } from '../../../hooks/useVolver';
import { mensajeDeError } from '../../../utils/errores';
import { useAuth } from '../../auth/hooks/useAuth';
import { ElegirProducto } from '../../shopping_list/components/ElegirProducto';
import { CosteReceta } from '../components/CosteReceta';
import { NutricionReceta } from '../components/NutricionReceta';
import { Ingredientes } from '../components/Ingredientes';
import { PlanificarReceta } from '../components/PlanificarReceta';
import { pasosDe } from '../pasos';

// La librería de PDF solo se descarga cuando se pulsa el botón.
const DescargaRecetaPDF = lazy(() => import('../components/DescargaRecetaPDF'));

export const RecipeDetailPage = () => {
    const { id } = useParams();
    const [parametros] = useSearchParams();
    const navigate = useNavigate();
    const { user, activeGroup } = useAuth();
    const grupoId = activeGroup?.id;
    const irAtras = useVolver('/recipes');
    const toast = useToast();

    const [receta, setReceta] = useState(null);
    // Desde el menú se llega con las personas de ese día (?personas=4).
    const [personas, setPersonas] = useState(() => Math.max(0, Number.parseInt(parametros.get('personas'), 10) || 0));
    const [franja, setFranja] = useState('LUNCH');
    const esEscritorio = useEsEscritorio();
    // 'planificar', 'borrar' o nada
    const [abierto, setAbierto] = useState(null);
    const [desglose, setDesglose] = useState(null);
    // Ingrediente al que se le está cambiando el producto
    const [eligiendo, setEligiendo] = useState(null);

    useEffect(() => {
        let vigente = true;
        api.get(`meals/${id}/`)
            .then(({ data }) => {
                if (!vigente) return;
                setReceta(data);
                setPersonas(previas => previas || data.base_servings);
            })
            .catch((error) => {
                if (!vigente) return;
                toast.error(mensajeDeError(error, 'No se ha podido abrir la receta'));
                navigate('/recipes', { replace: true });
            });
        return () => { vigente = false; };
    }, [id, navigate, toast]);

    const cargarCoste = useCallback(async () => {
        if (!grupoId) return;
        const pedir = async () => {
            const { data } = await api.get(`precios/recetas/${id}/`, { params: { group: grupoId } });
            setDesglose({ ...data, receta: id });
            return data;
        };
        try {
            const { por_buscar: porBuscar } = await pedir();
            if (!porBuscar) return;
            // Se enseña ya la estimación y se afina con las etiquetas que se encuentren.
            const { data } = await api.post(`precios/recetas/${id}/buscar_etiquetas/`, { group: grupoId });
            if (data.encontrados) await pedir();
        } catch { /* Es un dato de más: sin él, la receta se ve igual */ }
    }, [id, grupoId]);

    useEffect(() => {
        cargarCoste();
    }, [cargarCoste]);

    const volver = (
        <button type="button" onClick={irAtras} aria-label="Volver" className="boton-icono -ml-3.5">
            <ChevronLeftIcon className="size-[22px]" />
        </button>
    );

    if (!receta || String(receta.id) !== id) {
        return <Pagina titulo="Receta" antes={volver} casa={false}><Aviso>Cargando…</Aviso></Pagina>;
    }

    const esMia = receta.owner_name === user.username;

    const alternarFavorita = async () => {
        const valor = !receta.is_favorite;
        setReceta({ ...receta, is_favorite: valor });
        try {
            await api.post(`meals/${id}/toggle_favorite/`);
        } catch (error) {
            setReceta(previa => ({ ...previa, is_favorite: !valor }));
            toast.error(mensajeDeError(error, 'No se ha podido guardar'));
        }
    };

    const guardarCopia = async () => {
        try {
            const { data } = await api.post(`meals/${id}/import_recipe/`);
            toast.exito('Guardada en tus recetas');
            if (data.new_id) navigate(`/recipes/${data.new_id}`, { replace: true });
            else setReceta({ ...receta, is_saved_by_user: true });
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se ha podido guardar la copia'));
        }
    };

    const borrar = async () => {
        try {
            await api.delete(`meals/${id}/`);
            toast.exito(`${receta.name} borrada`);
            navigate('/recipes', { replace: true });
        } catch (error) {
            setAbierto(null);
            toast.error(mensajeDeError(error, 'No se ha podido borrar la receta'));
        }
    };

    const elegirProducto = async (producto) => {
        try {
            await api.post(`precios/ingredientes/${eligiendo}/elegir/`, { group: grupoId, producto: producto.id });
            setEligiendo(null);
            cargarCoste();
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se ha podido guardar el producto'));
        }
    };

    const linea = desglose?.lineas.find(l => l.id === eligiendo);
    const cerrar = () => { setAbierto(null); setEligiendo(null); };
    const pasos = pasosDe(receta.instructions);

    return (
        <Pagina
            titulo={receta.name}
            sub={[receta.prep_minutes && `${receta.prep_minutes} min`, !esMia && `de ${receta.owner_name}`].filter(Boolean).join(' · ')}
            ancho="lg:max-w-[880px]"
            antes={volver}
            casa={false}
            acciones={
                <>
                    <button type="button" onClick={alternarFavorita} aria-pressed={receta.is_favorite} aria-label="Favorita" className="boton-icono">
                        {receta.is_favorite ? <StarSolidIcon className="size-[22px]" /> : <StarIcon className="size-[22px]" />}
                    </button>
                    {esMia && (
                        <Link to={`/recipes/edit/${id}`} aria-label="Editar receta" className="boton-icono">
                            <PencilIcon className="size-5" />
                        </Link>
                    )}
                </>
            }
            hoja={linea ? (
                <Hoja titulo={linea.nombre} sub="El que elijas se usará también en la lista de la compra." onCerrar={cerrar}>
                    <ElegirProducto
                        url={`precios/ingredientes/${linea.id}/productos/`}
                        actual={linea.producto && { ...linea.producto, coste: linea.coste }}
                        onElegir={elegirProducto}
                    />
                </Hoja>
            ) : abierto === 'planificar' ? (
                <Hoja titulo="Añadir a la semana" sub={receta.name} onCerrar={cerrar}>
                    {/* En el móvil la hoja taparía el aviso con el "Deshacer". */}
                    <PlanificarReceta receta={receta} personas={personas} franja={franja} onFranja={setFranja} onAnyadida={() => { if (!esEscritorio) cerrar(); }} />
                </Hoja>
            ) : abierto === 'borrar' && (
                <Hoja titulo={`¿Borrar ${receta.name}?`} sub="No se puede deshacer." onCerrar={cerrar}>
                    <p>Los días que ya la tienen en el menú conservarán el nombre del plato, pero sin los ingredientes.</p>
                    <div className="mt-5 flex gap-2 *:flex-1">
                        <button type="button" onClick={borrar} className="boton text-error">Borrar receta</button>
                        <button type="button" onClick={cerrar} className="boton">Cancelar</button>
                    </div>
                </Hoja>
            )}
            claveHoja={eligiendo ?? abierto}
            onCerrarHoja={cerrar}
        >
            {receta.image && (
                <img src={receta.image} alt="" className="mb-5 aspect-video w-full rounded-lg object-cover lg:aspect-[21/9]" />
            )}

            {activeGroup && (
                <button type="button" onClick={() => setAbierto('planificar')} className="boton mb-5 w-full lg:w-auto">
                    Añadir a la semana
                </button>
            )}

            <div className="lg:grid lg:grid-cols-[320px_minmax(0,1fr)] lg:gap-12">
                <section>
                    <div className="mb-1 flex items-center justify-between">
                        <h2 className="rotulo">Ingredientes para</h2>
                        <Contador valor={personas} onCambiar={setPersonas} />
                    </div>
                    <Ingredientes receta={receta} personas={personas} />
                    {desglose?.receta === id && (
                        <>
                            <CosteReceta desglose={desglose} personas={personas} onCambiar={setEligiendo} />
                            <NutricionReceta desglose={desglose} />
                        </>
                    )}
                </section>

                <section className="mt-7 lg:mt-0">
                    <h2 className="rotulo flex min-h-[46px] items-center">Preparación</h2>
                    {pasos.length === 0 && (
                        <p className="py-2 text-apagado">
                            Sin pasos apuntados.
                            {esMia && <> <Link to={`/recipes/edit/${id}`} className="enlace text-tinta">Añadirlos</Link></>}
                        </p>
                    )}
                    {pasos.length === 1 && <p className="py-2 leading-6 break-words">{pasos[0]}</p>}
                    {pasos.length > 1 && (
                        <ol className="divide-y">
                            {pasos.map((paso, i) => (
                                <li key={i} className="flex gap-3 py-2.5 leading-6">
                                    <span className="w-5 shrink-0 text-apagado tabular-nums">{i + 1}</span>
                                    <span className="min-w-0 break-words">{paso}</span>
                                </li>
                            ))}
                        </ol>
                    )}
                </section>
            </div>

            <div className="mt-8 flex flex-wrap gap-2 border-t pt-5">
                <BotonPDF key={personas} componente={DescargaRecetaPDF} receta={receta} personas={personas} pasos={pasos} />
                {!esMia && !receta.is_saved_by_user && (
                    <button type="button" onClick={guardarCopia} className="boton">Guardar una copia mía</button>
                )}
                {esMia && (
                    <button type="button" onClick={() => setAbierto('borrar')} className="boton text-error">Borrar receta</button>
                )}
            </div>
        </Pagina>
    );
};
