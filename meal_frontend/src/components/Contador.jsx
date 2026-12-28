import { MinusIcon, PlusIcon } from '@heroicons/react/24/outline';

/** Cuántas personas: se toca, no se escribe. */
export const Contador = ({ valor, onCambiar, minimo = 1, maximo = 50, nombre = 'persona' }) => (
    <div className="flex items-center rounded-lg border border-campo">
        <button
            type="button"
            aria-label={`Una ${nombre} menos`}
            disabled={valor <= minimo}
            onClick={() => onCambiar(valor - 1)}
            className="boton-icono"
        >
            <MinusIcon className="size-[18px]" />
        </button>
        <span aria-live="polite" className="w-8 text-center font-semibold tabular-nums">{valor}</span>
        <button
            type="button"
            aria-label={`Una ${nombre} más`}
            disabled={valor >= maximo}
            onClick={() => onCambiar(valor + 1)}
            className="boton-icono"
        >
            <PlusIcon className="size-[18px]" />
        </button>
    </div>
);
