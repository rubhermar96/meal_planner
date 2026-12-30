import { useState } from 'react';
import { Hoja } from '../../../components/Hoja';
import { CATEGORIAS } from '../../../utils/categorias';
import { esProvisional } from '../cola';
import { necesita } from '../resumen';
import { ElegirProducto } from './ElegirProducto';

/** Qué producto se compra para una línea de la lista. */
export const DetalleLinea = ({ item, compra, onCerrar }) => {
    // Mientras nadie haya elegido, lo normal es querer lo mismo la próxima vez. Si
    // ya hay uno habitual, cambiarlo hoy (una oferta) no debería cambiarlo siempre.
    const [recordar, setRecordar] = useState(!item.producto || item.sugerido);

    return (
        <Hoja
            titulo={item.name}
            sub={`Necesitas ${necesita(item)}${item.sugerido ? '. Producto sugerido.' : ''}`}
            onCerrar={onCerrar}
        >
            <button
                type="button"
                onClick={async () => {
                    onCerrar();
                    await (item.is_custom ? compra.borrar(item) : compra.yaLoTengo(item));
                }}
                className="boton mb-3 w-full"
            >
                {item.is_custom ? 'Quitar de la lista' : 'Ya lo tengo en casa'}
            </button>

            <ElegirProducto
                url={esProvisional(item.id) ? null : `shopping-list-items/${item.id}/productos/`}
                actual={item.producto && { ...item.producto, paquetes: item.paquetes, coste: item.coste }}
                onElegir={async (p) => { await compra.elegirProducto(item, p, recordar); onCerrar(); }}
                pie={
                    <label className="mt-2 flex min-h-11 cursor-pointer items-center gap-3 border-t pt-2 text-[15px]">
                        <input type="checkbox" checked={recordar} onChange={e => setRecordar(e.target.checked)} className="size-[18px] accent-primario" />
                        Recordar lo que elija para las próximas listas
                    </label>
                }
            />

            <label className="mt-4 flex items-center gap-3 border-t pt-4 text-[15px]">
                <span className="shrink-0">Pasillo</span>
                <select value={item.category} onChange={e => compra.cambiarPasillo(item, e.target.value)} className="campo">
                    {CATEGORIAS.map(c => <option key={c.value} value={c.value} className="bg-panel">{c.label}</option>)}
                </select>
            </label>
        </Hoja>
    );
};
