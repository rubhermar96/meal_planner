import { createContext } from 'react';

// En su propio fichero: un módulo que exporta componentes y además otras cosas
// pierde el fast refresh de Vite.
export const ToastContext = createContext(null);
