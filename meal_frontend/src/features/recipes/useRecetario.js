import { useCallback, useState } from 'react';
import api, { pedirTodo } from '../../api/axios';
import { useToast } from '../../hooks/useToast';
import { mensajeDeError } from '../../utils/errores';

/**
 * Las recetas que se ven (las mías y las de casa), cuándo se comió cada una y qué
 * falta en casa para hacerlas.
 *
 * Se piden al abrir el selector, no con la pantalla: casi siempre se entra solo
 * a mirar qué toca hoy. Lo ya cargado se enseña mientras llega lo nuevo.
 */
export const useRecetario = (grupoId) => {
    const toast = useToast();
    const [recetas, setRecetas] = useState(null);
    const [historial, setHistorial] = useState({});
    const [sugerencias, setSugerencias] = useState({});

    const cargar = useCallback(async () => {
        try {
            const delGrupo = (url) => (grupoId ? api.get(url, { params: { group: grupoId } }).then(r => r.data) : {});
            const [lista, usos, segunElAlmacen] = await Promise.all([
                pedirTodo('meals/'), delGrupo('plans/history/'), delGrupo('pantry/suggestions/'),
            ]);
            setRecetas(lista);
            setHistorial(usos);
            setSugerencias(segunElAlmacen);
        } catch (error) {
            setRecetas(previas => previas ?? []);
            toast.error(mensajeDeError(error, 'No se han podido cargar las recetas'));
        }
    }, [grupoId, toast]);

    return { recetas, setRecetas, historial, sugerencias, cargar };
};
