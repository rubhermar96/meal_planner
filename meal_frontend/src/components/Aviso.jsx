/** Una pantalla o un hueco sin nada que enseñar: cargando, vacío o con error. */
export const Aviso = ({ children, accion }) => (
    <div className="py-10">
        <p className="text-apagado" role="status">{children}</p>
        {accion && <div className="mt-4">{accion}</div>}
    </div>
);
