import { CheckIcon } from '@heroicons/react/24/outline';

export const Casilla = ({ marcada }) => (
    <span
        aria-hidden="true"
        className={`flex size-[22px] shrink-0 items-center justify-center rounded-md ${marcada
            ? 'bg-primario text-sobre-primario'
            : 'border-[1.5px] border-tenue'}`}
    >
        {marcada && <CheckIcon className="size-4 stroke-[2.5]" />}
    </span>
);
