import { useState } from 'react';
import api from '../../../api/axios';
import { Plegable } from '../../../components/Plegable';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';
import { useAuth } from '../../auth/hooks/useAuth';
import { Seccion } from './Seccion';

/** Cambiar de casa o crear otra: la de los padres, el piso de estudiantes... */
export const OtrasCasas = () => {
    const { grupos, activeGroup, selectGroup, recargarGrupos } = useAuth();
    const toast = useToast();
    const [nombre, setNombre] = useState('');
    const [creando, setCreando] = useState(false);

    const crear = async (e) => {
        e.preventDefault();
        setCreando(true);
        try {
            const { data } = await api.post('groups/', { name: nombre.trim() });
            selectGroup(data);
            await recargarGrupos();
            setNombre('');
            toast.exito(`Ahora estás en ${data.name}`);
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se ha podido crear'));
        } finally {
            setCreando(false);
        }
    };

    const otras = grupos.filter(g => g.id !== activeGroup?.id);
    const formulario = (
        <form onSubmit={crear} className="flex gap-2">
            <label className="min-w-0 flex-1">
                <span className="sr-only">Nombre de la casa nueva</span>
                <input value={nombre} onChange={e => setNombre(e.target.value)} required maxLength={100} placeholder="Nombre" autoComplete="off" className="campo" />
            </label>
            <button type="submit" disabled={creando || !nombre.trim()} className="boton min-h-11">Crear</button>
        </form>
    );

    if (!activeGroup && otras.length === 0) {
        return (
            <Seccion titulo="Crea tu casa">
                <p className="nota mb-3">Es donde se guardan el menú y la compra. Puedes invitar a quien viva contigo.</p>
                {formulario}
            </Seccion>
        );
    }

    return (
        <section className="border-t py-2.5">
            {otras.length > 0 && <h2 className="pt-2.5 font-semibold">Otras casas</h2>}
            <ul className="divide-y">
                {otras.map(g => (
                    <li key={g.id} className="flex min-h-12 items-center justify-between gap-3">
                        <span className="min-w-0 break-words">{g.name}</span>
                        <button type="button" onClick={() => selectGroup(g)} className="min-h-11 shrink-0 text-[15px] font-medium">Cambiar a esta</button>
                    </li>
                ))}
            </ul>
            <Plegable titulo="Crear otra casa" nota="Con su propio menú y su compra: la de los padres, la de la playa…">{formulario}</Plegable>
        </section>
    );
};
