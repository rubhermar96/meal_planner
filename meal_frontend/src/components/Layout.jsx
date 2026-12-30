import { NavLink, Outlet } from 'react-router-dom';
import { ArchiveBoxIcon, BookOpenIcon, CalendarIcon, ShoppingBagIcon } from '@heroicons/react/24/outline';
import { SemanaProvider } from '../context/SemanaProvider';
import { useVaciarCola } from '../features/shopping_list/hooks/useColaCompra';
import { EnlaceCasa } from './EnlaceCasa';

const SECCIONES = [
    { a: '/', nombre: 'Semana', Icono: CalendarIcon, end: true },
    { a: '/recipes', nombre: 'Recetas', Icono: BookOpenIcon },
    { a: '/shopping-list', nombre: 'Compra', Icono: ShoppingBagIcon },
    { a: '/pantry', nombre: 'Almacén', Icono: ArchiveBoxIcon },
];

const claseArriba = ({ isActive }) =>
    'flex h-[61px] items-center gap-2 border-y-2 border-t-transparent text-[15px] font-medium ' +
    (isActive ? 'border-b-primario text-tinta' : 'border-b-transparent text-apagado hover:text-tinta');

const claseAbajo = ({ isActive }) =>
    'flex min-h-[52px] flex-1 flex-col items-center justify-center gap-[3px] rounded-lg text-[13px] leading-4 ' +
    (isActive ? 'font-semibold text-tinta' : 'font-medium text-apagado');

export const Layout = () => {
    useVaciarCola();

    return (
    <SemanaProvider>
        <header className="sticky top-0 z-20 hidden h-[61px] items-center gap-8 border-b bg-fondo px-8 lg:flex">
            <span className="font-semibold tracking-[-0.01em]">MealPlanner</span>
            <nav aria-label="Secciones" className="flex flex-1 gap-6">
                {SECCIONES.map(({ a, nombre, end }) => (
                    <NavLink key={a} to={a} end={end} className={claseArriba}>{nombre}</NavLink>
                ))}
            </nav>
            <EnlaceCasa conTexto className={claseArriba} />
        </header>

        <Outlet />

        <nav
            aria-label="Secciones"
            className="fixed inset-x-0 bottom-0 z-20 border-t bg-fondo px-3 pt-1.5 pb-[max(0.5rem,env(safe-area-inset-bottom))] lg:hidden"
        >
            <div className="mx-auto flex max-w-xl">
                {SECCIONES.map(({ a, nombre, Icono, end }) => (
                    <NavLink key={a} to={a} end={end} className={claseAbajo}>
                        <Icono className="size-[22px]" />
                        {nombre}
                    </NavLink>
                ))}
            </div>
        </nav>
    </SemanaProvider>
    );
};
