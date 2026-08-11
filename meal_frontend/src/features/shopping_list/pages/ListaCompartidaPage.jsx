import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import api from '../../../api/axios';
import { normalizeUnit } from '../../../utils/unitConstants';
import { agruparPorCategoria } from '../../../utils/categorias';
import { ShoppingCartIcon, CheckIcon, SparklesIcon } from '@heroicons/react/24/outline';

/**
 * Lista de la compra en modo público: la abre quien va al supermercado aunque
 * no tenga cuenta. Los tachados son solo suyos y no se guardan en el servidor,
 * para que no pueda alterar la lista de nadie.
 */
export const ListaCompartidaPage = () => {
    const { token } = useParams();

    const [lista, setLista] = useState(null);
    const [error, setError] = useState('');
    const [loading, setLoading] = useState(true);
    const [tachados, setTachados] = useState(() => new Set());

    useEffect(() => {
        api.get(`shared-list/${token}/`)
            .then(res => setLista(res.data))
            .catch(() => setError('Este enlace no existe o ha dejado de estar disponible.'))
            .finally(() => setLoading(false));
    }, [token]);

    const alternar = (id) => {
        setTachados(previos => {
            const copia = new Set(previos);
            if (copia.has(id)) copia.delete(id); else copia.add(id);
            return copia;
        });
    };

    if (loading) return (
        <div className="min-h-screen flex flex-col items-center justify-center text-[color:hsl(var(--muted-foreground))] animate-pulse bg-[color:hsl(var(--background))]">
            <SparklesIcon className="w-10 h-10 mb-4 text-[color:hsl(var(--primary))]" />
            <p>Cargando la lista...</p>
        </div>
    );

    if (error) return (
        <div className="min-h-screen flex flex-col items-center justify-center p-6 text-center bg-[color:hsl(var(--background))]">
            <ShoppingCartIcon className="w-12 h-12 mb-4 text-[color:hsl(var(--muted-foreground))] opacity-40" />
            <h1 className="text-xl font-bold text-[color:hsl(var(--foreground))]">Lista no disponible</h1>
            <p className="text-[color:hsl(var(--muted-foreground))] mt-2 max-w-sm">{error}</p>
        </div>
    );

    const grupos = agruparPorCategoria(lista.items);
    const pendientes = lista.items.filter(i => !tachados.has(i.id)).length;

    return (
        <div className="min-h-screen bg-[color:hsl(var(--background))] font-sans">
            <div className="max-w-2xl mx-auto px-4 py-8 pb-24 space-y-6">
                <header className="space-y-1">
                    <div className="flex items-center gap-2 text-[color:hsl(var(--primary))]">
                        <ShoppingCartIcon className="w-6 h-6" />
                        <span className="font-bold">Lista de la compra</span>
                    </div>
                    <p className="text-sm text-[color:hsl(var(--muted-foreground))]">
                        Del {lista.start_date} al {lista.end_date} · {pendientes} por comprar
                    </p>
                </header>

                {grupos.map(grupo => (
                    <section key={grupo.value} className="space-y-1">
                        <h2 className="text-xs font-bold uppercase tracking-wider text-[color:hsl(var(--muted-foreground))] px-1 flex items-center gap-2">
                            <span aria-hidden="true">{grupo.emoji}</span> {grupo.label}
                        </h2>

                        {grupo.items.map(item => {
                            const tachado = tachados.has(item.id);
                            return (
                                <button
                                    key={item.id}
                                    type="button"
                                    onClick={() => alternar(item.id)}
                                    aria-pressed={tachado}
                                    className={`w-full flex items-center justify-between gap-4 p-3.5 rounded-xl border border-transparent transition-all text-left cursor-pointer ${tachado
                                        ? 'opacity-50 bg-[color:hsl(var(--muted))]/20'
                                        : 'hover:bg-[color:hsl(var(--card))] hover:border-[color:hsl(var(--border))]'
                                        }`}
                                >
                                    <span className="flex items-center gap-3 min-w-0">
                                        <span className={`w-6 h-6 shrink-0 rounded-full flex items-center justify-center ring-2 transition-all ${tachado
                                            ? 'bg-green-500 ring-green-500'
                                            : 'ring-[color:hsl(var(--muted-foreground))]/30'
                                            }`}>
                                            {tachado && <CheckIcon className="w-3.5 h-3.5 text-white stroke-[4]" />}
                                        </span>
                                        <span className={`font-medium truncate ${tachado ? 'line-through' : 'text-[color:hsl(var(--foreground))]'}`}>
                                            {item.name}
                                        </span>
                                    </span>

                                    <span className="text-sm font-mono text-[color:hsl(var(--muted-foreground))] shrink-0">
                                        {item.quantity} {normalizeUnit(item.unit)}
                                    </span>
                                </button>
                            );
                        })}
                    </section>
                ))}

                {lista.items.length === 0 && (
                    <p className="py-16 text-center text-[color:hsl(var(--muted-foreground))]">
                        La lista está vacía.
                    </p>
                )}
            </div>
        </div>
    );
};
