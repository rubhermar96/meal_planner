import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import api, { listaDe } from '../../../api/axios';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';
import { useAuth } from '../../auth/hooks/useAuth';
import { StarIcon as StarSolidIcon } from '@heroicons/react/24/solid';
import {
    PlusIcon,
    StarIcon,
    UserIcon,
    MagnifyingGlassIcon,
    FunnelIcon,
    SparklesIcon
} from '@heroicons/react/24/outline';

export const RecipesPage = () => {
    const [recipes, setRecipes] = useState([]);
    const [loading, setLoading] = useState(true);
    // La API está paginada: sin esto, a partir de la receta 101 el resto
    // desaparecía del listado sin ningún aviso.
    const [siguientePagina, setSiguientePagina] = useState(null);
    const [cargandoMas, setCargandoMas] = useState(false);
    const toast = useToast();
    const { user } = useAuth();

    // --- ESTADOS PARA FILTROS ---
    const [searchTerm, setSearchTerm] = useState("");
    const [filterType, setFilterType] = useState("all"); // 'all' | 'mine' | 'favorites'

    useEffect(() => {
        fetchRecipes();
        // Solo en la carga inicial: las siguientes páginas las pide "Cargar más".
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);

    const fetchRecipes = async () => {
        try {
            const res = await api.get('meals/');
            setRecipes(listaDe(res));
            setSiguientePagina(res.data?.next ?? null);
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se pudieron cargar las recetas'));
        } finally {
            setLoading(false);
        }
    };

    const cargarMas = async () => {
        if (!siguientePagina) return;
        setCargandoMas(true);
        try {
            const res = await api.get(siguientePagina);
            setRecipes(previas => [...previas, ...listaDe(res)]);
            setSiguientePagina(res.data?.next ?? null);
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se pudieron cargar más recetas'));
        } finally {
            setCargandoMas(false);
        }
    };

    // --- LÓGICA DE FILTRADO ---
    const alternarFavorita = async (meal) => {
        // Se actualiza la pantalla antes de que responda el servidor.
        const previas = recipes;
        setRecipes(previas.map(r =>
            r.id === meal.id ? { ...r, is_favorite: !r.is_favorite } : r
        ));
        try {
            await api.post(`meals/${meal.id}/toggle_favorite/`);
        } catch (error) {
            setRecipes(previas);
            toast.error(mensajeDeError(error, 'No se pudo cambiar la favorita'));
        }
    };

    const filteredRecipes = recipes.filter((meal) => {
        const textLower = searchTerm.toLowerCase();
        const matchesText =
            meal.name.toLowerCase().includes(textLower) ||
            meal.ingredients.some(ing => ing.ingredient_name.toLowerCase().includes(textLower));

        const matchesType =
            filterType === 'mine' ? meal.owner_name === user?.username
            : filterType === 'favorites' ? meal.is_favorite
            : true;

        return matchesText && matchesType;
    });

    // --- RENDERIZADO DE CARGA ---
    if (loading) return (
        <div className="min-h-[60vh] flex flex-col items-center justify-center text-muted-foreground animate-pulse">
            <SparklesIcon className="w-10 h-10 mb-4 text-[color:hsl(var(--primary))]" />
            <p>Preparando la cocina...</p>
        </div>
    );

    return (
        <div className="space-y-8 pb-20 fade-in">

            {/* --- CABECERA --- */}
            <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
                <div>
                    <h1 className="text-3xl font-bold tracking-tight text-[color:hsl(var(--foreground))]">
                        Libro de Recetas
                    </h1>
                    <p className="text-[color:hsl(var(--muted-foreground))] mt-1">
                        Tienes <span className="font-bold text-[color:hsl(var(--foreground))]">{recipes.length}</span> platos listos para cocinar.
                    </p>
                </div>

                <Link
                    to="/recipes/new"
                    className="btn-primary shadow-lg shadow-pink-500/20"
                >
                    <PlusIcon className="w-5 h-5 mr-2" /> Nueva Receta
                </Link>
            </div>

            {/* --- BARRA DE HERRAMIENTAS (Glassmorphism) --- */}
            <div className="flex flex-col md:flex-row gap-4">

                {/* Buscador */}
                <div className="relative flex-1">
                    <MagnifyingGlassIcon className="absolute left-3 top-2.5 h-5 w-5 text-[color:hsl(var(--muted-foreground))]" />
                    <input
                        type="text"
                        className="input pl-10 bg-[color:hsl(var(--card))]"
                        placeholder="Buscar por nombre o ingrediente..."
                        value={searchTerm}
                        onChange={(e) => setSearchTerm(e.target.value)}
                    />
                </div>

                {/* Filtros (Segmented Control) */}
                <div className="bg-[color:hsl(var(--input))] p-1 rounded-lg flex shrink-0">
                    <button
                        onClick={() => setFilterType('all')}
                        className={`px-4 py-1.5 text-sm font-medium rounded-md transition-all ${filterType === 'all'
                                ? 'bg-[color:hsl(var(--background))] text-[color:hsl(var(--foreground))] shadow-sm'
                                : 'text-[color:hsl(var(--muted-foreground))] hover:text-[color:hsl(var(--foreground))]'
                            }`}
                    >
                        Todas
                    </button>
                    <button
                        onClick={() => setFilterType('favorites')}
                        className={`px-4 py-1.5 text-sm font-medium rounded-md transition-all flex items-center gap-1.5 cursor-pointer ${filterType === 'favorites'
                            ? 'bg-[color:hsl(var(--background))] text-amber-600 dark:text-amber-400 shadow-sm font-bold'
                            : 'text-[color:hsl(var(--muted-foreground))] hover:text-[color:hsl(var(--foreground))]'
                            }`}
                    >
                        <StarIcon className="w-4 h-4" /> Favoritas
                    </button>
                    <button
                        onClick={() => setFilterType('mine')}
                        className={`px-4 py-1.5 text-sm font-medium rounded-md transition-all ${filterType === 'mine'
                                ? 'bg-[color:hsl(var(--background))] text-[color:hsl(var(--primary))] shadow-sm font-bold'
                                : 'text-[color:hsl(var(--muted-foreground))] hover:text-[color:hsl(var(--foreground))]'
                            }`}
                    >
                        Solo Mías
                    </button>
                </div>
            </div>

            {/* --- GRID DE RECETAS --- */}
            {filteredRecipes.length > 0 ? (
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
                    {filteredRecipes.map((meal) => {
                        const isOwner = meal.owner_name === user?.username;

                        return (
                            <Link
                                to={`/recipes/${meal.id}`}
                                key={meal.id}
                                className="card group overflow-hidden hover:ring-2 hover:ring-[color:hsl(var(--ring))] hover:ring-offset-2 hover:ring-offset-[color:hsl(var(--background))] transition-all duration-300 flex flex-col h-full"
                            >
                                {/* IMAGEN */}
                                <div className="aspect-[4/3] overflow-hidden relative bg-[color:hsl(var(--muted))]">
                                    {meal.image ? (
                                        <img
                                            src={meal.image}
                                            alt={meal.name}
                                            className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500"
                                        />
                                    ) : (
                                        <div className="w-full h-full flex items-center justify-center text-4xl text-[color:hsl(var(--muted-foreground))]/40">
                                            🍳
                                        </div>
                                    )}

                                    {/* Estrella de favorita */}
                                    <button
                                        type="button"
                                        onClick={(e) => {
                                            // La tarjeta entera es un enlace al detalle.
                                            e.preventDefault();
                                            e.stopPropagation();
                                            alternarFavorita(meal);
                                        }}
                                        title={meal.is_favorite ? 'Quitar de favoritas' : 'Marcar como favorita'}
                                        aria-label={meal.is_favorite ? 'Quitar de favoritas' : 'Marcar como favorita'}
                                        className="absolute top-3 left-3 p-1.5 rounded-full bg-[color:hsl(var(--background))]/90 backdrop-blur shadow-sm hover:scale-110 transition-transform cursor-pointer"
                                    >
                                        {meal.is_favorite
                                            ? <StarSolidIcon className="w-4 h-4 text-amber-500" />
                                            : <StarIcon className="w-4 h-4 text-[color:hsl(var(--muted-foreground))]" />}
                                    </button>

                                    {/* Badge "Mía" */}
                                    {isOwner && (
                                        <div className="absolute top-3 right-3">
                                            <span className="bg-[color:hsl(var(--background))]/90 backdrop-blur text-[color:hsl(var(--primary))] text-[10px] font-bold px-2 py-1 rounded-full border border-[color:hsl(var(--primary))]/20 shadow-sm">
                                                MÍA
                                            </span>
                                        </div>
                                    )}
                                </div>

                                {/* CONTENIDO */}
                                <div className="p-4 flex-1 flex flex-col">
                                    <h3 className="font-bold text-lg text-[color:hsl(var(--foreground))] mb-1 leading-tight group-hover:text-[color:hsl(var(--primary))] transition-colors">
                                        {meal.name}
                                    </h3>

                                    <p className="text-sm text-[color:hsl(var(--muted-foreground))] mb-4 line-clamp-2 leading-relaxed">
                                        {meal.ingredients.length > 0
                                            ? meal.ingredients.map(i => i.ingredient_name).join(', ')
                                            : "Sin ingredientes detallados"}
                                    </p>

                                    <div className="mt-auto pt-4 border-t border-[color:hsl(var(--border))] flex items-center justify-between text-xs font-medium text-[color:hsl(var(--muted-foreground))]">
                                        <span className="flex items-center gap-1.5">
                                            <UserIcon className="w-3.5 h-3.5" />
                                            {isOwner ? 'Tú' : meal.owner_name}
                                        </span>
                                        <span className="bg-[color:hsl(var(--secondary))]/30 text-[color:hsl(var(--secondary-foreground))] px-2 py-0.5 rounded-md">
                                            {meal.base_servings} rac.
                                        </span>
                                    </div>
                                </div>
                            </Link>
                        );
                    })}
                    {/* Solo aparece si el servidor dice que quedan más */}
                    {siguientePagina && (
                        <div className="col-span-full flex justify-center pt-4">
                            <button
                                type="button"
                                onClick={cargarMas}
                                disabled={cargandoMas}
                                className="px-6 py-2.5 rounded-lg border border-[color:hsl(var(--border))] font-bold text-sm text-[color:hsl(var(--foreground))] hover:bg-[color:hsl(var(--muted))] transition-colors disabled:opacity-60 cursor-pointer"
                            >
                                {cargandoMas ? 'Cargando…' : 'Cargar más recetas'}
                            </button>
                        </div>
                    )}
                </div>
            ) : (
                /* --- ESTADO VACÍO --- */
                <div className="flex flex-col items-center justify-center py-20 text-center card border-dashed bg-[color:hsl(var(--muted))]/20">
                    <div className="w-16 h-16 bg-[color:hsl(var(--muted))] rounded-full flex items-center justify-center mb-4 text-[color:hsl(var(--muted-foreground))]">
                        <FunnelIcon className="w-8 h-8" />
                    </div>
                    <h3 className="text-lg font-bold text-[color:hsl(var(--foreground))]">No se encontraron recetas</h3>
                    <p className="text-[color:hsl(var(--muted-foreground))] mt-1 max-w-sm">
                        Intenta ajustar los filtros o busca otro ingrediente.
                    </p>
                    {filterType !== 'all' && (
                        <button
                            onClick={() => setFilterType('all')}
                            className="mt-4 text-[color:hsl(var(--primary))] font-bold hover:underline text-sm"
                        >
                            Ver recetas del grupo
                        </button>
                    )}
                </div>
            )}
        </div>
    );
};
