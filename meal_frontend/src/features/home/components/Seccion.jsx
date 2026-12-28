export const Seccion = ({ titulo, children }) => (
    <section className="border-t py-5 first:border-t-0 first:pt-0">
        <h2 className="mb-3 font-semibold">{titulo}</h2>
        {children}
    </section>
);
