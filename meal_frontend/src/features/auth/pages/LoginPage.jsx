import { useState } from 'react';
import { useAuth } from '../hooks/useAuth';
import { useNavigate, Link } from 'react-router-dom';
import { mensajeDeError } from '../../../utils/errores';
import {
    UserIcon,
    LockClosedIcon,
    SparklesIcon,
    ArrowRightIcon,
    ExclamationCircleIcon
} from '@heroicons/react/24/outline';

export const LoginPage = () => {
    const [username, setUsername] = useState('');
    const [password, setPassword] = useState('');
    const { login } = useAuth();
    const navigate = useNavigate();
    const [error, setError] = useState('');
    const [loading, setLoading] = useState(false);

    const handleSubmit = async (e) => {
        e.preventDefault();
        setError('');
        setLoading(true);
        try {
            await login(username, password);
            navigate('/');
        } catch (err) {
            // 401 es credenciales; el resto (servidor caído, red) merece
            // su propio mensaje en lugar de culpar a la contraseña.
            setError(err.response?.status === 401
                ? 'Usuario o contraseña incorrectos'
                : mensajeDeError(err, 'No se pudo iniciar sesión'));
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="min-h-screen flex flex-col items-center justify-center bg-[color:hsl(var(--background))] relative overflow-hidden p-6 font-sans">

            {/* FONDO DECORATIVO ATMOSFÉRICO */}
            <div className="absolute inset-0 z-0 pointer-events-none">
                <div className="absolute -top-[20%] -left-[10%] w-[70%] h-[70%] rounded-full bg-[color:hsl(var(--primary))] opacity-[0.15] blur-[100px] animate-pulse-slow"></div>
                <div className="absolute -bottom-[20%] -right-[10%] w-[60%] h-[60%] rounded-full bg-[color:hsl(var(--secondary))] opacity-[0.2] blur-[100px]"></div>
            </div>

            {/* CONTENEDOR PRINCIPAL */}
            <div className="w-full max-w-sm relative z-10 animate-fade-in space-y-10 text-center md:text-left">

                {/* CABECERA */}
                <div className="flex flex-col items-center md:items-start">
                    <div className="inline-flex items-center justify-center w-14 h-14 rounded-2xl bg-gradient-to-br from-[color:hsl(var(--primary))] to-[color:hsl(var(--primary))]/80 text-white mb-6 shadow-lg shadow-pink-500/30 ring-4 ring-[color:hsl(var(--background))]">
                        <SparklesIcon className="w-7 h-7" />
                    </div>
                    <h2 className="text-4xl font-extrabold text-[color:hsl(var(--foreground))] tracking-tight leading-none">
                        Bienvenido
                    </h2>
                    <p className="text-lg text-[color:hsl(var(--muted-foreground))] mt-3 font-medium">
                        Tu cocina te espera. Inicia sesión para empezar a planificar.
                    </p>
                </div>

                {/* ERROR Y FORMULARIO */}
                <div className="space-y-6">
                    {error && (
                        <div className="p-4 rounded-xl bg-red-50 border border-red-100 text-red-600 text-sm flex items-start gap-3 animate-pulse shadow-sm dark:bg-red-900/20 dark:border-red-900/50 dark:text-red-300">
                            <ExclamationCircleIcon className="w-5 h-5 shrink-0 mt-0.5" />
                            <p className="font-medium">{error}</p>
                        </div>
                    )}

                    <form onSubmit={handleSubmit} className="space-y-5">

                        {/* Input Usuario */}
                        <div className="space-y-2">
                            <label className="text-sm font-bold text-[color:hsl(var(--foreground))] ml-1 flex items-center gap-2">
                                Usuario
                            </label>
                            <div className="relative group">
                                {/* AÑADIDO Z-10 AQUÍ */}
                                <div className="absolute inset-y-0 left-0 pl-4 flex items-center pointer-events-none z-10">
                                    <UserIcon className="h-5 w-5 text-[color:hsl(var(--muted-foreground))] group-focus-within:text-[color:hsl(var(--primary))] transition-colors" />
                                </div>
                                <input
                                    type="text"
                                    required
                                    value={username}
                                    onChange={e => setUsername(e.target.value)}
                                    className="input pl-12 py-3 h-auto text-base bg-[color:hsl(var(--background))]/80 backdrop-blur-md shadow-sm border-[color:hsl(var(--border))]/50 focus:border-[color:hsl(var(--primary))] hover:border-[color:hsl(var(--border))]"
                                    placeholder="Ej: chef_master"
                                />
                            </div>
                        </div>

                        {/* Input Contraseña */}
                        <div className="space-y-2">
                            <div className="flex justify-between items-center ml-1">
                                <label className="text-sm font-bold text-[color:hsl(var(--foreground))] flex items-center gap-2">
                                    Contraseña
                                </label>
                                <a href="/forgot-password" className="text-xs font-medium text-[color:hsl(var(--primary))] hover:underline">
                                    ¿Olvidaste la contraseña?
                                </a>
                            </div>
                            <div className="relative group">
                                {/* AÑADIDO Z-10 AQUÍ */}
                                <div className="absolute inset-y-0 left-0 pl-4 flex items-center pointer-events-none z-10">
                                    <LockClosedIcon className="h-5 w-5 text-[color:hsl(var(--muted-foreground))] group-focus-within:text-[color:hsl(var(--primary))] transition-colors" />
                                </div>
                                <input
                                    type="password"
                                    required
                                    value={password}
                                    onChange={e => setPassword(e.target.value)}
                                    className="input pl-12 py-3 h-auto text-base bg-[color:hsl(var(--background))]/80 backdrop-blur-md shadow-sm border-[color:hsl(var(--border))]/50 focus:border-[color:hsl(var(--primary))] hover:border-[color:hsl(var(--border))]"
                                    placeholder="••••••••"
                                />
                            </div>
                        </div>

                        {/* Botón Submit */}
                        <button
                            type="submit"
                            disabled={loading}
                            className="btn-primary w-full py-3.5 text-base shadow-xl shadow-pink-500/30 group relative overflow-hidden mt-4"
                        >
                            {loading ? (
                                <span className="flex items-center justify-center gap-3">
                                    <svg className="animate-spin h-5 w-5 text-white" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                                        <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                                        <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                                    </svg>
                                    Validando...
                                </span>
                            ) : (
                                <span className="flex items-center justify-center gap-2 font-bold">
                                    Iniciar Sesión <ArrowRightIcon className="w-5 h-5 group-hover:translate-x-1 transition-transform" />
                                </span>
                            )}
                        </button>
                    </form>
                </div>

                {/* FOOTER */}
                <div className="text-center text-[color:hsl(var(--muted-foreground))] font-medium">
                    <p>
                        ¿Todavía no tienes una cuenta?{' '}
                        <Link to="/register" className="font-bold text-[color:hsl(var(--primary))] hover:underline transition-all">
                            Crea una gratis aquí
                        </Link>
                    </p>
                </div>
            </div>

            {/* Footer Créditos */}
            <div className="absolute bottom-4 md:bottom-8 text-center w-full text-xs text-[color:hsl(var(--muted-foreground))] opacity-40 font-medium">
                © {new Date().getFullYear()} MealPlanner. Cocina inteligente.
            </div>
        </div>
    );
};
