import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { DocumentArrowUpIcon } from '@heroicons/react/24/outline';
import { AnyadirTexto } from '../../../components/AnyadirTexto';
import { Aviso } from '../../../components/Aviso';
import { Pagina } from '../../../components/Pagina';
import { agruparPorCategoria } from '../../../utils/categorias';
import { diaYMes } from '../../../utils/fechas';
import { useAuth } from '../../auth/hooks/useAuth';
import { FichaReceta } from '../../recipes/components/FichaReceta';
import { DetalleExistencia } from '../components/DetalleExistencia';
import { useAlmacen } from '../hooks/useAlmacen';
import { detalleDeExistencia, loQueFalta, proponer } from '../textos';

const A_LA_VISTA = 4;
const mayuscula = (texto) => texto.charAt(0).toUpperCase() + texto.slice(1);

const Fila = ({ nombre, detalle, onClick, children }) => (
    <li>
        <button type="button" onClick={onClick} className="flex min-h-[54px] w-full items-center gap-3 py-1.5 text-left">
            <span className="min-w-0 flex-1">
                <span className="block leading-5 font-medium break-words">{nombre}</span>
                <span className="nota block">{detalle}</span>
            </span>
            {children}
        </button>
    </li>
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

    // { tipo: 'cosa' | 'receta', id }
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

    const cosa = abierto?.tipo === 'cosa' && items.find(i => i.id === abierto.id);
    const receta = abierto?.tipo === 'receta' && recetas.find(r => r.id === abierto.id);
    let hoja = null;
    if (cosa) hoja = <DetalleExistencia key={cosa.id} item={cosa} almacen={almacen} onCerrar={cerrar} />;
    else if (receta) {
        hoja = (
            <FichaReceta
                key={receta.id}
                receta={receta}
                personas={activeGroup.default_servings ?? 2}
                faltan={sugerencias[receta.id]?.missing}
                onCerrar={cerrar}
                onAnyadida={almacen.cargar}
            />
        );
    }

    const propuesta = ({ receta: r, info }) => (
        <Fila
            key={r.id}
            nombre={r.name}
            detalle={mayuscula(loQueFalta(info))}
            onClick={() => setAbierto({ tipo: 'receta', id: r.id })}
        >
            {r.prep_minutes && <span className="nota whitespace-nowrap">{r.prep_minutes} min</span>}
        </Fila>
    );

    const fila = (item) => (
        <Fila key={item.id} nombre={item.name} detalle={detalleDeExistencia(item)} onClick={() => setAbierto({ tipo: 'cosa', id: item.id })} />
    );

    return (
        <Pagina
            titulo="Almacén"
            sub={estado === 'listo' && items.length > 0 ? `${items.length} cosa${items.length === 1 ? '' : 's'} en casa` : 'Lo que hay en casa'}
            ancho="lg:max-w-[640px]"
            acciones={activeGroup && (
                <>
                    <Link to="/pantry/ticket" aria-label="Leer un ticket" className="boton-icono lg:hidden">
                        <DocumentArrowUpIcon className="size-[22px]" />
                    </Link>
                    <Link to="/pantry/ticket" className="boton ml-auto hidden min-h-11 text-[15px] lg:inline-flex">Leer un ticket</Link>
                </>
            )}
            hoja={hoja}
            claveHoja={abierto && `${abierto.tipo}-${abierto.id}`}
            onCerrarHoja={cerrar}
        >
            {!activeGroup ? <Aviso>Para tener un almacén hace falta una casa. Créala en el apartado Casa.</Aviso>
                : estado === 'cargando' ? <Aviso>Cargando…</Aviso>
                : estado === 'error' ? (
                    <Aviso accion={<button type="button" onClick={almacen.cargar} className="boton">Reintentar</button>}>
                        No se ha podido cargar el almacén.
                    </Aviso>
                ) : (
                    <>
                        <AnyadirTexto etiqueta="Añadir algo que ya tienes" onAnyadir={almacen.anyadir} />

                        {items.length === 0 && (
                            <Aviso accion={<Link to="/pantry/ticket" className="boton">Leer un ticket de Mercadona</Link>}>
                                Lo que taches en la compra aparecerá aquí solo, y saldrá cuando cocinéis.
                                Para empezar, apunta lo que ya tenéis: «1 kg de arroz», «6 huevos».
                            </Aviso>
                        )}

                        {seTiene.length > 0 && <Grupo titulo="Se puede cocinar ya">{seTiene.map(propuesta)}</Grupo>}

                        {faltaPoco.length > 0 && (
                            <>
                                <Grupo titulo="Falta poco">
                                    {faltaPoco.slice(0, verTodas ? undefined : A_LA_VISTA).map(propuesta)}
                                </Grupo>
                                {!verTodas && faltaPoco.length > A_LA_VISTA && (
                                    <button type="button" onClick={() => setVerTodas(true)} className="min-h-11 text-[15px] font-medium">
                                        Ver {faltaPoco.length - A_LA_VISTA} más
                                    </button>
                                )}
                            </>
                        )}

                        {conPrisa.length > 0 && (
                            <Grupo titulo="Gastar pronto">
                                {conPrisa.map(item => (
                                    <Fila
                                        key={item.id}
                                        nombre={item.name}
                                        detalle={[detalleDeExistencia(item), item.use_by && `antes del ${diaYMes(item.use_by)}`].filter(Boolean).join(' · ')}
                                        onClick={() => setAbierto({ tipo: 'cosa', id: item.id })}
                                    />
                                ))}
                            </Grupo>
                        )}

                        {agruparPorCategoria(cosas.filter(i => !i.corre_prisa)).map(pasillo => (
                            <Grupo key={pasillo.value} titulo={pasillo.label}>{pasillo.items.map(fila)}</Grupo>
                        ))}

                        {basicos.length > 0 && (
                            <Grupo titulo="Básicos">
                                {basicos.map(item => (
                                    <li key={item.id} className="flex min-h-[54px] items-center gap-3">
                                        <button type="button" onClick={() => setAbierto({ tipo: 'cosa', id: item.id })} className="min-h-11 min-w-0 flex-1 text-left font-medium break-words">
                                            {item.name}
                                        </button>
                                        <button
                                            type="button"
                                            onClick={() => (item.available ? almacen.acabar(item) : almacen.cambiar(item, { available: true }))}
                                            className={`min-h-11 shrink-0 text-[15px] ${item.available ? 'text-apagado' : 'font-medium text-acento'}`}
                                            aria-label={item.available ? `Hay ${item.name}. Marcar que se ha acabado` : `No queda ${item.name}. Marcar que hay`}
                                        >
                                            {item.available ? 'Hay' : 'No queda'}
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
