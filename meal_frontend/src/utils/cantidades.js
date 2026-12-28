/**
 * Leer y escribir ingredientes tal como los apunta la gente.
 *
 * El formulario de recetas es un cuadro de texto: "400 g de garbanzos", una
 * línea por ingrediente. Antes había que elegir cada uno de una lista, poner la
 * cantidad en otra casilla y la unidad en un desplegable.
 */

// Unidad canónica (la que guarda el servidor, ver recipes/units.py) y cómo la
// escribe la gente. En singular: el plural se admite siempre.
const UNIDADES = {
    gramos: ['g', 'gr', 'gramo'],
    kilogramos: ['kg', 'kilo', 'kilogramo'],
    mililitros: ['ml', 'mililitro'],
    litros: ['l', 'lt', 'litro'],
    unidades: ['u', 'ud', 'unidad'],
    cucharada: ['cucharada', 'cda', 'cs'],
    cucharadita: ['cucharadita', 'cdta', 'cp'],
    taza: ['taza'],
    pizca: ['pizca'],
    vaso: ['vaso'],
    diente: ['diente'],
    loncha: ['loncha'],
    rebanada: ['rebanada'],
    lata: ['lata'],
    bote: ['bote'],
    paquete: ['paquete'],
    sobre: ['sobre'],
    hoja: ['hoja'],
    rama: ['rama', 'ramita'],
    manojo: ['manojo'],
    'puñado': ['puñado'],
};

const CANONICA = new Map();
for (const [canonica, formas] of Object.entries(UNIDADES)) {
    for (const forma of [canonica, ...formas]) {
        CANONICA.set(forma, canonica);
        CANONICA.set(`${forma}s`, canonica);
        CANONICA.set(`${forma}.`, canonica);
    }
}

export const AL_GUSTO = 'al gusto';

const CORTAS = { gramos: 'g', kilogramos: 'kg', mililitros: 'ml', litros: 'l' };

const FRACCIONES = { '½': 0.5, '¼': 0.25, '¾': 0.75, '⅓': 1 / 3, '⅔': 2 / 3 };
const EN_LETRA = { un: 1, una: 1, medio: 0.5, media: 0.5, dos: 2, tres: 3, cuatro: 4, cinco: 5, seis: 6 };

const NUMERO = /^(?:(\d+)\s+)?(\d+)\s*\/\s*(\d+)|^(\d+(?:[.,]\d+)?)?\s*([½¼¾⅓⅔])|^(\d+(?:[.,]\d+)?)/;

const aNumero = (texto) => Number(texto.replace(',', '.'));

/** Cantidad con la que empieza el texto y lo que queda después, o null. */
const leerCantidad = (texto) => {
    const m = texto.match(NUMERO);
    if (m) {
        const resto = texto.slice(m[0].length);
        if (m[3]) {
            const divisor = Number(m[3]);
            return divisor ? { cantidad: Number(m[1] ?? 0) + Number(m[2]) / divisor, resto } : null;
        }
        if (m[5]) return { cantidad: (m[4] ? aNumero(m[4]) : 0) + FRACCIONES[m[5]], resto };
        return { cantidad: aNumero(m[6]), resto };
    }

    const [primera] = texto.split(/\s+/, 1);
    const valor = EN_LETRA[primera.toLowerCase()];
    return valor ? { cantidad: valor, resto: texto.slice(primera.length) } : null;
};

const mayuscula = (texto) => texto.charAt(0).toUpperCase() + texto.slice(1);

/**
 * "400 g de garbanzos" -> { name: 'Garbanzos', quantity: 400, unit: 'gramos' }
 * "2 huevos" -> unidades. "Sal" o "sal al gusto" -> sin cantidad.
 * Devuelve null si la línea no nombra nada.
 */
export const leerIngrediente = (linea) => {
    // Guiones y puntos de las listas copiadas de una web.
    let texto = linea.replace(/^[\s\-–—•*·]+/, '').replace(/\s+/g, ' ').trim();
    if (!texto) return null;

    const sinGusto = texto.replace(/[\s,(]*(?:al gusto|c\/s)\)?$/i, '');
    if (sinGusto !== texto) {
        // "Sal al gusto", pero también "1 pizca de sal al gusto".
        const leido = leerIngrediente(sinGusto);
        return leido && { ...leido, quantity: 0, unit: AL_GUSTO };
    }

    const numero = leerCantidad(texto);
    let cantidad = 0;
    let unidad = AL_GUSTO;

    if (numero) {
        cantidad = numero.cantidad;
        unidad = 'unidades';
        texto = numero.resto.trim();

        // La unidad puede ir pegada al número: "400g".
        const [palabra] = texto.split(' ', 1);
        const canonica = CANONICA.get(palabra.toLowerCase());
        const despues = texto.slice(palabra.length).trim();
        if (canonica && despues) {
            unidad = canonica;
            texto = despues;
        } else if (CORTAS[canonica]) {
            return null;   // "200 g", a medio escribir: aún no se sabe de qué
        }
        texto = texto.replace(/^(?:de\s+|d')/i, '');
    }

    if (!texto || !/\p{L}/u.test(texto)) return null;
    return { name: mayuscula(texto).slice(0, 100), quantity: Math.round(cantidad * 1000) / 1000, unit: unidad };
};

export const leerIngredientes = (texto) => texto.split('\n').map(leerIngrediente).filter(Boolean);

/** 1.5 -> "1,5" */
export const numeroTexto = (n) => String(Math.round(n * 100) / 100).replace('.', ',');

/** Cantidad para leer: "1,2 kg", "3 unidades", "2 cucharadas", "al gusto". */
export const cantidadTexto = (cantidad, unidad) => {
    if (!cantidad || unidad === AL_GUSTO) return AL_GUSTO;
    if (unidad === 'gramos' && cantidad >= 1000) return `${numeroTexto(cantidad / 1000)} kg`;
    if (unidad === 'mililitros' && cantidad >= 1000) return `${numeroTexto(cantidad / 1000)} l`;

    const numero = numeroTexto(cantidad);
    if (CORTAS[unidad]) return `${numero} ${CORTAS[unidad]}`;
    if (unidad === 'unidades') return `${numero} ${cantidad === 1 ? 'unidad' : 'unidades'}`;
    return `${numero} ${unidad}${cantidad > 1 && /[aeo]$/.test(unidad) ? 's' : ''}`;
};

/** El camino de vuelta, para editar una receta: lo que sale se vuelve a leer igual. */
export const escribirIngrediente = ({ name, quantity, unit }) => {
    if (!quantity || unit === AL_GUSTO) return `${name} al gusto`;
    const nombre = name.charAt(0).toLowerCase() + name.slice(1);
    if (unit === 'unidades') return `${numeroTexto(quantity)} ${nombre}`;
    return `${cantidadTexto(quantity, unit)} de ${nombre}`;
};
