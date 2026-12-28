/**
 * Los pasos de una receta, uno por línea. Se les quita la numeración que
 * trajeran ("1.", "2)", "-"), porque la pone la pantalla.
 */
export const pasosDe = (texto) => (texto ?? '')
    .split(/\r?\n/)
    .map(linea => linea.replace(/^\s*(?:(?:paso\s*)?\d{1,2}\s*[.):-]+(?!\d)\s*|[-•*]\s+)/i, '').trim())
    .filter(Boolean);
