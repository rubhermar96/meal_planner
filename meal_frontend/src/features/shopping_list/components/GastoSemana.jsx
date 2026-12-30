import { useCallback, useEffect, useState } from 'react';
import { XMarkIcon } from '@heroicons/react/24/outline';
import { addDays, parseISO } from 'date-fns';
import api from '../../../api/axios';
import { AnyadirTexto } from '../../../components/AnyadirTexto';
import { Hoja } from '../../../components/Hoja';
import { useEsEscritorio } from '../../../hooks/useEsEscritorio';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';
import { diaCorto, rango } from '../../../utils/fechas';
import { useAuth } from '../../auth/hooks/useAuth';
import { esPasajero } from '../cola';
import { euros, leerEuros, leerGasto, saldo } from '../resumen';

const Fila = ({ children, valor, fuerte = false }) => (
    <div className={`flex min-h-9 items-center justify-between gap-3 ${fuerte ? 'font-semibold' : ''}`}>
        <span className="min-w-0">{children}</span>
        <span className="whitespace-nowrap tabular-nums">{euros(valor)}</span>
    </div>
);

const deSemana = (lunes) => rango(parseISO(lunes), addDays(parseISO(lunes), 6));

/** Cuánto se quiere gastar a la semana. Se guarda al salir del campo. */
const Presupuesto = ({ total }) => {
    const { activeGroup: casa, selectGroup, recargarGrupos } = useAuth();
    const toast = useToast();
    const actual = casa.weekly_budget == null ? null : Number(casa.weekly_budget);
    const [texto, setTexto] = useState(actual == null ? '' : String(actual).replace('.', ','));
    const queda = saldo(total, actual);

    const guardar = async () => {
        const nuevo = texto.trim() ? leerEuros(texto) : null;
        if (texto.trim() && !(nuevo >= 1)) {
            toast.error('Escribe una cantidad, por ejemplo 80.');
            return;
        }
        if (nuevo === actual) return;
        try {
            const { data } = await api.patch(`groups/${casa.id}/`, { weekly_budget: nuevo });
            selectGroup(data);
            recargarGrupos().catch(() => {});
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se ha podido guardar el presupuesto'));
        }
    };

    return (
        <form
            className="mt-2 border-t pt-3"
            onSubmit={(e) => { e.preventDefault(); e.currentTarget.querySelector('input').blur(); }}
        >
            <label className="flex items-center justify-between gap-3">
                <span>
                    Presupuesto semanal
                    {queda && <span className={`nota block ${queda.pasado ? 'text-acento' : ''}`}>{queda.texto}</span>}
                </span>
                <span className="flex items-center gap-2">
                    <input
                        value={texto}
                        onChange={e => setTexto(e.target.value)}
                        onBlur={guardar}
                        inputMode="decimal"
                        enterKeyHint="done"
                        autoComplete="off"
                        placeholder="Sin fijar"
                        maxLength={8}
                        className="campo w-24 text-right tabular-nums"
                    />
                    €
                </span>
            </label>
        </form>
    );
};

/** Lo gastado y lo que queda por gastar en la compra de una semana. */
export const GastoSemana = ({ semana, compra, onCerrar }) => {
    const { activeGroup: casa } = useAuth();
    const toast = useToast();
    const esEscritorio = useEsEscritorio();
    const [datos, setDatos] = useState(null);
    const [sinConexion, setSinConexion] = useState(false);
    const [corrigiendo, setCorrigiendo] = useState(false);
    const { gastado, porComprar, total, pasada, cargar: cargarCompra } = compra;

    const cargar = useCallback(async () => {
        try {
            const { data } = await api.get('gastos/', { params: { group: casa.id, week: semana } });
            setDatos(data);
            setSinConexion(false);
        } catch (error) {
            if (esPasajero(error)) setSinConexion(true);
            else toast.error(mensajeDeError(error, 'No se han podido cargar los gastos'));
        }
    }, [casa.id, semana, toast]);

    useEffect(() => {
        // Pide datos y los guarda al llegar: no hay ningún setState inmediato.
        // eslint-disable-next-line react-hooks/set-state-in-effect
        cargar();
        // `gastado` cambia al tachar algo con esto abierto (en el ordenador se puede).
    }, [cargar, gastado]);

    const hacer = async (accion, siFalla) => {
        try {
            await accion();
            await Promise.all([cargar(), cargarCompra()]);
            return true;
        } catch (error) {
            toast.error(esPasajero(error) ? 'Para apuntar gastos hace falta conexión.' : mensajeDeError(error, siFalla));
            return false;
        }
    };

    const apuntar = (gasto) => hacer(
        () => api.post('gastos/', { group: casa.id, week: semana, ...gasto }), 'No se ha podido apuntar');

    const quitar = async (g) => {
        if (await hacer(() => api.delete(`gastos/${g.id}/`), 'No se ha podido quitar')) {
            // En el móvil, con la hoja abierta no se puede pulsar el "Deshacer".
            if (!esEscritorio) onCerrar();
            toast.hecho(`${g.concepto} quitado`, () => apuntar({
                amount: g.amount.toFixed(2), concepto: g.concepto, sustituye: g.sustituye,
            }));
        }
    };

    const leer = (texto) => {
        const gasto = leerGasto(texto);
        if (!gasto) toast.error('Escribe cuánto y dónde, por ejemplo «12,50 frutería».');
        return gasto;
    };

    return (
        <Hoja titulo="Gasto de la semana" sub={deSemana(semana)} onCerrar={onCerrar}>
            <Fila valor={gastado} fuerte={pasada}>Gastado</Fila>
            {!pasada && <Fila valor={porComprar}>Por comprar</Fila>}
            {!pasada && <Fila valor={total} fuerte>Total aproximado</Fila>}
            <Presupuesto key={casa.weekly_budget} total={total} />

            {sinConexion && <p className="nota mt-4">Para ver y apuntar gastos hace falta conexión.</p>}

            {datos && (
                <>
                    <h3 className="rotulo mt-5 mb-1">Detalle</h3>
                    <ul className="divide-y">
                        {datos.tachado.productos > 0 && (
                            <li className="py-2">
                                <div className="flex min-h-9 items-center justify-between gap-3">
                                    <span>
                                        Tachado en la lista
                                        <span className="nota block">
                                            {datos.tachado.productos} producto{datos.tachado.productos === 1 ? '' : 's'}, a precio de catálogo
                                        </span>
                                    </span>
                                    <span className="whitespace-nowrap tabular-nums">{euros(datos.tachado.total)}</span>
                                </div>
                                {corrigiendo ? (
                                    <div className="mt-2">
                                        <AnyadirTexto
                                            etiqueta="Lo que has pagado por ellos"
                                            onAnyadir={async (texto) => {
                                                const amount = leerEuros(texto);
                                                if (!amount) { toast.error('Escribe solo la cantidad, por ejemplo 43,20.'); return false; }
                                                const bien = await apuntar({ amount, sustituye: true });
                                                if (bien) setCorrigiendo(false);
                                                return bien;
                                            }}
                                        />
                                    </div>
                                ) : (
                                    <button type="button" onClick={() => setCorrigiendo(true)} className="enlace min-h-11 text-[15px]">
                                        Poner lo que he pagado
                                    </button>
                                )}
                            </li>
                        )}
                        {datos.apuntados.map(g => (
                            <li key={g.id} className="flex min-h-12 items-center gap-1 py-1">
                                <span className="min-w-0 flex-1 break-words">
                                    {g.concepto} <span className="nota">· {diaCorto(parseISO(g.date))}</span>
                                </span>
                                <span className="whitespace-nowrap tabular-nums">{euros(g.amount)}</span>
                                {g.se_puede_quitar && (
                                    <button type="button" onClick={() => quitar(g)} aria-label={`Quitar ${g.concepto}`} className="boton-icono -mr-2.5 text-apagado">
                                        <XMarkIcon className="size-5" />
                                    </button>
                                )}
                            </li>
                        ))}
                    </ul>
                    <div className="mt-2">
                        <AnyadirTexto
                            etiqueta="Otra compra: 12,50 frutería"
                            onAnyadir={async (texto) => {
                                const gasto = leer(texto);
                                return gasto ? apuntar(gasto) : false;
                            }}
                        />
                    </div>

                    {datos.anteriores.length > 0 && (
                        <>
                            <h3 className="rotulo mt-6 mb-1">Semanas anteriores</h3>
                            {datos.anteriores.map(a => <Fila key={a.week} valor={a.total}>{deSemana(a.week)}</Fila>)}
                        </>
                    )}
                </>
            )}
        </Hoja>
    );
};
