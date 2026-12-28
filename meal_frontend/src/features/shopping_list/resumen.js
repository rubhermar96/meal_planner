import { cantidadTexto } from '../../utils/cantidades.js';

const formato = new Intl.NumberFormat('es-ES', { style: 'currency', currency: 'EUR' });
export const euros = (n) => formato.format(n);

/** "300 g y 2 cucharadas" */
export const necesita = (item) =>
    [cantidadTexto(item.quantity, item.unit), item.extra_quantity].filter(Boolean).join(' y ');

/** Lo que se lee debajo del nombre: cuántos envases de qué, o la cantidad si no hay producto. */
export const detalleDeLinea = (item) => {
    if (!item.producto) return item.is_custom && item.unit === 'unidades' && item.quantity === 1 ? 'Añadido a mano' : necesita(item);
    const cuantos = item.paquetes > 1 ? `${item.paquetes} × ` : '';
    return `${cuantos}${item.producto.presentacion} · ${item.producto.nombre}`;
};

/** Separa la lista en lo que falta, lo comprado y lo que ya hay en casa, con el total. */
export const repartir = (items) => {
    const enLista = items.filter(i => !i.at_home);
    const conPrecio = enLista.filter(i => i.coste != null);
    // La fecha más antigua: un precio de hace meses no debe quedar tapado por otros de ayer.
    const fechas = conPrecio.map(i => i.producto?.actualizado_en).filter(Boolean).sort();
    return {
        enLista,
        pendientes: enLista.filter(i => !i.is_purchased),
        comprados: enLista.filter(i => i.is_purchased),
        enCasa: items.filter(i => i.at_home),
        total: conPrecio.reduce((suma, i) => suma + i.coste, 0),
        sinPrecio: enLista.length - conPrecio.length,
        preciosDel: fechas[0] ?? null,
    };
};
