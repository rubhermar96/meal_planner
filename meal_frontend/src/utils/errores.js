/**
 * Convierte el error de una petición en algo que se le pueda enseñar a alguien.
 *
 * DRF devuelve los fallos de validación por campo ({"group": ["..."]}) o como
 * {"error": "..."}. Hasta ahora cada pantalla mostraba un "Error al guardar"
 * genérico y el motivo real se quedaba en la consola.
 */
export const mensajeDeError = (error, porDefecto = 'Algo ha fallado, inténtalo de nuevo') => {
    const datos = error?.response?.data;

    if (typeof datos === 'string' && datos.trim()) return datos;

    if (datos && typeof datos === 'object') {
        if (typeof datos.error === 'string') return datos.error;
        if (typeof datos.detail === 'string') return datos.detail;

        // Errores por campo: nos quedamos con el primero que tenga texto.
        const textos = Object.values(datos)
            .flat()
            .filter(v => typeof v === 'string' && v.trim());
        if (textos.length) return textos.join(' ');
    }

    // Sin respuesta del servidor: o no hay red, o el backend no está levantado.
    if (error?.request && !error?.response) {
        return 'No se pudo conectar con el servidor. Comprueba tu conexión.';
    }

    return porDefecto;
};
