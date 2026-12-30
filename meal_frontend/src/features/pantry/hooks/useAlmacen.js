import { useCallback, useEffect, useRef, useState } from 'react';
import api, { pedirTodo } from '../../../api/axios';
import { useToast } from '../../../hooks/useToast';
import { leerIngrediente } from '../../../utils/cantidades';
import { mensajeDeError } from '../../../utils/errores';

/** Lo que hay en casa y las recetas que se pueden hacer con ello. */
export const useAlmacen = (grupoId) => {
    const toast = useToast();
    const [items, setItems] = useState([]);
    const [recetas, setRecetas] = useState([]);
    const [sugerencias, setSugerencias] = useState({});
    const [estado, setEstado] = useState('cargando');   // 'cargando' | 'listo' | 'error'
    const ultima = useRef(0);

    const cargar = useCallback(async () => {
        if (!grupoId) return;
        const peticion = ++ultima.current;
        try {
            const params = { group: grupoId };
            // En orden: pedir el almacén da por cocinado lo de ayer, y las
            // sugerencias tienen que contar ya con eso.
            const enCasa = await pedirTodo('pantry/', params);
            const [propuestas, todas] = await Promise.all([
                api.get('pantry/suggestions/', { params }).then(r => r.data),
                pedirTodo('meals/'),
            ]);
            if (peticion !== ultima.current) return;
            setItems(enCasa);
            setSugerencias(propuestas);
            setRecetas(todas);
            setEstado('listo');
        } catch (error) {
            if (peticion !== ultima.current) return;
            setEstado(previo => (previo === 'listo' ? previo : 'error'));
            toast.error(mensajeDeError(error, 'No se ha podido cargar el almacén'));
        }
    }, [grupoId, toast]);

    useEffect(() => {
        // Pide datos y los guarda al llegar: no hay ningún setState inmediato.
        // eslint-disable-next-line react-hooks/set-state-in-effect
        cargar();
    }, [cargar]);

    const hacer = async (accion, siFalla) => {
        try {
            await accion();
            await cargar();
            return true;
        } catch (error) {
            toast.error(mensajeDeError(error, siFalla));
            return false;
        }
    };

    const anyadir = (texto) => {
        const leido = leerIngrediente(texto);
        if (!leido) return false;
        const cantidad = leido.quantity ? { quantity: leido.quantity, unit: leido.unit } : {};
        return hacer(() => api.post('pantry/', { group: grupoId, name: leido.name, ...cantidad }), 'No se ha podido añadir');
    };

    const cambiar = (item, cambio) => hacer(() => api.patch(`pantry/${item.id}/`, cambio), 'No se ha podido guardar');

    /** Se ha acabado. Un básico se queda apuntado, para que vuelva a la compra. */
    const acabar = (item) => hacer(async () => {
        await api.patch(`pantry/${item.id}/`, { available: false });
        if (item.is_staple) {
            toast.hecho(`${item.name}: a la lista de la compra`, () => cambiar(item, { available: true }));
            return;
        }
        toast.hecho(`${item.name}: se ha acabado`, async () => {
            const { name, category, quantity, unit, bought_on, use_by } = item;
            await api.post('pantry/', { group: grupoId, name, category, quantity, unit, bought_on, use_by });
            await cargar();
        });
    }, 'No se ha podido guardar');

    return { items, recetas, sugerencias, estado, cargar, anyadir, cambiar, acabar };
};
