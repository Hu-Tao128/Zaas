import { useState } from 'react';
import { Link, Navigate } from 'react-router-dom';
import Navbar from '../components/Navbar';
import ActividadChart from '../components/admin/ActividadChart';
import { useAuth } from '../context/AuthContext';
import { useComunicacionResource } from '../hooks/useComunicacionResource';
import './catalogo/catalogo.css';
import './admin.css';
import './dashboard.css';

const indicadores = [
  { clave: 'usuarios', titulo: 'Usuarios registrados', descripcion: 'Cuentas registradas en la plataforma.', to: '/admin?modulo=usuarios', enlace: 'Ver usuarios' },
  { clave: 'demos', titulo: 'Demos solicitadas', descripcion: 'Solicitudes acumuladas de demostración.' },
  { clave: 'contratos_activos', titulo: 'Contratos activos', descripcion: 'Aceptados, en progreso o entregados.', to: '/admin?modulo=contratos', enlace: 'Ver contratos' },
  { clave: 'incidencias_pendientes', titulo: 'Incidencias pendientes', descripcion: 'Reportes abiertos o en proceso.', to: '/incidencias', enlace: 'Ver incidencias' },
];
const periodos = { semana: 'Semanal', mes: 'Mensual', anio: 'Anual' };
const eventos = {
  usuario: { titulo: 'Usuario registrado', inicial: 'U', destino: () => '/admin?modulo=usuarios' },
  proyecto: { titulo: 'Proyecto publicado', inicial: 'P', destino: id => `/proyecto/${id}` },
  oferta: { titulo: 'Oferta publicada', inicial: 'O', destino: id => `/oferta/${id}` },
  contrato: { titulo: 'Contrato creado', inicial: 'C', destino: id => `/contratos/${id}` },
  demo: { titulo: 'Demo solicitada', inicial: 'D' },
  incidencia: { titulo: 'Incidencia reportada', inicial: 'I', destino: () => '/incidencias' },
  disputa: { titulo: 'Disputa abierta', inicial: 'D', destino: id => `/disputas/${id}` },
};
const fechaCompleta = new Intl.DateTimeFormat('es-MX', { dateStyle: 'medium', timeStyle: 'short' });
const relativa = new Intl.RelativeTimeFormat('es-MX', { numeric: 'auto' });

function tiempo(fecha) {
  const minutos = Math.floor((Date.now() - new Date(fecha).getTime()) / 60000);
  if (minutos < 1) return 'Hace un momento';
  if (minutos < 60) return relativa.format(-minutos, 'minute');
  if (minutos < 1440) return relativa.format(-Math.floor(minutos / 60), 'hour');
  return relativa.format(-Math.floor(minutos / 1440), 'day');
}

function Variacion({ datos }) {
  if (!datos) return null;
  if (!datos.anterior) return <span className={`dashboard-change ${datos.actual ? 'positive' : ''}`}>
    {datos.actual ? 'Nuevo' : 'Sin cambios'}</span>;
  const cambio = Math.round((datos.actual - datos.anterior) / datos.anterior * 100);
  return <span className={`dashboard-change ${cambio > 0 ? 'positive' : ''}`}
    title="Registros del periodo seleccionado frente al periodo anterior">
    {cambio > 0 ? '+' : ''}{cambio}%
  </span>;
}

export default function AdminDashboard() {
  const { usuario } = useAuth();
  const [periodo, setPeriodo] = useState('semana');
  const { result, loading, error, status, reload } = useComunicacionResource(`/admin/dashboard?periodo=${periodo}`);
  if (status === 401) return <Navigate to="/login" replace />;
  if (status === 403) return <Navigate to="/" replace />;
  const data = result?.data;
  return <div className="catalogo-app admin-app dashboard-app">
    <Navbar usuario={usuario || data?.usuario} />
    <main className="catalogo-container dashboard-container" id="contenido-principal">
      <header className="dashboard-heading">
        <div><span className="admin-eyebrow">Zaas · Administración</span>
          <h1>Dashboard</h1><p>El pulso de la plataforma.</p>
        </div>
        <div className="dashboard-actions">
          <button type="button" className="btn btn-secondary" disabled={loading} onClick={reload}>Actualizar</button>
          <Link to="/admin" className="btn btn-primary">Panel administrativo <span aria-hidden="true">→</span></Link>
        </div>
      </header>
      {error && <div className="alert alert-danger" role="alert"><p>{error}</p>
        <button className="btn btn-secondary" onClick={reload} type="button">Reintentar</button></div>}
      {data && <>
        <section className="dashboard-metrics" aria-label="Indicadores de la plataforma">
          {indicadores.map(item => <article className="card dashboard-metric" key={item.clave}>
            <div className="dashboard-metric-heading"><h2>{item.titulo}</h2>
              {item.clave !== 'usuarios' && <Variacion datos={data.actividad.variacion[item.clave]} />}
            </div>
            <div className="dashboard-metric-value"><strong>{data.indicadores[item.clave].toLocaleString('es-MX')}</strong>
              {item.clave === 'incidencias_pendientes' && data.indicadores[item.clave] === 0 &&
                <span className="dashboard-change positive">¡Todo al día!</span>}
            </div>
            <p>{item.descripcion}</p>
            {item.to && <Link to={item.to}>{item.enlace} <span aria-hidden="true">→</span></Link>}
          </article>)}
        </section>
        <div className="dashboard-detail-grid">
          <section className="card dashboard-chart" aria-labelledby="actividad-titulo">
            <div className="dashboard-chart-heading">
              <div><h2 id="actividad-titulo">Actividad de la plataforma</h2>
                <p>Registros nuevos durante el periodo seleccionado.</p></div>
              <div className="dashboard-periods" role="group" aria-label="Periodo de actividad">
                {Object.entries(periodos).map(([clave, label]) =>
                  <button key={clave} type="button" aria-pressed={periodo === clave}
                    onClick={() => setPeriodo(clave)}>{label}</button>)}
              </div>
            </div>
            <div className="dashboard-legend">
              <span><i className="dashboard-dot users" aria-hidden="true" />Usuarios <strong>{data.actividad.variacion.usuarios.actual}</strong></span>
              <span><i className="dashboard-dot contracts" aria-hidden="true" />Contratos <strong>{data.actividad.variacion.contratos.actual}</strong></span>
            </div>
            <ActividadChart key={periodo} serie={data.actividad.serie} anual={periodo === 'anio'} />
          </section>
          <section className="card dashboard-recent" aria-labelledby="reciente-titulo">
            <h2 id="reciente-titulo">Actividad reciente</h2>
            <p className="dashboard-recent-intro">Últimos registros de Zaas.</p>
            {data.actividad.recientes.length ? <ul>
              {data.actividad.recientes.map(item => {
                const evento = eventos[item.tipo];
                const contenido = <><strong>{evento.titulo}</strong>
                  {item.detalle && <span className="dashboard-event-detail">{item.detalle.replaceAll('_', ' ')}</span>}
                  <time dateTime={item.fecha} title={fechaCompleta.format(new Date(item.fecha))}>{tiempo(item.fecha)}</time></>;
                return <li key={`${item.tipo}-${item.id}`}>
                  <span className={`dashboard-event-icon ${item.tipo}`} aria-hidden="true">{evento.inicial}</span>
                  {evento.destino ? <Link to={evento.destino(item.id)}>{contenido}</Link> : <div>{contenido}</div>}
                </li>;
              })}
            </ul> : <p className="admin-empty">La actividad aparecerá cuando se registren operaciones.</p>}
          </section>
        </div>
        <p className="dashboard-updated">Actualizado {fechaCompleta.format(new Date(data.actividad.actualizado))}.
          {' '}Variaciones de nuevos registros frente al periodo anterior.</p>
      </>}
    </main>
  </div>;
}
