import { useMemo, useState } from 'react';
import { addWeeks, parseISO } from 'date-fns';
import { Link } from 'react-router-dom';
import { Aviso } from '../../../components/Aviso';
import { Hoja } from '../../../components/Hoja';
import { NavegarSemana } from '../../../components/NavegarSemana';
import { Pagina } from '../../../components/Pagina';
import { useEsEscritorio } from '../../../hooks/useEsEscritorio';
import { useSemana } from '../../../hooks/useSemana';
import { diaLargo, iso } from '../../../utils/fechas';
import { PRINCIPALES } from '../../../utils/franjas';
import { useAuth } from '../../auth/hooks/useAuth';
import { useRecetario } from '../../recipes/useRecetario';
import { DetalleLinea } from '../../shopping_list/components/DetalleLinea';
import { ListaCompra } from '../../shopping_list/components/ListaCompra';
import { useListaCompra } from '../../shopping_list/hooks/useListaCompra';
import { DetallePlato } from '../components/DetallePlato';
import { ElegirPlato } from '../components/ElegirPlato';
import { SemanaEnLista } from '../components/SemanaEnLista';
import { SemanaEnTabla } from '../components/SemanaEnTabla';
import { momento, nombreDelPlan, useMenu } from '../hooks/useMenu';

const ORDEN_DE_HUECOS = ['LUNCH', 'DINNER', 'BREAKFAST', 'SNACK'];

export const PlannerPage = () => {
    const { activeGroup } = useAuth();
    const { dias, inicio, fin, rango, esPasada } = useSemana();
    const esEscritorio = useEsEscritorio();
    const grupoId = activeGroup?.id;
    const personasHabituales = activeGroup?.default_servings ?? 2;

    const menu = useMenu({ grupoId, inicio, fin });
    const recetario = useRecetario(grupoId);
    // En el ordenador la compra va al lado y se pone al día al cambiar el menú.
    const compra = useListaCompra({ grupoId, inicio, fin, version: menu.version, activa: esEscritorio });

    // { tipo: 'elegir', fecha, franja, planId? } | { tipo: 'plato', planId } | { tipo: 'linea', id }
    const [hoja, setHoja] = useState(null);
    const cerrar = () => setHoja(null);

    const { planes, estado } = menu;
    const estaSemana = useMemo(() => new Set(planes.map(p => p.meal).filter(Boolean)), [planes]);
    const enElHueco = (fecha, slot) => planes.filter(p => p.date === fecha && p.meal_slot === slot);

    const abrirSelector = (dia, slot, planId) => {
        const fecha = iso(dia);
        const libre = ORDEN_DE_HUECOS.find(f => enElHueco(fecha, f).length === 0) ?? 'SNACK';
        setHoja({ tipo: 'elegir', fecha, franja: slot ?? libre, planId });
        recetario.cargar();
    };

    const elegir = async (comida) => {
        const dia = parseISO(hoja.fecha);
        const plan = planes.find(p => p.id === hoja.planId);
        const bien = plan
            ? await menu.cambiar(plan, comida)
            : await menu.poner(dia, hoja.fecha, hoja.franja, comida, personasHabituales);
        if (bien) cerrar();
    };

    // --- Detalle abierto ---
    const plan = hoja?.planId ? planes.find(p => p.id === hoja.planId) : null;
    const linea = hoja?.tipo === 'linea' ? compra.items.find(i => i.id === hoja.id) : null;
    let detalle = null;

    if (hoja?.tipo === 'elegir') {
        const dia = parseISO(hoja.fecha);
        const ya = enElHueco(hoja.fecha, hoja.franja).map(nombreDelPlan).join(' y ');
        detalle = (
            <Hoja
                titulo={`${diaLargo(dia).replace(/^./, c => c.toUpperCase())} ${dia.getDate()}`}
                sub={plan ? `En lugar de ${nombreDelPlan(plan)}` : ya ? `Ya hay ${ya}. Se añade otro plato.` : 'Elige un plato'}
                onCerrar={cerrar}
            >
                <ElegirPlato
                    franja={hoja.franja}
                    onFranja={(slot) => setHoja({ ...hoja, franja: slot, planId: undefined })}
                    recetas={recetario.recetas}
                    historial={recetario.historial}
                    sugerencias={recetario.sugerencias}
                    estaSemana={estaSemana}
                    onElegir={elegir}
                />
            </Hoja>
        );
    } else if (hoja?.tipo === 'plato' && plan) {
        const dia = parseISO(plan.date);
        detalle = (
            <Hoja titulo={nombreDelPlan(plan)} sub={momento(dia, plan.meal_slot)} onCerrar={cerrar}>
                <DetallePlato
                    plan={plan}
                    dias={dias}
                    onCocinar={async (hecho) => { if (await menu.cocinar(plan, hecho)) cerrar(); }}
                    onPersonas={(n) => menu.cambiarPersonas(plan, n)}
                    onMover={async (fecha, slot) => {
                        const bien = await menu.mover(plan, parseISO(fecha), fecha, slot);
                        // En el móvil la hoja taparía el resultado y el "Deshacer".
                        if (bien && !esEscritorio) cerrar();
                    }}
                    onRepetir={async () => { if (await menu.repetir(plan)) cerrar(); }}
                    onCambiar={() => abrirSelector(dia, plan.meal_slot, plan.id)}
                    onQuitar={async () => { if (await menu.quitar(plan)) cerrar(); }}
                />
            </Hoja>
        );
    } else if (linea) {
        detalle = <DetalleLinea key={linea.id} item={linea} compra={compra} onCerrar={cerrar} />;
    }

    // --- Semana ---
    const hoy = iso(new Date());
    const quedanHuecos = !esPasada && dias.some(dia => iso(dia) >= hoy
        && PRINCIPALES.some(f => enElHueco(iso(dia), f).length === 0));
    const vacia = planes.length === 0;
    const semanaAnterior = iso(addWeeks(dias[0], -1));

    const botonCompletar = estado === 'listo' && quedanHuecos && (
        <div className="flex flex-col gap-2 pt-3.5 lg:ml-auto lg:flex-row lg:pt-0">
            {vacia && (
                <button type="button" onClick={() => menu.copiarSemana(semanaAnterior)} className="boton lg:min-h-11 lg:text-[15px]">
                    Copiar la semana anterior
                </button>
            )}
            <button type="button" onClick={menu.completar} className="boton lg:min-h-11 lg:text-[15px]">
                Completar comidas y cenas
            </button>
        </div>
    );

    const abierto = detalle && (hoja.tipo === 'plato' ? { plan: hoja.planId } : { fecha: hoja.fecha, franja: hoja.franja });
    const comun = {
        dias, planes, personasHabituales,
        onAbrir: (p) => setHoja({ tipo: 'plato', planId: p.id }),
        onAnyadir: abrirSelector,
    };

    return (
        <Pagina
            titulo={esEscritorio ? rango : 'Semana'}
            sub={esEscritorio ? undefined : rango}
            acciones={<><NavegarSemana />{esEscritorio && botonCompletar}</>}
            hoja={detalle}
            claveHoja={hoja && `${hoja.tipo}-${hoja.planId ?? hoja.id ?? hoja.fecha}`}
            onCerrarHoja={cerrar}
            lateral={grupoId && (
                <>
                    <h2 className="subtitulo">Compra</h2>
                    <p className="nota mt-px mb-3.5">{compra.resumen}</p>
                    <ListaCompra compra={compra} onAbrir={(item) => setHoja({ tipo: 'linea', id: item.id })} />
                </>
            )}
        >
            {!grupoId ? (
                <Aviso>Para planificar hace falta una casa. Créala en el apartado Casa.</Aviso>
            ) : estado === 'error' ? (
                <Aviso accion={<button type="button" onClick={menu.cargar} className="boton">Reintentar</button>}>
                    No se ha podido cargar el menú. Si no tienes cobertura, la <Link to="/shopping-list" className="enlace text-tinta">lista de la compra</Link> sí funciona.
                </Aviso>
            ) : (
                <div aria-busy={estado === 'cargando'} className={`transition-opacity ${estado === 'cargando' ? 'opacity-50' : ''}`}>
                    {esEscritorio
                        ? <SemanaEnTabla {...comun} abierto={abierto} />
                        : <><SemanaEnLista {...comun} />{botonCompletar}</>}
                </div>
            )}
        </Pagina>
    );
};
