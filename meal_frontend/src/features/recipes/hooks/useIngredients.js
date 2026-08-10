import { useEffect, useState } from 'react';
import api, { listaDe } from '../../../api/axios';

/**
 * Lista de ingredientes compartida por todos los selectores de la pantalla.
 *
 * El selector se monta una vez por fila de la receta y cada instancia pedía
 * GET /ingredients/ por su cuenta: una receta de 8 ingredientes lanzaba 8
 * peticiones idénticas, y una más cada vez que se añadía una fila. Con esta
 * caché a nivel de módulo se hace una sola, y las siguientes se reaprovechan.
 */

let cache = null;
let peticionEnCurso = null;
const suscriptores = new Set();

const avisarASuscriptores = () => {
    suscriptores.forEach(notificar => notificar(cache ?? []));
};

const cargarIngredientes = () => {
    if (cache) return Promise.resolve(cache);

    if (!peticionEnCurso) {
        peticionEnCurso = api.get('ingredients/')
            .then(res => {
                cache = listaDe(res);
                avisarASuscriptores();
                return cache;
            })
            .finally(() => {
                peticionEnCurso = null;
            });
    }
    return peticionEnCurso;
};

/** Fuerza que la próxima pantalla vuelva a pedirlos (p. ej. tras un logout). */
export const invalidarIngredientes = () => {
    cache = null;
};

export const useIngredients = () => {
    const [ingredientes, setIngredientes] = useState(cache ?? []);
    const [cargando, setCargando] = useState(cache === null);

    useEffect(() => {
        let montado = true;
        suscriptores.add(setIngredientes);

        cargarIngredientes()
            .catch(error => console.error('Error cargando ingredientes:', error))
            .finally(() => {
                if (montado) setCargando(false);
            });

        return () => {
            montado = false;
            suscriptores.delete(setIngredientes);
        };
    }, []);

    /** Añade a la caché uno recién creado para no tener que recargar la lista. */
    const anyadirIngrediente = (ingrediente) => {
        const yaEstaba = (cache ?? []).some(i => i.id === ingrediente.id);
        cache = yaEstaba ? cache : [...(cache ?? []), ingrediente];
        avisarASuscriptores();
    };

    return { ingredientes, cargando, anyadirIngrediente };
};
