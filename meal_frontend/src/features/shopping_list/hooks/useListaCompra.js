import { useCallback, useEffect, useRef, useState } from 'react';
import api from '../../../api/axios';
import { useToast } from '../../../hooks/useToast';
import { leerIngrediente } from '../../../utils/cantidades';
import { mensajeDeError } from '../../../utils/errores';
import { euros, repartir } from '../resumen';

/**
 * La lista de la compra de una semana, siempre al día con el menú.
 *
 * Se recalcula en el servidor al abrirla, cuando cambia el menú (`version`) y al
 * volver a la pestaña: si dos personas la tienen abierta, la segunda ve lo que ha
 * comprado la primera.
 */
export const useListaCompra = ({ grupoId, inicio, fin, version = 0, activa = true }) => {
    const toast = useToast();
    const [lista, setLista] = useState(null);
    const [estado, setEstado] = useState('cargando');
    const ultima = useRef(0);
    const enMarcha = useRef(false);

    const cargar = useCallback(async () => {
        if (!grupoId || !activa) return;
        const peticion = ++ultima.current;
        enMarcha.current = true;
        try {
            const { data } = await api.post('shopping-lists/generate/', {
                group: grupoId, start_date: inicio, end_date: fin,
            });
            if (peticion !== ultima.current) return;
            setLista(data);
            setEstado('listo');
        } catch (error) {
            if (peticion !== ultima.current) return;
            setEstado('error');
            toast.error(mensajeDeError(error, 'No se ha podido cargar la compra'));
        } finally {
            if (peticion === ultima.current) enMarcha.current = false;
        }
    }, [grupoId, inicio, fin, activa, toast]);

    // Al cambiar de semana se vacía; al cambiar solo el menú se deja lo que hay
    // en pantalla hasta que llega lo nuevo, para que no parpadee.
    useEffect(() => {
        // eslint-disable-next-line react-hooks/set-state-in-effect
        setLista(null);
        setEstado('cargando');
    }, [grupoId, inicio]);

    useEffect(() => {
        // Pide datos y los guarda al llegar: no hay ningún setState inmediato.
        // eslint-disable-next-line react-hooks/set-state-in-effect
        cargar();
    }, [cargar, version]);

    useEffect(() => {
        const alVolver = () => { if (document.visibilityState === 'visible') cargar(); };
        document.addEventListener('visibilitychange', alVolver);
        return () => document.removeEventListener('visibilitychange', alVolver);
    }, [cargar]);

    const ponerItem = (id, cambio) => setLista(previa => previa && ({
        ...previa,
        items: previa.items.map(i => (i.id === id ? { ...i, ...cambio } : i)),
    }));

    /** Cambia una línea: primero en pantalla y luego en el servidor. */
    const marcar = async (item, cambio) => {
        const antes = Object.fromEntries(Object.keys(cambio).map(k => [k, item[k]]));
        // Una carga en marcha traería la línea sin marcar: se descarta y se
        // repite al terminar.
        const repetir = enMarcha.current;
        ultima.current++;
        ponerItem(item.id, cambio);
        try {
            await api.patch(`shopping-list-items/${item.id}/`, cambio);
            if (repetir) cargar();
            return true;
        } catch (error) {
            ponerItem(item.id, antes);
            toast.error(mensajeDeError(error, 'No se ha podido guardar'));
            return false;
        }
    };

    const tachar = (item) => marcar(item, { is_purchased: !item.is_purchased });

    const yaLoTengo = async (item) => {
        if (await marcar(item, { at_home: true })) {
            toast.hecho(`${item.name}: ya en casa`, async () => {
                await marcar(item, { at_home: false });
                await cargar();
            });
        }
    };

    /** No quedaba: se quita del almacén, así que puede hacer falta más cantidad. */
    const devolver = async (item) => {
        if (await marcar(item, { at_home: false })) await cargar();
    };

    /** Corrige el pasillo, también para las próximas listas. */
    const cambiarPasillo = (item, category) => marcar(item, { category });

    const anyadir = async (texto) => {
        const leido = leerIngrediente(texto);
        if (!leido || !lista) return false;
        try {
            // Sin cantidad ("leche") se entiende que hace falta uno.
            const cantidad = leido.quantity ? leido : { ...leido, quantity: 1, unit: 'unidades' };
            const { data } = await api.post('shopping-list-items/', { shopping_list: lista.id, ...cantidad });
            setLista(previa => previa && ({ ...previa, items: [...previa.items, data] }));
            return true;
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se ha podido añadir'));
            return false;
        }
    };

    const borrar = async (item) => {
        try {
            await api.delete(`shopping-list-items/${item.id}/`);
            setLista(previa => previa && ({ ...previa, items: previa.items.filter(i => i.id !== item.id) }));
            toast.hecho(`${item.name} quitado`, async () => {
                const { data } = await api.post('shopping-list-items/', {
                    shopping_list: lista.id, name: item.name, quantity: item.quantity, unit: item.unit,
                });
                setLista(previa => previa && ({ ...previa, items: [...previa.items, data] }));
            });
            return true;
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se ha podido quitar'));
            return false;
        }
    };

    const elegirProducto = async (item, producto, recordar) => {
        try {
            const { data } = await api.post(`shopping-list-items/${item.id}/elegir/`, {
                producto: producto.id, recordar,
            });
            ponerItem(item.id, data);
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se ha podido guardar el producto'));
        }
    };

    const items = lista?.items ?? [];
    const partes = repartir(items);

    return {
        lista, items, estado, cargar, ...partes,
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
