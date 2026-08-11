import { useCallback, useEffect, useState } from 'react';
import api, { listaDe } from '../../../api/axios';
import { useAuth } from '../../auth/hooks/useAuth';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';
import { UNITS, normalizeUnit } from '../../../utils/unitConstants';
import {
    ArchiveBoxIcon,
    PlusIcon,
    TrashIcon,
    SparklesIcon
} from '@heroicons/react/24/outline';

/**
 * Lo que ya hay en casa. Se descuenta al generar la lista de la compra, así que
 * deja de aparecer cada semana el kilo de arroz que sigue en el armario.
 */
export const PantryPage = () => {
    const { activeGroup } = useAuth();
    const toast = useToast();

    const [productos, setProductos] = useState([]);
    const [loading, setLoading] = useState(true);
    const [nuevo, setNuevo] = useState({ name: '', quantity: '', unit: 'gramos' });

    const cargar = useCallback(async () => {
        if (!activeGroup?.id) {
            setProductos([]);
            setLoading(false);
            return;
        }
        try {
            const res = await api.get('pantry/', { params: { group: activeGroup.id } });
            setProductos(listaDe(res));
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se pudo cargar la despensa'));
        } finally {
            setLoading(false);
        }
    }, [activeGroup?.id, toast]);

    useEffect(() => {
        cargar();
    }, [cargar]);

    const anyadir = async (e) => {
        e.preventDefault();
        if (!nuevo.name.trim() || !activeGroup?.id) return;

        try {
            await api.post('pantry/', {
                group: activeGroup.id,
                name: nuevo.name.trim(),
                quantity: nuevo.quantity || 0,
                unit: nuevo.unit,
            });
            setNuevo({ name: '', quantity: '', unit: 'gramos' });
            cargar();
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se pudo guardar el producto'));
        }
    };

    const actualizarCantidad = async (producto, cantidad) => {
        try {
            await api.patch(`pantry/${producto.id}/`, { quantity: cantidad });
            setProductos(previos => previos.map(p =>
                p.id === producto.id ? { ...p, quantity: cantidad } : p
            ));
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se pudo actualizar la cantidad'));
            cargar();
        }
    };

    const borrar = async (producto) => {
        const previos = productos;
        setProductos(previos.filter(p => p.id !== producto.id));
        try {
            await api.delete(`pantry/${producto.id}/`);
        } catch (error) {
            setProductos(previos);
            toast.error(mensajeDeError(error, 'No se pudo borrar el producto'));
        }
    };

    if (loading) return (
        <div className="min-h-[60vh] flex flex-col items-center justify-center text-[color:hsl(var(--muted-foreground))] animate-pulse">
            <SparklesIcon className="w-10 h-10 mb-4 text-[color:hsl(var(--primary))]" />
            <p>Mirando qué hay en casa...</p>
        </div>
    );

    return (
        <div className="max-w-3xl mx-auto pb-32 px-4 font-sans animate-fade-in space-y-8">
            <div>
                <h1 className="text-3xl font-extrabold text-[color:hsl(var(--foreground))] tracking-tight">
                    Despensa
                </h1>
                <p className="text-[color:hsl(var(--muted-foreground))] mt-1">
                    Apunta lo que ya tienes en casa y se descontará de la lista de la compra.
                </p>
            </div>

            {!activeGroup?.id ? (
                <div className="py-16 text-center text-[color:hsl(var(--muted-foreground))] border-2 border-dashed border-[color:hsl(var(--border))] rounded-2xl">
                    Selecciona un grupo para ver su despensa.
                </div>
            ) : (
                <>
                    <form
                        onSubmit={anyadir}
                        className="card p-4 flex flex-col sm:flex-row gap-3"
                    >
                        <input
                            type="text"
                            value={nuevo.name}
                            onChange={e => setNuevo({ ...nuevo, name: e.target.value })}
                            placeholder="Producto (ej: arroz)"
                            className="input flex-1 bg-[color:hsl(var(--background))]"
                        />
                        <div className="flex gap-3">
                            <input
                                type="number"
                                min="0"
                                step="any"
                                value={nuevo.quantity}
                                onChange={e => setNuevo({ ...nuevo, quantity: e.target.value })}
                                placeholder="Cant."
                                className="input w-24 text-center bg-[color:hsl(var(--background))]"
                            />
                            <select
                                value={nuevo.unit}
                                onChange={e => setNuevo({ ...nuevo, unit: e.target.value })}
                                className="input w-32 bg-[color:hsl(var(--background))] text-sm cursor-pointer"
                            >
                                {UNITS.map(u => (
                                    <option key={u.value} value={u.value}>{u.label}</option>
                                ))}
                            </select>
                            <button
                                type="submit"
                                disabled={!nuevo.name.trim()}
                                className="btn-primary px-4 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
                                title="Añadir a la despensa"
                            >
                                <PlusIcon className="w-5 h-5" />
                            </button>
                        </div>
                    </form>

                    {productos.length === 0 ? (
                        <div className="py-16 flex flex-col items-center justify-center text-center text-[color:hsl(var(--muted-foreground))] border-2 border-dashed border-[color:hsl(var(--border))] rounded-2xl">
                            <ArchiveBoxIcon className="w-10 h-10 mb-3 opacity-40" />
                            <p className="font-medium text-lg">La despensa está vacía</p>
                            <p className="text-sm mt-1 max-w-xs opacity-70">
                                Lo que apuntes aquí se restará automáticamente de la próxima
                                lista de la compra.
                            </p>
                        </div>
                    ) : (
                        <div className="grid gap-1">
                            {productos.map(producto => (
                                <div
                                    key={producto.id}
                                    className="group flex items-center justify-between gap-4 p-4 rounded-xl border border-transparent hover:bg-[color:hsl(var(--card))] hover:border-[color:hsl(var(--border))] transition-all"
                                >
                                    <span className="font-medium text-[color:hsl(var(--foreground))] flex-1 min-w-0 truncate">
                                        {producto.name}
                                    </span>

                                    <div className="flex items-center gap-2 shrink-0">
                                        <input
                                            type="number"
                                            min="0"
                                            step="any"
                                            defaultValue={producto.quantity}
                                            onBlur={e => {
                                                const valor = parseFloat(e.target.value) || 0;
                                                if (valor !== producto.quantity) {
                                                    actualizarCantidad(producto, valor);
                                                }
                                            }}
                                            aria-label={`Cantidad de ${producto.name}`}
                                            className="input w-24 text-center text-sm py-1.5 bg-[color:hsl(var(--background))]"
                                        />
                                        <span className="text-sm text-[color:hsl(var(--muted-foreground))] w-24">
                                            {normalizeUnit(producto.unit)}
                                        </span>
                                        <button
                                            type="button"
                                            onClick={() => borrar(producto)}
                                            title={`Quitar ${producto.name} de la despensa`}
                                            className="p-1.5 rounded-md text-[color:hsl(var(--muted-foreground))] opacity-0 group-hover:opacity-100 focus:opacity-100 hover:text-red-500 hover:bg-red-500/10 transition-all cursor-pointer"
                                        >
                                            <TrashIcon className="w-4 h-4" />
                                        </button>
                                    </div>
                                </div>
                            ))}
                        </div>
                    )}
                </>
            )}
        </div>
    );
};
