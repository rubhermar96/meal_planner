import { useCallback, useState } from 'react';
import api from '../../api/axios';

/**
 * Lo que cuesta cada receta por persona: { id: { por_persona, sin_precio } }.
 *
 * Va aparte de las recetas para no hacerlas esperar. Si falla no se avisa: es un
 * dato de más, y sin él la pantalla sirve igual.
 */
export const useCostes = (grupoId) => {
    const [costes, setCostes] = useState({});

    const cargarCostes = useCallback(async () => {
        if (!grupoId) return;
        try {
            const { data } = await api.get('precios/recetas/', { params: { group: grupoId } });
            setCostes(data);
        } catch { /* se queda lo que hubiera */ }
    }, [grupoId]);

    return { costes, cargarCostes };
};
