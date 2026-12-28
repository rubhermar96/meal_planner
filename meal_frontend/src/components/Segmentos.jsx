/** Elegir una opción entre pocas, a la vista. `opciones`: [{ clave, nombre }]. */
export const Segmentos = ({ opciones, valor, onCambiar, etiqueta }) => (
    <div role="group" aria-label={etiqueta} className="flex gap-0.5 rounded-lg bg-relleno p-[3px]">
        {opciones.map(({ clave, nombre }) => (
            <button
                key={clave}
                type="button"
                aria-pressed={valor === clave}
                onClick={() => onCambiar(clave)}
                className={`min-h-11 min-w-0 flex-1 rounded-md px-1 text-sm font-medium transition-colors ${valor === clave
                    ? 'bg-primario text-sobre-primario'
                    : 'hover:bg-linea'}`}
            >
                {nombre}
            </button>
        ))}
    </div>
);
