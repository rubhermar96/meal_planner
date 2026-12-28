import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { mensajeDeError } from '../../../utils/errores';
import { Campo, ErrorFormulario, MarcoAcceso } from '../components/MarcoAcceso';
import { useAuth } from '../hooks/useAuth';

export const RegisterPage = () => {
    const [datos, setDatos] = useState({ username: '', email: '', password: '' });
    const [error, setError] = useState('');
    const [enviando, setEnviando] = useState(false);
    const { register } = useAuth();
    const navigate = useNavigate();

    const campo = (nombre) => ({
        value: datos[nombre],
        onChange: e => setDatos(previos => ({ ...previos, [nombre]: e.target.value })),
        required: true,
    });

    const crear = async (e) => {
        e.preventDefault();
        setError('');
        setEnviando(true);
        try {
            await register({ ...datos, username: datos.username.trim() });
            navigate('/');
        } catch (err) {
            setError(mensajeDeError(err, 'No se ha podido crear la cuenta'));
            setEnviando(false);
        }
    };

    return (
        <MarcoAcceso
            titulo="Crear cuenta"
            pie={<>¿Ya tienes una? <Link to="/login" className="enlace text-tinta">Inicia sesión</Link></>}
        >
            <form onSubmit={crear} className="space-y-4">
                <Campo etiqueta="Usuario" {...campo('username')} autoComplete="username" autoCapitalize="none" ayuda="Es el nombre con el que te invitarán a su casa." />
                <Campo etiqueta="Correo" type="email" {...campo('email')} autoComplete="email" />
                <Campo etiqueta="Contraseña" type="password" {...campo('password')} autoComplete="new-password" minLength={8} ayuda="Al menos 8 caracteres." />
                <ErrorFormulario>{error}</ErrorFormulario>
                <button type="submit" disabled={enviando} className="boton-primario w-full">
                    {enviando ? 'Creando…' : 'Crear cuenta'}
                </button>
            </form>
        </MarcoAcceso>
    );
};
