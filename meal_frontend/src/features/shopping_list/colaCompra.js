import api from '../../api/axios';
import { crearCola } from './cola';
import { ponerEnCopias } from './copias';

// Con mala cobertura es mejor rendirse pronto y reintentar que quedarse colgado.
const ESPERA = 12000;

const enviar = async ({ tipo, itemId, cambio, datos }) => {
    const { data } = tipo === 'crear'
        ? await api.post('shopping-list-items/', datos, { timeout: ESPERA })
        : await api.patch(`shopping-list-items/${itemId}/`, cambio, { timeout: ESPERA });
    return data;
};

const colas = new Map();

/** Una por persona: si en este móvil entra otra, no manda lo de la primera. */
export const colaDe = (username) => {
    if (!colas.has(username)) {
        const cola = crearCola({ storage: localStorage, clave: `compra_pendiente_${username}`, enviar });
        cola.escuchar({
            alEnviar: ({ tipo }, linea) => ponerEnCopias(localStorage, username, linea, tipo === 'crear'),
        });
        colas.set(username, cola);
    }
    return colas.get(username);
};
