/**
 * La última lista que se vio de cada semana, guardada en el móvil para poder
 * abrirla sin cobertura.
 */
const PREFIJO = 'compra_copia_';
const MAXIMO = 4;

const nombre = (username, grupoId, inicio) => `${PREFIJO}${username}_${grupoId}_${inicio}`;

const claves = (storage) => {
    const todas = [];
    for (let i = 0; i < storage.length; i++) {
        const clave = storage.key(i);
        if (clave?.startsWith(PREFIJO)) todas.push(clave);
    }
    return todas;
};

export const guardarCopia = (storage, username, grupoId, inicio, lista) => {
    try {
        storage.setItem(nombre(username, grupoId, inicio), JSON.stringify({ cuando: Date.now(), lista }));
        // Las más antiguas sobran: nadie va a la compra de hace un mes.
        const porFecha = claves(storage)
            .map(clave => ({ clave, cuando: JSON.parse(storage.getItem(clave)).cuando }))
            .sort((a, b) => b.cuando - a.cuando);
        porFecha.slice(MAXIMO).forEach(({ clave }) => storage.removeItem(clave));
    } catch {
        // Sin espacio: se sigue sin copia.
    }
};

/** { cuando, lista } o null. */
export const leerCopia = (storage, username, grupoId, inicio) => {
    try {
        return JSON.parse(storage.getItem(nombre(username, grupoId, inicio)));
    } catch {
        return null;
    }
};

/**
 * Pone una línea recién guardada en las copias que la tengan. Lo pendiente se
 * puede mandar desde cualquier pantalla: sin esto, al volver a quedarse sin
 * cobertura la copia enseñaría sin tachar lo que ya se compró.
 */
export const ponerEnCopias = (storage, username, linea, esNueva = false) => {
    try {
        for (const clave of claves(storage)) {
            if (!clave.startsWith(`${PREFIJO}${username}_`)) continue;
            const copia = JSON.parse(storage.getItem(clave));
            if (copia.lista.id !== linea.shopping_list) continue;
            const { items } = copia.lista;
            const esta = items.some(i => i.id === linea.id);
            if (!esta && !esNueva) continue;
            copia.lista.items = esta ? items.map(i => (i.id === linea.id ? linea : i)) : [...items, linea];
            storage.setItem(clave, JSON.stringify(copia));
        }
    } catch { /* se queda como estaba */ }
};

/** Al cerrar sesión: el móvil puede no ser de quien ha entrado. */
export const borrarCopias = (storage) => {
    try {
        claves(storage).forEach(clave => storage.removeItem(clave));
    } catch { /* sin almacenamiento */ }
};
