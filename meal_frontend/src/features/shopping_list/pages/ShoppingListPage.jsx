import { lazy, useCallback, useEffect, useState } from 'react';
import api, { listaDe } from '../../../api/axios';
import { useWeeklyCalendar } from '../../../hooks/useWeeklyCalendar';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';
import { useAuth } from '../../auth/hooks/useAuth';

import { BotonPDF } from '../../../components/BotonPDF';
import { normalizeUnit, UNITS } from '../../../utils/unitConstants';
import { agruparPorCategoria } from '../../../utils/categorias';
import { SelectorProductoModal } from '../components/SelectorProductoModal';
import {
    ShoppingCartIcon,
    CheckIcon,
    ShareIcon,
    ArchiveBoxIcon,
    SparklesIcon,
    FunnelIcon,
    PlusIcon,
    TrashIcon
} from '@heroicons/react/24/outline';

// La librería de PDF solo se descarga cuando se pulsa el botón.
const DescargaCompraPDF = lazy(() => import('../components/DescargaCompraPDF'));

export const ShoppingListPage = () => {
    const { startDate, endDate, format } = useWeeklyCalendar();
    const { activeGroup } = useAuth();
    const toast = useToast();

    const [dates, setDates] = useState({
        start: format(startDate, 'yyyy-MM-dd'),
        end: format(endDate, 'yyyy-MM-dd')
    });

    const [shoppingList, setShoppingList] = useState(null);
    const [loading, setLoading] = useState(false);
    const [nuevoProducto, setNuevoProducto] = useState({ name: '', quantity: '', unit: 'unidades' });
    // Línea a la que se le está eligiendo producto de supermercado
    const [emparejando, setEmparejando] = useState(null);

    // Al abrir la página (o al cambiar de fechas/grupo) recuperamos la lista ya
    // generada para ese rango, en vez de partir de cero cada vez.
    const cargarListaExistente = useCallback(async () => {
        if (!activeGroup?.id) {
            setShoppingList(null);
            return;
        }
        try {
            const res = await api.get('shopping-lists/', {
                params: { group: activeGroup.id, start_date: dates.start, end_date: dates.end }
            });
            setShoppingList(listaDe(res)[0] || null);
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se pudo recuperar la lista'));
        }
    }, [activeGroup?.id, dates.start, dates.end, toast]);

    useEffect(() => {
        cargarListaExistente();
    }, [cargarListaExistente]);

    const handleGenerate = async () => {
        // El backend ya no asume ningún grupo por defecto, así que avisamos aquí
        // en lugar de dejar que devuelva un 400 sin contexto.
        if (!activeGroup?.id) {
            toast.info('Selecciona primero un grupo en la página de Grupos.');
            return;
        }

        setLoading(true);
        try {
            const res = await api.post('shopping-lists/generate/', {
                start_date: dates.start,
                end_date: dates.end,
                group: activeGroup.id
            });
            setShoppingList(res.data);
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se pudo generar la lista'));
        } finally {
            setLoading(false);
        }
    };

    // Marcar/desmarcar ahora se guarda en el servidor. Actualizamos primero la
    // pantalla y revertimos si la petición falla.
    const toggleItem = async (itemId, currentStatus) => {
        const previo = shoppingList;
        setShoppingList({
            ...shoppingList,
            items: shoppingList.items.map(item =>
                item.id === itemId ? { ...item, is_purchased: !currentStatus } : item
            )
        });

        try {
            await api.patch(`shopping-list-items/${itemId}/`, { is_purchased: !currentStatus });
        } catch (error) {
            setShoppingList(previo);
            toast.error(mensajeDeError(error, 'No se pudo guardar el cambio'));
        }
    };

    // Pasa el producto a la despensa y lo quita de la lista: es lo que uno
    // hace al ver "1 kg de arroz" sabiendo que ya lo tiene en casa.
    const yaLoTengo = async (item) => {
        try {
            await api.post('pantry/', {
                group: activeGroup.id,
                name: item.name,
                quantity: item.quantity,
                unit: item.unit,
            });
            await api.delete(`shopping-list-items/${item.id}/`);
            setShoppingList({
                ...shoppingList,
                items: shoppingList.items.filter(i => i.id !== item.id),
            });
            toast.exito(`${item.name} guardado en la despensa`);
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se pudo guardar en la despensa'));
        }
    };

    const compartirLista = async () => {
        try {
            const res = await api.post(`shopping-lists/${shoppingList.id}/share/`);
            const url = res.data.url;

            // El portapapeles falla si la pestaña no tiene el foco o no hay HTTPS.
            try {
                await navigator.clipboard.writeText(url);
                toast.exito('Enlace copiado. Ya puedes pegarlo donde quieras.');
            } catch {
                toast.info(url);
            }
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se pudo crear el enlace'));
        }
    };

    const anyadirProducto = async (e) => {
        e.preventDefault();
        if (!nuevoProducto.name.trim() || !shoppingList) return;

        try {
            const res = await api.post('shopping-list-items/', {
                shopping_list: shoppingList.id,
                name: nuevoProducto.name.trim(),
                quantity: nuevoProducto.quantity || 1,
                unit: nuevoProducto.unit
            });
            setShoppingList({ ...shoppingList, items: [...shoppingList.items, res.data] });
            setNuevoProducto({ name: '', quantity: '', unit: 'unidades' });
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se pudo añadir el producto'));
        }
    };

    const borrarProducto = async (itemId) => {
        const previo = shoppingList;
        setShoppingList({
            ...shoppingList,
            items: shoppingList.items.filter(item => item.id !== itemId)
        });
        try {
            await api.delete(`shopping-list-items/${itemId}/`);
        } catch (error) {
            setShoppingList(previo);
            toast.error(mensajeDeError(error, 'No se pudo borrar el producto'));
        }
    };

    return (
        <div className="max-w-5xl mx-auto pb-32 px-4 font-sans animate-fade-in space-y-8">

            {/* 1. CABECERA TEXTO */}
            <div className="flex flex-col md:flex-row justify-between items-end gap-4">
                <div>
                    <h1 className="text-3xl font-extrabold text-[color:hsl(var(--foreground))] tracking-tight">
                        Lista de la Compra
                    </h1>
                    <p className="text-[color:hsl(var(--muted-foreground))] mt-1">
                        Genera automáticamente los ingredientes que necesitas basándote en tu planificador.
                    </p>
                </div>
            </div>

            {/* 2. TOOLBAR DE FECHAS (EN TARJETA) */}
            <div className="card p-6 shadow-sm border-[color:hsl(var(--border))] bg-[color:hsl(var(--card))]">
                <div className="grid md:grid-cols-3 gap-6 items-end">

                    {/* Input Desde */}
                    <div className="space-y-2">
                        <label className="text-xs font-bold text-[color:hsl(var(--muted-foreground))] uppercase tracking-wider">
                            Desde
                        </label>
                        <input
                            type="date"
                            value={dates.start}
                            onChange={e => setDates({ ...dates, start: e.target.value })}
                            className="input w-full bg-[color:hsl(var(--background))]"
                        />
                    </div>

                    {/* Input Hasta */}
                    <div className="space-y-2">
                        <label className="text-xs font-bold text-[color:hsl(var(--muted-foreground))] uppercase tracking-wider">
                            Hasta
                        </label>
                        <input
                            type="date"
                            value={dates.end}
                            onChange={e => setDates({ ...dates, end: e.target.value })}
                            className="input w-full bg-[color:hsl(var(--background))]"
                        />
                    </div>

                    {/* Botón Generar */}
                    <button
                        onClick={handleGenerate}
                        disabled={loading}
                        className="btn-primary w-full shadow-md shadow-pink-500/20 disabled:opacity-50"
                    >
                        {loading ? (
                            <span className="flex items-center justify-center gap-2">
                                <SparklesIcon className="w-5 h-5 animate-spin" /> Generando...
                            </span>
                        ) : (
                            <span className="flex items-center justify-center gap-2">
                                <ShoppingCartIcon className="w-5 h-5" /> Generar Lista
                            </span>
                        )}
                    </button>
                </div>
            </div>

            {/* 3. RESULTADOS (LISTA ABIERTA - SIN TARJETA) */}
            {shoppingList && (
                <div className="animate-in fade-in slide-in-from-bottom-4 duration-500">

                    {/* Cabecera de la Lista */}
                    <div className="flex items-center justify-between border-b border-[color:hsl(var(--border))] pb-4 mb-2">
                        <h2 className="text-xl font-bold text-[color:hsl(var(--foreground))] flex items-center gap-3 flex-wrap">
                            Productos
                            <span className="bg-[color:hsl(var(--secondary))] text-[color:hsl(var(--secondary-foreground))] text-sm font-bold px-2.5 py-0.5 rounded-full shadow-sm">
                                {shoppingList.items.length}
                            </span>

                            {shoppingList.coste_estimado && (
                                <span
                                    className="text-sm font-mono font-bold text-[color:hsl(var(--primary))]"
                                    title={shoppingList.coste_estimado.lineas_sin_precio > 0
                                        ? `${shoppingList.coste_estimado.lineas_sin_precio} productos sin precio: el total real será mayor`
                                        : 'Todos los productos tienen precio'}
                                >
                                    ≈ {shoppingList.coste_estimado.total.toFixed(2)} €
                                    {shoppingList.coste_estimado.lineas_sin_precio > 0 && (
                                        <span className="ml-1 font-sans font-normal text-xs text-[color:hsl(var(--muted-foreground))]">
                                            (faltan {shoppingList.coste_estimado.lineas_sin_precio})
                                        </span>
                                    )}
                                </span>
                            )}
                        </h2>

                        <div className="flex items-center gap-2">
                        {shoppingList.items.length > 0 && (
                            <button
                                type="button"
                                onClick={compartirLista}
                                title="Crear un enlace para quien vaya a comprar"
                                className="text-xs font-bold text-[color:hsl(var(--muted-foreground))] hover:text-[color:hsl(var(--primary))] border border-[color:hsl(var(--border))] hover:border-[color:hsl(var(--primary))]/30 px-4 py-2 rounded-lg transition-colors flex items-center gap-2 cursor-pointer"
                            >
                                <ShareIcon className="w-4 h-4" /> Compartir
                            </button>
                        )}
                        {shoppingList.items.length > 0 && (
                            <BotonPDF
                                componente={DescargaCompraPDF}
                                shoppingList={shoppingList}
                                groupName={activeGroup?.name || "Mi Grupo"}
                            />
                        )}
                        </div>
                    </div>

                    {/* Agrupada por pasillo, en el orden en que se recorre la tienda */}
                    {agruparPorCategoria(shoppingList.items).map((pasillo) => (
                    <div key={pasillo.value} className="grid grid-cols-1 gap-1 mb-4">
                        <h3 className="text-xs font-bold uppercase tracking-wider text-[color:hsl(var(--muted-foreground))] px-1 mt-3 flex items-center gap-2">
                            <span aria-hidden="true">{pasillo.emoji}</span> {pasillo.label}
                        </h3>
                        {pasillo.items.map((item) => (
                            <div
                                key={item.id}
                                role="checkbox"
                                aria-checked={item.is_purchased}
                                tabIndex={0}
                                onClick={() => toggleItem(item.id, item.is_purchased)}
                                onKeyDown={(e) => {
                                    // Con div suelto no funcionaban ni el tabulador
                                    // ni Enter, y un lector de pantalla no la
                                    // anunciaba como algo pulsable.
                                    if (e.key === 'Enter' || e.key === ' ') {
                                        e.preventDefault();
                                        toggleItem(item.id, item.is_purchased);
                                    }
                                }}
                                className={`group flex items-center justify-between p-4 rounded-xl cursor-pointer transition-all duration-200 select-none border border-transparent focus:outline-none focus-visible:ring-2 focus-visible:ring-[color:hsl(var(--ring))]
                                    ${item.is_purchased
                                        ? 'text-[color:hsl(var(--muted-foreground))] opacity-50 bg-[color:hsl(var(--muted))]/20'
                                        : 'hover:bg-[color:hsl(var(--card))] hover:shadow-sm hover:border-[color:hsl(var(--border))]'
                                    }`}
                            >
                                <div className="flex items-center gap-4">
                                    {/* Checkbox Custom */}
                                    <div className={`w-6 h-6 rounded-full flex items-center justify-center transition-all duration-300 ring-2 ring-offset-2 ring-offset-[color:hsl(var(--background))]
                                        ${item.is_purchased
                                            ? 'bg-green-500 ring-green-500 scale-90'
                                            : 'bg-transparent ring-[color:hsl(var(--muted-foreground))]/30 group-hover:ring-[color:hsl(var(--primary))]'
                                        }`}
                                    >
                                        {item.is_purchased && <CheckIcon className="w-3.5 h-3.5 text-white stroke-[4]" />}
                                    </div>

                                    {/* Nombre y, debajo, el producto concreto elegido */}
                                    <span className="min-w-0">
                                        <span className={`block text-base font-medium transition-all truncate ${item.is_purchased ? 'line-through decoration-2 decoration-[color:hsl(var(--muted-foreground))]/50' : 'text-[color:hsl(var(--foreground))]'}`}>
                                            {item.name}
                                        </span>
                                        {item.producto && (
                                            <span className="block text-xs text-[color:hsl(var(--muted-foreground))] truncate">
                                                {item.producto.nombre}
                                            </span>
                                        )}
                                    </span>
                                </div>

                                {/* Cantidad */}
                                <div className="flex items-center gap-2">
                                    <button
                                        type="button"
                                        onClick={(e) => { e.stopPropagation(); yaLoTengo(item); }}
                                        className="p-1.5 rounded-md text-[color:hsl(var(--muted-foreground))] opacity-0 group-hover:opacity-100 focus:opacity-100 hover:text-[color:hsl(var(--primary))] hover:bg-[color:hsl(var(--primary))]/10 transition-all cursor-pointer"
                                        title="Ya lo tengo: pasar a la despensa"
                                        aria-label={`Ya tengo ${item.name}: pasar a la despensa`}
                                    >
                                        <ArchiveBoxIcon className="w-4 h-4" />
                                    </button>
                                    {item.is_custom && (
                                        <button
                                            type="button"
                                            onClick={(e) => { e.stopPropagation(); borrarProducto(item.id); }}
                                            className="p-1.5 rounded-md text-[color:hsl(var(--muted-foreground))] opacity-0 group-hover:opacity-100 hover:text-red-500 hover:bg-red-500/10 transition-all cursor-pointer"
                                            title="Quitar de la lista"
                                        >
                                            <TrashIcon className="w-4 h-4" />
                                        </button>
                                    )}
                                    <div className={`text-sm font-mono font-medium px-3 py-1 rounded-md transition-colors
                                    ${item.is_purchased
                                            ? 'bg-transparent text-[color:hsl(var(--muted-foreground))]'
                                            : 'bg-[color:hsl(var(--muted))]/50 text-[color:hsl(var(--foreground))]'
                                        }`}
                                    >
                                        {item.quantity} {normalizeUnit(item.unit)}
                                    </div>

                                    {/* Precio estimado, o invitación a emparejarlo */}
                                    <button
                                        type="button"
                                        onClick={(e) => { e.stopPropagation(); setEmparejando(item); }}
                                        title={item.producto
                                            ? `${item.producto.nombre} · pulsa para cambiarlo`
                                            : 'Elegir el producto de Mercadona para saber el precio'}
                                        className={`text-xs font-mono font-bold px-2 py-1 rounded-md transition-colors cursor-pointer shrink-0 w-20 text-right ${item.coste != null
                                            ? 'text-[color:hsl(var(--primary))] hover:bg-[color:hsl(var(--primary))]/10'
                                            : 'text-[color:hsl(var(--muted-foreground))]/60 hover:text-[color:hsl(var(--primary))] hover:bg-[color:hsl(var(--primary))]/10'
                                            }`}
                                    >
                                        {item.coste != null ? `${item.coste.toFixed(2)} €` : '— €'}
                                    </button>
                                </div>
                            </div>
                        ))}

                    </div>
                    ))}

                    <div className="grid grid-cols-1 gap-1">
                        {/* Estado Vacío */}
                        {shoppingList.items.length === 0 && (
                            <div className="py-16 flex flex-col items-center justify-center text-[color:hsl(var(--muted-foreground))] text-center border-2 border-dashed border-[color:hsl(var(--border))] rounded-2xl mt-4">
                                <div className="w-16 h-16 bg-[color:hsl(var(--muted))]/30 rounded-full flex items-center justify-center mb-4">
                                    <FunnelIcon className="w-8 h-8 opacity-50" />
                                </div>
                                <p className="font-medium text-lg">Tu lista está vacía</p>
                                <p className="text-sm mt-1 max-w-xs opacity-70">
                                    Parece que no hay ingredientes para este rango de fechas. ¡Planifica algunas recetas primero!
                                </p>
                            </div>
                        )}
                    </div>

                    {/* Añadir productos que no vienen de ninguna receta */}
                    <form
                        onSubmit={anyadirProducto}
                        className="mt-6 pt-6 border-t border-[color:hsl(var(--border))] flex flex-col sm:flex-row gap-3"
                    >
                        <input
                            type="text"
                            value={nuevoProducto.name}
                            onChange={e => setNuevoProducto({ ...nuevoProducto, name: e.target.value })}
                            placeholder="Añadir producto (ej: papel higiénico)"
                            className="input flex-1 bg-[color:hsl(var(--background))]"
                        />
                        <div className="flex gap-3">
                            <input
                                type="number"
                                min="0"
                                step="any"
                                value={nuevoProducto.quantity}
                                onChange={e => setNuevoProducto({ ...nuevoProducto, quantity: e.target.value })}
                                placeholder="Cant."
                                className="input w-24 text-center bg-[color:hsl(var(--background))]"
                            />
                            <select
                                value={nuevoProducto.unit}
                                onChange={e => setNuevoProducto({ ...nuevoProducto, unit: e.target.value })}
                                className="input w-32 bg-[color:hsl(var(--background))] text-sm cursor-pointer"
                            >
                                {UNITS.map(u => (
                                    <option key={u.value} value={u.value}>{u.label}</option>
                                ))}
                            </select>
                            <button
                                type="submit"
                                disabled={!nuevoProducto.name.trim()}
                                className="btn-primary px-4 disabled:opacity-50 disabled:cursor-not-allowed"
                            >
                                <PlusIcon className="w-5 h-5" />
                            </button>
                        </div>
                    </form>
                </div>
            )}

            {emparejando && (
                <SelectorProductoModal
                    item={emparejando}
                    onClose={() => setEmparejando(null)}
                    onEmparejado={cargarListaExistente}
                />
            )}
        </div>
    );
};
