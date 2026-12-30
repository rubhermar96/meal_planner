import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import api from '../../../api/axios';
import { useToast } from '../../../hooks/useToast';
import { leerIngrediente } from '../../../utils/cantidades';
import { mensajeDeError } from '../../../utils/errores';
import { iso } from '../../../utils/fechas';
import { useAuth } from '../../auth/hooks/useAuth';
import { aplicar, esPasajero, esProvisional } from '../cola';
import { guardarCopia, leerCopia } from '../copias';
import { euros, repartir, saldo } from '../resumen';
import { useColaCompra } from './useColaCompra';

/**
 * La lista de la compra de una semana, siempre al día con el menú.
 *
 * Se recalcula en el servidor al abrirla, cuando cambia el menú (`version`) y al
 * volver a la pestaña: si dos personas la tienen abierta, la segunda ve lo que ha
 * comprado la primera.
 *
 * Funciona sin cobertura: enseña la última lista que se vio, y lo que se tacha se
 * apunta en el móvil (ver cola.js) y se manda después.
 */
export const useListaCompra = ({ grupoId, inicio, fin, version = 0, activa = true }) => {
    const toast = useToast();
    const { user, activeGroup } = useAuth();
    const { cola, anotaciones } = useColaCompra();

    const semana = `${grupoId}_${inicio}`;
    // Lo último que se sabe del servidor, y de qué semana es.
    const [vista, setVista] = useState(() => ({ semana: null, lista: null }));
    const [conexion, setConexion] = useState('cargando');   // 'cargando' | 'bien' | 'sin' | 'error'
    const ultima = useRef(0);
    const enMarcha = useRef(false);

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
    }, [grupoId, inicio, fin, activa, cola, guardar, toast]);

    useEffect(() => {
        // Pide datos y los guarda al llegar: no hay ningún setState inmediato.
        // eslint-disable-next-line react-hooks/set-state-in-effect
        cargar();
    }, [cargar, version]);

    useEffect(() => {
        const alVolver = () => { if (document.visibilityState === 'visible') cargar(); };
        document.addEventListener('visibilitychange', alVolver);
        window.addEventListener('online', cargar);
        return () => {
            document.removeEventListener('visibilitychange', alVolver);
            window.removeEventListener('online', cargar);
        };
    }, [cargar]);

    useEffect(() => cola.escuchar({
        alEnviar: (anotacion, linea) => {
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
        cola.cambiar(item.id, cambio);
        cola.vaciar().then(vacia => { if (!vacia) setConexion('sin'); });
    };

    const tachar = (item) => marcar(item, { is_purchased: !item.is_purchased });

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
            await api.delete(`shopping-list-items/${item.id}/`);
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
    const partes = repartir(items, { otros: lista?.otros_gastos ?? 0, pasada: fin < iso(new Date()) });
    const presupuesto = Number(activeGroup?.weekly_budget ?? 0);

    return {
        lista, items, estado, cargar, ...partes,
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
