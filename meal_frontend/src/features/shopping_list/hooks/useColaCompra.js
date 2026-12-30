import { useEffect, useMemo, useSyncExternalStore } from 'react';
import { useAuth } from '../../auth/hooks/useAuth';
import { colaDe } from '../colaCompra';

const CADA = 20000;

export const useColaCompra = () => {
    const { user } = useAuth();
    const cola = useMemo(() => colaDe(user.username), [user.username]);
    const anotaciones = useSyncExternalStore(cola.suscribir, cola.leer);
    return { cola, anotaciones };
};

/**
 * Manda lo pendiente en cuanto se puede: al abrir la aplicación, al recuperar la
 * conexión, al volver a mirarla y, mientras quede algo, cada poco.
 *
 * Va en el armazón y no en la pantalla de la compra: al salir del súper lo normal
 * es abrir otra cosa.
 */
export const useVaciarCola = () => {
    const { cola, anotaciones } = useColaCompra();
    const hayPendiente = anotaciones.length > 0;

    useEffect(() => {
        const intentar = () => { if (document.visibilityState === 'visible') cola.vaciar(); };
        intentar();
        window.addEventListener('online', intentar);
        document.addEventListener('visibilitychange', intentar);
        // Que el móvil diga que hay red no garantiza que la haya, ni al revés.
        const reloj = hayPendiente ? setInterval(intentar, CADA) : null;
        return () => {
            window.removeEventListener('online', intentar);
            document.removeEventListener('visibilitychange', intentar);
            clearInterval(reloj);
        };
    }, [cola, hayPendiente]);
};
