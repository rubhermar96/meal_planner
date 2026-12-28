import { useState } from 'react';
import api from '../../../api/axios';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';
import { useAuth } from '../../auth/hooks/useAuth';
import { Seccion } from './Seccion';

export const Invitaciones = () => {
    const { invitaciones, recargarGrupos, selectGroup } = useAuth();
    const toast = useToast();
    const [ocupado, setOcupado] = useState(false);

    if (invitaciones.length === 0) return null;

    const responder = async (invitacion, respuesta) => {
        setOcupado(true);
        try {
            const { data } = await api.post(`invitations/${invitacion.id}/${respuesta}/`);
            // Quien acepta una invitación quiere ver esa casa, no seguir en la suya.
            if (respuesta === 'accept') selectGroup(data.group);
            await recargarGrupos();
            toast.exito(data.status);
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se ha podido responder'));
        } finally {
            setOcupado(false);
        }
    };

    return (
        <Seccion titulo="Invitaciones">
            {invitaciones.map(inv => (
                <div key={inv.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 py-1">
                    <p className="min-w-48 flex-1">
                        {inv.invited_by_name ?? 'Alguien'} te invita a <strong className="font-semibold">{inv.group_name}</strong>
                    </p>
                    <div className="flex gap-2">
                        <button type="button" disabled={ocupado} onClick={() => responder(inv, 'accept')} className="boton-primario min-h-11">Unirme</button>
                        <button type="button" disabled={ocupado} onClick={() => responder(inv, 'reject')} className="boton min-h-11">Rechazar</button>
                    </div>
                </div>
            ))}
        </Seccion>
    );
};
