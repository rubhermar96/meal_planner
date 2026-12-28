import { useEsEscritorio } from '../hooks/useEsEscritorio';
import { EnlaceCasa } from './EnlaceCasa';
import { HojaModal, PanelLateral } from './Hoja';

/**
 * Armazón de todas las pantallas: título, acciones, contenido y detalle.
 *
 * `hoja` es el detalle abierto, si lo hay. `lateral` es lo que ocupa su sitio en
 * el ordenador mientras no hay ninguno (la compra, al lado de la semana).
 */
export const Pagina = ({ titulo, sub, antes, acciones, ancho = '', casa = true, hoja, claveHoja, onCerrarHoja, lateral, children }) => {
    const esEscritorio = useEsEscritorio();
    const hayLateral = esEscritorio && (hoja || lateral);

    return (
        <div className="mx-auto flex max-w-xl items-start lg:max-w-none">
            <main className="min-w-0 flex-1 px-5 pt-[18px] pb-28 lg:px-8 lg:pt-7 lg:pb-12">
                <div className={ancho}>
                    <header className="mb-3.5 flex min-h-12 items-center lg:mb-6">
                        {antes}
                        <div className="min-w-0 flex-1 pr-2 lg:flex-none lg:pr-3">
                            <h1 className="titulo break-words">{titulo}</h1>
                            {sub && <p className="nota mt-0.5">{sub}</p>}
                        </div>
                        <div className="-mr-2.5 flex items-center lg:mr-0 lg:flex-1 lg:gap-1">
                            {acciones}
                            {casa && <EnlaceCasa className="boton-icono lg:hidden" />}
                        </div>
                    </header>
                    {children}
                </div>
            </main>

            {hayLateral && (
                <aside className="sticky top-[61px] h-[calc(100dvh-61px)] w-[380px] shrink-0 overflow-y-auto overscroll-contain border-l px-7 pt-7 pb-6 [scrollbar-width:thin]">
                    {hoja
                        ? <PanelLateral key={claveHoja} onCerrar={onCerrarHoja}>{hoja}</PanelLateral>
                        : lateral}
                </aside>
            )}

            {!esEscritorio && hoja && <HojaModal onCerrar={onCerrarHoja}>{hoja}</HojaModal>}
        </div>
    );
};
