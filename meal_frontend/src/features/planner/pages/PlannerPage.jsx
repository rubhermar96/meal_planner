import { useEffect, useMemo, useState } from 'react';
import { addDays, addWeeks, parseISO } from 'date-fns';
import { Link } from 'react-router-dom';
import { ChevronRightIcon } from '@heroicons/react/24/outline';
import api, { pedirTodo } from '../../../api/axios';
import { Aviso } from '../../../components/Aviso';
import { Hoja } from '../../../components/Hoja';
import { NavegarSemana } from '../../../components/NavegarSemana';
import { Pagina } from '../../../components/Pagina';
import { SinCasa } from '../../../components/SinCasa';
import { useEsEscritorio } from '../../../hooks/useEsEscritorio';
import { useSemana } from '../../../hooks/useSemana';
import { diaLargo, iso } from '../../../utils/fechas';
import { PRINCIPALES } from '../../../utils/franjas';
import { useAuth } from '../../auth/hooks/useAuth';
import { Invitaciones } from '../../home/components/Invitaciones';
import { costeDelPlato } from '../../recipes/coste';
import { kcalTexto } from '../../recipes/nutricion';
import { useCostes } from '../../recipes/useCostes';
import { useRecetario } from '../../recipes/useRecetario';
import { DetalleLinea } from '../../shopping_list/components/DetalleLinea';
import { GastoSemana } from '../../shopping_list/components/GastoSemana';
import { ListaCompra } from '../../shopping_list/components/ListaCompra';
import { useListaCompra } from '../../shopping_list/hooks/useListaCompra';
import { DetallePlato } from '../components/DetallePlato';
import { ElegirPlato } from '../components/ElegirPlato';
import { SemanaEnLista } from '../components/SemanaEnLista';
import { SemanaEnTabla } from '../components/SemanaEnTabla';
import { momento, nombreDelPlan, useMenu } from '../hooks/useMenu';
import { posiblesSobras } from '../sobras';

const ORDEN_DE_HUECOS = ['LUNCH', 'DINNER', 'BREAKFAST', 'SNACK'];

export const PlannerPage = () => {
    const { activeGroup, invitaciones } = useAuth();
    const { dias, inicio, fin, rango, esPasada } = useSemana();
    const esEscritorio = useEsEscritorio();
    const grupoId = activeGroup?.id;
    const personasHabituales = activeGroup?.default_servings ?? 2;

    const menu = useMenu({ grupoId, inicio, fin });
    const recetario = useRecetario(grupoId);
    const { costes, cargarCostes } = useCostes(grupoId);
    // Se pone al día al cambiar el menú. En el ordenador va al lado; en el móvil se
    // ve lo que sube, y queda guardada para abrirla luego sin cobertura.
    const compra = useListaCompra({ grupoId, inicio, fin, version: menu.version, viva: esEscritorio });

    // { tipo: 'elegir', fecha, franja, planId? } | { tipo: 'plato', planId } | { tipo: 'linea', id } | { tipo: 'gasto' }
    const [hoja, setHoja] = useState(null);
    const cerrar = () => setHoja(null);
    // Los últimos días de la semana anterior: el lunes puede haber sobras del domingo.
    const [deAntes, setDeAntes] = useState([]);

    const { planes, estado } = menu;
    const estaSemana = useMemo(() => new Set(planes.map(p => p.meal).filter(Boolean)), [planes]);
    const enElHueco = (fecha, slot) => planes.filter(p => p.date === fecha && p.meal_slot === slot);

    const abrirSelector = (dia, slot, planId) => {
        const fecha = iso(dia);
        const libre = ORDEN_DE_HUECOS.find(f => enElHueco(fecha, f).length === 0) ?? 'SNACK';
        setHoja({ tipo: 'elegir', fecha, franja: slot ?? libre, planId });
        recetario.cargar();
        cargarCostes();
        if (dia < addDays(dias[0], 3)) {
            pedirTodo('plans/', { group: grupoId, start_date: iso(addDays(dias[0], -3)), end_date: iso(addDays(dias[0], -1)) })
                .then(setDeAntes)
                .catch(() => { /* Se ofrecen las de esta semana y ya está */ });
        }
    };

    const abrirPlato = (p) => {
        setHoja({ tipo: 'plato', planId: p.id });
        if (p.meal) cargarCostes();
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
                    costes={costes}
                    sobras={posiblesSobras([...deAntes.filter(p => p.date < inicio), ...planes], hoja.fecha, hoja.franja, hoja.planId)}
                    personas={plan?.target_servings ?? personasHabituales}
                    estaSemana={estaSemana}
                    onElegir={elegir}
                />
            </Hoja>
        );
    } else if (hoja?.tipo === 'plato' && plan) {
        const dia = parseISO(plan.date);
        detalle = (
            <Hoja titulo={nombreDelPlan(plan)} sub={[momento(dia, plan.meal_slot), costeDelPlato(costes[plan.meal], plan.target_servings), costes[plan.meal]?.kcal != null && `${kcalTexto(costes[plan.meal].kcal)} por persona`].filter(Boolean).join(' · ')} onCerrar={cerrar}>
                <DetallePlato
                    plan={plan}
                    dias={dias}
                    onCocinar={async (hecho) => { if (await menu.cocinar(plan, hecho)) cerrar(); }}
                    onPersonas={(n) => menu.cambiarPersonas(plan, n)}
                    onSobras={async (fecha, slot) => {
                        const bien = await menu.poner(parseISO(fecha), fecha, slot, { leftover_of: plan.id }, plan.target_servings);
                        if (bien && !esEscritorio) cerrar();
                    }}
                    onCocinarAparte={async () => { if (await menu.cocinarAparte(plan) && !esEscritorio) cerrar(); }}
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
    } else if (hoja?.tipo === 'gasto') {
        detalle = <GastoSemana key={inicio} semana={inicio} compra={compra} onCerrar={cerrar} />;
    }

    // --- Semana ---
    const hoy = iso(new Date());
    const quedanHuecos = !esPasada && dias.some(dia => iso(dia) >= hoy
        && PRINCIPALES.some(f => enElHueco(iso(dia), f).length === 0));
    const vacia = estado === 'listo' && planes.length === 0;
    const semanaAnterior = iso(addWeeks(dias[0], -1));

    // Con qué se puede llenar la semana: no se ofrece un botón que no vaya a hacer nada.
    const [punto, setPunto] = useState({ grupoId: null });
    useEffect(() => {
        if (!grupoId) return;
        let vigente = true;
        Promise.all([
            api.get('meals/'),
            api.get('plans/', { params: { group: grupoId, start_date: semanaAnterior, end_date: iso(addDays(dias[0], -1)) } }),
        ]).then(([recetas, anterior]) => {
            if (vigente) setPunto({ grupoId, recetas: recetas.data.count, anterior: anterior.data.count });
        }).catch(() => { /* Sin saberlo no se ofrece nada: se puede añadir a mano. */ });
        return () => { vigente = false; };
    }, [grupoId, semanaAnterior, dias]);
    const { recetas: cuantasRecetas, anterior: haySemanaAnterior } = punto.grupoId === grupoId ? punto : {};
    const sinEstrenar = vacia && cuantasRecetas === 0 && invitaciones.length === 0;

    const botonCompletar = estado === 'listo' && quedanHuecos && cuantasRecetas > 0 && (
        <div className="flex flex-col gap-2 pt-3.5 lg:ml-auto lg:flex-row lg:pt-0">
            {vacia && haySemanaAnterior > 0 && (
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
        onAbrir: abrirPlato,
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
                    <ListaCompra compra={compra} onAbrir={(item) => setHoja({ tipo: 'linea', id: item.id })} onGasto={() => setHoja({ tipo: 'gasto' })} />
                </>
            )}
        >
            <Invitaciones />
            {sinEstrenar && (
                <div className="mb-4 rounded-lg border border-campo px-4 py-4">
                    <p className="font-semibold">Empieza por tus recetas</p>
                    <p className="nota mt-1 mb-3.5">Con cinco o seis de las que más hacéis ya se puede llenar la semana, y la lista de la compra sale sola.</p>
                    <Link to="/recipes/new" className="boton-primario w-full lg:w-auto">Escribir la primera</Link>
                </div>
            )}
            {!grupoId ? (
                <SinCasa />
            ) : estado === 'error' ? (
                <Aviso accion={<button type="button" onClick={menu.cargar} className="boton">Reintentar</button>}>
                    No se ha podido cargar el menú. Si no tienes cobertura, la <Link to="/shopping-list" className="enlace text-tinta">lista de la compra</Link> sí funciona.
                </Aviso>
            ) : (
                <div aria-busy={estado === 'cargando'} className={`transition-opacity ${estado === 'cargando' ? 'opacity-50' : ''}`}>
                    {esEscritorio
                        ? <SemanaEnTabla {...comun} abierto={abierto} />
                        : (
                            <>
                                <SemanaEnLista {...comun} />
                                {compra.total > 0 && (
                                    <Link to="/shopping-list" className="flex min-h-14 items-center gap-3 border-t border-campo py-2">
                                        <span className="min-w-0 flex-1">
                                            <span className="block font-medium">Compra</span>
                                            <span className="nota block">{compra.resumen}</span>
                                            {compra.saldo && (
                                                <span className={`nota block ${compra.saldo.pasado ? 'text-acento' : ''}`}>{compra.saldo.texto}</span>
                                            )}
                                        </span>
                                        <ChevronRightIcon className="size-5 shrink-0 text-apagado" />
                                    </Link>
                                )}
                                {botonCompletar}
                            </>
                        )}
                </div>
            )}
        </Pagina>
    );
};
