import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import api from '../../../api/axios';
import { mensajeDeError } from '../../../utils/errores';
import { useToast } from '../../../hooks/useToast';
import { LockClosedIcon, ArrowLeftIcon } from '@heroicons/react/24/outline';

export const ResetPasswordPage = () => {
    // El enlace del correo es /reset-password/<uid>/<token>
    const { uid, token } = useParams();
    const navigate = useNavigate();
    const toast = useToast();

    const [password, setPassword] = useState('');
    const [repetida, setRepetida] = useState('');
    const [error, setError] = useState('');
    const [loading, setLoading] = useState(false);

    const handleSubmit = async (e) => {
        e.preventDefault();
        setError('');

        if (password !== repetida) {
            setError('Las dos contraseñas no coinciden');
            return;
        }

        setLoading(true);
        try {
            await api.post('password-reset/confirm/', { uid, token, new_password: password });
            toast.exito('Contraseña actualizada. Ya puedes iniciar sesión.');
            navigate('/login');
        } catch (err) {
            setError(mensajeDeError(err, 'No se pudo cambiar la contraseña'));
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

                <div className="card p-8 space-y-6">
                    <div className="space-y-2">
                        <h1 className="text-2xl font-bold text-[color:hsl(var(--foreground))]">
                            Elige una contraseña nueva
                        </h1>
                        <p className="text-sm text-[color:hsl(var(--muted-foreground))]">
                            Al menos 8 caracteres, y que no sea demasiado obvia.
                        </p>
                    </div>

                    {error && (
                        <div className="p-3 rounded-lg text-sm bg-red-50 text-red-700 border border-red-200 dark:bg-red-950/50 dark:text-red-300 dark:border-red-900">
                            {error}
                        </div>
                    )}

                    <form onSubmit={handleSubmit} className="space-y-4">
                        {[
                            { id: 'password', etiqueta: 'Contraseña nueva', valor: password, set: setPassword },
                            { id: 'repetida', etiqueta: 'Repítela', valor: repetida, set: setRepetida },
                        ].map(campo => (
                            <div key={campo.id} className="space-y-2">
                                <label htmlFor={campo.id} className="text-sm font-medium text-[color:hsl(var(--foreground))]">
                                    {campo.etiqueta}
                                </label>
                                <div className="relative group">
                                    <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                                        <LockClosedIcon className="h-5 w-5 text-[color:hsl(var(--muted-foreground))] group-focus-within:text-[color:hsl(var(--primary))] transition-colors" />
                                    </div>
                                    <input
                                        id={campo.id}
                                        type="password"
                                        required
                                        value={campo.valor}
                                        onChange={e => campo.set(e.target.value)}
                                        placeholder="••••••••"
                                        className="input w-full pl-10 bg-[color:hsl(var(--background))]"
                                    />
                                </div>
                            </div>
                        ))}

                        <button
                            type="submit"
                            disabled={loading}
                            className="btn-primary w-full disabled:opacity-60 cursor-pointer"
                        >
                            {loading ? 'Guardando…' : 'Cambiar contraseña'}
                        </button>
                    </form>
                </div>
            </div>
        </div>
    );
};
