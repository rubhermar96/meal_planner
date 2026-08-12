import { useCallback, useEffect, useState } from 'react';
import api, { listaDe } from '../../../api/axios';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';
import {
    MagnifyingGlassIcon,
    XMarkIcon,
    ArrowTrendingDownIcon,
    CheckCircleIcon
} from '@heroicons/react/24/outline';

/**
 * Elige qué producto concreto se compra para una línea de la lista.
 *
 * Si el ingrediente tiene tipo genérico ("Arroz"), se ofrecen directamente sus
 * productos ordenados de más barato a más caro por kilo o litro, que es el
 * orden en que se decide de verdad. Si no, se busca por nombre en el catálogo.
 *
 * Lo elegido se guarda de dos formas: como producto de ESTA lista y como
 * preferido del ingrediente para las siguientes.
 */
export const SelectorProductoModal = ({ item, onClose, onEmparejado }) => {
    const toast = useToast();

    const tipo = item?.tipo ?? null;
    const [texto, setTexto] = useState(tipo ? '' : (item?.name ?? ''));
    const [productos, setProductos] = useState([]);
    const [catalogoVacio, setCatalogoVacio] = useState(false);
    const [cargando, setCargando] = useState(false);
    const [guardando, setGuardando] = useState(false);

    const cargar = useCallback(async (params) => {
        setCargando(true);
        try {
            const res = await api.get('precios/buscar/', { params });
            setProductos(listaDe(res));
            setCatalogoVacio(Boolean(res.data?.catalogo_vacio));
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se pudo consultar el catálogo'));
        } finally {
            setCargando(false);
        }
    }, [toast]);

    useEffect(() => {
        // Con tipo y sin búsqueda escrita, se listan sus candidatos.
        if (tipo && !texto.trim()) {
            cargar({ tipo: tipo.id });
            return;
        }
        if (!texto.trim()) {
            setProductos([]);
            return;
        }
        // Se espera a que deje de escribir para no buscar en cada tecla.
        const temporizador = setTimeout(() => cargar({ q: texto }), 350);
        return () => clearTimeout(temporizador);
    }, [texto, tipo, cargar]);

    const elegir = async (producto) => {
        setGuardando(true);
        try {
            // 1. Para esta lista
            await api.patch(`shopping-list-items/${item.id}/`, { producto_elegido: producto.id });

            // 2. Y como preferido del ingrediente, si existe como tal
            const ingredientes = listaDe(
                await api.get('ingredients/', { params: { search: item.name } })
            );
            const ingrediente = ingredientes.find(
                i => i.name.trim().toLowerCase() === item.name.trim().toLowerCase()
            );
            if (ingrediente) {
                await api.post('equivalencias/', {
                    ingrediente: ingrediente.id,
                    producto: producto.id,
                });
            }

            toast.exito(`${item.name}: ${producto.nombre}`);
            onEmparejado?.();
            onClose();
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se pudo guardar la elección'));
        } finally {
            setGuardando(false);
        }
    };

    const elegido = item?.producto?.id;

    return (
        <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 p-4 backdrop-blur-sm">
            <div className="bg-[color:hsl(var(--card))] rounded-2xl shadow-xl w-full max-w-xl max-h-[85vh] flex flex-col overflow-hidden">
                <div className="p-5 border-b border-[color:hsl(var(--border))] flex items-start justify-between gap-4">
                    <div className="min-w-0">
                        <h3 className="font-bold text-lg text-[color:hsl(var(--foreground))] truncate">
                            {item.name}
                        </h3>
                        <p className="text-sm text-[color:hsl(var(--muted-foreground))]">
                            {tipo
                                ? `Productos de "${tipo.nombre}", del más barato al más caro`
                                : 'Busca el producto en el catálogo de Mercadona'}
                        </p>
                    </div>
                    <button
                        type="button"
                        onClick={onClose}
                        className="p-1.5 rounded-lg hover:bg-[color:hsl(var(--muted))] transition-colors cursor-pointer shrink-0"
                        aria-label="Cerrar"
                    >
                        <XMarkIcon className="w-5 h-5" />
                    </button>
                </div>

                <div className="p-5 pb-3">
                    <div className="relative">
                        <MagnifyingGlassIcon className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-[color:hsl(var(--muted-foreground))]" />
                        <input
                            type="text"
                            value={texto}
                            onChange={e => setTexto(e.target.value)}
                            placeholder={tipo ? 'Buscar en todo el catálogo…' : 'Buscar producto…'}
                            className="input w-full pl-10 bg-[color:hsl(var(--background))]"
                        />
                    </div>
                </div>

                <div className="flex-1 overflow-y-auto px-5 pb-5 space-y-1">
                    {catalogoVacio && (
                        <p className="text-sm text-[color:hsl(var(--muted-foreground))] py-6 text-center">
                            El catálogo está vacío. Hay que ejecutar
                            <code className="mx-1 px-1.5 py-0.5 rounded bg-[color:hsl(var(--muted))] text-xs">
                                manage.py actualizar_precios
                            </code>
                        </p>
                    )}

                    {!catalogoVacio && cargando && (
                        <p className="text-sm text-[color:hsl(var(--muted-foreground))] py-6 text-center">
                            Buscando…
                        </p>
                    )}

                    {!catalogoVacio && !cargando && productos.length === 0 && (
                        <p className="text-sm text-[color:hsl(var(--muted-foreground))] py-6 text-center">
                            {texto.trim() ? 'Nada con ese nombre.' : 'Escribe para buscar.'}
                        </p>
                    )}

                    {productos.map(producto => (
                        <button
                            key={producto.id}
                            type="button"
                            disabled={guardando}
                            onClick={() => elegir(producto)}
                            className={`w-full text-left p-3 rounded-xl flex items-center gap-3 border transition-all disabled:opacity-50 cursor-pointer ${producto.id === elegido
                                ? 'border-[color:hsl(var(--primary))] bg-[color:hsl(var(--primary))]/5'
                                : 'border-transparent hover:bg-[color:hsl(var(--muted))]/50 hover:border-[color:hsl(var(--border))]'
                                }`}
                        >
                            {producto.miniatura ? (
                                <img
                                    src={producto.miniatura}
                                    alt=""
                                    loading="lazy"
                                    className="w-12 h-12 rounded-lg object-contain bg-white shrink-0"
                                />
                            ) : (
                                <span className="w-12 h-12 rounded-lg bg-[color:hsl(var(--muted))] shrink-0" />
                            )}

                            <span className="min-w-0 flex-1">
                                <span className="flex items-center gap-1.5">
                                    <span className="font-medium text-sm text-[color:hsl(var(--foreground))] truncate">
                                        {producto.nombre}
                                    </span>
                                    {producto.id === elegido && (
                                        <CheckCircleIcon className="w-4 h-4 text-[color:hsl(var(--primary))] shrink-0" />
                                    )}
                                </span>
                                <span className="block text-xs text-[color:hsl(var(--muted-foreground))]">
                                    {producto.envase}
                                    {producto.tamano ? ` · ${producto.tamano} ${producto.unidad_referencia}` : ''}
                                </span>
                            </span>

                            <span className="text-right shrink-0">
                                <span className="block text-sm font-mono font-bold text-[color:hsl(var(--foreground))]">
                                    {producto.precio} €
                                </span>
                                {producto.precio_referencia && (
                                    <span className="block text-xs font-mono text-[color:hsl(var(--muted-foreground))]">
                                        {producto.precio_referencia} €/{producto.unidad_referencia}
                                    </span>
                                )}
                                {producto.precio_bajado && (
                                    <span className="inline-flex items-center gap-0.5 text-[10px] font-bold text-green-600 dark:text-green-400">
                                        <ArrowTrendingDownIcon className="w-3 h-3" /> ha bajado
                                    </span>
                                )}
                            </span>
                        </button>
                    ))}
                </div>
            </div>
        </div>
    );
};
