import { useCallback, useEffect, useSyncExternalStore } from 'react';

/**
 * Tema de la aplicación: 'auto' (el del sistema), 'light' o 'dark'.
 *
 * index.html aplica el mismo criterio antes de que cargue React, para que no se
 * vea un fogonazo blanco en modo oscuro. Si cambia aquí, hay que cambiarlo allí.
 */
const CLAVE = 'theme';
const delSistema = () => window.matchMedia('(prefers-color-scheme: dark)');
const suscriptores = new Set();

const leer = () => {
    try {
        const guardado = localStorage.getItem(CLAVE);
        return guardado === 'light' || guardado === 'dark' ? guardado : 'auto';
    } catch {
        return 'auto';
    }
};

const aplicar = () => {
    const tema = leer();
    const oscuro = tema === 'dark' || (tema === 'auto' && delSistema().matches);
    document.documentElement.classList.toggle('dark', oscuro);
    // La barra del navegador del móvil, del mismo color que el fondo.
    document.querySelector('meta[name="theme-color"]')
        ?.setAttribute('content', oscuro ? '#111214' : '#ffffff');
};

const suscribir = (avisar) => {
    suscriptores.add(avisar);
    return () => suscriptores.delete(avisar);
};

export const useTema = () => {
    const tema = useSyncExternalStore(suscribir, leer);

    const cambiar = useCallback((nuevo) => {
        try {
            if (nuevo === 'auto') localStorage.removeItem(CLAVE);
            else localStorage.setItem(CLAVE, nuevo);
        } catch {
            // Navegación privada: el tema dura lo que dure la pestaña.
        }
        aplicar();
        suscriptores.forEach(avisar => avisar());
    }, []);

    return { tema, cambiar };
};

/** Mantiene el tema al día si el sistema cambia de claro a oscuro con la app abierta. */
export const useTemaDelSistema = () => {
    useEffect(() => {
        aplicar();
        const consulta = delSistema();
        consulta.addEventListener('change', aplicar);
        return () => consulta.removeEventListener('change', aplicar);
    }, []);
};
