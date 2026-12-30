import { ChevronRightIcon } from '@heroicons/react/24/outline';

/** Una opción que enseña sus controles al tocarla, para no tenerlos todos a la vista. */
export const Plegable = ({ titulo, nota, alAbrir, children }) => (
    <details className="group" onToggle={(e) => { if (e.currentTarget.open) alAbrir?.(); }}>
        <summary className="flex min-h-12 list-none items-center justify-between gap-3 py-1 font-medium [&::-webkit-details-marker]:hidden">
            <span>
                {titulo}
                {nota && <span className="nota block font-normal">{nota}</span>}
            </span>
            <ChevronRightIcon className="size-5 shrink-0 text-apagado transition-transform group-open:rotate-90" />
        </summary>
        <div className="pt-1 pb-3">{children}</div>
    </details>
);
