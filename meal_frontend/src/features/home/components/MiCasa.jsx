import { useEffect, useRef, useState } from 'react';
import { XMarkIcon } from '@heroicons/react/24/outline';
import api from '../../../api/axios';
import { Contador } from '../../../components/Contador';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';
import { useAuth } from '../../auth/hooks/useAuth';
import { Seccion } from './Seccion';

/** La casa activa: cómo se llama, cuántos comen y quién está. */
export const MiCasa = ({ onQuitar, onSalir }) => {
    const { user, activeGroup: casa, recargarGrupos, selectGroup } = useAuth();
    const toast = useToast();
    const [nombre, setNombre] = useState(casa.name);
    const [invitado, setInvitado] = useState('');
    const [enviando, setEnviando] = useState(false);

    const guardar = async (cambio) => {
        try {
            const { data } = await api.patch(`groups/${casa.id}/`, cambio);
            selectGroup(data);
            await recargarGrupos();
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se ha podido guardar'));
            setNombre(casa.name);
            await recargarGrupos().catch(() => {});
        }
    };

    // Se responde al momento y se guarda cuando se deja de pulsar.
    const temporizador = useRef(null);
    useEffect(() => () => clearTimeout(temporizador.current), []);
    const cambiarPersonas = (n) => {
        selectGroup({ ...casa, default_servings: n });
        clearTimeout(temporizador.current);
        temporizador.current = setTimeout(() => guardar({ default_servings: n }), 500);
    };

    const guardarNombre = () => {
        const limpio = nombre.trim();
        if (!limpio) setNombre(casa.name);
        else if (limpio !== casa.name) guardar({ name: limpio });
    };

    const invitar = async (e) => {
        e.preventDefault();
        setEnviando(true);
        try {
            const { data } = await api.post(`groups/${casa.id}/invite/`, { username: invitado.trim() });
            toast.exito(data.status);
            setInvitado('');
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se ha podido invitar'));
        } finally {
            setEnviando(false);
        }
    };

    const miembros = casa.members_detail ?? [];

    return (
        <Seccion titulo="Nuestra casa">
            <form onSubmit={(e) => { e.preventDefault(); e.currentTarget.querySelector('input').blur(); }}>
                <label className="block text-sm font-medium">
                    Nombre
                    <input value={nombre} onChange={e => setNombre(e.target.value)} onBlur={guardarNombre} maxLength={100} className="campo mt-1.5" />
                </label>
            </form>

            <div className="mt-4 flex items-center justify-between gap-4">
                <p>
                    Personas habituales
                    <span className="nota block">Cada plato nuevo se añade para este número.</span>
                </p>
                <Contador valor={casa.default_servings ?? 2} onCambiar={cambiarPersonas} />
            </div>

            <h3 className="rotulo mt-5 mb-1">Comparten menú, recetas y compra</h3>
            <ul className="divide-y">
                {miembros.map(m => (
                    <li key={m.id} className="flex min-h-11 items-center justify-between gap-3">
                        <span className="min-w-0 break-words">
                            {m.first_name || m.username}{m.username === user.username && <span className="text-apagado"> (tú)</span>}
                        </span>
                        {m.username !== user.username && (
                            <button type="button" onClick={() => onQuitar(m)} aria-label={`Quitar a ${m.username} de la casa`} className="boton-icono -mr-2.5 text-apagado">
                                <XMarkIcon className="size-5" />
                            </button>
                        )}
                    </li>
                ))}
            </ul>

            <form onSubmit={invitar} className="mt-3 flex gap-2">
                <label className="min-w-0 flex-1">
                    <span className="sr-only">Usuario o correo de quien quieres invitar</span>
                    <input value={invitado} onChange={e => setInvitado(e.target.value)} required placeholder="Usuario o correo" autoCapitalize="none" autoComplete="off" className="campo" />
                </label>
                <button type="submit" disabled={enviando || !invitado.trim()} className="boton min-h-11">Invitar</button>
            </form>

            <button type="button" onClick={onSalir} className="mt-3 min-h-11 text-[15px] font-medium text-error">
                Salir de esta casa
            </button>
        </Seccion>
    );
};
