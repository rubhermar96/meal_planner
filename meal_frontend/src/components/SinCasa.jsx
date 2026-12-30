import { Link } from 'react-router-dom';
import { Aviso } from './Aviso';

/** Sin casa no hay dónde guardar el menú, la compra ni el almacén. */
export const SinCasa = () => (
    <Aviso accion={<Link to="/home" className="boton-primario">Crear mi casa</Link>}>
        El menú, la compra y el almacén son de una casa, y ahora no estás en ninguna.
    </Aviso>
);
