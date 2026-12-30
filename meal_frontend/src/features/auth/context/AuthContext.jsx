import { useCallback, useEffect, useMemo, useState } from 'react';
import { jwtDecode } from 'jwt-decode';
import api, { pedirTodo } from '../../../api/axios';
import { borrarCopias } from '../../shopping_list/copias';
import { AuthContext } from './auth-context';

const leerJSON = (clave) => {
    try {
        return JSON.parse(localStorage.getItem(clave));
    } catch {
        localStorage.removeItem(clave);
        return null;
    }
};

const olvidarSesion = () => {
    for (const clave of ['access_token', 'refresh_token', 'user_data', 'active_group']) {
        localStorage.removeItem(clave);
    }
    borrarCopias(localStorage);
};

const sirve = (token) => {
    try {
        return Boolean(token) && jwtDecode(token).exp > Date.now() / 1000;
    } catch {
        return false;   // Ilegible
    }
};

/**
 * Sesión guardada en el navegador. Basta con que valga uno de los dos tokens: si
 * ha caducado el de acceso, se renueva con el otro en la primera petición.
 */
const leerSesionGuardada = () =>
    sirve(localStorage.getItem('access_token')) || sirve(localStorage.getItem('refresh_token'))
        ? leerJSON('user_data')
        : null;

const claveDeLaCasa = (username) => `preference_active_group_${username}`;

export const AuthProvider = ({ children }) => {
    // Se calcula al montar en lugar de dentro de un efecto: así no hay un
    // primer render "sin sesión" seguido de otro con ella.
    const [user, setUser] = useState(leerSesionGuardada);
    const [activeGroup, setActiveGroup] = useState(() => leerJSON('active_group'));
    const [grupos, setGrupos] = useState([]);
    const [invitaciones, setInvitaciones] = useState([]);

    const selectGroup = useCallback((grupo) => {
        setActiveGroup(grupo);
        const username = leerJSON('user_data')?.username;

        // Es null al salir del último grupo: hay que limpiar, no guardar "null".
        if (grupo) {
            localStorage.setItem('active_group', JSON.stringify(grupo));
            if (username) localStorage.setItem(claveDeLaCasa(username), JSON.stringify(grupo));
        } else {
            localStorage.removeItem('active_group');
            if (username) localStorage.removeItem(claveDeLaCasa(username));
        }
    }, []);

    const logout = useCallback(() => {
        olvidarSesion();
        setUser(null);
        setActiveGroup(null);
        setGrupos([]);
        setInvitaciones([]);
    }, []);

    /**
     * Grupos e invitaciones, según el servidor.
     *
     * El grupo activo vive en el navegador y puede haberse quedado viejo: ya no
     * existe, le han cambiado el nombre o las personas habituales. Y quien acaba
     * de registrarse aún no tiene ninguno elegido.
     */
    const recargarGrupos = useCallback(async () => {
        const [lista, pendientes] = await Promise.all([pedirTodo('groups/'), pedirTodo('invitations/')]);
        setGrupos(lista);
        setInvitaciones(pendientes);
        const activo = leerJSON('active_group');
        selectGroup(lista.find(g => g.id === activo?.id) ?? lista[0] ?? null);
        return lista;
    }, [selectGroup]);

    const username = user?.username;
    useEffect(() => {
        if (!username) {
            // Restos de una sesión caducada.
            if (localStorage.getItem('access_token')) olvidarSesion();
            return;
        }
        const recargar = () => {
            // Sin red se sigue con el grupo guardado; cada pantalla avisa de lo suyo.
            if (document.visibilityState === 'visible') recargarGrupos().catch(() => {});
        };
        recargar();
        // Al volver a mirarla, por si han llegado invitaciones.
        document.addEventListener('visibilitychange', recargar);
        return () => document.removeEventListener('visibilitychange', recargar);
    }, [username, recargarGrupos]);

    const login = useCallback(async (nombre, password) => {
        const { data } = await api.post('token/', { username: nombre, password });
        const datos = { username: nombre };

        localStorage.setItem('access_token', data.access);
        localStorage.setItem('refresh_token', data.refresh);
        localStorage.setItem('user_data', JSON.stringify(datos));

        // El grupo de quien entra, no el de quien usó antes este navegador.
        const suyo = leerJSON(claveDeLaCasa(nombre));
        if (suyo) localStorage.setItem('active_group', JSON.stringify(suyo));
        else localStorage.removeItem('active_group');

        setActiveGroup(suyo);
        setUser(datos);
    }, []);

    const register = useCallback(async (datos) => {
        await api.post('register/', datos);
        await login(datos.username, datos.password);
    }, [login]);

    const valor = useMemo(() => ({
        user, login, register, logout, activeGroup, selectGroup, grupos, invitaciones, recargarGrupos,
    }), [user, login, register, logout, activeGroup, selectGroup, grupos, invitaciones, recargarGrupos]);

    return <AuthContext.Provider value={valor}>{children}</AuthContext.Provider>;
};
