import { useEffect, useRef } from 'react';

/**
 * Repite algo mientras se está mirando la pantalla. `accion` devuelve si ha ido
 * bien: si no (no hay cobertura), se espera más antes de volver a intentarlo.
 *
 * La espera cuenta desde que termina, para que con mala red no se amontonen.
 */
export const useCadaPoco = (accion, { activo, cada = 3000 }) => {
    const ultima = useRef(accion);
    useEffect(() => { ultima.current = accion; });

    useEffect(() => {
        if (!activo) return;
        let reloj;
        let sigue = true;
        const turno = async () => {
            const bien = document.visibilityState !== 'visible' || await ultima.current();
            if (sigue) reloj = setTimeout(turno, bien ? cada : cada * 3);
        };
        reloj = setTimeout(turno, cada);
        return () => { sigue = false; clearTimeout(reloj); };
    }, [activo, cada]);
};
