import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { PlusIcon, StarIcon } from '@heroicons/react/24/outline';
import { StarIcon as StarSolidIcon } from '@heroicons/react/24/solid';
import api from '../../../api/axios';
import { Aviso } from '../../../components/Aviso';
import { Pagina } from '../../../components/Pagina';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';
import { haceCuanto } from '../../../utils/fechas';
import { useAuth } from '../../auth/hooks/useAuth';
import { costePorPersona, masBaratas } from '../coste';
import { encaja } from '../orden';
import { useCostes } from '../useCostes';
import { useRecetario } from '../useRecetario';

export const RecipesPage = () => {
    const { user, activeGroup } = useAuth();
    const toast = useToast();
    const { recetas, setRecetas, historial, cargar } = useRecetario(activeGroup?.id);
    const { costes, cargarCostes } = useCostes(activeGroup?.id);

    const [busqueda, setBusqueda] = useState('');
    const [filtro, setFiltro] = useState('todas');

    useEffect(() => {
        // Pide datos y los guarda al llegar: no hay ningún setState inmediato.
        cargar();
        cargarCostes();
    }, [cargar, cargarCostes]);

    const marcar = (id, valor) => setRecetas(previas => previas.map(r => (r.id === id ? { ...r, is_favorite: valor } : r)));

    const alternarFavorita = async (receta) => {
        marcar(receta.id, !receta.is_favorite);
        try {
            await api.post(`meals/${receta.id}/toggle_favorite/`);
        } catch (error) {
            marcar(receta.id, receta.is_favorite);
            toast.error(mensajeDeError(error, 'No se ha podido guardar'));
        }
    };

    const todas = recetas ?? [];
    const esMia = (receta) => receta.owner_name === user.username;
    const filtros = [
        ['todas', 'Todas', () => true],
        ['favoritas', 'Favoritas', r => r.is_favorite],
        // Solo tiene sentido si hay recetas de alguien más.
        ...(todas.some(r => !esMia(r)) ? [['mias', 'Mías', esMia]] : []),
        ...(Object.keys(costes).length ? [['baratas', 'Más baratas', () => true]] : []),
    ];
    const cumple = (filtros.find(([clave]) => clave === filtro) ?? filtros[0])[2];
    const encontradas = todas.filter(r => cumple(r) && encaja(r, busqueda));
    const visibles = filtro === 'baratas' ? masBaratas(encontradas, costes) : encontradas;

    const detalle = (r) => [
        r.prep_minutes && `${r.prep_minutes} min`,
        !esMia(r) && `de ${r.owner_name}`,
        haceCuanto(historial[r.id]?.last),
        costePorPersona(costes[r.id]),
    ].filter(Boolean).join(' · ');

    return (
        <Pagina
            titulo="Recetas"
            sub={recetas && `${todas.length} receta${todas.length === 1 ? '' : 's'}`}
            ancho="lg:max-w-[720px]"
            acciones={
                <>
                    <Link to="/recipes/new" aria-label="Nueva receta" className="boton-icono lg:hidden">
                        <PlusIcon className="size-[22px]" />
                    </Link>
                    <Link to="/recipes/new" className="boton-primario ml-auto hidden min-h-11 text-[15px] lg:inline-flex">Nueva receta</Link>
                </>
            }
        >
            {recetas === null ? <Aviso>Cargando…</Aviso> : todas.length === 0 ? (
                <Aviso accion={<Link to="/recipes/new" className="boton-primario">Escribir la primera</Link>}>
                    Aún no hay recetas.
                </Aviso>
            ) : (
                <>
                    <label>
                        <span className="sr-only">Buscar por nombre o ingrediente</span>
                        <input type="search" value={busqueda} onChange={e => setBusqueda(e.target.value)} placeholder="Buscar por nombre o ingrediente" autoComplete="off" className="campo" />
                    </label>

                    <div role="group" aria-label="Filtrar recetas" className="flex gap-4 overflow-x-auto py-1.5 [scrollbar-width:none]">
                        {filtros.map(([clave, nombre]) => (
                            <button
                                key={clave}
                                type="button"
                                aria-pressed={filtro === clave}
                                onClick={() => setFiltro(clave)}
                                className={`min-h-11 min-w-11 text-left text-[15px] font-medium whitespace-nowrap ${filtro === clave ? '' : 'text-apagado hover:text-tinta'}`}
                            >
                                <span className={`border-b-[1.5px] pb-1 ${filtro === clave ? 'border-tinta' : 'border-transparent'}`}>{nombre}</span>
                            </button>
                        ))}
                    </div>

                    {visibles.length === 0 && (
                        <Aviso>
                            {busqueda.trim() ? `Ninguna receta con «${busqueda.trim()}».` : 'Marca con la estrella las que más os gusten y aparecerán aquí.'}
                        </Aviso>
                    )}

                    <ul className="divide-y">
                        {visibles.map(r => (
                            <li key={r.id} className="flex items-center">
                                <Link to={`/recipes/${r.id}?personas=${activeGroup?.default_servings ?? r.base_servings}`} className="flex min-h-[60px] min-w-0 flex-1 items-center gap-3 py-2 text-left">
                                    <span className="min-w-0 flex-1">
                                        <span className="block leading-[21px] font-medium break-words">{r.name}</span>
                                        <span className="nota block">{detalle(r)}</span>
                                    </span>
                                    {r.image && <img src={r.image} alt="" loading="lazy" className="size-11 rounded-md object-cover" />}
                                </Link>
                                <button
                                    type="button"
                                    onClick={() => alternarFavorita(r)}
                                    aria-pressed={r.is_favorite}
                                    aria-label={`Favorita: ${r.name}`}
                                    className="boton-icono -mr-2.5"
                                >
                                    {r.is_favorite ? <StarSolidIcon className="size-5" /> : <StarIcon className="size-5 text-tenue" />}
                                </button>
                            </li>
                        ))}
                    </ul>
                </>
            )}
        </Pagina>
    );
};
