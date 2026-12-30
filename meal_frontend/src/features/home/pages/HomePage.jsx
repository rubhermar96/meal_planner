import { useEffect, useState } from 'react';
import api from '../../../api/axios';
import { Hoja } from '../../../components/Hoja';
import { Pagina } from '../../../components/Pagina';
import { Segmentos } from '../../../components/Segmentos';
import { useTema } from '../../../hooks/useTema';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';
import { useAuth } from '../../auth/hooks/useAuth';
import { BorrarCuenta } from '../components/BorrarCuenta';
import { Invitaciones } from '../components/Invitaciones';
import { MiCasa } from '../components/MiCasa';
import { MiCuenta } from '../components/MiCuenta';
import { OtrasCasas } from '../components/OtrasCasas';
import { Seccion } from '../components/Seccion';

const TEMAS = [
    { clave: 'auto', nombre: 'Automático' },
    { clave: 'light', nombre: 'Claro' },
    { clave: 'dark', nombre: 'Oscuro' },
];

/** Casa, cuenta y aspecto: lo que se toca de vez en cuando, en un solo sitio. */
export const HomePage = () => {
    const { activeGroup: casa, recargarGrupos } = useAuth();
    const { tema, cambiar } = useTema();
    const toast = useToast();
    // Puede haber entrado alguien, o haber llegado una invitación.
    useEffect(() => { recargarGrupos().catch(() => {}); }, [recargarGrupos]);
    // Persona a la que se va a quitar, 'salir', 'cuenta' o nada
    const [confirmar, setConfirmar] = useState(null);
    const cerrar = () => setConfirmar(null);

    const hacer = async (peticion, siFalla) => {
        try {
            const { data } = await peticion();
            await recargarGrupos();
            toast.exito(data.status);
        } catch (error) {
            toast.error(mensajeDeError(error, siFalla));
        }
        cerrar();
    };

    const soloYo = (casa?.members_detail ?? []).length <= 1;
    const pregunta = confirmar && confirmar !== 'cuenta' && (confirmar === 'salir' ? {
        titulo: `¿Salir de ${casa.name}?`,
        texto: soloYo
            ? 'Eres la única persona, así que se borrarán también su menú y sus listas. No se puede deshacer.'
            : 'Dejarás de ver su menú y su compra. Para volver tendrán que invitarte.',
        boton: soloYo ? 'Salir y borrar la casa' : 'Salir',
        accion: () => hacer(() => api.post(`groups/${casa.id}/leave/`), 'No se ha podido salir'),
    } : {
        titulo: `¿Quitar a ${confirmar.username}?`,
        texto: 'Dejará de ver el menú y la compra de esta casa.',
        boton: 'Quitar',
        accion: () => hacer(() => api.post(`groups/${casa.id}/remove_member/`, { user_id: confirmar.id }), 'No se ha podido quitar'),
    });

    return (
        <Pagina
            titulo="Casa"
            ancho="lg:max-w-[480px]"
            casa={false}
            hoja={confirmar === 'cuenta' ? <BorrarCuenta onCerrar={cerrar} /> : pregunta && (
                <Hoja titulo={pregunta.titulo} onCerrar={cerrar}>
                    <p>{pregunta.texto}</p>
                    <div className="mt-5 flex gap-2 *:flex-1">
                        <button type="button" onClick={pregunta.accion} className="boton text-error">{pregunta.boton}</button>
                        <button type="button" onClick={cerrar} className="boton">Cancelar</button>
                    </div>
                </Hoja>
            )}
            claveHoja="confirmar"
            onCerrarHoja={cerrar}
        >
            <div>
                <Invitaciones />
                {casa && <MiCasa key={casa.id} onQuitar={setConfirmar} onSalir={() => setConfirmar('salir')} />}
                <OtrasCasas />
                <Seccion titulo="Aspecto">
                    <Segmentos etiqueta="Aspecto" opciones={TEMAS} valor={tema} onCambiar={cambiar} />
                </Seccion>
                <MiCuenta onBorrar={() => setConfirmar('cuenta')} />
            </div>
        </Pagina>
    );
};
