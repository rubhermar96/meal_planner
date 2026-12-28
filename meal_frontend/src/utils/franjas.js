/** Las comidas del día, en orden. `repetir` es como se dice en plural. */
export const FRANJAS = [
    { clave: 'BREAKFAST', nombre: 'Desayuno', repetir: 'todos los desayunos' },
    { clave: 'LUNCH', nombre: 'Comida', repetir: 'todas las comidas' },
    { clave: 'DINNER', nombre: 'Cena', repetir: 'todas las cenas' },
    { clave: 'SNACK', nombre: 'Otros', repetir: 'todos los días' },
];

export const PRINCIPALES = ['LUNCH', 'DINNER'];

export const franja = (clave) => FRANJAS.find(f => f.clave === clave) ?? FRANJAS[1];
