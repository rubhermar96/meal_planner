import { useState } from 'react';
import { Link } from 'react-router-dom';
import api from '../../../api/axios';
import { mensajeDeError } from '../../../utils/errores';
import { EnvelopeIcon, CheckCircleIcon, ArrowLeftIcon } from '@heroicons/react/24/outline';

export const ForgotPasswordPage = () => {
    const [email, setEmail] = useState('');
    const [enviado, setEnviado] = useState(false);
    const [error, setError] = useState('');
    const [loading, setLoading] = useState(false);

    const handleSubmit = async (e) => {
        e.preventDefault();
        setError('');
        setLoading(true);
        try {
            await api.post('password-reset/', { email });
            setEnviado(true);
        } catch (err) {
            setError(mensajeDeError(err, 'No se pudo enviar el correo'));
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="min-h-screen flex flex-col items-center justify-center bg-[color:hsl(var(--background))] p-6 font-sans">
            <div className="w-full max-w-md">
                <Link
                    to="/login"
                    className="inline-flex items-center gap-2 text-sm text-[color:hsl(var(--muted-foreground))] hover:text-[color:hsl(var(--foreground))] transition-colors mb-6"
                >
                    <ArrowLeftIcon className="w-4 h-4" /> Volver a iniciar sesión
                </Link>

                {enviado ? (
                    <div className="card p-8 text-center space-y-4">
                        <CheckCircleIcon className="w-12 h-12 mx-auto text-green-500" />
                        <h1 className="text-2xl font-bold text-[color:hsl(var(--foreground))]">
                            Revisa tu correo
                        </h1>
                        <p className="text-[color:hsl(var(--muted-foreground))]">
                            Si <span className="font-medium text-[color:hsl(var(--foreground))]">{email}</span> tiene
                            una cuenta, te hemos enviado un enlace para elegir una contraseña nueva.
                            Caduca en unas horas y solo sirve una vez.
                        </p>
                    </div>
                ) : (
                    <div className="card p-8 space-y-6">
                        <div className="space-y-2">
                            <h1 className="text-2xl font-bold text-[color:hsl(var(--foreground))]">
                                ¿Olvidaste la contraseña?
                            </h1>
                            <p className="text-sm text-[color:hsl(var(--muted-foreground))]">
                                Escribe el correo de tu cuenta y te mandamos un enlace para cambiarla.
                            </p>
                        </div>

                        {error && (
                            <div className="p-3 rounded-lg text-sm bg-red-50 text-red-700 border border-red-200 dark:bg-red-950/50 dark:text-red-300 dark:border-red-900">
                                {error}
                            </div>
                        )}

                        <form onSubmit={handleSubmit} className="space-y-4">
                            <div className="space-y-2">
                                <label htmlFor="email" className="text-sm font-medium text-[color:hsl(var(--foreground))]">
                                    Correo electrónico
                                </label>
                                <div className="relative group">
                                    <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                                        <EnvelopeIcon className="h-5 w-5 text-[color:hsl(var(--muted-foreground))] group-focus-within:text-[color:hsl(var(--primary))] transition-colors" />
                                    </div>
                                    <input
                                        id="email"
                                        type="email"
                                        required
                                        value={email}
                                        onChange={e => setEmail(e.target.value)}
                                        placeholder="tu@email.com"
                                        className="input w-full pl-10 bg-[color:hsl(var(--background))]"
                                    />
                                </div>
                            </div>

                            <button
                                type="submit"
                                disabled={loading}
                                className="btn-primary w-full disabled:opacity-60 cursor-pointer"
                            >
                                {loading ? 'Enviando…' : 'Enviar enlace'}
                            </button>
                        </form>
                    </div>
                )}
            </div>
        </div>
    );
};
