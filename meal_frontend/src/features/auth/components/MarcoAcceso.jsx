/** Las pantallas sin sesión: entrar, registrarse y recuperar la contraseña. */
export const MarcoAcceso = ({ titulo, sub, children, pie }) => (
    <div className="mx-auto flex min-h-dvh max-w-[22rem] flex-col justify-center px-5 py-10">
        <p className="mb-10 font-semibold tracking-[-0.01em]">MealPlanner</p>
        <h1 className="titulo">{titulo}</h1>
        {sub && <p className="mt-1.5 text-apagado">{sub}</p>}
        <div className="mt-7">{children}</div>
        {pie && <p className="mt-6 text-apagado">{pie}</p>}
    </div>
);

export const Campo = ({ etiqueta, ayuda, ...props }) => (
    <label className="block text-sm font-medium">
        {etiqueta}
        <input {...props} className="campo mt-1.5" />
        {ayuda && <span className="nota mt-1 block font-normal">{ayuda}</span>}
    </label>
);

export const ErrorFormulario = ({ children }) =>
    children ? <p role="alert" className="text-[15px] text-error">{children}</p> : null;
