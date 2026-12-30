import { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeftIcon, ChevronRightIcon } from '@heroicons/react/24/outline';
import api from '../../../api/axios';
import { Aviso } from '../../../components/Aviso';
import { Casilla } from '../../../components/Casilla';
import { Hoja } from '../../../components/Hoja';
import { Pagina } from '../../../components/Pagina';
import { useToast } from '../../../hooks/useToast';
import { useVolver } from '../../../hooks/useVolver';
import { cantidadTexto } from '../../../utils/cantidades';
import { mensajeDeError } from '../../../utils/errores';
import { diaYMes } from '../../../utils/fechas';
import { useAuth } from '../../auth/hooks/useAuth';
import { euros } from '../../shopping_list/resumen';
import { leerCantidad } from '../textos';

const etiqueta = 'block text-sm font-medium';

/** Corregir una línea. Lo que se corrija se recuerda para el próximo ticket. */
const CorregirLinea = ({ linea, onGuardar, onCerrar }) => {
    const [nombre, setNombre] = useState(linea.name);
    const [cantidad, setCantidad] = useState(cantidadTexto(linea.quantity, linea.unit));
    const [error, setError] = useState('');

    const guardar = (e) => {
        e.preventDefault();
        const leida = leerCantidad(cantidad);
        if (!leida) {
            setError('No entiendo esa cantidad. Prueba con «500 g» o «3 unidades».');
            return;
        }
        onGuardar({ name: nombre.trim(), ...leida, incluir: true });
    };

    return (
        <Hoja titulo={linea.texto} sub={euros(linea.importe)} onCerrar={onCerrar}>
            <form onSubmit={guardar} className="space-y-4">
                <label className={etiqueta}>
                    Qué es
                    <input value={nombre} onChange={e => setNombre(e.target.value)} required maxLength={100} autoComplete="off" className="campo mt-1.5" />
                </label>
                <label className={etiqueta}>
                    Cuánto
                    <input value={cantidad} onChange={e => { setCantidad(e.target.value); setError(''); }} required autoComplete="off" className="campo mt-1.5" />
                </label>
                {error && <p role="alert" className="text-[15px] text-error">{error}</p>}
                <p className="nota">Si usas el mismo nombre que en tus recetas, contará para ellas. Lo recordaré para el próximo ticket.</p>
                <button type="submit" disabled={!nombre.trim()} className="boton-primario w-full">Guardar</button>
            </form>
        </Hoja>
    );
};

export const TicketPage = () => {
    const { activeGroup } = useAuth();
    const navigate = useNavigate();
    const volver = useVolver('/pantry');
    const toast = useToast();
    const selector = useRef(null);

    const [ticket, setTicket] = useState(null);
    const [ocupado, setOcupado] = useState(false);
    const [corrigiendo, setCorrigiendo] = useState(null);   // Posición de la línea

    const leer = async (e) => {
        const [fichero] = e.target.files;
        e.target.value = '';      // Para poder volver a elegir el mismo
        if (!fichero) return;
        setOcupado(true);
        try {
            const datos = new FormData();
            datos.append('group', activeGroup.id);
            datos.append('file', fichero);
            const { data } = await api.post('pantry/ticket/', datos, { headers: { 'Content-Type': 'multipart/form-data' } });
            setTicket(data);
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se ha podido leer el ticket'));
        } finally {
            setOcupado(false);
        }
    };

    const cambiar = (posicion, cambio) => setTicket(previo => ({
        ...previo,
        lineas: previo.lineas.map((l, i) => (i === posicion ? { ...l, ...cambio } : l)),
    }));

    const guardar = async () => {
        setOcupado(true);
        try {
            const { fecha, total, huella, lineas } = ticket;
            const { data } = await api.post('pantry/save_ticket/', { group: activeGroup.id, fecha, total, huella, lineas });
            toast.exito(`${data.guardados} cosa${data.guardados === 1 ? '' : 's'} al almacén`);
            navigate('/pantry', { replace: true });
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se ha podido guardar'));
            setOcupado(false);
        }
    };

    const atras = (
        <button type="button" onClick={ticket ? () => setTicket(null) : volver} aria-label="Volver" className="boton-icono -ml-3.5">
            <ChevronLeftIcon className="size-[22px]" />
        </button>
    );

    if (!activeGroup) {
        return <Pagina titulo="Leer un ticket" antes={atras} casa={false}><Aviso>Primero hace falta una casa. Créala en el apartado Casa.</Aviso></Pagina>;
    }

    if (!ticket) {
        return (
            <Pagina titulo="Leer un ticket" antes={atras} casa={false} ancho="lg:max-w-[560px]">
                <p>Sube el PDF del ticket digital de Mercadona y toda la compra entra en el almacén de una vez.</p>
                <input ref={selector} type="file" accept="application/pdf,.pdf" onChange={leer} className="hidden" />
                <button type="button" disabled={ocupado} onClick={() => selector.current.click()} className="boton-primario mt-5 w-full">
                    {ocupado ? 'Leyendo…' : 'Elegir el PDF'}
                </button>

                <h2 className="mt-8 font-semibold">Si todavía no lo recibes</h2>
                <ol className="mt-1 divide-y">
                    {[
                        'La próxima vez que compres, pide en caja el ticket digital antes de pagar con tarjeta.',
                        'Mercadona te escribirá por WhatsApp para que confirmes tu correo.',
                        'Desde entonces, cada compra con esa tarjeta te llega por correo en PDF.',
                    ].map((paso, i) => (
                        <li key={paso} className="flex gap-3 py-2.5">
                            <span className="w-5 shrink-0 text-apagado tabular-nums">{i + 1}</span>
                            {paso}
                        </li>
                    ))}
                </ol>
                <p className="nota mt-3">El PDF se lee y se descarta: aquí solo se guarda lo que apuntes en el almacén, la fecha y el total.</p>
            </Pagina>
        );
    }

    const conPosicion = ticket.lineas.map((linea, posicion) => ({ ...linea, posicion }));
    const yaEstaban = conPosicion.filter(l => l.ya_estaba);
    const entran = conPosicion.filter(l => l.incluir && !l.ya_estaba);
    const fuera = conPosicion.filter(l => !l.incluir && !l.ya_estaba);
    const linea = corrigiendo !== null && ticket.lineas[corrigiendo];

    const fila = (l) => (
        <li key={l.posicion} className="flex items-stretch">
            <button
                type="button"
                onClick={() => cambiar(l.posicion, { incluir: !l.incluir })}
                aria-pressed={l.incluir}
                aria-label={`Guardar ${l.name}`}
                className="flex w-11 shrink-0 items-center"
            >
                <Casilla marcada={l.incluir} />
            </button>
            <button type="button" onClick={() => setCorrigiendo(l.posicion)} className="flex min-h-[54px] min-w-0 flex-1 items-center gap-3 py-1.5 text-left">
                <span className="min-w-0 flex-1">
                    <span className="block leading-5 font-medium break-words">{l.name}</span>
                    <span className="nota block break-words">{l.texto}</span>
                </span>
                <span className="text-[15px] whitespace-nowrap text-apagado tabular-nums">{cantidadTexto(l.quantity, l.unit)}</span>
            </button>
        </li>
    );

    return (
        <Pagina
            titulo="Repasa el ticket"
            sub={`${diaYMes(ticket.fecha)} · ${euros(ticket.total)}`}
            antes={atras}
            casa={false}
            ancho="lg:max-w-[560px]"
            hoja={linea && (
                <CorregirLinea
                    linea={linea}
                    onGuardar={(cambio) => { cambiar(corrigiendo, cambio); setCorrigiendo(null); }}
                    onCerrar={() => setCorrigiendo(null)}
                />
            )}
            claveHoja={corrigiendo}
            onCerrarHoja={() => setCorrigiendo(null)}
        >
            {ticket.repetido && (
                <p role="alert" className="mb-3 rounded-lg border border-campo px-4 py-3">
                    Este ticket ya lo guardaste. Si sigues, se sumará otra vez.
                </p>
            )}
            {!ticket.cuadra && (
                <p role="alert" className="mb-3 rounded-lg border border-campo px-4 py-3">
                    Lo que he leído no suma el total del ticket. Puede faltar algo: repásalo.
                </p>
            )}
            <p className="nota">Toca una línea para corregir el nombre o la cantidad.</p>

            <h2 className="rotulo pt-4 pb-1.5">Van al almacén ({entran.length})</h2>
            <ul className="divide-y">{entran.map(fila)}</ul>

            {yaEstaban.length > 0 && (
                <>
                    <h2 className="rotulo pt-5 pb-1.5">Ya estaban, de la lista de la compra ({yaEstaban.length})</h2>
                    <p className="text-apagado">{yaEstaban.map(l => l.name).join(', ')}</p>
                </>
            )}

            {fuera.length > 0 && (
                <details className="group pt-3" open={entran.length === 0}>
                    <summary className="rotulo flex min-h-11 list-none items-center gap-1 [&::-webkit-details-marker]:hidden">
                        No se guardan ({fuera.length})
                        <ChevronRightIcon className="size-4 transition-transform group-open:rotate-90" />
                    </summary>
                    <ul className="divide-y">{fuera.map(fila)}</ul>
                </details>
            )}

            <button type="button" onClick={guardar} disabled={ocupado || (entran.length === 0 && yaEstaban.length === 0)} className="boton-primario mt-6 w-full">
                {ocupado ? 'Guardando…' : `Guardar ${entran.length} cosa${entran.length === 1 ? '' : 's'}`}
            </button>
        </Pagina>
    );
};
