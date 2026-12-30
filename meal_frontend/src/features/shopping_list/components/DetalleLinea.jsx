import { useEffect, useState } from 'react';
import api, { listaDe } from '../../../api/axios';
import { Hoja } from '../../../components/Hoja';
import { useToast } from '../../../hooks/useToast';
import { CATEGORIAS } from '../../../utils/categorias';
import { mensajeDeError } from '../../../utils/errores';
import { esPasajero, esProvisional } from '../cola';
import { euros, necesita } from '../resumen';

const UNIDAD = { '100 g': '100 g', '100 ml': '100 ml', dc: 'ud', dz: 'ud', lv: 'lavado' };

const precioPorUnidad = (p) => p.precio_referencia && p.unidad_referencia
    ? `${euros(Number(p.precio_referencia))}/${UNIDAD[p.unidad_referencia] ?? p.unidad_referencia}`
    : null;

/** Qué producto se compra para una línea de la lista. */
export const DetalleLinea = ({ item, compra, onCerrar }) => {
    const toast = useToast();
    const [texto, setTexto] = useState('');
    const [productos, setProductos] = useState(null);
    const [catalogoVacio, setCatalogoVacio] = useState(false);
    const [sinConexion, setSinConexion] = useState(esProvisional(item.id));
    // Mientras nadie haya elegido, lo normal es querer lo mismo la próxima vez. Si
    // ya hay uno habitual, cambiarlo hoy (una oferta) no debería cambiarlo siempre.
    const [recordar, setRecordar] = useState(!item.producto || item.sugerido);

    const q = texto.trim();
    useEffect(() => {
        // Se apuntó sin cobertura y el servidor aún no la conoce.
        if (esProvisional(item.id)) return;
        let vigente = true;
        // Se espera a que deje de escribir para no buscar en cada tecla.
        const temporizador = setTimeout(async () => {
            try {
                const res = await api.get(`shopping-list-items/${item.id}/productos/`, { params: q ? { q } : {} });
                if (!vigente) return;
                setProductos(listaDe(res));
                setSinConexion(false);
                setCatalogoVacio(res.data.catalogo_vacio);
            } catch (error) {
                if (!vigente) return;
                setProductos([]);
                if (esPasajero(error)) setSinConexion(true);
                else toast.error(mensajeDeError(error, 'No se han podido cargar los productos'));
            }
        }, q ? 300 : 0);
        return () => { vigente = false; clearTimeout(temporizador); };
    }, [q, item.id, toast]);

    // El elegido siempre a la vista, aunque no esté entre los propuestos.
    const elegido = item.producto && { ...item.producto, paquetes: item.paquetes, coste: item.coste };
    const opciones = !productos ? []
        : elegido && !q && !productos.some(p => p.id === elegido.id) ? [elegido, ...productos] : productos;

    return (
        <Hoja
            titulo={item.name}
            sub={`Necesitas ${necesita(item)}${item.sugerido ? '. Producto sugerido.' : ''}`}
            onCerrar={onCerrar}
        >
            <button
                type="button"
                onClick={async () => {
                    onCerrar();
                    await (item.is_custom ? compra.borrar(item) : compra.yaLoTengo(item));
                }}
                className="boton w-full"
            >
                {item.is_custom ? 'Quitar de la lista' : 'Ya lo tengo en casa'}
            </button>

            {!catalogoVacio && !sinConexion && (
                <label className="mt-3 block">
                    <span className="sr-only">Buscar otro producto</span>
                    <input type="search" value={texto} onChange={e => setTexto(e.target.value)} placeholder="Buscar otro producto" autoComplete="off" className="campo" />
                </label>
            )}

            {productos === null && !sinConexion && <p className="nota py-6" role="status">Buscando productos…</p>}

            <ul className="mt-1.5 divide-y">
                {opciones.map(p => {
                    const actual = p.id === item.producto?.id;
                    return (
                        <li key={p.id}>
                            <button
                                type="button"
                                aria-pressed={actual}
                                onClick={() => compra.elegirProducto(item, p, recordar)}
                                className="flex min-h-[58px] w-full items-center gap-3.5 py-2 text-left"
                            >
                                <span aria-hidden="true" className={`size-5 shrink-0 rounded-full ${actual ? 'border-[6px] border-primario' : 'border-[1.5px] border-tenue'}`} />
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

            {sinConexion && <p className="nota pt-4">Para ver otros productos hace falta conexión.</p>}

            {productos?.length === 0 && !sinConexion && (
                <p className="nota py-4">
                    {catalogoVacio ? 'Aún no se ha descargado el catálogo de Mercadona, así que no hay precios.'
                        : q ? `Nada en el catálogo con «${q}».`
                        : 'No hay ningún producto parecido. Prueba a buscarlo con otro nombre.'}
                </p>
            )}

            {opciones.length > 0 && !sinConexion && (
                <label className="mt-2 flex min-h-11 cursor-pointer items-center gap-3 border-t pt-2 text-[15px]">
                    <input type="checkbox" checked={recordar} onChange={e => setRecordar(e.target.checked)} className="size-[18px] accent-primario" />
                    Recordar lo que elija para las próximas listas
                </label>
            )}

            <label className="mt-4 flex items-center gap-3 border-t pt-4 text-[15px]">
                <span className="shrink-0">Pasillo</span>
                <select value={item.category} onChange={e => compra.cambiarPasillo(item, e.target.value)} className="campo">
                    {CATEGORIAS.map(c => <option key={c.value} value={c.value} className="bg-panel">{c.label}</option>)}
                </select>
            </label>
        </Hoja>
    );
};
