import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import api from '../../../api/axios';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';
import { useAuth } from '../../auth/hooks/useAuth';
import { Campo, ErrorFormulario } from '../../auth/components/MarcoAcceso';
import { Seccion } from './Seccion';

const EDITABLES = ['first_name', 'last_name', 'email'];

const CambiarContrasenya = () => {
    const toast = useToast();
    const [abierto, setAbierto] = useState(false);
    const [actual, setActual] = useState('');
    const [nueva, setNueva] = useState('');
    const [error, setError] = useState('');
    const [guardando, setGuardando] = useState(false);

    if (!abierto) {
        return <button type="button" onClick={() => setAbierto(true)} className="boton mt-5 w-full">Cambiar contraseña</button>;
    }

    const cerrar = () => { setAbierto(false); setActual(''); setNueva(''); setError(''); };

    const guardar = async (e) => {
        e.preventDefault();
        setGuardando(true);
        setError('');
        try {
            const { data } = await api.post('users/change_password/', { current_password: actual, new_password: nueva });
            localStorage.setItem('access_token', data.access);
            localStorage.setItem('refresh_token', data.refresh);
            cerrar();
            toast.exito('Contraseña cambiada. Se han cerrado las demás sesiones.');
        } catch (err) {
            setError(mensajeDeError(err, 'No se ha podido cambiar la contraseña'));
        } finally {
            setGuardando(false);
        }
    };

    return (
        <form onSubmit={guardar} className="mt-5 space-y-4 border-t pt-5">
            <Campo etiqueta="Contraseña actual" type="password" value={actual} onChange={e => setActual(e.target.value)} required autoComplete="current-password" />
            <Campo etiqueta="Nueva contraseña" type="password" value={nueva} onChange={e => setNueva(e.target.value)} required minLength={8} autoComplete="new-password" ayuda="Al menos 8 caracteres." />
            <ErrorFormulario>{error}</ErrorFormulario>
            <div className="flex gap-2 *:flex-1">
                <button type="submit" disabled={guardando} className="boton-primario">{guardando ? 'Guardando…' : 'Cambiarla'}</button>
                <button type="button" onClick={cerrar} className="boton">Cancelar</button>
            </div>
        </form>
    );
};

export const MiCuenta = ({ onBorrar }) => {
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
            <CambiarContrasenya />
            <button type="button" onClick={() => { logout(); navigate('/login'); }} className="boton mt-3 w-full">
                Cerrar sesión
            </button>
            <button type="button" onClick={onBorrar} className="mt-3 min-h-11 text-[15px] font-medium text-error">
                Borrar mi cuenta
            </button>
        </Seccion>
    );
};
