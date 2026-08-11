import { useContext } from 'react';
import { AuthContext } from '../context/auth-context';

/**
 * Sesión y grupo activo. Vive aparte del provider para que el fichero del
 * contexto solo exporte componentes y Vite conserve el fast refresh.
 */
export const useAuth = () => useContext(AuthContext);
