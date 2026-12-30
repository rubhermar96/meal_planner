/**
 * Lo que se ha hecho en la compra y aún no sabe el servidor.
 *
 * En el supermercado la cobertura va y viene. Cada cosa que se tacha se apunta
 * primero aquí, en el propio móvil, y se manda cuando se puede: aunque se cierre
 * la aplicación o se apague el móvil, no se pierde.
 *
 * Hay dos tipos de anotación:
 *   { tipo: 'cambiar', itemId, cambio }   tachar, "ya lo tengo", el pasillo...
 *   { tipo: 'crear', itemId, datos }      algo añadido a mano, con un id provisional
 */

const PROVISIONAL = 'nuevo-';
export const esProvisional = (id) => String(id).startsWith(PROVISIONAL);

/** Un fallo que se arregla esperando: no hay red, o el servidor está caído. */
export const esPasajero = (error) => {
    const codigo = error?.response?.status;
    return !codigo || codigo >= 500 || codigo === 429 || codigo === 401 || codigo === 408;
};

const nuevoId = () => globalThis.crypto?.randomUUID?.()
    // Sin HTTPS (probando desde el móvil en casa) no existe randomUUID.
    ?? '10000000-1000-4000-8000-100000000000'.replace(/[018]/g, c =>
        (+c ^ (Math.random() * 16) >> (+c / 4)).toString(16));

/**
 * `enviar(anotacion)` la manda al servidor y devuelve la línea resultante.
 * `alEnviar(anotacion, linea)` y `alRechazar(anotacion, error)` avisan de cada una.
 */
export const crearCola = ({ storage, clave, enviar }) => {
    const suscriptores = new Set();
    const oyentes = new Set();
    let enCurso = null;
    let copia = null;         // La misma referencia mientras no cambie nada
    let textoDeLaCopia = null;

    const leer = () => {
        let texto = null;
        try { texto = storage.getItem(clave); } catch { /* sin almacenamiento */ }
        // Otra pestaña puede haberla cambiado: se mira siempre lo guardado.
        if (copia === null || texto !== textoDeLaCopia) {
            textoDeLaCopia = texto;
            try { copia = JSON.parse(texto) ?? []; } catch { copia = []; }
        }
        return copia;
    };

    const guardar = (anotaciones) => {
        copia = anotaciones;
        textoDeLaCopia = JSON.stringify(anotaciones);
        try {
            if (anotaciones.length) storage.setItem(clave, textoDeLaCopia);
            else { storage.removeItem(clave); textoDeLaCopia = null; }
        } catch {
            // Sin espacio o en navegación privada: vive mientras no se cierre.
        }
        suscriptores.forEach(avisar => avisar());
    };

    const cambiar = (itemId, cambio) => {
        const anotaciones = leer();
        const previa = anotaciones.find(a => a.tipo === 'cambiar' && a.itemId === itemId);
        // Se sustituye por una nueva en vez de retocarla: si la previa se está
        // mandando ahora mismo, al terminar se quitará esa y quedará esta.
        guardar([
            ...anotaciones.filter(a => a !== previa),
            { id: nuevoId(), tipo: 'cambiar', itemId, cambio: { ...previa?.cambio, ...cambio } },
        ]);
    };

    const crear = (datos) => {
        const id = nuevoId();
        guardar([...leer(), { id, tipo: 'crear', itemId: PROVISIONAL + id, datos: { ...datos, client_id: id } }]);
        return PROVISIONAL + id;
    };

    /** Olvida lo apuntado de una línea. Para quitar algo que nunca llegó a salir de aquí. */
    const olvidar = (itemId) => guardar(leer().filter(a => a.itemId !== itemId));

    const quitar = (anotacion) => guardar(leer().filter(a => a.id !== anotacion.id));

    /** Manda todo lo pendiente, en orden. Devuelve si no ha quedado nada. */
    const vaciar = () => {
        enCurso ??= (async () => {
            for (let anotacion = leer()[0]; anotacion; anotacion = leer()[0]) {
                try {
                    const linea = await enviar(anotacion);
                    guardar(leer()
                        .filter(a => a.id !== anotacion.id)
                        // Lo que se tachó antes de que tuviera su id de verdad.
                        .map(a => (anotacion.tipo === 'crear' && a.itemId === anotacion.itemId ? { ...a, itemId: linea.id } : a)));
                    oyentes.forEach(o => o.alEnviar?.(anotacion, linea));
                } catch (error) {
                    if (esPasajero(error)) return false;
                    // El servidor no lo quiere (la línea ya no existe): insistir
                    // atascaría lo que viene detrás.
                    quitar(anotacion);
                    if (anotacion.tipo === 'crear') olvidar(anotacion.itemId);
                    oyentes.forEach(o => o.alRechazar?.(anotacion, error));
                }
            }
            return true;
        })().finally(() => { enCurso = null; });
        return enCurso;
    };

    return {
        leer, cambiar, crear, olvidar, vaciar,
        suscribir: (avisar) => { suscriptores.add(avisar); return () => suscriptores.delete(avisar); },
        escuchar: (oyente) => { oyentes.add(oyente); return () => oyentes.delete(oyente); },
    };
};

/** La lista tal como la dejaría lo pendiente. */
export const aplicar = (items, anotaciones) => {
    let resultado = items;
    for (const a of anotaciones) {
        if (a.tipo === 'crear') {
            const { name, quantity, unit, category } = a.datos;
            resultado = [...resultado, {
                id: a.itemId, name, quantity, unit, category: category ?? 'OTROS', extra_quantity: '',
                is_purchased: false, at_home: false, is_custom: true,
                coste: null, paquetes: null, producto: null, sugerido: false,
            }];
        } else {
            resultado = resultado.map(i => (i.id === a.itemId ? { ...i, ...a.cambio } : i));
        }
    }
    return resultado;
};
