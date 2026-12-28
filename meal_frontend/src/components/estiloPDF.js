/** Los colores de la aplicación en claro, para los PDF: allí no hay variables CSS. */
export const TINTA = '#17181a';
export const APAGADO = '#666b73';
export const LINEA = '#e7e8ea';

export const pagina = {
    paddingVertical: 44,
    paddingHorizontal: 48,
    fontFamily: 'Helvetica',
    fontSize: 11,
    lineHeight: 1.4,
    color: TINTA,
};
export const titulo = { fontSize: 22, fontFamily: 'Helvetica-Bold', lineHeight: 1.2 };
export const sub = { marginTop: 3, fontSize: 10, color: APAGADO };
export const rotulo = { marginTop: 18, marginBottom: 4, fontSize: 9.5, color: APAGADO };
export const fila = {
    flexDirection: 'row', alignItems: 'center', paddingVertical: 6,
    borderBottomWidth: 0.75, borderBottomColor: LINEA,
};
