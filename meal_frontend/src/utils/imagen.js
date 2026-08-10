/**
 * Redimensiona y comprime una foto en el navegador antes de subirla.
 *
 * El formulario mandaba el fichero original en base64 (que además infla un 33%),
 * así que una foto de móvil se convertía en una subida de más de 10 MB por una
 * imagen que el servidor acaba guardando a 800 px de ancho. Con esto la subida
 * baja a unos pocos cientos de KB, que en datos móviles es la diferencia entre
 * un par de segundos y medio minuto.
 *
 * Ojo con la orientación: al recomprimir aquí se pierden los metadatos EXIF, así
 * que el backend ya no puede enderezar la foto por su cuenta. Por eso se aplica
 * la orientación de forma explícita al decodificarla.
 */

const ANCHO_MAXIMO = 1280;   // Holgado: el backend reduce después a 800
const CALIDAD = 0.82;

const decodificarConOrientacion = async (file) => {
    // createImageBitmap con imageOrientation aplica el EXIF de forma explícita.
    if (typeof createImageBitmap === 'function') {
        try {
            return await createImageBitmap(file, { imageOrientation: 'from-image' });
        } catch {
            // Safari antiguo no admite la opción: seguimos por el camino de <img>,
            // que en navegadores actuales también respeta la orientación.
        }
    }

    return new Promise((resolve, reject) => {
        const url = URL.createObjectURL(file);
        const img = new Image();
        img.onload = () => {
            URL.revokeObjectURL(url);
            resolve(img);
        };
        img.onerror = () => {
            URL.revokeObjectURL(url);
            reject(new Error('No se pudo abrir la imagen'));
        };
        img.src = url;
    });
};

export const comprimirImagen = async (file, anchoMaximo = ANCHO_MAXIMO) => {
    if (!file || !file.type?.startsWith('image/')) {
        throw new Error('El fichero no es una imagen');
    }

    const bitmap = await decodificarConOrientacion(file);

    const escala = Math.min(1, anchoMaximo / bitmap.width);
    const ancho = Math.round(bitmap.width * escala);
    const alto = Math.round(bitmap.height * escala);

    const canvas = document.createElement('canvas');
    canvas.width = ancho;
    canvas.height = alto;
    canvas.getContext('2d').drawImage(bitmap, 0, 0, ancho, alto);

    if (typeof bitmap.close === 'function') bitmap.close();

    return canvas.toDataURL('image/jpeg', CALIDAD);
};
