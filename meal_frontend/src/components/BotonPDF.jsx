import { Suspense, useState } from 'react';
import { ArrowDownTrayIcon } from '@heroicons/react/24/outline';

/**
 * Envoltorio para los botones de descarga de PDF.
 *
 * @react-pdf/renderer pesa más que todo el resto de la aplicación junta y se
 * incluía en el bundle inicial, así que lo descargaba hasta quien nunca abre un
 * PDF. `componente` es un React.lazy() con el enlace de descarga dentro, de modo
 * que la librería solo se pide al pulsar el botón.
 */
export const BotonPDF = ({ componente: EnlaceDescarga, etiqueta = 'Descargar PDF', className, ...props }) => {
    const [activado, setActivado] = useState(false);

    const estilo = className ??
        'text-xs font-bold text-[color:hsl(var(--primary))] hover:bg-[color:hsl(var(--primary))]/10 ' +
        'border border-[color:hsl(var(--primary))]/20 px-4 py-2 rounded-lg transition-colors ' +
        'flex items-center gap-2 cursor-pointer';

    const contenido = <><ArrowDownTrayIcon className="w-4 h-4 mr-1" /> {etiqueta}</>;

    if (!activado) {
        return (
            <button type="button" onClick={() => setActivado(true)} className={estilo}>
                {contenido}
            </button>
        );
    }

    return (
        <Suspense fallback={<span className={estilo}>Preparando PDF…</span>}>
            <EnlaceDescarga className={estilo} etiqueta={etiqueta} {...props} />
        </Suspense>
    );
};
