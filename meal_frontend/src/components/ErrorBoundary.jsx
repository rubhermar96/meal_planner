import { Component } from 'react';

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
            <div className="mx-auto flex min-h-dvh max-w-sm flex-col justify-center px-5">
                <h1 className="titulo">Algo ha fallado</h1>
                <p className="mt-2 text-apagado">
                    No hemos podido mostrar esta pantalla. Tus datos están a salvo: prueba a recargar.
                </p>
                <button type="button" onClick={() => window.location.reload()} className="boton-primario mt-6">
                    Recargar
                </button>
            </div>
        );
    }
}
