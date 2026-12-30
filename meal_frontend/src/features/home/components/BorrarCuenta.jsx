import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import api from '../../../api/axios';
import { Hoja } from '../../../components/Hoja';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';
import { Campo, ErrorFormulario } from '../../auth/components/MarcoAcceso';
import { useAuth } from '../../auth/hooks/useAuth';

/** Última pregunta antes de borrar la cuenta. Pide la contraseña porque no se puede deshacer. */
export const BorrarCuenta = ({ onCerrar }) => {
    const { logout } = useAuth();
    const navigate = useNavigate();
    const toast = useToast();
    const [password, setPassword] = useState('');
    const [error, setError] = useState('');
    const [borrando, setBorrando] = useState(false);

    const borrar = async (e) => {
        e.preventDefault();
        setBorrando(true);
        setError('');
        try {
            await api.post('users/delete_account/', { password });
            logout();
            navigate('/login', { replace: true });
            toast.exito('Tu cuenta se ha borrado');
        } catch (err) {
            setError(mensajeDeError(err, 'No se ha podido borrar la cuenta'));
            setBorrando(false);
        }
    };

    return (
        <Hoja titulo="¿Borrar tu cuenta?" sub="No se puede deshacer." onCerrar={onCerrar}>
            <p>
                Se borrarán tus recetas y tus datos. En las casas que compartes, los demás
                conservan el menú; las que solo son tuyas se borran enteras.
            </p>
            <form onSubmit={borrar} className="mt-5 space-y-4">
                <Campo etiqueta="Tu contraseña" type="password" value={password} onChange={e => setPassword(e.target.value)} required autoComplete="current-password" />
                <ErrorFormulario>{error}</ErrorFormulario>
                <div className="flex gap-2 *:flex-1">
                    <button type="submit" disabled={borrando || !password} className="boton text-error">Borrar mi cuenta</button>
                    <button type="button" onClick={onCerrar} className="boton">Cancelar</button>
                </div>
            </form>
        </Hoja>
    );
};
