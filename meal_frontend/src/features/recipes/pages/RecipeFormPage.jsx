import { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { ChevronLeftIcon } from '@heroicons/react/24/outline';
import api from '../../../api/axios';
import { Aviso } from '../../../components/Aviso';
import { Contador } from '../../../components/Contador';
import { Pagina } from '../../../components/Pagina';
import { useToast } from '../../../hooks/useToast';
import { useVolver } from '../../../hooks/useVolver';
import { cantidadTexto, escribirIngrediente, leerIngredientes } from '../../../utils/cantidades';
import { mensajeDeError } from '../../../utils/errores';
import { comprimirImagen } from '../../../utils/imagen';
import { useAuth } from '../../auth/hooks/useAuth';

const etiqueta = 'block text-sm font-medium';

/**
 * Escribir una receta, nueva o existente. Eran dos pantallas casi iguales.
 *
 * Los ingredientes se escriben o se pegan, uno por línea, y debajo se ve cómo se
 * han entendido.
 */
export const RecipeFormPage = () => {
    const { id } = useParams();
    const navigate = useNavigate();
    const toast = useToast();
    const { activeGroup } = useAuth();
    const volver = useVolver(id ? `/recipes/${id}` : '/recipes');

    const [cargando, setCargando] = useState(Boolean(id));
    const [guardando, setGuardando] = useState(false);
    const [nombre, setNombre] = useState('');
    const [personas, setPersonas] = useState(activeGroup?.default_servings ?? 2);
    const [minutos, setMinutos] = useState('');
    const [ingredientes, setIngredientes] = useState('');
    const [preparacion, setPreparacion] = useState('');
    // La foto que se ve, y lo que hay que mandar: undefined es "no se ha tocado".
    const [foto, setFoto] = useState(null);
    const [fotoNueva, setFotoNueva] = useState(undefined);
    const selector = useRef(null);

    useEffect(() => {
        if (!id) return;
        let vigente = true;
        api.get(`meals/${id}/`)
            .then(({ data }) => {
                if (!vigente) return;
                setNombre(data.name);
                setPersonas(data.base_servings);
                setMinutos(data.prep_minutes ?? '');
                setIngredientes(data.ingredients.map(i =>
                    escribirIngrediente({ name: i.ingredient_name, quantity: i.quantity, unit: i.unit })
                ).join('\n'));
                setPreparacion(data.instructions ?? '');
                setFoto(data.image);
                setCargando(false);
            })
            .catch((error) => {
                if (!vigente) return;
                toast.error(mensajeDeError(error, 'No se ha podido abrir la receta'));
                navigate('/recipes', { replace: true });
            });
        return () => { vigente = false; };
    }, [id, navigate, toast]);

    const elegirFoto = async (e) => {
        const [fichero] = e.target.files;
        e.target.value = '';   // Para poder volver a elegir la misma
        if (!fichero) return;
        try {
            const comprimida = await comprimirImagen(fichero);
            setFoto(comprimida);
            setFotoNueva(comprimida);
        } catch {
            toast.error('No se ha podido abrir esa imagen. Prueba con otra.');
        }
    };

    const leidos = leerIngredientes(ingredientes);

    const guardar = async (e) => {
        e.preventDefault();
        setGuardando(true);
        const datos = {
            name: nombre.trim(),
            base_servings: personas,
            prep_minutes: minutos === '' ? null : Number(minutos),
            ingredients: leidos,
            instructions: preparacion.trim(),
            ...(fotoNueva !== undefined && { image: fotoNueva }),
        };
        try {
            const { data } = id ? await api.patch(`meals/${id}/`, datos) : await api.post('meals/', datos);
            toast.exito('Receta guardada');
            // Al editar se vuelve a la ficha de la que se venía, sin duplicarla en el
            // historial; una nueva ocupa el sitio del formulario.
            if (id) volver();
            else navigate(`/recipes/${data.id}`, { replace: true });
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se ha podido guardar la receta'));
            setGuardando(false);
        }
    };

    return (
        <Pagina
            titulo={id ? 'Editar receta' : 'Nueva receta'}
            ancho="lg:max-w-[560px]"
            casa={false}
            antes={
                <button type="button" onClick={volver} aria-label="Volver" className="boton-icono -ml-3.5">
                    <ChevronLeftIcon className="size-[22px]" />
                </button>
            }
        >
            {cargando ? <Aviso>Cargando…</Aviso> : (
                <form onSubmit={guardar} className="flex flex-col gap-[18px]">
                    <label className={etiqueta}>
                        Nombre
                        <input value={nombre} onChange={e => setNombre(e.target.value)} required maxLength={200} autoComplete="off" className="campo mt-1.5" />
                    </label>

                    <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
                        <div>
                            <p className={`${etiqueta} mb-1.5`}>Personas</p>
                            <Contador valor={personas} onCambiar={setPersonas} />
                        </div>
                        <label className={etiqueta}>
                            Minutos <span className="font-normal text-apagado">(opcional)</span>
                            <input type="number" inputMode="numeric" min={1} max={2880} value={minutos} onChange={e => setMinutos(e.target.value)} className="campo mt-1.5 w-36" />
                        </label>
                    </div>

                    <div>
                        <label className={etiqueta}>
                            Ingredientes para {personas}
                            <textarea
                                value={ingredientes}
                                onChange={e => setIngredientes(e.target.value)}
                                rows={6}
                                placeholder={'400 g de garbanzos\n2 huevos\n1 cucharadita de comino\nSal al gusto'}
                                aria-describedby="ingredientes-leidos"
                                className="campo mt-1.5 field-sizing-content min-h-[162px] resize-none leading-6"
                            />
                        </label>
                        <div id="ingredientes-leidos" className="mt-2">
                            {leidos.length === 0 ? <p className="nota">Uno por línea. También puedes pegar una lista.</p> : (
                                <>
                                    <p className="nota pt-1">{leidos.length === 1 ? '1 ingrediente' : `${leidos.length} ingredientes`}</p>
                                    <ul className="divide-y">
                                        {leidos.map((i, n) => (
                                            <li key={n} className="flex justify-between gap-3 py-2">
                                                <span className="min-w-0 break-words">{i.name}</span>
                                                <span className="whitespace-nowrap text-apagado tabular-nums">{cantidadTexto(i.quantity, i.unit)}</span>
                                            </li>
                                        ))}
                                    </ul>
                                </>
                            )}
                        </div>
                    </div>

                    <label className={etiqueta}>
                        Preparación <span className="font-normal text-apagado">(opcional)</span>
                        <textarea value={preparacion} onChange={e => setPreparacion(e.target.value)} rows={4} placeholder="Un paso por línea" className="campo mt-1.5 field-sizing-content min-h-[114px] resize-none leading-6" />
                    </label>

                    <div>
                        <p className={`${etiqueta} mb-1.5`}>Foto <span className="font-normal text-apagado">(opcional)</span></p>
                        {foto && <img src={foto} alt="La foto de la receta" className="mb-2 aspect-video w-full rounded-lg object-cover" />}
                        <input ref={selector} type="file" accept="image/*" onChange={elegirFoto} className="hidden" />
                        <div className="flex gap-2">
                            <button type="button" onClick={() => selector.current.click()} className="boton min-h-11 text-[15px]">
                                {foto ? 'Cambiar foto' : 'Añadir foto'}
                            </button>
                            {foto && (
                                <button type="button" onClick={() => { setFoto(null); setFotoNueva(null); }} className="boton min-h-11 text-[15px]">
                                    Quitar foto
                                </button>
                            )}
                        </div>
                    </div>

                    <button type="submit" disabled={guardando || !nombre.trim()} className="boton-primario mt-1">
                        {guardando ? 'Guardando…' : 'Guardar receta'}
                    </button>
                </form>
            )}
        </Pagina>
    );
};
