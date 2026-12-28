import { PDFDownloadLink } from '@react-pdf/renderer';
import { ShoppingListPDF } from './ShoppingListPDF';

/**
 * Se carga con React.lazy desde BotonPDF, así que todo lo que se importe aquí
 * (incluida la librería de PDF) queda fuera del bundle inicial.
 */
const DescargaCompraPDF = ({ items, rango, archivo, className, etiqueta }) => (
    <PDFDownloadLink document={<ShoppingListPDF items={items} rango={rango} />} fileName={archivo} className={className}>
        {({ loading }) => (loading ? 'Preparando…' : etiqueta)}
    </PDFDownloadLink>
);

export default DescargaCompraPDF;
