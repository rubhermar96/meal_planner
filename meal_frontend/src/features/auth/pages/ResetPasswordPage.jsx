import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import api from '../../../api/axios';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';
import { Campo, ErrorFormulario, MarcoAcceso } from '../components/MarcoAcceso';

export const ResetPasswordPage = () => {
    // El enlace del correo es /reset-password/<uid>/<token>
    const { uid, token } = useParams();
    const navigate = useNavigate();
    const toast = useToast();

    const [password, setPassword] = useState('');
    const [repetida, setRepetida] = useState('');
    const [error, setError] = useState('');
    const [enviando, setEnviando] = useState(false);

    const guardar = async (e) => {
        e.preventDefault();
        if (password !== repetida) {
            setError('Las dos contraseñas no coinciden.');
            return;
        }
        setError('');
        setEnviando(true);
        try {
            await api.post('password-reset/confirm/', { uid, token, new_password: password });
            toast.exito('Contraseña cambiada. Ya puedes iniciar sesión.');
            navigate('/login');
        } catch (err) {
            setError(mensajeDeError(err, 'No se ha podido cambiar la contraseña'));
            setEnviando(false);
        }
    };

    return (
        <MarcoAcceso
            titulo="Nueva contraseña"
            pie={<Link to="/login" className="enlace text-tinta">Volver a iniciar sesión</Link>}
        >
            <form onSubmit={guardar} className="space-y-4">
                <Campo etiqueta="Nueva contraseña" type="password" value={password} onChange={e => setPassword(e.target.value)} autoComplete="new-password" minLength={8} ayuda="Al menos 8 caracteres." required />
                <Campo etiqueta="Repítela" type="password" value={repetida} onChange={e => setRepetida(e.target.value)} autoComplete="new-password" required />
                <ErrorFormulario>{error}</ErrorFormulario>
                <button type="submit" disabled={enviando} className="boton-primario w-full">
                    {enviando ? 'Guardando…' : 'Guardar contraseña'}
                </button>
            </form>
        </MarcoAcceso>
    );
};
