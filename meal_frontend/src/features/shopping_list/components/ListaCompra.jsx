import { ChevronRightIcon } from '@heroicons/react/24/outline';
import { AnyadirTexto } from '../../../components/AnyadirTexto';
import { Aviso } from '../../../components/Aviso';
import { Casilla } from '../../../components/Casilla';
import { agruparPorCategoria } from '../../../utils/categorias';
import { diaYMes } from '../../../utils/fechas';
import { detalleDeLinea, euros } from '../resumen';

/** Lista de la compra: se usa en su pantalla y al lado de la semana. */
export const ListaCompra = ({ compra, onAbrir, onGasto }) => {
    const { estado, pendientes, comprados, enCasa, enLista, total, gastado, porComprar, pasada, saldo, sinPrecio, preciosDel } = compra;

    if (estado === 'cargando') return <Aviso>Cargando…</Aviso>;
    if (estado === 'sin') {
        return (
            <Aviso accion={<button type="button" onClick={compra.cargar} className="boton">Reintentar</button>}>
                Sin conexión, y esta semana no la habías abierto antes en este dispositivo.
            </Aviso>
        );
    }
    if (estado === 'error') {
        return (
            <Aviso accion={<button type="button" onClick={compra.cargar} className="boton">Reintentar</button>}>
                No se ha podido cargar la compra.
            </Aviso>
        );
    }

    return (
        <>
            {compra.sinConexion && (
                <p role="status" className="mb-3 rounded-lg border border-campo px-4 py-2.5 text-[15px]">
                    Sin conexión. Puedes seguir tachando
                    {compra.porGuardar > 0
                        ? `: ${compra.porGuardar === 1 ? 'hay 1 cambio' : `hay ${compra.porGuardar} cambios`} por guardar.`
                        : ', se guardará al recuperarla.'}
                </p>
            )}

            <AnyadirTexto etiqueta="Añadir producto" onAnyadir={compra.anyadir} />

            {enLista.length === 0 && enCasa.length === 0 && (
                <Aviso>Lo que planifiques en la semana aparecerá aquí.</Aviso>
            )}

            {agruparPorCategoria(pendientes).map(pasillo => (
                <section key={pasillo.value}>
                    <h3 className="rotulo pt-5 pb-1.5">{pasillo.label}</h3>
                    <ul className="divide-y">
                        {pasillo.items.map(item => (
                            <li key={item.id} className="flex items-stretch">
                                <button
                                    type="button"
                                    onClick={() => compra.tachar(item)}
                                    aria-label={`Marcar ${item.name} como comprado`}
                                    className="flex w-11 shrink-0 items-center"
                                >
                                    <Casilla />
                                </button>
                                <button
                                    type="button"
                                    onClick={() => onAbrir(item)}
                                    className="flex min-h-[54px] min-w-0 flex-1 items-center gap-3 py-1.5 text-left"
                                >
                                    <span className="min-w-0 flex-1">
                                        <span className="block leading-5 font-medium break-words">{item.name}</span>
                                        <span className="nota block truncate">{detalleDeLinea(item)}</span>
                                    </span>
                                    {item.coste != null && (
                                        <span className="text-[15px] whitespace-nowrap tabular-nums">{euros(item.coste)}</span>
                                    )}
                                </button>
                            </li>
                        ))}
                    </ul>
                </section>
            ))}

            {comprados.length > 0 && (
                <section>
                    <h3 className="rotulo pt-5 pb-1.5">Comprado ({comprados.length})</h3>
                    <ul>
                        {comprados.map(item => (
                            <li key={item.id}>
                                <button
                                    type="button"
                                    onClick={() => compra.tachar(item)}
                                    aria-label={`Devolver ${item.name} a la lista`}
                                    className="flex min-h-11 w-full items-center gap-[22px] text-left text-apagado"
                                >
                                    <Casilla marcada />
                                    <span className="min-w-0 break-words line-through">{item.name}</span>
                                </button>
                            </li>
                        ))}
                    </ul>
                </section>
            )}

            {enCasa.length > 0 && (
                <details className="group pt-2">
                    <summary className="rotulo flex min-h-11 list-none items-center gap-1 [&::-webkit-details-marker]:hidden">
                        Ya en casa ({enCasa.length})
                        <ChevronRightIcon className="size-4 transition-transform group-open:rotate-90" />
                    </summary>
                    <ul>
                        {enCasa.map(item => (
                            <li key={item.id} className="flex min-h-11 items-center justify-between gap-3 text-apagado">
                                <span className="min-w-0 break-words">{item.name}</span>
                                <button type="button" onClick={() => compra.devolver(item)} className="min-h-11 shrink-0 text-[15px] font-medium text-tinta">
                                    Hace falta
                                </button>
                            </li>
                        ))}
                    </ul>
                </details>
            )}

            {total > 0 && (
                <div className="mt-5 border-t border-campo pt-3.5">
                    <p className="flex justify-between font-semibold">
                        <span>{pasada ? 'Gastado' : 'Total aproximado'}</span>
                        <span className="tabular-nums">{euros(total)}</span>
                    </p>
                    <p className="nota mt-0.5">
                        {gastado > 0 && porComprar > 0 && `${euros(gastado)} ya gastados y ${euros(porComprar)} por comprar. `}
                        Envases enteros, con precios de Mercadona{preciosDel && ` del ${diaYMes(preciosDel)}`}.
                        {sinPrecio > 0 && ` De ${sinPrecio === 1 ? '1 producto' : `${sinPrecio} productos`} no se sabe el precio.`}
                    </p>
                </div>
            )}

            {(total > 0 || saldo) && (
                <button type="button" onClick={onGasto} className="mt-3 flex min-h-14 w-full items-center gap-3 border-t py-2 text-left font-medium">
                    <span className="min-w-0 flex-1">
                        Gasto y presupuesto
                        {saldo && <span className={`nota block font-normal ${saldo.pasado ? 'text-acento' : ''}`}>{saldo.texto}</span>}
                    </span>
                    <ChevronRightIcon className="size-5 shrink-0 text-apagado" />
                </button>
            )}
        </>
    );
};
