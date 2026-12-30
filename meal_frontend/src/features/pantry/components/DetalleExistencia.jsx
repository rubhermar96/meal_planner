import { useState } from 'react';
import { Hoja } from '../../../components/Hoja';
import { Plegable } from '../../../components/Plegable';
import { cantidadTexto } from '../../../utils/cantidades';
import { haceCuanto } from '../../../utils/fechas';
import { leerCantidad } from '../textos';

const etiqueta = 'block text-sm font-medium';

/** Corregir algo del almacén. Lo normal es no tener que entrar aquí. */
export const DetalleExistencia = ({ item, almacen, onCerrar }) => {
    const original = item.quantity == null ? '' : cantidadTexto(item.quantity, item.unit);
    const [nombre, setNombre] = useState(item.name);
    const [cantidad, setCantidad] = useState(original);
    const [fecha, setFecha] = useState(item.use_by ?? '');
    const [basico, setBasico] = useState(item.is_staple);
    const [error, setError] = useState('');

    const guardar = async (e) => {
        e.preventDefault();
        const cambio = { name: nombre.trim(), is_staple: basico };
        if (!basico) {
            cambio.use_by = fecha || null;
            if (cantidad.trim() !== original) {
                const leida = cantidad.trim() ? leerCantidad(cantidad) : { quantity: null, unit: '' };
                if (!leida) {
                    setError('No entiendo esa cantidad. Prueba con «500 g» o «3 unidades».');
                    return;
                }
                Object.assign(cambio, leida);
            }
        }
        if (await almacen.cambiar(item, cambio)) onCerrar();
    };

    const cuando = haceCuanto(item.bought_on);

    return (
        <Hoja titulo={item.name} sub={cuando ? `Comprado ${cuando}` : undefined} onCerrar={onCerrar}>
            {(item.available || !item.is_staple) && (
                <button
                    type="button"
                    onClick={async () => { if (await almacen.acabar(item)) onCerrar(); }}
                    className="boton w-full"
                >
                    Se ha acabado
                </button>
            )}

            <form onSubmit={guardar} className="mt-5 space-y-4">
                {!basico && (
                    <label className={etiqueta}>
                        Cuánto queda
                        <input
                            value={cantidad}
                            onChange={e => { setCantidad(e.target.value); setError(''); }}
                            placeholder="500 g"
                            autoComplete="off"
                            aria-invalid={Boolean(error)}
                            aria-describedby={error ? 'error-cantidad' : undefined}
                            className="campo mt-1.5"
                        />
                    </label>
                )}
                {error && <p id="error-cantidad" role="alert" className="text-[15px] text-error">{error}</p>}

                <Plegable titulo="Más opciones">
                    <div className="space-y-4">
                        <label className={etiqueta}>
                            Nombre
                            <input value={nombre} onChange={e => setNombre(e.target.value)} required maxLength={100} autoComplete="off" className="campo mt-1.5" />
                        </label>
                        {!basico && (
                            <label className={etiqueta}>
                                Gastar antes del
                                <input type="date" value={fecha} onChange={e => setFecha(e.target.value)} className="campo mt-1.5" />
                            </label>
                        )}
                        <label className="flex min-h-11 cursor-pointer items-center gap-3 text-[15px]">
                            <input type="checkbox" checked={basico} onChange={e => setBasico(e.target.checked)} className="size-[18px] accent-primario" />
                            <span>
                                Es un básico
                                <span className="nota block">Como la sal: solo se apunta si hay o no.</span>
                            </span>
                        </label>
                    </div>
                </Plegable>

                <button type="submit" disabled={!nombre.trim()} className="boton-primario w-full">Guardar</button>
            </form>
        </Hoja>
    );
};
