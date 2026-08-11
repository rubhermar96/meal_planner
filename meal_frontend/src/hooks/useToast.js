import { useContext } from 'react';
import { ToastContext } from '../components/toastContext';

/**
 * Avisos de la aplicación: toast.exito(...), toast.error(...), toast.info(...).
 *
 * Vive aparte del componente para que Vite pueda seguir haciendo fast refresh
 * del provider (un fichero que exporta componentes y otras cosas lo pierde).
 */
export const useToast = () => {
    const contexto = useContext(ToastContext);
    if (!contexto) {
        throw new Error('useToast tiene que usarse dentro de <ToastProvider>');
    }
    return contexto;
};
