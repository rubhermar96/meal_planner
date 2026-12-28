import { Document, Image, Page, StyleSheet, Text, View } from '@react-pdf/renderer';
import { APAGADO, fila, pagina, rotulo, sub, titulo } from '../../../components/estiloPDF';
import { cantidadTexto } from '../../../utils/cantidades';

const estilos = StyleSheet.create({
    pagina, titulo, sub, rotulo, fila,
    foto: { height: 190, marginTop: 16, borderRadius: 6, objectFit: 'cover' },
    ingrediente: { flex: 1, paddingRight: 12 },
    apagado: { color: APAGADO },
    paso: { flexDirection: 'row', paddingVertical: 4 },
    numero: { width: 20, color: APAGADO },
    textoPaso: { flex: 1 },
});

/**
 * La foto se pide a través de la API: el PDF se genera en el navegador y
 * necesita las cabeceras CORS, que el servidor de ficheros no pone.
 */
const fotoParaPDF = (url) => (url?.includes('/media/') ? url.replace('/media/', '/api/media-proxy/') : url);

export const RecipePDF = ({ receta, personas, pasos }) => (
    <Document title={receta.name} language="es">
        <Page size="A4" style={estilos.pagina}>
            <Text style={estilos.titulo}>{receta.name}</Text>
            <Text style={estilos.sub}>
                {[receta.prep_minutes && `${receta.prep_minutes} min`, `Para ${personas} ${personas === 1 ? 'persona' : 'personas'}`].filter(Boolean).join(' · ')}
            </Text>

            {receta.image && <Image src={fotoParaPDF(receta.image)} style={estilos.foto} />}

            <Text style={estilos.rotulo}>Ingredientes</Text>
            {receta.ingredients.map(i => (
                <View key={i.id} style={estilos.fila} wrap={false}>
                    <Text style={estilos.ingrediente}>{i.ingredient_name}</Text>
                    <Text style={estilos.apagado}>
                        {cantidadTexto(i.quantity * (personas / Math.max(receta.base_servings, 1)), i.unit)}
                    </Text>
                </View>
            ))}

            {pasos.length > 0 && <Text style={estilos.rotulo} minPresenceAhead={40}>Preparación</Text>}
            {pasos.map((paso, n) => (
                <View key={n} style={estilos.paso} wrap={false}>
                    {pasos.length > 1 && <Text style={estilos.numero}>{n + 1}</Text>}
                    <Text style={estilos.textoPaso}>{paso}</Text>
                </View>
            ))}
        </Page>
    </Document>
);
