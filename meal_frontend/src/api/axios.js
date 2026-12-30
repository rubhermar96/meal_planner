import axios from 'axios';
import { borrarCopias } from '../features/shopping_list/copias';

const api = axios.create({
    baseURL: import.meta.env.VITE_API_URL || "http://localhost:8000/api/",
    timeout: 120000,
    headers: {
        'Content-Type': 'application/json',
        accept: 'application/json',
    },
});

api.interceptors.request.use((config) => {
    const token = localStorage.getItem('access_token');
    if (token) config.headers.Authorization = `Bearer ${token}`;
    return config;
});

const cerrarSesion = () => {
    for (const clave of ['access_token', 'refresh_token', 'user_data', 'active_group']) localStorage.removeItem(clave);
    borrarCopias(localStorage);
    window.location.href = '/login';
};

let renovacion = null;

/**
 * Pide un token de acceso nuevo. Si varias peticiones fallan a la vez (al abrir
 * la aplicación salen cinco), todas esperan a la misma renovación.
 */
const renovar = () => {
    renovacion ??= (async () => {
        // Sin pasar por `api`: su interceptor volvería a llamar aquí.
        const { data } = await axios.post(`${api.defaults.baseURL}token/refresh/`, {
            refresh: localStorage.getItem('refresh_token'),
        });
        localStorage.setItem('access_token', data.access);
        if (data.refresh) localStorage.setItem('refresh_token', data.refresh);
    })().finally(() => { renovacion = null; });
    return renovacion;
};

// El token de acceso dura una hora. Cuando caduca se renueva y se repite la
// petición, sin que se note: antes la aplicación te echaba cada 24 horas.
api.interceptors.response.use(
    (respuesta) => respuesta,
    async (error) => {
        const peticion = error.config;
        const esDeEntrar = peticion?.url?.startsWith('token/');
        if (error.response?.status !== 401 || esDeEntrar || !peticion) throw error;

        if (!peticion.repetida && localStorage.getItem('refresh_token')) {
            try {
                await renovar();
            } catch (alRenovar) {
                // Sin conexión no se cierra la sesión: puede que vuelva.
                if (alRenovar.response) cerrarSesion();
                throw error;
            }
            return api({ ...peticion, repetida: true });
        }
        cerrarSesion();
        throw error;
    }
);

/**
 * Devuelve el array de resultados de una respuesta de listado.
 * La API está paginada ({count, next, previous, results}), pero este helper
 * también acepta un array plano para no depender de que la paginación siga
 * activada ni de cómo esté configurada.
 */
export const listaDe = (res) => {
    const datos = res?.data;
    if (Array.isArray(datos)) return datos;
    return datos?.results ?? [];
};

/**
 * Todos los elementos de un listado, siguiendo las páginas.
 *
 * Quedarse con la primera hacía desaparecer sin avisar lo que pasara de 100.
 */
export const pedirTodo = async (url, params) => {
    let res = await api.get(url, { params });
    const todo = [...listaDe(res)];
    while (res.data?.next) {
        res = await api.get(res.data.next);
        todo.push(...listaDe(res));
    }
    return todo;
};

export default api;
