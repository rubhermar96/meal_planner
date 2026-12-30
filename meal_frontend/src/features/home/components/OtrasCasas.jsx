import { useState } from 'react';
import api from '../../../api/axios';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';
import { useAuth } from '../../auth/hooks/useAuth';
import { Seccion } from './Seccion';

/** Crear la casa si no se está en ninguna, o cambiar entre las que haya. */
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
    if (!activeGroup && otras.length === 0) {
        return (
            <Seccion titulo="Crea tu casa">
                <p className="nota mb-3">Es donde se guardan el menú y la compra. Puedes invitar a quien viva contigo.</p>
                <form onSubmit={crear} className="flex gap-2">
                    <label className="min-w-0 flex-1">
                        <span className="sr-only">Nombre de la casa nueva</span>
                        <input value={nombre} onChange={e => setNombre(e.target.value)} required maxLength={100} placeholder="Nombre" autoComplete="off" className="campo" />
                    </label>
                    <button type="submit" disabled={creando || !nombre.trim()} className="boton min-h-11">Crear</button>
                </form>
            </Seccion>
        );
    }

    if (otras.length === 0) return null;

    return (
        <Seccion titulo="Otras casas">
            <ul className="divide-y">
                {otras.map(g => (
                    <li key={g.id} className="flex min-h-12 items-center justify-between gap-3">
                        <span className="min-w-0 break-words">{g.name}</span>
                        <button type="button" onClick={() => selectGroup(g)} className="min-h-11 shrink-0 text-[15px] font-medium">Cambiar a esta</button>
                    </li>
                ))}
            </ul>
        </Seccion>
    );
};
