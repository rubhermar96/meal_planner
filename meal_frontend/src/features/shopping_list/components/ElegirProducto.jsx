import { useEffect, useState } from 'react';
import api, { listaDe } from '../../../api/axios';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';
import { esPasajero } from '../cola';
import { euros } from '../resumen';

const UNIDAD = { '100 g': '100 g', '100 ml': '100 ml', dc: 'ud', dz: 'ud', lv: 'lavado' };

const precioPorUnidad = (p) => p.precio_referencia && p.unidad_referencia
    ? `${euros(Number(p.precio_referencia))}/${UNIDAD[p.unidad_referencia] ?? p.unidad_referencia}`
    : null;

// Los que caben sin tener que bajar a buscar lo demás.
const A_LA_VISTA = 5;

/**
 * Los productos del supermercado que sirven para algo, con un buscador para los
 * demás. `url` es de dónde salen; vacía si el servidor aún no conoce la línea,
 * porque se apuntó sin cobertura. `pie` se enseña debajo si hay algo que elegir.
 */
export const ElegirProducto = ({ url, actual, onElegir, pie }) => {
    const toast = useToast();
    const [texto, setTexto] = useState('');
    const [productos, setProductos] = useState(null);
    const [catalogoVacio, setCatalogoVacio] = useState(false);
    const [fallo, setFallo] = useState(false);
    const [verTodos, setVerTodos] = useState(false);
    const sinConexion = fallo || !url;

    const q = texto.trim();
    useEffect(() => {
        if (!url) return;
        let vigente = true;
        // Se espera a que deje de escribir para no buscar en cada tecla.
        const temporizador = setTimeout(async () => {
            try {
                const res = await api.get(url, { params: q ? { q } : {} });
                if (!vigente) return;
                setProductos(listaDe(res));
                setFallo(false);
                setCatalogoVacio(res.data.catalogo_vacio);
            } catch (error) {
                if (!vigente) return;
                setProductos([]);
                if (esPasajero(error)) setFallo(true);
                else toast.error(mensajeDeError(error, 'No se han podido cargar los productos'));
            }
        }, q ? 300 : 0);
        return () => { vigente = false; clearTimeout(temporizador); };
    }, [q, url, toast]);

    // El elegido siempre a la vista, aunque no esté entre los primeros.
    const todos = !productos ? []
        : actual && !q && !productos.slice(0, A_LA_VISTA).some(p => p.id === actual.id)
            ? [actual, ...productos.filter(p => p.id !== actual.id)] : productos;
    const opciones = verTodos ? todos : todos.slice(0, A_LA_VISTA);

    return (
        <>
            {!catalogoVacio && !sinConexion && (
                <label className="block">
                    <span className="sr-only">Buscar otro producto</span>
                    <input type="search" value={texto} onChange={e => setTexto(e.target.value)} placeholder="Buscar otro producto" autoComplete="off" className="campo" />
                </label>
            )}

            {productos === null && !sinConexion && <p className="nota py-6" role="status">Buscando productos…</p>}

            <ul className="mt-1.5 divide-y">
                {opciones.map(p => {
                    const elegido = p.id === actual?.id;
                    return (
                        <li key={p.id}>
                            <button
                                type="button"
                                aria-pressed={elegido}
                                onClick={() => onElegir(p)}
                                className="flex min-h-[58px] w-full items-center gap-3.5 py-2 text-left"
                            >
                                <span aria-hidden="true" className={`size-5 shrink-0 rounded-full ${elegido ? 'border-[6px] border-primario' : 'border-[1.5px] border-tenue'}`} />
                                <span className="min-w-0 flex-1">
                                    <span className="block leading-5 font-medium break-words">{p.nombre}</span>
                                    <span className="nota block">
                                        {[p.paquetes > 1 ? `${p.paquetes} × ${p.presentacion}` : p.presentacion, precioPorUnidad(p)].filter(Boolean).join(' · ')}
                                    </span>
                                </span>
                                {p.coste != null && <span className="whitespace-nowrap tabular-nums">{euros(p.coste)}</span>}
                            </button>
                        </li>
                    );
                })}
            </ul>
            {todos.length > opciones.length && (
                <button type="button" onClick={() => setVerTodos(true)} className="min-h-11 text-[15px] font-medium">
                    Ver {todos.length - opciones.length} más
                </button>
            )}

            {sinConexion && <p className="nota pt-4">Para ver otros productos hace falta conexión.</p>}

            {productos?.length === 0 && !sinConexion && (
                <p className="nota py-4">
                    {catalogoVacio ? 'Aún no se ha descargado el catálogo de Mercadona, así que no hay precios.'
                        : q ? `Nada en el catálogo con «${q}».`
                        : 'No hay ningún producto parecido. Prueba a buscarlo con otro nombre.'}
                </p>
            )}

            {opciones.length > 0 && !sinConexion && pie}
        </>
    );
};
