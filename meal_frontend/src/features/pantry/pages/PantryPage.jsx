import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { AnyadirTexto } from '../../../components/AnyadirTexto';
import { Aviso } from '../../../components/Aviso';
import { Pagina } from '../../../components/Pagina';
import { SinCasa } from '../../../components/SinCasa';
import { diaYMes } from '../../../utils/fechas';
import { useAuth } from '../../auth/hooks/useAuth';
import { DetalleExistencia } from '../components/DetalleExistencia';
import { useAlmacen } from '../hooks/useAlmacen';
import { detalleDeExistencia, loQueFalta, proponer } from '../textos';

const A_LA_VISTA = 4;
const mayuscula = (texto) => texto.charAt(0).toUpperCase() + texto.slice(1);

const fila = 'flex min-h-[54px] w-full items-center gap-3 py-1.5 text-left';

const Textos = ({ nombre, detalle }) => (
    <span className="min-w-0 flex-1">
        <span className="block leading-5 font-medium break-words">{nombre}</span>
        <span className="nota block">{detalle}</span>
    </span>
);

const Grupo = ({ titulo, children }) => (
    <section>
        <h2 className="rotulo pt-5 pb-1.5">{titulo}</h2>
        <ul className="divide-y">{children}</ul>
    </section>
);

/** Lo que hay en casa, qué se puede cocinar con ello y qué hay que gastar antes. */
export const PantryPage = () => {
    const { activeGroup } = useAuth();
    const almacen = useAlmacen(activeGroup?.id);
    const { items, recetas, sugerencias, estado } = almacen;

    const [abierto, setAbierto] = useState(null);
    const [verTodas, setVerTodas] = useState(false);
    const cerrar = () => setAbierto(null);

    const basicos = items.filter(i => i.is_staple);
    const cosas = items.filter(i => !i.is_staple);
    const conPrisa = cosas.filter(i => i.corre_prisa)
        .sort((a, b) => (a.gastar_antes ?? '').localeCompare(b.gastar_antes ?? ''));
    const propuestas = useMemo(() => proponer(recetas, sugerencias), [recetas, sugerencias]);
    const seTiene = propuestas.filter(p => p.info.missing.length === 0);
    const faltaPoco = propuestas.filter(p => p.info.missing.length > 0);

    const aLaVista = verTodas ? Infinity : A_LA_VISTA;
    const cosa = items.find(i => i.id === abierto);

    const propuesta = ({ receta: r, info }) => (
        <li key={r.id}>
            <Link to={`/recipes/${r.id}?personas=${activeGroup.default_servings ?? 2}`} className={fila}>
                <Textos nombre={r.name} detalle={mayuscula(loQueFalta(info))} />
                {r.prep_minutes && <span className="nota whitespace-nowrap">{r.prep_minutes} min</span>}
            </Link>
        </li>
    );

    const existencia = (item, detalle = detalleDeExistencia(item)) => (
        <li key={item.id}>
            <button type="button" onClick={() => setAbierto(item.id)} className={fila}>
                <Textos nombre={item.name} detalle={detalle} />
            </button>
        </li>
    );

    return (
        <Pagina
            titulo="Almacén"
            sub={estado === 'listo' && items.length > 0 ? `${items.length} cosa${items.length === 1 ? '' : 's'} en casa` : 'Lo que hay en casa'}
            ancho="lg:max-w-[640px]"
            acciones={activeGroup && (
                <Link to="/pantry/ticket" className="ml-auto flex min-h-11 items-center rounded-lg px-2.5 text-sm font-medium whitespace-nowrap hover:bg-relleno">Leer un ticket</Link>
            )}
            hoja={cosa && <DetalleExistencia key={cosa.id} item={cosa} almacen={almacen} onCerrar={cerrar} />}
            claveHoja={abierto}
            onCerrarHoja={cerrar}
        >
            {!activeGroup ? <SinCasa />
                : estado === 'cargando' ? <Aviso>Cargando…</Aviso>
                : estado === 'error' ? (
                    <Aviso accion={<button type="button" onClick={almacen.cargar} className="boton">Reintentar</button>}>
                        No se ha podido cargar el almacén.
                    </Aviso>
                ) : (
                    <>
                        <AnyadirTexto etiqueta="Añadir algo que ya tienes" onAnyadir={almacen.anyadir} />

                        {items.length === 0 && (
                            <Aviso>
                                Lo que taches en la compra aparecerá aquí solo, y saldrá cuando cocinéis.
                                Para empezar, apunta lo que ya tenéis: «1 kg de arroz», «6 huevos».
                            </Aviso>
                        )}

                        {seTiene.length > 0 && <Grupo titulo="Se puede cocinar ya">{seTiene.slice(0, aLaVista).map(propuesta)}</Grupo>}

                        {faltaPoco.length > 0 && <Grupo titulo="Falta poco">{faltaPoco.slice(0, aLaVista).map(propuesta)}</Grupo>}

                        {(seTiene.length > aLaVista || faltaPoco.length > aLaVista) && (
                            <button type="button" onClick={() => setVerTodas(true)} className="min-h-11 text-[15px] font-medium">
                                Ver todas las recetas posibles
                            </button>
                        )}

                        {conPrisa.length > 0 && (
                            <Grupo titulo="Gastar pronto">
                                {conPrisa.map(item => existencia(item, [
                                    detalleDeExistencia(item), item.use_by && `antes del ${diaYMes(item.use_by)}`,
                                ].filter(Boolean).join(' · ')))}
                            </Grupo>
                        )}

                        {cosas.length > conPrisa.length && (
                            <Grupo titulo="En casa">{cosas.filter(i => !i.corre_prisa).map(item => existencia(item))}</Grupo>
                        )}

                        {basicos.length > 0 && (
                            <Grupo titulo="Básicos">
                                {basicos.map(item => (
                                    <li key={item.id} className="flex min-h-[54px] items-center gap-3">
                                        <button type="button" onClick={() => setAbierto(item.id)} className={fila}>
                                            <Textos nombre={item.name} detalle={item.available ? 'Hay' : 'No queda: está en la compra'} />
                                        </button>
                                        <button
                                            type="button"
                                            onClick={() => (item.available ? almacen.acabar(item) : almacen.cambiar(item, { available: true }))}
                                            aria-label={item.available ? `${item.name}: se ha acabado` : `${item.name}: ya hay`}
                                            className="boton min-h-11 shrink-0 px-3 text-[15px]"
                                        >
                                            {item.available ? 'Se acabó' : 'Ya hay'}
                                        </button>
                                    </li>
                                ))}
                            </Grupo>
                        )}
                    </>
                )}
        </Pagina>
    );
};
