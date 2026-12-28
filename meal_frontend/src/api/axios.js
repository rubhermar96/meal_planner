import axios from 'axios';

const api = axios.create({
    baseURL: import.meta.env.VITE_API_URL || "http://localhost:8000/api/",
    timeout: 120000,
    headers: {
        'Content-Type': 'application/json',
        accept: 'application/json',
    },
});

// INTERCEPTOR: Se ejecuta antes de cada petición
api.interceptors.request.use(
    (config) => {
        // Buscamos el token en el almacenamiento local
        const token = localStorage.getItem('access_token');

        // Si existe, lo pegamos en la cabecera "Authorization"
        if (token) {
            config.headers['Authorization'] = `Bearer ${token}`;
        }
        return config;
    },
    (error) => {
        return Promise.reject(error);
    }
);

// INTERCEPTOR: Se ejecuta cuando recibimos respuesta (para detectar si el token caducó)
api.interceptors.response.use(
    (response) => response,
    (error) => {
        // Si el backend dice "401 Unauthorized" y no estamos en la página de login
        if (error.response?.status === 401 && window.location.pathname !== '/login') {
            localStorage.removeItem('access_token');
            localStorage.removeItem('refresh_token');
            window.location.href = '/login'; // Forzamos logout
        }
        return Promise.reject(error);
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
