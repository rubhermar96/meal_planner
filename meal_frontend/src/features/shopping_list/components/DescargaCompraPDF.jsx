import { PDFDownloadLink } from '@react-pdf/renderer';
import { ArrowDownTrayIcon } from '@heroicons/react/24/outline';
import { ShoppingListPDF } from './ShoppingListPDF';

/**
 * Se carga con React.lazy desde BotonPDF, así que todo lo que se importe aquí
 * (incluida la librería de PDF) queda fuera del bundle inicial.
 */
const DescargaCompraPDF = ({ shoppingList, groupName, className, etiqueta }) => (
    <PDFDownloadLink
        document={<ShoppingListPDF shoppingList={shoppingList} groupName={groupName} />}
        fileName={`Compra_${shoppingList.start_date}.pdf`}
        className={className}
    >
        {({ loading }) => loading
            ? 'Preparando PDF…'
            : <><ArrowDownTrayIcon className="w-4 h-4 mr-1" /> {etiqueta}</>}
    </PDFDownloadLink>
);

export default DescargaCompraPDF;
