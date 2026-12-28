import { Suspense, useState } from 'react';

/**
 * Descarga de un PDF.
 *
 * @react-pdf/renderer pesa más que el resto de la aplicación junta, así que solo
 * se pide al pulsar. `componente` es un React.lazy() con el enlace dentro.
 */
export const BotonPDF = ({ componente: EnlaceDescarga, etiqueta = 'Descargar PDF', ...props }) => {
    const [activado, setActivado] = useState(false);

    if (!activado) {
        return <button type="button" onClick={() => setActivado(true)} className="boton">{etiqueta}</button>;
    }

    return (
        <Suspense fallback={<span className="boton">Preparando…</span>}>
            <EnlaceDescarga className="boton" etiqueta="Guardar PDF" {...props} />
        </Suspense>
    );
};
