import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ToastContext } from './toastContext';
import { mensajeDeError } from '../utils/errores';

/**
 * Avisos breves abajo de la pantalla.
 *
 * Solo hay uno a la vez: el último es el que importa. Lo que se puede deshacer
 * lleva su botón, en lugar de preguntar "¿seguro?" antes de cada cosa.
 *
 * No estorba: lo que hay debajo se puede pulsar a través de él, menos el botón.
 */
const DURACION = { exito: 2500, info: 4000, error: 7000, deshacer: 7000 };

export const ToastProvider = ({ children }) => {
    const [aviso, setAviso] = useState(null);
    const caja = useRef(null);
    const temporizador = useRef(null);

    const cerrar = useCallback(() => {
        clearTimeout(temporizador.current);
        setAviso(null);
    }, []);

    const mostrar = useCallback((texto, tipo, deshacer) => {
        if (!texto) return;
        clearTimeout(temporizador.current);
        setAviso({ id: Symbol('aviso'), texto, tipo, deshacer });
        temporizador.current = setTimeout(() => setAviso(null), DURACION[deshacer ? 'deshacer' : tipo]);
    }, []);

    useEffect(() => () => clearTimeout(temporizador.current), []);

    // Como popover se dibuja por encima de todo, también de una hoja abierta:
    // un error al guardar quedaba tapado por la propia ventana.
    useEffect(() => {
        const el = caja.current;
        if (!el?.showPopover) return;
        if (el.matches(':popover-open')) el.hidePopover();
        if (aviso) el.showPopover();
    }, [aviso]);

    const valor = useMemo(() => ({
        exito: (texto) => mostrar(texto, 'exito'),
        info: (texto) => mostrar(texto, 'info'),
        error: (texto) => mostrar(texto, 'error'),
        /** Avisa de algo ya hecho y ofrece deshacerlo. */
        hecho: (texto, deshacer) => mostrar(texto, 'exito', deshacer),
    }), [mostrar]);

    const alDeshacer = async () => {
        const { deshacer } = aviso;
        cerrar();
        try {
            await deshacer();
        } catch (error) {
            mostrar(mensajeDeError(error, 'No se ha podido deshacer'), 'error');
        }
    };

    return (
        <ToastContext.Provider value={valor}>
            {children}

            <div
                ref={caja}
                popover="manual"
                role="status"
                aria-live="polite"
                className="fixed inset-x-3 top-auto bottom-[calc(84px+env(safe-area-inset-bottom))] m-0 mx-auto w-auto max-w-lg pointer-events-none border-0 bg-transparent p-0 lg:right-auto lg:bottom-6 lg:left-8 lg:mx-0 lg:min-w-80"
            >
                {aviso && (
                    <div className="flex items-center gap-3 rounded-lg border border-[#43464d] bg-[#17181a] py-1 pr-4 pl-4 text-[15px] has-[button]:pr-1.5 leading-5 text-white">
                        <span className="min-w-0 flex-1 py-2.5 break-words">{aviso.texto}</span>
                        {aviso.deshacer && (
                            <button type="button" onClick={alDeshacer} className="pointer-events-auto min-h-11 shrink-0 rounded-md px-2.5 font-semibold hover:bg-white/10">
                                Deshacer
                            </button>
                        )}
                    </div>
                )}
            </div>
        </ToastContext.Provider>
    );
};
