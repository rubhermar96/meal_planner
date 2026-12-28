import { useState } from 'react';
import { Link } from 'react-router-dom';
import api from '../../../api/axios';
import { mensajeDeError } from '../../../utils/errores';
import { Campo, ErrorFormulario, MarcoAcceso } from '../components/MarcoAcceso';

const volver = <Link to="/login" className="enlace text-tinta">Volver a iniciar sesión</Link>;

export const ForgotPasswordPage = () => {
    const [email, setEmail] = useState('');
    const [enviado, setEnviado] = useState(false);
    const [error, setError] = useState('');
    const [enviando, setEnviando] = useState(false);

    const pedir = async (e) => {
        e.preventDefault();
        setError('');
        setEnviando(true);
        try {
            await api.post('password-reset/', { email });
            setEnviado(true);
        } catch (err) {
            setError(mensajeDeError(err, 'No se ha podido enviar el correo'));
        } finally {
            setEnviando(false);
        }
    };

    if (enviado) {
        return (
            <MarcoAcceso
                titulo="Mira tu correo"
                sub={`Si hay una cuenta con ${email}, recibirás un enlace en unos minutos. Comprueba también el correo no deseado.`}
                pie={volver}
            />
        );
    }

    return (
        <MarcoAcceso titulo="Recuperar contraseña" sub="Te enviaremos un enlace para poner una nueva." pie={volver}>
            <form onSubmit={pedir} className="space-y-4">
                <Campo etiqueta="Correo" type="email" value={email} onChange={e => setEmail(e.target.value)} autoComplete="email" required />
                <ErrorFormulario>{error}</ErrorFormulario>
                <button type="submit" disabled={enviando} className="boton-primario w-full">
                    {enviando ? 'Enviando…' : 'Enviar enlace'}
                </button>
            </form>
        </MarcoAcceso>
    );
};
