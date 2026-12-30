import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import api from '../../../api/axios';
import { Casilla } from '../../../components/Casilla';
import { agruparPorCategoria } from '../../../utils/categorias';
import { rango } from '../../../utils/fechas';
import { detalleDeLinea, euros } from '../resumen';

const leerTachados = (clave) => {
    try {
        return new Set(JSON.parse(localStorage.getItem(clave)) ?? []);
    } catch {
        return new Set();
    }
};

const leerCopia = (clave) => {
    try {
        return JSON.parse(localStorage.getItem(clave));
    } catch {
        return null;
    }
};

/**
 * La lista para quien va al supermercado sin tener cuenta.
 *
 * Lo que tacha se queda en su móvil: no puede cambiar la lista de nadie, pero
 * tampoco lo pierde al bloquear la pantalla, que era lo que pasaba antes.
 */
export const ListaCompartidaPage = () => {
    const { token } = useParams();
    const clave = `lista_${token}`;
    const [lista, setLista] = useState(() => leerCopia(`${clave}_copia`));
    const [sinConexion, setSinConexion] = useState(false);
    const [error, setError] = useState(false);
    const [tachados, setTachados] = useState(() => leerTachados(clave));

    useEffect(() => {
        api.get(`shared-list/${token}/`, { timeout: 20000 })
            .then(({ data }) => {
                setLista(data);
                try { localStorage.setItem(`${clave}_copia`, JSON.stringify(data)); } catch { /* sin espacio */ }
            })
            .catch((err) => {
                if (err.response) {
                    setLista(null);
                    setError(true);
                    localStorage.removeItem(`${clave}_copia`);
                } else {
                    // Sin cobertura sirve la que ya se vio, si la hay.
                    setSinConexion(true);
                }
            });
    }, [token, clave]);

    const alternar = (id) => {
        const copia = new Set(tachados);
        if (!copia.delete(id)) copia.add(id);
        setTachados(copia);
        try {
            localStorage.setItem(clave, JSON.stringify([...copia]));
        } catch {
            // Navegación privada: se conserva mientras no se cierre la pestaña.
        }
    };

    const marco = (contenido) => <main className="mx-auto max-w-xl px-5 pt-[18px] pb-12">{contenido}</main>;

    if (error) {
        return marco(
            <>
                <h1 className="titulo">Lista no disponible</h1>
                <p className="mt-2 text-apagado">Este enlace no existe o han dejado de compartirlo. Pide uno nuevo.</p>
            </>
        );
    }
    if (!lista && sinConexion) return marco(<p className="text-apagado" role="status">Sin conexión. Abre el enlace una vez con cobertura y podrás usarlo sin ella.</p>);
    if (!lista) return marco(<p className="text-apagado" role="status">Cargando…</p>);

    const hecho = (item) => item.is_purchased || tachados.has(item.id);
    const quedan = lista.items.filter(i => !hecho(i)).length;

    return marco(
        <>
            <h1 className="titulo">Compra</h1>
            <p className="nota mt-0.5">
                {rango(lista.start_date, lista.end_date)} · {quedan ? `${quedan} por comprar` : 'todo comprado'}
            </p>

            {agruparPorCategoria(lista.items).map(pasillo => (
                <section key={pasillo.value}>
                    <h2 className="rotulo pt-5 pb-1.5">{pasillo.label}</h2>
                    <ul className="divide-y">
                        {pasillo.items.map(item => (
                            <li key={item.id}>
                                <button
                                    type="button"
                                    onClick={() => alternar(item.id)}
                                    disabled={item.is_purchased}
                                    aria-pressed={hecho(item)}
                                    className={`flex min-h-[54px] w-full items-center gap-[22px] py-1.5 text-left ${hecho(item) ? 'text-apagado' : ''}`}
                                >
                                    <Casilla marcada={hecho(item)} />
                                    <span className="min-w-0 flex-1">
                                        <span className={`block leading-5 font-medium break-words ${hecho(item) ? 'line-through' : ''}`}>{item.name}</span>
                                        <span className="nota block break-words">{detalleDeLinea(item)}</span>
                                    </span>
                                    {item.coste != null && <span className="text-[15px] whitespace-nowrap tabular-nums">{euros(item.coste)}</span>}
                                </button>
                            </li>
                        ))}
                    </ul>
                </section>
            ))}

            {lista.items.length === 0 && <p className="py-10 text-apagado">La lista está vacía.</p>}
        </>
    );
};
