import { Component } from 'react';
import { ExclamationTriangleIcon, ArrowPathIcon } from '@heroicons/react/24/outline';

/**
 * Red de seguridad para los errores de renderizado.
 *
 * Sin esto, cualquier excepción durante el render deja la pantalla en blanco:
 * React desmonta el árbol entero y el usuario no sabe si la app se ha roto o
 * si es su conexión.
 *
 * Tiene que ser un componente de clase: no hay equivalente con hooks.
 */
export class ErrorBoundary extends Component {
    state = { error: null };

    static getDerivedStateFromError(error) {
        return { error };
    }

    componentDidCatch(error, info) {
        console.error('Error no controlado en el render:', error, info);
    }

    render() {
        if (!this.state.error) return this.props.children;

        return (
            <div className="min-h-screen flex items-center justify-center p-6 bg-[color:hsl(var(--background))] font-sans">
                <div className="card p-8 max-w-md text-center space-y-4">
                    <ExclamationTriangleIcon className="w-12 h-12 mx-auto text-[color:hsl(var(--primary))]" />
                    <h1 className="text-2xl font-bold text-[color:hsl(var(--foreground))]">
                        Algo se ha roto
                    </h1>
                    <p className="text-[color:hsl(var(--muted-foreground))]">
                        No hemos podido mostrar esta pantalla. Tus datos están a salvo:
                        prueba a recargar la página.
                    </p>
                    <button
                        type="button"
                        onClick={() => window.location.reload()}
                        className="btn-primary cursor-pointer"
                    >
                        <ArrowPathIcon className="w-5 h-5 mr-2" /> Recargar
                    </button>
                </div>
            </div>
        );
    }
}
