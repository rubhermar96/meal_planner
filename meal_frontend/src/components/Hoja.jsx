import { useEffect, useRef } from 'react';
import { XMarkIcon } from '@heroicons/react/24/outline';

/**
 * El detalle de algo: un plato, un producto, una pregunta.
 *
 * Este componente es solo el contenido. Dónde se enseña lo decide <Pagina>: en
 * el móvil sube desde abajo (HojaModal) y en el ordenador va al lado
 * (PanelLateral), para no tapar la semana.
 */
export const Hoja = ({ titulo, sub, onCerrar, children }) => (
    <>
        <div className="mb-3.5 flex items-start gap-2">
            <div className="min-w-0 flex-1 pt-1">
                <h2 className="subtitulo break-words">{titulo}</h2>
                {sub && <p className="nota mt-px">{sub}</p>}
            </div>
            <button type="button" onClick={onCerrar} aria-label="Cerrar" className="boton-icono -mt-0.5 -mr-2.5">
                <XMarkIcon className="size-[22px]" />
            </button>
        </div>
        {children}
    </>
);

/**
 * Usa <dialog>, que ya trae lo que las ventanas anteriores no tenían: se cierra
 * con Escape, el tabulador no se escapa a la página de debajo y un lector de
 * pantalla sabe que se ha abierto.
 */
export const HojaModal = ({ onCerrar, children }) => {
    const ref = useRef(null);

    useEffect(() => {
        const dialogo = ref.current;
        dialogo.showModal();
        document.documentElement.style.overflow = 'hidden';
        return () => {
            document.documentElement.style.overflow = '';
            dialogo.close();
        };
    }, []);

    return (
        // Si tiene buscador ocupa siempre lo mismo: encogerse con cada letra
        // mandaría el campo y los resultados debajo del teclado del móvil.
        <dialog
            ref={ref}
            onCancel={(e) => { e.preventDefault(); onCerrar(); }}
            onClick={(e) => { if (e.target === e.currentTarget) onCerrar(); }}
            className="fixed inset-x-0 top-auto bottom-0 m-0 mx-auto max-h-[calc(100dvh-4.5rem)] w-full has-[input[type=search]]:min-h-[calc(100dvh-4.5rem)] max-w-xl overflow-y-auto overscroll-contain rounded-t-2xl bg-panel p-0 text-tinta transition-transform duration-200 starting:translate-y-8"
        >
            <div className="px-5 pt-4 pb-[max(1.5rem,env(safe-area-inset-bottom))]">{children}</div>
        </dialog>
    );
};

export const PanelLateral = ({ onCerrar, children }) => {
    const ref = useRef(null);

    useEffect(() => {
        // El foco va al panel y, al cerrarlo, vuelve a donde estaba.
        const anterior = document.activeElement;
        ref.current.focus({ preventScroll: true });
        return () => anterior?.focus?.({ preventScroll: true });
    }, []);

    useEffect(() => {
        const alPulsar = (e) => { if (e.key === 'Escape') onCerrar(); };
        document.addEventListener('keydown', alPulsar);
        return () => document.removeEventListener('keydown', alPulsar);
    }, [onCerrar]);

    return <div ref={ref} tabIndex={-1} className="outline-none">{children}</div>;
};
