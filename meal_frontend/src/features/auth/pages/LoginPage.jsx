import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { mensajeDeError } from '../../../utils/errores';
import { Campo, ErrorFormulario, MarcoAcceso } from '../components/MarcoAcceso';
import { useAuth } from '../hooks/useAuth';

export const LoginPage = () => {
    const [username, setUsername] = useState('');
    const [password, setPassword] = useState('');
    const [error, setError] = useState('');
    const [enviando, setEnviando] = useState(false);
    const { login } = useAuth();
    const navigate = useNavigate();

    const entrar = async (e) => {
        e.preventDefault();
        setError('');
        setEnviando(true);
        try {
            await login(username.trim(), password);
            navigate('/');
        } catch (err) {
            // 401 es credenciales; el resto (servidor caído, red) merece su
            // propio mensaje en lugar de culpar a la contraseña.
            setError(err.response?.status === 401
                ? 'El usuario o la contraseña no son correctos.'
                : mensajeDeError(err, 'No se ha podido iniciar sesión'));
            setEnviando(false);
        }
    };

    return (
        <MarcoAcceso
            titulo="Iniciar sesión"
            pie={<>¿Primera vez? <Link to="/register" className="enlace text-tinta">Crea una cuenta</Link></>}
        >
            <form onSubmit={entrar} className="space-y-4">
                <Campo etiqueta="Usuario" value={username} onChange={e => setUsername(e.target.value)} autoComplete="username" autoCapitalize="none" required />
                <Campo etiqueta="Contraseña" type="password" value={password} onChange={e => setPassword(e.target.value)} autoComplete="current-password" required />
                <ErrorFormulario>{error}</ErrorFormulario>
                <button type="submit" disabled={enviando} className="boton-primario w-full">
                    {enviando ? 'Entrando…' : 'Entrar'}
                </button>
                <Link to="/forgot-password" className="flex min-h-11 items-center justify-center text-[15px] text-apagado hover:text-tinta">
                    He olvidado la contraseña
                </Link>
            </form>
        </MarcoAcceso>
    );
};
