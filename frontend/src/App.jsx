import { Fragment } from 'react';
import { BrowserRouter, Routes, Route, Navigate, useLocation, useParams } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { NotificacionesProvider } from './context/NotificacionesContext';
import { PageLoadingProvider } from './context/PageLoadingContext';
import { CatalogoProvider, useCatalogo } from './context/CatalogoContext';
import CatalogoLayout from './components/catalogo/CatalogoLayout';
import { Cargando } from './components/catalogo/CatalogoUI';
import LoginPage from './pages/LoginPage';
import RegisterPage from './pages/RegisterPage';
import ComunicacionPage from './pages/ComunicacionPage';
import AdminPage from './pages/AdminPage';
import AdminDashboard from './pages/AdminDashboard';
import AdminIotPage from './pages/iot/AdminIotPage';
import DispositivoDetallePage from './pages/iot/DispositivoDetallePage';
import AgenteChatPage from './pages/AgenteChatPage';
import CatalogoIndexPage from './pages/catalogo/CatalogoIndexPage';
import DetalleProyectoPage from './pages/catalogo/DetalleProyectoPage';
import ProyectoFormPage from './pages/catalogo/ProyectoFormPage';
import MisProductosPage from './pages/catalogo/MisProductosPage';
import DemoFormPage from './pages/catalogo/DemoFormPage';
import OfertasPage from './pages/catalogo/OfertasPage';
import OfertaFormPage from './pages/catalogo/OfertaFormPage';
import DetalleOfertaPage from './pages/catalogo/DetalleOfertaPage';
import MisOfertasPage from './pages/catalogo/MisOfertasPage';
import PostularPage from './pages/catalogo/PostularPage';
import MisPostulacionesPage from './pages/catalogo/MisPostulacionesPage';
import DetallePostulacionPage from './pages/catalogo/DetallePostulacionPage';
import PerfilPage from './pages/catalogo/PerfilPage';
import ContratosList from './pages/contratos/ContratosList';
import ContratoForm from './pages/contratos/ContratoForm';
import ContratoDetalle from './pages/contratos/ContratoDetalle';
import NotificacionesPage from './pages/comunicacion/NotificacionesPage';
import IncidenciasPage from './pages/comunicacion/IncidenciasPage';
import IncidenciaFormPage from './pages/comunicacion/IncidenciaFormPage';
import PagosContratoPage from './pages/pagos/PagosContratoPage';
import DisputasPage from './pages/pagos/DisputasPage';
import DisputaDetallePage from './pages/pagos/DisputaDetallePage';
import './pages/catalogo/catalogo.css';
import './pages/contratos/contratos.css';

function ProtectedRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <Cargando />;
  return user ? <Fragment key={user.uid}>{children}</Fragment> : <Navigate to="/login" />;
}

function RoleRoute({ roles, children }) {
  const { usuario } = useCatalogo();
  return roles.includes(usuario.tipo_usuario) ? children : <Navigate to="/" replace />;
}

const soDesarrollador = (elemento) => <RoleRoute roles={['desarrollador']}>{elemento}</RoleRoute>;
const soCliente = (elemento) => <RoleRoute roles={['cliente']}>{elemento}</RoleRoute>;

function Inicio() {
  const { usuario } = useCatalogo();
  return usuario.tipo_usuario === 'admin' ? <Navigate to="/dashboard" replace /> : <CatalogoIndexPage />;
}

function ListadoParticipante({ children, modulo }) {
  const { usuario } = useCatalogo();
  const destino = modulo === 'catalogo' ? '/admin#catalogo-admin' : `/admin?modulo=${modulo}`;
  return usuario.tipo_usuario === 'admin' ? <Navigate to={destino} replace /> : children;
}

// Las URLs antiguas (/catalogo/...) y el redirect que aún devuelve el login ("/catalogo/")
// se llevan a su equivalente en la raíz, conservando la búsqueda (?q=...).
function RedirigirDesdeCatalogo() {
  const { '*': resto } = useParams();
  const { search } = useLocation();
  return <Navigate to={`/${resto || ''}${search}`} replace />;
}

function CatalogoArea() {
  const { usuario } = useAuth();
  const { pathname } = useLocation();
  if (usuario?.tipo_usuario === 'admin' && pathname === '/') {
    return <Navigate to="/dashboard" replace />;
  }
  return (
    <ProtectedRoute>
      <CatalogoProvider>
        <CatalogoLayout />
      </CatalogoProvider>
    </ProtectedRoute>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <NotificacionesProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/registro" element={<RegisterPage />} />
            <Route path="/comunicacion" element={
              <ProtectedRoute><PageLoadingProvider><ComunicacionPage /></PageLoadingProvider></ProtectedRoute>
            } />
            <Route path="/admin" element={<ProtectedRoute><PageLoadingProvider><AdminPage /></PageLoadingProvider></ProtectedRoute>} />
            <Route path="/dashboard" element={<ProtectedRoute><PageLoadingProvider><AdminDashboard /></PageLoadingProvider></ProtectedRoute>} />
            <Route path="/admin/iot" element={<ProtectedRoute><PageLoadingProvider><AdminIotPage /></PageLoadingProvider></ProtectedRoute>} />
            <Route path="/admin/iot/dispositivos/:id" element={<ProtectedRoute><PageLoadingProvider><DispositivoDetallePage /></PageLoadingProvider></ProtectedRoute>} />
            <Route path="/catalogo/*" element={<RedirigirDesdeCatalogo />} />
            <Route path="/" element={<CatalogoArea />}>
              <Route index element={<Inicio />} />
              <Route path="proyecto/nuevo" element={soDesarrollador(<ProyectoFormPage />)} />
              <Route path="proyecto/:id" element={<DetalleProyectoPage />} />
              <Route path="proyecto/:id/editar" element={soDesarrollador(<ProyectoFormPage />)} />
              <Route path="proyecto/:id/demo" element={<DemoFormPage />} />
              <Route path="mis-productos" element={soDesarrollador(<MisProductosPage />)} />
              <Route path="ofertas" element={<ListadoParticipante modulo="catalogo"><OfertasPage /></ListadoParticipante>} />
              <Route path="oferta/nueva" element={soCliente(<OfertaFormPage />)} />
              <Route path="oferta/:id" element={<DetalleOfertaPage />} />
              <Route path="oferta/:id/editar" element={soCliente(<OfertaFormPage />)} />
              <Route path="oferta/:id/postular" element={soDesarrollador(<PostularPage />)} />
              <Route path="mis-ofertas" element={soCliente(<MisOfertasPage />)} />
              <Route path="mis-postulaciones" element={soDesarrollador(<MisPostulacionesPage />)} />
              <Route path="postulacion/:id" element={<DetallePostulacionPage />} />
              <Route path="contratos" element={<ListadoParticipante modulo="contratos"><ContratosList /></ListadoParticipante>} />
              <Route path="contratos/nuevo" element={soCliente(<ContratoForm />)} />
              <Route path="contratos/:id" element={<ContratoDetalle />} />
              <Route path="contratos/:id/pagos" element={<PagosContratoPage />} />
              <Route path="agente" element={<RoleRoute roles={['admin']}><AgenteChatPage /></RoleRoute>} />
              <Route path="disputas" element={<DisputasPage />} />
              <Route path="disputas/:id" element={<DisputaDetallePage />} />
              <Route path="notificaciones" element={<NotificacionesPage />} />
              <Route path="incidencias" element={<IncidenciasPage />} />
              <Route path="incidencias/nueva" element={<IncidenciaFormPage />} />
              <Route path="perfil" element={<PerfilPage />} />
              <Route path="perfil/:id" element={<PerfilPage />} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </NotificacionesProvider>
    </AuthProvider>
  );
}
