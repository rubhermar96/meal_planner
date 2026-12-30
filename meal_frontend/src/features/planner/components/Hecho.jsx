import { CheckIcon } from '@heroicons/react/24/outline';

/** Marca de que un plato ya se ha cocinado. */
export const Hecho = () => (
    <>
        <CheckIcon aria-hidden="true" className="ml-1.5 inline size-4 align-[-2px]" />
        <span className="sr-only"> (hecho)</span>
    </>
);
