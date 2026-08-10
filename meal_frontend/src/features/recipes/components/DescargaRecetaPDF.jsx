import { PDFDownloadLink } from '@react-pdf/renderer';
import { ArrowDownTrayIcon } from '@heroicons/react/24/outline';
import { RecipePDF } from './RecipePDF';

/**
 * Se carga con React.lazy desde BotonPDF, así que todo lo que se importe aquí
 * (incluida la librería de PDF) queda fuera del bundle inicial.
 */
const DescargaRecetaPDF = ({ recipe, className, etiqueta }) => (
    <PDFDownloadLink
        document={<RecipePDF recipe={recipe} />}
        fileName={`Receta_${recipe.name}.pdf`}
        className={className}
    >
        {({ loading }) => loading
            ? 'Preparando PDF…'
            : <><ArrowDownTrayIcon className="w-5 h-5 mr-1" /> {etiqueta}</>}
    </PDFDownloadLink>
);

export default DescargaRecetaPDF;
