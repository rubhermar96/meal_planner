import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import api from '../../../api/axios';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';
import { useAuth } from '../../auth/hooks/useAuth';
import { Campo } from '../../auth/components/MarcoAcceso';
import { Seccion } from './Seccion';

const EDITABLES = ['first_name', 'last_name', 'email'];

export const MiCuenta = () => {
    const { user, logout, recargarGrupos } = useAuth();
    const navigate = useNavigate();
    const toast = useToast();
    const [guardado, setGuardado] = useState(null);
    const [datos, setDatos] = useState(null);

    useEffect(() => {
        let vigente = true;
        api.get('users/me/')
            .then(({ data }) => { if (vigente) { setGuardado(data); setDatos(data); } })
            .catch(error => toast.error(mensajeDeError(error, 'No se ha podido cargar tu cuenta')));
        return () => { vigente = false; };
    }, [toast]);

    const guardar = async (e) => {
        e.preventDefault();
        try {
            const { data } = await api.patch('users/me/', Object.fromEntries(EDITABLES.map(k => [k, datos[k].trim()])));
            setGuardado(data);
            setDatos(data);
            toast.exito('Cuenta guardada');
            recargarGrupos().catch(() => {});   // El nombre sale en la lista de la casa
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se ha podido guardar'));
        }
    };

    const campo = (k) => ({ value: datos[k], onChange: e => setDatos({ ...datos, [k]: e.target.value }) });
    const hayCambios = datos && EDITABLES.some(k => datos[k] !== guardado[k]);

    return (
        <Seccion titulo="Tu cuenta">
            <p className="mb-3 text-apagado">{user.username}</p>
            {datos && (
                <form onSubmit={guardar} className="space-y-4">
                    <div className="grid grid-cols-2 gap-3">
                        <Campo etiqueta="Nombre" {...campo('first_name')} maxLength={150} autoComplete="given-name" />
                        <Campo etiqueta="Apellidos" {...campo('last_name')} maxLength={150} autoComplete="family-name" />
                    </div>
                    <Campo etiqueta="Correo" type="email" {...campo('email')} required autoComplete="email" />
                    {hayCambios && <button type="submit" className="boton-primario w-full">Guardar cambios</button>}
                </form>
            )}
            <button type="button" onClick={() => { logout(); navigate('/login'); }} className="boton mt-5 w-full">
                Cerrar sesión
            </button>
        </Seccion>
    );
};
