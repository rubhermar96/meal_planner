const pendiente = (item) => Boolean(item) && !item.is_purchased && !item.at_home;

/**
 * Qué ha hecho otra persona con la lista mientras se miraba: lo que ha cogido y lo
 * que ha hecho falta de más. Son identificadores de línea.
 */
export const comparar = (antes, despues) => {
    const previas = new Map(antes.map(i => [i.id, i]));
    return {
        cogidos: despues.filter(i => i.is_purchased && pendiente(previas.get(i.id))).map(i => i.id),
        // También lo que se daba por comprado o en casa y resulta que no llega.
        nuevos: despues.filter(i => pendiente(i) && !pendiente(previas.get(i.id))).map(i => i.id),
    };
};
