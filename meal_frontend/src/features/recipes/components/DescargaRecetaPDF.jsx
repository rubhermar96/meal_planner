import { PDFDownloadLink } from '@react-pdf/renderer';
import { RecipePDF } from './RecipePDF';

/**
 * Se carga con React.lazy desde BotonPDF, así que todo lo que se importe aquí
 * (incluida la librería de PDF) queda fuera del bundle inicial.
 */
const DescargaRecetaPDF = ({ receta, personas, pasos, className, etiqueta }) => (
    <PDFDownloadLink
        document={<RecipePDF receta={receta} personas={personas} pasos={pasos} />}
        fileName={`${receta.name}.pdf`}
        className={className}
    >
        {({ loading }) => (loading ? 'Preparando…' : etiqueta)}
    </PDFDownloadLink>
);

export default DescargaRecetaPDF;
