import { Document, Page, StyleSheet, Text, View } from '@react-pdf/renderer';
import { APAGADO, TINTA, fila, pagina, rotulo, sub, titulo } from '../../../components/estiloPDF';
import { agruparPorCategoria } from '../../../utils/categorias';
import { detalleDeLinea, euros } from '../resumen';

const estilos = StyleSheet.create({
    pagina, titulo, sub, rotulo, fila,
    casilla: { width: 12, height: 12, marginRight: 12, borderWidth: 1, borderColor: APAGADO, borderRadius: 3 },
    marcada: { backgroundColor: TINTA, borderColor: TINTA },
    texto: { flex: 1, paddingRight: 12 },
    nombre: { fontFamily: 'Helvetica-Bold' },
    tachado: { color: APAGADO, textDecoration: 'line-through' },
    detalle: { fontSize: 9.5, color: APAGADO },
    total: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 16, fontFamily: 'Helvetica-Bold' },
});

/** La lista por pasillos y con lo que hay que coger, como en la pantalla. */
export const ShoppingListPDF = ({ items, rango }) => {
    const total = items.reduce((suma, i) => suma + (i.pagado || i.coste || 0), 0);

    return (
        <Document title={`Compra, ${rango}`} language="es">
            <Page size="A4" style={estilos.pagina}>
                <Text style={estilos.titulo}>Compra</Text>
                <Text style={estilos.sub}>{rango} · {items.length} producto{items.length === 1 ? '' : 's'}</Text>

                {agruparPorCategoria(items).map(pasillo => (
                    <View key={pasillo.value}>
                        <Text style={estilos.rotulo} minPresenceAhead={40}>{pasillo.label}</Text>
                        {pasillo.items.map(item => (
                            <View key={item.id} style={estilos.fila} wrap={false}>
                                <View style={[estilos.casilla, item.is_purchased && estilos.marcada]} />
                                <View style={estilos.texto}>
                                    <Text style={item.is_purchased ? estilos.tachado : estilos.nombre}>{item.name}</Text>
                                    <Text style={estilos.detalle}>{detalleDeLinea(item)}</Text>
                                </View>
                                {item.coste != null && <Text>{euros(item.coste)}</Text>}
                            </View>
                        ))}
                    </View>
                ))}

                {total > 0 && (
                    <View style={estilos.total}>
                        <Text>Total aproximado</Text>
                        <Text>{euros(total)}</Text>
                    </View>
                )}
            </Page>
        </Document>
    );
};
