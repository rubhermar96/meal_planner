import { useState, useEffect, useCallback } from 'react';
import { AuthContext } from './auth-context';
import api, { listaDe } from '../../../api/axios';
import { jwtDecode } from "jwt-decode";

/** Sesión guardada en el navegador, si el token sigue siendo válido. */
const leerSesionGuardada = () => {
    const token = localStorage.getItem('access_token');
    if (!token) return null;

    try {
        const { exp } = jwtDecode(token);
        if (exp < Date.now() / 1000) return null;   // Caducado
    } catch {
        return null;                                 // Token ilegible
    }

    api.defaults.headers.common['Authorization'] = `Bearer ${token}`;

    const datos = localStorage.getItem('user_data');
    try {
        return datos ? JSON.parse(datos) : null;
    } catch {
        return null;
    }
};

/** Grupo activo guardado en el navegador, si sigue siendo legible. */
const leerGrupoGuardado = () => {
    const guardado = localStorage.getItem('active_group');
    if (!guardado) return null;
    try {
        return JSON.parse(guardado);
    } catch {
        localStorage.removeItem('active_group');
        return null;
    }
};

export const AuthProvider = ({ children }) => {
    // Se calcula al montar en lugar de dentro de un efecto: así no hay un
    // primer render "sin sesión" seguido de otro con ella.
    const [user, setUser] = useState(() => leerSesionGuardada());

    const [activeGroup, setActiveGroup] = useState(() => leerGrupoGuardado());

    // Declarado antes del efecto porque este lo llama cuando el token ha
    // caducado; con la definición más abajo se usaba antes de existir.
    const logout = useCallback(() => {
        localStorage.removeItem('access_token');
        localStorage.removeItem('refresh_token');
        localStorage.removeItem('user_data');
        setUser(null);

        setActiveGroup(null);
        localStorage.removeItem('active_group');
    }, []);

    useEffect(() => {
        // Limpiar claves antiguas por si existen (migración silenciosa)
        localStorage.removeItem('active_group_id');
        localStorage.removeItem('active_group_name');

        // El estado inicial ya es null cuando el token no vale, así que aquí
        // solo queda tirar lo que quedó guardado. Nada de setState: sería un
        // render extra para dejar las cosas como ya estaban.
        if (localStorage.getItem('access_token') && !leerSesionGuardada()) {
            localStorage.removeItem('access_token');
            localStorage.removeItem('refresh_token');
            localStorage.removeItem('user_data');
            localStorage.removeItem('active_group');
        }
    }, []);

    // Si hay sesión pero ningún grupo elegido, cogemos el primero del servidor.
    // Sin esto, quien acaba de registrarse ve el planificador pero no puede
    // planificar nada hasta que descubre que tiene que pasar por "Mis Grupos".
    useEffect(() => {
        if (!user || activeGroup) return;

        let cancelado = false;
        api.get('groups/')
            .then(res => {
                const grupos = listaDe(res);
                if (!cancelado && grupos.length > 0) {
                    seleccionarGrupo(grupos[0]);
                }
            })
            .catch(() => {
                // Sin grupos o sin red: la pantalla de Grupos ya lo gestiona.
            });

        return () => { cancelado = true; };
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [user, activeGroup]);

    const login = async (username, password) => {
        const response = await api.post('token/', { username, password });

        // Guardamos los tokens
        localStorage.setItem('access_token', response.data.access);
        localStorage.setItem('refresh_token', response.data.refresh);

        // Guardamos datos del usuario para persistencia
        const userData = { username };
        localStorage.setItem('user_data', JSON.stringify(userData));

        // El grupo activo se guardaba en una clave común, así que si en este
        // navegador había entrado otra persona, la siguiente heredaba su grupo.
        setActiveGroup(null);
        localStorage.removeItem('active_group');

        // Decodificamos para tener datos del usuario
        // const decoded = jwtDecode(response.data.access); // No strictly needed just for username if we have it from input
        setUser(userData);

        // RESTORE USER PREFERENCE: Active Group
        const savedPreference = localStorage.getItem(`preference_active_group_${username}`);
        if (savedPreference) {
            try {
                const group = JSON.parse(savedPreference);
                setActiveGroup(group);
                // Sync session storage
                localStorage.setItem('active_group', savedPreference);
            } catch (e) {
                console.error("Error restoring group preference:", e);
            }
        }

        return true;
    };

    const register = async (userData) => {
        await api.post('register/', userData);
        // Después de registrarse, hacemos login automático
        return login(userData.username, userData.password);
    };

    const seleccionarGrupo = (group) => {
        setActiveGroup(group);

        // group puede ser null cuando el usuario sale de su último grupo: en ese
        // caso hay que limpiar, no guardar la cadena "null".
        if (!group) {
            localStorage.removeItem('active_group');
            if (user?.username) {
                localStorage.removeItem(`preference_active_group_${user.username}`);
            }
            return;
        }

        localStorage.setItem('active_group', JSON.stringify(group));

        // SAVE USER PREFERENCE
        if (user && user.username) {
            localStorage.setItem(`preference_active_group_${user.username}`, JSON.stringify(group));
        }
    };

    return (
        <AuthContext.Provider value={{ user, login, register, logout, activeGroup, selectGroup: seleccionarGrupo }}>
            {children}
        </AuthContext.Provider>
    );
};
