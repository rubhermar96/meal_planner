import { useCallback, useMemo, useRef, useState } from 'react';
import { ToastContext } from './toastContext';
import {
    CheckCircleIcon,
    ExclamationTriangleIcon,
    InformationCircleIcon,
    XMarkIcon
} from '@heroicons/react/24/outline';

/**
 * Avisos flotantes, en sustitución de los alert() del navegador.
 *
 * alert() bloquea la página, no se puede leer mientras se sigue trabajando y
 * corta cualquier animación en curso. Además obligaba a que un fallo al marcar
 * un producto de la compra pareciera tan grave como perder una receta entera.
 */

const ESTILOS = {
    exito: {
        Icono: CheckCircleIcon,
        clases: 'border-green-500/30 bg-green-50 text-green-800 dark:bg-green-950/60 dark:text-green-200 dark:border-green-500/40',
        iconoClases: 'text-green-600 dark:text-green-400',
    },
    error: {
        Icono: ExclamationTriangleIcon,
        clases: 'border-red-500/30 bg-red-50 text-red-800 dark:bg-red-950/60 dark:text-red-200 dark:border-red-500/40',
        iconoClases: 'text-red-600 dark:text-red-400',
    },
    info: {
        Icono: InformationCircleIcon,
        clases: 'border-[color:hsl(var(--border))] bg-[color:hsl(var(--card))] text-[color:hsl(var(--foreground))]',
        iconoClases: 'text-[color:hsl(var(--primary))]',
    },
};

const DURACION = { exito: 3500, info: 4000, error: 6000 };

export const ToastProvider = ({ children }) => {
    const [avisos, setAvisos] = useState([]);
    const siguienteId = useRef(1);

    const cerrar = useCallback((id) => {
        setAvisos(previos => previos.filter(a => a.id !== id));
    }, []);

    const mostrar = useCallback((texto, tipo = 'info') => {
        if (!texto) return;
        const id = siguienteId.current++;
        setAvisos(previos => [...previos, { id, texto, tipo }]);
        setTimeout(() => cerrar(id), DURACION[tipo] ?? DURACION.info);
    }, [cerrar]);

    const valor = useMemo(() => ({
        exito: (texto) => mostrar(texto, 'exito'),
        error: (texto) => mostrar(texto, 'error'),
        info: (texto) => mostrar(texto, 'info'),
    }), [mostrar]);

    return (
        <ToastContext.Provider value={valor}>
            {children}

            {/* aria-live para que un lector de pantalla anuncie el aviso */}
            <div
                aria-live="polite"
                className="fixed bottom-4 right-4 z-[100] flex flex-col gap-2 w-[calc(100%-2rem)] max-w-sm pointer-events-none"
            >
                {avisos.map(({ id, texto, tipo }) => {
                    const { Icono, clases, iconoClases } = ESTILOS[tipo] ?? ESTILOS.info;
                    return (
                        <div
                            key={id}
                            role="status"
                            className={`pointer-events-auto flex items-start gap-3 p-4 rounded-xl border shadow-lg backdrop-blur-sm animate-in fade-in slide-in-from-bottom-4 duration-300 ${clases}`}
                        >
                            <Icono className={`w-5 h-5 shrink-0 mt-0.5 ${iconoClases}`} />
                            <p className="text-sm font-medium flex-1 leading-snug">{texto}</p>
                            <button
                                type="button"
                                onClick={() => cerrar(id)}
                                className="shrink-0 opacity-60 hover:opacity-100 transition-opacity cursor-pointer"
                                aria-label="Cerrar aviso"
                            >
                                <XMarkIcon className="w-4 h-4" />
                            </button>
                        </div>
                    );
                })}
            </div>
        </ToastContext.Provider>
    );
};
