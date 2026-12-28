import { useSyncExternalStore } from 'react';

// El mismo corte que la variante lg: de Tailwind.
const CONSULTA = '(min-width: 1024px)';

const suscribir = (avisar) => {
    const consulta = window.matchMedia(CONSULTA);
    consulta.addEventListener('change', avisar);
    return () => consulta.removeEventListener('change', avisar);
};

/** Si hay sitio para enseñar el detalle al lado en lugar de encima. */
export const useEsEscritorio = () =>
    useSyncExternalStore(suscribir, () => window.matchMedia(CONSULTA).matches);
