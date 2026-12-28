import { useCallback } from 'react';
import { useNavigate } from 'react-router-dom';

/**
 * Volver a la pantalla anterior; si se ha entrado directamente por un enlace no
 * hay anterior (el botón sacaría de la aplicación) y se va a `siNo`.
 */
export const useVolver = (siNo) => {
    const navigate = useNavigate();
    return useCallback(() => {
        if (window.history.state?.idx > 0) navigate(-1);
        else navigate(siNo, { replace: true });
    }, [navigate, siNo]);
};
