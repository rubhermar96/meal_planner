import { useCallback, useState } from 'react';
import api, { pedirTodo } from '../../api/axios';
import { useToast } from '../../hooks/useToast';
import { mensajeDeError } from '../../utils/errores';

/**
 * Las recetas que se ven (las mías y las de casa) y cuándo se comió cada una.
 *
 * Se piden al abrir el selector, no con la pantalla: casi siempre se entra solo
 * a mirar qué toca hoy. Lo ya cargado se enseña mientras llega lo nuevo.
 */
export const useRecetario = (grupoId) => {
    const toast = useToast();
    const [recetas, setRecetas] = useState(null);
    const [historial, setHistorial] = useState({});

    const cargar = useCallback(async () => {
        try {
            const [lista, usos] = await Promise.all([
                pedirTodo('meals/'),
                grupoId ? api.get('plans/history/', { params: { group: grupoId } }).then(r => r.data) : {},
            ]);
            setRecetas(lista);
            setHistorial(usos);
        } catch (error) {
            setRecetas(previas => previas ?? []);
            toast.error(mensajeDeError(error, 'No se han podido cargar las recetas'));
        }
    }, [grupoId, toast]);

    return { recetas, setRecetas, historial, cargar };
};
