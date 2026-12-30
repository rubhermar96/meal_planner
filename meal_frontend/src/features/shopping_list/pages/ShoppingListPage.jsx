import { lazy, useState } from 'react';
import { ShareIcon } from '@heroicons/react/24/outline';
import api from '../../../api/axios';
import { Aviso } from '../../../components/Aviso';
import { BotonPDF } from '../../../components/BotonPDF';
import { NavegarSemana } from '../../../components/NavegarSemana';
import { Pagina } from '../../../components/Pagina';
import { useSemana } from '../../../hooks/useSemana';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';
import { useAuth } from '../../auth/hooks/useAuth';
import { DetalleLinea } from '../components/DetalleLinea';
import { GastoSemana } from '../components/GastoSemana';
import { ListaCompra } from '../components/ListaCompra';
import { useListaCompra } from '../hooks/useListaCompra';

// La librería de PDF solo se descarga cuando se pulsa el botón.
const DescargaCompraPDF = lazy(() => import('../components/DescargaCompraPDF'));

export const ShoppingListPage = () => {
    const { activeGroup } = useAuth();
    const { inicio, fin, rango } = useSemana();
    const toast = useToast();
    const compra = useListaCompra({ grupoId: activeGroup?.id, inicio, fin, viva: true });

    // El id de una línea, o 'gasto'
    const [abierto, setAbierto] = useState(null);
    const item = compra.items.find(i => i.id === abierto);
    const cerrar = () => setAbierto(null);

    const compartir = async () => {
        try {
            const { data } = await api.post(`shopping-lists/${compra.lista.id}/share/`);
            // En el móvil, el menú de compartir del sistema (WhatsApp...).
            if (navigator.share) {
                try {
                    await navigator.share({ title: `Compra, ${rango}`, url: data.url });
                    return;
                } catch (error) {
                    if (error.name === 'AbortError') return;   // Lo ha cerrado sin compartir
                }
            }
            try {
                await navigator.clipboard.writeText(data.url);
                toast.exito('Enlace copiado');
            } catch {
                // Sin HTTPS o sin el foco no hay portapapeles: al menos se ve.
                toast.info(data.url);
            }
        } catch (error) {
            toast.error(mensajeDeError(error, 'No se ha podido crear el enlace'));
        }
    };

    const quedan = compra.pendientes.length;
    const estado = compra.estado !== 'listo' || compra.enLista.length === 0 ? null
        : quedan ? `${quedan} por comprar` : 'todo comprado';

    return (
        <Pagina
            titulo="Compra"
            sub={[rango, estado].filter(Boolean).join(' · ')}
            ancho="lg:max-w-[640px]"
            acciones={<NavegarSemana />}
            hoja={abierto === 'gasto' ? <GastoSemana key={inicio} semana={inicio} compra={compra} onCerrar={cerrar} />
                : item && <DetalleLinea key={item.id} item={item} compra={compra} onCerrar={cerrar} />}
            claveHoja={abierto}
            onCerrarHoja={cerrar}
        >
            {!activeGroup ? (
                <Aviso>Para tener una lista hace falta una casa. Créala en el apartado Casa.</Aviso>
            ) : (
                <>
                    <ListaCompra compra={compra} onAbrir={(i) => setAbierto(i.id)} onGasto={() => setAbierto('gasto')} marcarNuevos />
                    {compra.enLista.length > 0 && (
                        <div className="mt-6 flex gap-2 *:flex-1">
                            <button type="button" onClick={compartir} className="boton">
                                <ShareIcon className="size-5" /> Compartir
                            </button>
                            <BotonPDF
                                key={compra.lista.id}
                                componente={DescargaCompraPDF}
                                items={compra.enLista}
                                rango={rango}
                                archivo={`Compra ${inicio}.pdf`}
                            />
                        </div>
                    )}
                </>
            )}
        </Pagina>
    );
};
