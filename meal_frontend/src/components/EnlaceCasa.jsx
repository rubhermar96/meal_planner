import { NavLink } from 'react-router-dom';
import { HomeIcon } from '@heroicons/react/24/outline';
import { useAuth } from '../features/auth/hooks/useAuth';

/** Acceso a "Casa", con un punto si hay una invitación esperando respuesta. */
export const EnlaceCasa = ({ conTexto = false, className }) => {
    const { invitaciones } = useAuth();

    return (
        <NavLink to="/home" aria-label={conTexto ? undefined : 'Casa'} className={className}>
            <span className="relative">
                <HomeIcon className={conTexto ? 'size-5' : 'size-[22px]'} />
                {invitaciones.length > 0 && (
                    <span className="absolute -top-0.5 -right-1 size-2 rounded-full bg-acento">
                        <span className="sr-only">Tienes una invitación</span>
                    </span>
                )}
            </span>
            {conTexto && 'Casa'}
        </NavLink>
    );
};
