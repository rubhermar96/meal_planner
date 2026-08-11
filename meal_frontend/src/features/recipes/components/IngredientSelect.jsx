import { useState } from 'react';
import CreatableSelect from 'react-select/creatable';
import api from '../../../api/axios';
import { useIngredients } from '../hooks/useIngredients';
import { useToast } from '../../../hooks/useToast';
import { mensajeDeError } from '../../../utils/errores';

export const IngredientSelect = ({ value, onChange }) => {
    // La lista se comparte entre todas las filas de la receta (una sola petición).
    const { ingredientes, cargando, anyadirIngrediente } = useIngredients();
    const [creando, setCreando] = useState(false);
    const toast = useToast();

    const options = ingredientes.map(i => ({ value: i.id, label: i.name }));

    const handleCreate = async (inputValue) => {
        setCreando(true);
        try {
            // Creamos el ingrediente. Si ya existía uno equivalente, el backend
            // devuelve ese mismo en lugar de duplicarlo.
            const res = await api.post('ingredients/', { name: inputValue });

            anyadirIngrediente(res.data);

            // Seleccionamos el nuevo valor automáticamente
            onChange(res.data.id);

        } catch (error) {
            toast.error(mensajeDeError(error, 'No se pudo crear el ingrediente'));
        } finally {
            setCreando(false);
        }
    };

    const isLoading = cargando || creando;
    const currentOption = options.find(op => op.value === value) ?? null;

    // --- ESTILOS PERSONALIZADOS PARA QUE PAREZCA TAILWIND ---
    // React-Select usa JS para estilos, así que mapeamos tus variables CSS aquí.
    const customStyles = {
        control: (base, state) => ({
            ...base,
            backgroundColor: 'hsl(var(--background))',
            borderColor: state.isFocused ? 'hsl(var(--primary))' : 'hsl(var(--border))', // Borde gris suave o Berry al foco
            borderWidth: '1px',
            borderRadius: '0.5rem', // rounded-lg
            padding: '2px',
            boxShadow: state.isFocused ? '0 0 0 1px hsl(var(--primary))' : 'none', // Anillo de foco Berry
            '&:hover': {
                borderColor: state.isFocused ? 'hsl(var(--primary))' : 'hsl(var(--border))',
            },
            minHeight: '42px', // Altura consistente con los otros inputs
        }),
        menu: (base) => ({
            ...base,
            backgroundColor: 'hsl(var(--card))',
            border: '1px solid hsl(var(--border))',
            borderRadius: '0.75rem', // rounded-xl
            boxShadow: '0 10px 15px -3px rgba(0, 0, 0, 0.1)', // shadow-lg
            zIndex: 50,
            overflow: 'hidden',
            padding: 0
        }),
        option: (base, state) => ({
            ...base,
            backgroundColor: state.isFocused ? 'hsl(var(--muted))' : 'transparent', // Hover gris suave
            color: 'hsl(var(--foreground))',
            cursor: 'pointer',
            padding: '10px 12px',
            fontSize: '0.875rem', // text-sm
            '&:active': {
                backgroundColor: 'hsl(var(--primary))',
                color: 'white'
            },
            '&:hover': {
                backgroundColor: 'hsl(var(--primary))',
                color: 'white',
            }
        }),
        singleValue: (base) => ({
            ...base,
            color: 'hsl(var(--foreground))',
            fontWeight: 500,
        }),
        input: (base) => ({
            ...base,
            color: 'hsl(var(--foreground))',
        }),
        placeholder: (base) => ({
            ...base,
            color: 'hsl(var(--muted-foreground))',
            fontSize: '0.875rem',
        }),
    };

    return (
        <CreatableSelect
            isClearable
            isDisabled={isLoading}
            isLoading={isLoading}
            onChange={(newValue) => onChange(newValue?.value || "")}
            onCreateOption={handleCreate}
            options={options}
            value={currentOption}
            placeholder="Selecciona o escribe..."
            formatCreateLabel={(inputValue) => `✨ Crear nuevo: "${inputValue}"`}
            styles={customStyles} // APLICAMOS LOS ESTILOS
            classNamePrefix="react-select"
        />
    );
};
