import { useState } from 'react';
import { PlusIcon } from '@heroicons/react/24/outline';

/**
 * Apuntar algo escribiéndolo: "2 kg de naranjas". `onAnyadir` recibe el texto y
 * devuelve si ha ido bien.
 */
export const AnyadirTexto = ({ etiqueta, onAnyadir }) => {
    const [texto, setTexto] = useState('');

    return (
        <form
            className="flex gap-2"
            onSubmit={async (e) => {
                e.preventDefault();
                // Se vacía ya, para poder escribir el siguiente sin esperar.
                const escrito = texto;
                setTexto('');
                if (escrito.trim() && !await onAnyadir(escrito)) setTexto(actual => actual || escrito);
            }}
        >
            <label className="min-w-0 flex-1">
                <span className="sr-only">{etiqueta}</span>
                <input value={texto} onChange={e => setTexto(e.target.value)} placeholder={etiqueta} maxLength={120} autoComplete="off" enterKeyHint="done" className="campo" />
            </label>
            <button type="submit" aria-label="Añadir" className="boton-icono border border-campo">
                <PlusIcon className="size-5" />
            </button>
        </form>
    );
};
