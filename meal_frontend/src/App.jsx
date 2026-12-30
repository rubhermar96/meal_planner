import { BrowserRouter, Navigate, Outlet, Route, Routes } from 'react-router-dom';
import { ErrorBoundary } from './components/ErrorBoundary';
import { Layout } from './components/Layout';
import { ToastProvider } from './components/Toast';
import { AuthProvider } from './features/auth/context/AuthContext';
import { useAuth } from './features/auth/hooks/useAuth';
import { ForgotPasswordPage } from './features/auth/pages/ForgotPasswordPage';
import { LoginPage } from './features/auth/pages/LoginPage';
import { RegisterPage } from './features/auth/pages/RegisterPage';
import { ResetPasswordPage } from './features/auth/pages/ResetPasswordPage';
import { HomePage } from './features/home/pages/HomePage';
import { PantryPage } from './features/pantry/pages/PantryPage';
import { TicketPage } from './features/pantry/pages/TicketPage';
import { PlannerPage } from './features/planner/pages/PlannerPage';
import { RecipeDetailPage } from './features/recipes/pages/RecipeDetailPage';
import { RecipeFormPage } from './features/recipes/pages/RecipeFormPage';
import { RecipesPage } from './features/recipes/pages/RecipesPage';
import { ListaCompartidaPage } from './features/shopping_list/pages/ListaCompartidaPage';
import { ShoppingListPage } from './features/shopping_list/pages/ShoppingListPage';
import { useTemaDelSistema } from './hooks/useTema';

const Privada = () => {
  const { user } = useAuth();
  return user ? <Outlet /> : <Navigate to="/login" replace />;
};

export default function App() {
  useTemaDelSistema();

  return (
    <ErrorBoundary>
      <ToastProvider>
        <AuthProvider>
          <BrowserRouter>
            <Routes>
              <Route path="/login" element={<LoginPage />} />
              <Route path="/register" element={<RegisterPage />} />
              <Route path="/forgot-password" element={<ForgotPasswordPage />} />
              <Route path="/reset-password/:uid/:token" element={<ResetPasswordPage />} />
              {/* Pública: la abre quien va a comprar aunque no tenga cuenta */}
              <Route path="/compra/:token" element={<ListaCompartidaPage />} />

              <Route element={<Privada />}>
                <Route element={<Layout />}>
                  <Route index element={<PlannerPage />} />
                  <Route path="recipes" element={<RecipesPage />} />
                  {/* La key vacía el formulario al pasar de editar a crear */}
                  <Route path="recipes/new" element={<RecipeFormPage key="nueva" />} />
                  <Route path="recipes/edit/:id" element={<RecipeFormPage key="editar" />} />
                  <Route path="recipes/:id" element={<RecipeDetailPage />} />
                  <Route path="shopping-list" element={<ShoppingListPage />} />
                  <Route path="pantry" element={<PantryPage />} />
                  <Route path="pantry/ticket" element={<TicketPage />} />
                  <Route path="home" element={<HomePage />} />
                  {/* Direcciones de antes del rediseño, por si alguien las guardó */}
                  <Route path="groups" element={<Navigate to="/home" replace />} />
                  <Route path="profile" element={<Navigate to="/home" replace />} />
                </Route>
              </Route>

              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </BrowserRouter>
        </AuthProvider>
      </ToastProvider>
    </ErrorBoundary>
  );
}
