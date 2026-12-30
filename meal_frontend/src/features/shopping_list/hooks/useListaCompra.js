import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import api from '../../../api/axios';
import { useCadaPoco } from '../../../hooks/useCadaPoco';
import { useToast } from '../../../hooks/useToast';
import { leerIngrediente } from '../../../utils/cantidades';
import { mensajeDeError } from '../../../utils/errores';
import { iso } from '../../../utils/fechas';
import { useAuth } from '../../auth/hooks/useAuth';
import { aplicar, esPasajero, esProvisional } from '../cola';
import { guardarCopia, leerCopia } from '../copias';
import { comparar } from '../novedades';
import { euros, repartir, saldo } from '../resumen';
import { useColaCompra } from './useColaCompra';

// Un par de preguntas sin respuesta no son quedarse sin cobertura.
const FALLOS_SEGUIDOS = 3;

const NADA = new Set();

/**
 * La lista de la compra de una semana, siempre al día con el menú.
 *
 * Se recalcula en el servidor al abrirla, cuando cambia el menú (`version`) y al
 * volver a la pestaña. Con `viva` se pregunta además cada pocos segundos si ha
 * cambiado algo: si dos personas la tienen abierta, cada una ve lo que coge la otra.
 *
 * Funciona sin cobertura: enseña la última lista que se vio, y lo que se tacha se
 * apunta en el móvil (ver cola.js) y se manda después.
 */
export const useListaCompra = ({ grupoId, inicio, fin, version = 0, activa = true, viva = false }) => {
    const toast = useToast();
    const { user, activeGroup } = useAuth();
    const { cola, anotaciones } = useColaCompra();

    const semana = `${grupoId}_${inicio}`;
    // Lo último que se sabe del servidor, y de qué semana es.
    const [vista, setVista] = useState(() => ({ semana: null, lista: null }));
    const [conexion, setConexion] = useState('cargando');   // 'cargando' | 'bien' | 'sin' | 'error'
    const ultima = useRef(0);
    const enMarcha = useRef(false);
    // Cuántas veces se ha tocado algo aquí: lo que se pidió antes ya es viejo.
    const tocado = useRef(0);
    const fallos = useRef(0);
    // Lo que ha hecho otra persona desde que se abrió.
    const [ajeno, setAjeno] = useState({ semana: null, cogidos: NADA, nuevos: NADA });

    const copia = useMemo(
        () => (activa && grupoId ? leerCopia(localStorage, user.username, grupoId, inicio)?.lista ?? null : null),
        [activa, grupoId, inicio, user.username],
    );
    // Mientras llega la buena se enseña la copia: con mala cobertura, esperar a la
    // red para ver la lista es justo lo que no se quiere.
    const lista = vista.semana === semana ? vista.lista : copia;
    const estado = lista ? 'listo' : conexion === 'error' || conexion === 'sin' ? conexion : 'cargando';

    const guardar = useCallback((cambiar) => setVista(previa => {
        const nueva = cambiar(previa.semana === semana ? previa.lista : copia);
        if (!nueva) return previa;
        guardarCopia(localStorage, user.username, grupoId, inicio, nueva);
        return { semana, lista: nueva };
    }), [semana, copia, user.username, grupoId, inicio]);

    // Lo que se está viendo, para compararlo con lo que llegue.
    const alaVista = useRef([]);
    const senyalar = useCallback((lineas, { cogidos = true } = {}) => {
        // Lo que se acaba de tocar aquí y aún no ha llegado al servidor no es ajeno.
        const mias = new Set(cola.leer().map(a => a.itemId));
        const cambios = comparar(alaVista.current, lineas.filter(i => !mias.has(i.id)));
        setAjeno(previo => {
            const suyo = previo.semana === semana ? previo : { cogidos: NADA, nuevos: NADA };
            return {
                semana,
                cogidos: cogidos ? new Set([...suyo.cogidos, ...cambios.cogidos]) : NADA,
                nuevos: new Set([...suyo.nuevos, ...cambios.nuevos]),
            };
        });
    }, [semana, cola]);

    // Si hay que señalar lo ajeno cuando llegue la carga. Va aparte porque una carga
    // puede sustituir a otra que estaba en marcha.
    const alLlegar = useRef(null);

    const cargar = useCallback(async () => {
        if (!grupoId || !activa) return;
        const peticion = ++ultima.current;
        enMarcha.current = true;
        try {
            // Primero lo pendiente: el servidor calcula la lista contando con ello.
            await cola.vaciar();
            const { data } = await api.post('shopping-lists/generate/', {
                group: grupoId, start_date: inicio, end_date: fin,
            }, { timeout: 20000 });
            if (peticion !== ultima.current) return;
            if (alLlegar.current?.semana === semana) senyalar(data.items, alLlegar.current);
            alLlegar.current = null;
            guardar(() => data);
            setConexion('bien');
        } catch (error) {
            if (peticion !== ultima.current) return;
            const sinRed = !error.response;
            setConexion(sinRed ? 'sin' : 'error');
            if (!sinRed) toast.error(mensajeDeError(error, 'No se ha podido cargar la compra'));
        } finally {
            if (peticion === ultima.current) enMarcha.current = false;
        }
    }, [grupoId, inicio, fin, activa, semana, cola, guardar, senyalar, toast]);

    useEffect(() => {
        // Pide datos y los guarda al llegar: no hay ningún setState inmediato.
        // eslint-disable-next-line react-hooks/set-state-in-effect
        cargar();
    }, [cargar, version]);

    useEffect(() => {
        const alVolver = () => {
            if (document.visibilityState !== 'visible') return;
            // Tras un rato sin mirar, lo cogido va directamente a Comprado.
            alLlegar.current ??= { semana, cogidos: false };
            cargar();
        };
        document.addEventListener('visibilitychange', alVolver);
        const alRecuperar = () => { alLlegar.current = { semana, cogidos: true }; cargar(); };
        window.addEventListener('online', alRecuperar);
        return () => {
            document.removeEventListener('visibilitychange', alVolver);
            window.removeEventListener('online', alRecuperar);
        };
    }, [cargar, semana]);

    /** ¿Ha cambiado algo? Casi siempre la respuesta es que no, y viene vacía. */
    const mirar = async () => {
        if (enMarcha.current || !lista?.huella) return true;
        const [peticion, toques] = [ultima.current, tocado.current];
        try {
            const { data, status } = await api.get(`shopping-lists/${lista.id}/novedades/`, {
                params: { huella: lista.huella }, timeout: 8000,
            });
            fallos.current = 0;
            // Si mientras tanto se ha tachado algo aquí, esto no lo sabe y lo
            // enseñaría sin tachar. Se deja para la siguiente.
            if (peticion !== ultima.current || toques !== tocado.current) return true;
            setConexion('bien');
            if (status !== 204) {
                senyalar(data.items);
                guardar(() => data);
            }
            if (cola.leer().length) cola.vaciar();
            return true;
        } catch (error) {
            fallos.current += 1;
            if (!error.response && fallos.current >= FALLOS_SEGUIDOS && peticion === ultima.current) setConexion('sin');
            return false;
        }
    };
    useCadaPoco(mirar, { activo: viva && activa && Boolean(lista) });

    useEffect(() => cola.escuchar({
        alEnviar: (anotacion, linea) => {
            tocado.current += 1;
            setConexion('bien');
            guardar(previa => previa && ({
                ...previa,
                items: anotacion.tipo === 'crear' && linea.shopping_list === previa.id
                    ? [...previa.items.filter(i => i.id !== linea.id), linea]
                    : previa.items.map(i => (i.id === linea.id ? linea : i)),
            }));
            // "Hace falta" cambia la cantidad, y una carga que ya estaba en marcha
            // traería la línea de antes: en los dos casos hay que volver a pedirla.
            if (anotacion.cambio?.at_home === false || enMarcha.current) cargar();
        },
        alRechazar: (anotacion, error) => {
            // 404: el plato se quitó del menú y la línea ya no existe.
            if (error.response?.status !== 404) toast.error(mensajeDeError(error, 'No se ha podido guardar'));
            cargar();
        },
    }), [cola, guardar, cargar, toast]);

    /** Apunta un cambio: se ve al momento y se manda cuando se pueda. */
    const marcar = (item, cambio) => {
        tocado.current += 1;
        cola.cambiar(item.id, cambio);
        cola.vaciar().then(vacia => { if (!vacia) setConexion('sin'); });
    };

    const tachar = (item) => {
        // Al tocar algo la lista ya se mueve: es el momento de recoger lo demás.
        setAjeno(previo => ({ ...previo, cogidos: NADA }));
        marcar(item, { is_purchased: !item.is_purchased });
    };

    const yaLoTengo = (item) => {
        marcar(item, { at_home: true });
        toast.hecho(`${item.name}: ya en casa`, async () => marcar(item, { at_home: false }));
    };

    /** No quedaba: se quita del almacén, así que puede hacer falta más cantidad. */
    const devolver = (item) => marcar(item, { at_home: false });

    /** Corrige el pasillo, también para las próximas listas. */
    const cambiarPasillo = (item, category) => marcar(item, { category });

    const anyadir = (texto) => {
        const leido = leerIngrediente(texto);
        if (!leido || !lista) return false;
        // Sin cantidad ("leche") se entiende que hace falta uno.
        const cantidad = leido.quantity ? leido : { ...leido, quantity: 1, unit: 'unidades' };
        tocado.current += 1;
        cola.crear({ shopping_list: lista.id, ...cantidad });
        cola.vaciar().then(vacia => { if (!vacia) setConexion('sin'); });
        return true;
    };

    const borrar = async (item) => {
        const deshacer = async () => {
            cola.crear({ shopping_list: lista.id, name: item.name, quantity: item.quantity, unit: item.unit });
            cola.vaciar();
        };
        if (esProvisional(item.id)) {
            cola.olvidar(item.id);
            toast.hecho(`${item.name} quitado`, deshacer);
            return true;
        }
        try {
            tocado.current += 1;
            await api.delete(`shopping-list-items/${item.id}/`);
            tocado.current += 1;
            guardar(previa => previa && ({ ...previa, items: previa.items.filter(i => i.id !== item.id) }));
            toast.hecho(`${item.name} quitado`, deshacer);
            return true;
        } catch (error) {
            toast.error(esPasajero(error) ? 'Para quitarlo hace falta conexión.' : mensajeDeError(error, 'No se ha podido quitar'));
            return false;
        }
    };

    const elegirProducto = async (item, producto, recordar) => {
        try {
            const { data } = await api.post(`shopping-list-items/${item.id}/elegir/`, {
                producto: producto.id, recordar,
            });
            tocado.current += 1;
            guardar(previa => previa && ({ ...previa, items: previa.items.map(i => (i.id === item.id ? data : i)) }));
        } catch (error) {
            toast.error(esPasajero(error) ? 'Para cambiar de producto hace falta conexión.' : mensajeDeError(error, 'No se ha podido guardar el producto'));
        }
    };

    const items = useMemo(() => {
        if (!lista) return [];
        // Lo apuntado para la lista de otra semana no se enseña aquí.
        return aplicar(lista.items, anotaciones.filter(a => a.tipo !== 'crear' || a.datos.shopping_list === lista.id));
    }, [lista, anotaciones]);
    useEffect(() => { alaVista.current = items; }, [items]);
    const { cogidos, nuevos } = ajeno.semana === semana ? ajeno : { cogidos: NADA, nuevos: NADA };
    const partes = repartir(items, { otros: lista?.otros_gastos ?? 0, pasada: fin < iso(new Date()) });
    const presupuesto = Number(activeGroup?.weekly_budget ?? 0);

    return {
        lista, items, estado, cargar, ...partes, nuevos,
        // Lo que ha cogido otra persona se queda en su sitio, ya tachado, para que la
        // lista no se mueva justo cuando se va a tocar. Por eso el orden no depende de
        // si está tachado, que es como los manda el servidor.
        aLaVista: partes.enLista.filter(i => !i.is_purchased || cogidos.has(i.id)).sort((a, b) => a.name.localeCompare(b.name, 'es')),
        recogidos: partes.comprados.filter(i => !cogidos.has(i.id)),
        sinConexion: conexion === 'sin',
        porGuardar: anotaciones.length,
        saldo: saldo(partes.total, presupuesto),
        resumen: estado !== 'listo' ? 'Cargando…'
            : partes.enLista.length === 0 ? 'Sin productos'
            : [
                partes.comprados.length > 0
                    ? `${partes.comprados.length} de ${partes.enLista.length}`
                    : `${partes.enLista.length} producto${partes.enLista.length === 1 ? '' : 's'}`,
                partes.total > 0 && euros(partes.total),
            ].filter(Boolean).join(' · '),
        tachar, yaLoTengo, devolver, cambiarPasillo, anyadir, borrar, elegirProducto,
    };
};
