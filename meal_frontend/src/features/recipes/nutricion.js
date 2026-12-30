/** Los nutrientes en el orden de las etiquetas. Los `dentro` son parte del anterior. */
export const NUTRIENTES = [
    { clave: 'grasas', nombre: 'Grasas' },
    { clave: 'saturadas', nombre: 'de las cuales saturadas', dentro: true },
    { clave: 'hidratos', nombre: 'Hidratos de carbono' },
    { clave: 'azucares', nombre: 'de los cuales azúcares', dentro: true },
    { clave: 'fibra', nombre: 'Fibra' },
    { clave: 'proteinas', nombre: 'Proteínas' },
];

/** Es una estimación: "770 kcal", no "766,3". */
export const kcalTexto = (kcal) => `${Math.round(kcal / 10) * 10} kcal`;

export const gramosTexto = (g) => `${g < 10 ? String(Math.round(g * 10) / 10).replace('.', ',') : Math.round(g)} g`;

/**
 * Lo que come cada persona, sumando los ingredientes del desglose. No depende de
 * para cuántos se cocine.
 */
export const sumarNutricion = ({ lineas, raciones }) => {
    const conDatos = lineas.filter(l => l.nutricion);
    const suma = (clave) => conDatos.reduce((total, l) => total + (l.nutricion.valores[clave] ?? 0), 0) / Math.max(raciones, 1);
    return {
        kcal: suma('kcal'),
        nutrientes: NUTRIENTES.map(n => ({ ...n, gramos: suma(n.clave) })),
        sinDatos: lineas.filter(l => !l.nutricion).map(l => l.nombre),
        exactos: conDatos.filter(l => l.nutricion.exacto).length,
        // Con la mitad o más sin saber, la cifra engaña más que ayuda (igual en nutricion.py).
        seSabe: (lineas.length - conDatos.length) * 2 < lineas.length,
    };
};
