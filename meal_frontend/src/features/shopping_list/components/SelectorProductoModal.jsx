import { useEffect, useState } from 'react';
import api, { listaDe } from '../../../api/axios';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';
import { MagnifyingGlassIcon, XMarkIcon, TagIcon } from '@heroicons/react/24/outline';

/**
 * Elige qué producto del supermercado corresponde a un ingrediente.
 *
 * Es el paso que no se puede automatizar: la lista dice "200 g de pollo" y el
 * catálogo vende "Pechuga de pollo fileteada, bandeja 800 g". Se elige una vez
 * y queda guardado para siempre.
 */
export const SelectorProductoModal = ({ item, onClose, onEmparejado }) => {
    const toast = useToast();

    const [texto, setTexto] = useState(item?.name ?? '');
    const [resultados, setResultados] = useState([]);
    const [catalogoVacio, setCatalogoVacio] = useState(false);
    const [buscando, setBuscando] = useState(false);
    const [guardando, setGuardando] = useState(false);

    useEffect(() => {
        if (!texto.trim()) {
            setResultados([]);
            return;
        }

        // Se espera a que deje de escribir para no buscar en cada tecla.
        const temporizador = setTimeout(async () => {
            setBuscando(true);
            try {
                const res = await api.get('precios/buscar/', { params: { q: texto } });
                setResultados(listaDe(res));
                setCatalogoVacio(Boolean(res.data?.catalogo_vacio));
            } catch (error) {
                toast.error(mensajeDeError(error, 'No se pudo buscar en el catálogo'));
            } finally {
                setBuscando(false);
            }
        }, 350);

        return () => clearTimeout(temporizador);
    }, [texto, toast]);

    const elegir = async (producto) => {
        setGuardando(true);
        try {
            // Hace falta el ingrediente, no la línea de la compra: la
            // equivalencia se guarda para todas las listas futuras.
            const ingredientes = listaDe(
                await api.get('ingredients/', { params: { search: item.name } })
            );
            const ingrediente = ingredientes.find(
                i => i.name.trim().toLowerCase() === item.name.trim().toLowerCase()
            );

            if (!ingrediente) {
                toast.error('Este producto se añadió a mano y no tiene ingrediente asociado.');
                return;
            }

            await api.post('equivalencias/', {
                ingrediente: ingrediente.id,
                producto: producto.id,
            });
            toast.exito(`${item.name} enlazado con "${producto.nombre}"`);
            onEmparejado?.();
            onClose();
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se pudo guardar la equivalencia'));
        } finally {
            setGuardando(false);
        }
    };

    return (
        <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 p-4 backdrop-blur-sm">
            <div className="bg-[color:hsl(var(--card))] rounded-2xl shadow-xl w-full max-w-lg max-h-[85vh] flex flex-col overflow-hidden">
                <div className="p-5 border-b border-[color:hsl(var(--border))] flex items-start justify-between gap-4">
                    <div>
                        <h3 className="font-bold text-lg text-[color:hsl(var(--foreground))]">
                            Precio de {item.name}
                        </h3>
                        <p className="text-sm text-[color:hsl(var(--muted-foreground))]">
                            Elige el producto de Mercadona que le corresponde.
                        </p>
                    </div>
                    <button
                        type="button"
                        onClick={onClose}
                        className="p-1.5 rounded-lg hover:bg-[color:hsl(var(--muted))] transition-colors cursor-pointer"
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
                            autoFocus
                            value={texto}
                            onChange={e => setTexto(e.target.value)}
                            placeholder="Buscar en el catálogo..."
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
                            en el servidor.
                        </p>
                    )}

                    {!catalogoVacio && buscando && (
                        <p className="text-sm text-[color:hsl(var(--muted-foreground))] py-6 text-center">
                            Buscando…
                        </p>
                    )}

                    {!catalogoVacio && !buscando && resultados.length === 0 && texto.trim() && (
                        <p className="text-sm text-[color:hsl(var(--muted-foreground))] py-6 text-center">
                            Nada con ese nombre. Prueba con otra palabra.
                        </p>
                    )}

                    {resultados.map(producto => (
                        <button
                            key={producto.id}
                            type="button"
                            disabled={guardando}
                            onClick={() => elegir(producto)}
                            className="w-full text-left p-3 rounded-xl flex items-center justify-between gap-3 hover:bg-[color:hsl(var(--muted))]/50 border border-transparent hover:border-[color:hsl(var(--border))] transition-all disabled:opacity-50 cursor-pointer"
                        >
                            <span className="min-w-0">
                                <span className="block font-medium text-sm text-[color:hsl(var(--foreground))] truncate">
                                    {producto.nombre}
                                </span>
                                <span className="block text-xs text-[color:hsl(var(--muted-foreground))]">
                                    {producto.formato}
                                </span>
                            </span>
                            <span className="text-sm font-mono font-bold text-[color:hsl(var(--primary))] shrink-0 flex items-center gap-1">
                                <TagIcon className="w-3.5 h-3.5" />
                                {producto.precio_referencia
                                    ? `${producto.precio_referencia} €/${producto.unidad_referencia}`
                                    : `${producto.precio} €`}
                            </span>
                        </button>
                    ))}
                </div>
            </div>
        </div>
    );
};
