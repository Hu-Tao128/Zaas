import { useState } from 'react';
import { Link, Navigate, useSearchParams } from 'react-router-dom';
import Navbar from '../../components/Navbar';
import { Cargando } from '../../components/catalogo/CatalogoUI';
import { useAuth } from '../../context/AuthContext';
import { useIotResource } from '../../hooks/useIotResource';
import IotAnomalias from './IotAnomalias';
import IotDataset from './IotDataset';
import IotDispositivos from './IotDispositivos';
import IotEvaluacion from './IotEvaluacion';
import IotHallazgos from './IotHallazgos';
import IotResumen from './IotResumen';
import IotTelemetria from './IotTelemetria';
import { construirQuery } from './iotUtils';
import './iot.css';
import '../catalogo/catalogo.css';
import '../admin.css';

const TABS = [
  { id: 'resumen', etiqueta: 'Resumen' },
  { id: 'hallazgos', etiqueta: 'Hallazgos' },
  { id: 'evaluacion', etiqueta: 'Evaluación' },
  { id: 'dispositivos', etiqueta: 'Dispositivos' },
  { id: 'telemetria', etiqueta: 'Telemetría' },
  { id: 'anomalias', etiqueta: 'Anomalías' },
  { id: 'dataset', etiqueta: 'Dataset y ETL' },
];

export default function AdminIotPage() {
  const { usuario } = useAuth();
  const [params, setParams] = useSearchParams();
  const tab = params.get('tab') || 'resumen';
  const [periodo, setPeriodo] = useState('semana');
  const [desde, setDesde] = useState('');
  const [hasta, setHasta] = useState('');
  const [modulo, setModulo] = useState('');
  const [idDispositivo, setIdDispositivo] = useState('');

  const periodoActivo = periodo === 'personalizado' && (!desde || !hasta)
    ? 'semana'
    : periodo;
  const filtros = {
    periodo: periodoActivo,
    modulo: modulo.trim() || undefined,
    id_dispositivo: idDispositivo.trim() || undefined,
    ...(periodoActivo === 'personalizado' ? { desde, hasta } : {}),
  };
  const query = construirQuery(filtros);
  const resumen = useIotResource(tab === 'resumen' ? `/ecbd/resumen?${query}` : null);

  if (resumen.status === 401) return <Navigate to="/login" replace />;
  if (resumen.status === 403 || (usuario && usuario.tipo_usuario !== 'admin')) {
    return <Navigate to="/" replace />;
  }

  function cambiarTab(nuevo) {
    setParams({ tab: nuevo });
  }

  return (
    <div className="catalogo-app admin-app iot-app">
      <Navbar usuario={usuario} />
      <main className="catalogo-container iot-container" id="contenido-principal">
        <header className="iot-heading">
          <div>
            <span className="admin-eyebrow">Zaas · Administración</span>
            <h1>Consola IoT / ECBD</h1>
            <p>Dispositivos, telemetría y analítica del borde.</p>
          </div>
          <div className="iot-heading-actions">
            <Link to="/dashboard" className="btn btn-secondary">Dashboard</Link>
            <Link to="/agente" className="btn btn-primary">Abrir agente</Link>
          </div>
        </header>

        <section className="card iot-filters" aria-label="Filtros del ECBD">
          <label>
            Periodo
            <select value={periodo} onChange={(event) => setPeriodo(event.target.value)}>
              <option value="hoy">Hoy</option>
              <option value="ayer">Ayer</option>
              <option value="semana">Últimos 7 días</option>
              <option value="mes">Últimos 30 días</option>
              <option value="anio">Últimos 12 meses</option>
              <option value="personalizado">Personalizado</option>
            </select>
          </label>
          {periodo === 'personalizado' && (
            <>
              <label>
                Desde
                <input type="date" value={desde} onChange={(event) => setDesde(event.target.value)} />
              </label>
              <label>
                Hasta
                <input type="date" value={hasta} onChange={(event) => setHasta(event.target.value)} />
              </label>
            </>
          )}
          <label>
            Módulo
            <input
              value={modulo}
              onChange={(event) => setModulo(event.target.value)}
              placeholder="todos"
              maxLength={50}
            />
          </label>
          <label>
            ID dispositivo
            <input
              value={idDispositivo}
              onChange={(event) => setIdDispositivo(event.target.value.replace(/\D/g, ''))}
              placeholder="todos"
              inputMode="numeric"
            />
          </label>
        </section>

        <nav className="iot-tabs" aria-label="Secciones de IoT">
          {TABS.map((item) => (
            <button
              key={item.id}
              type="button"
              aria-pressed={tab === item.id}
              onClick={() => cambiarTab(item.id)}
            >
              {item.etiqueta}
            </button>
          ))}
        </nav>

        {tab === 'resumen' && (
          <>
            {resumen.loading && <Cargando />}
            {resumen.error && (
              <div className="alert alert-danger" role="alert">
                <p>{resumen.error}</p>
                <button type="button" className="btn btn-secondary" onClick={resumen.reload}>
                  Reintentar
                </button>
              </div>
            )}
            {resumen.result?.data && <IotResumen data={resumen.result.data} />}
          </>
        )}
        {tab === 'hallazgos' && <IotHallazgos filtros={filtros} />}
        {tab === 'evaluacion' && <IotEvaluacion />}
        {tab === 'dispositivos' && <IotDispositivos />}
        {tab === 'telemetria' && <IotTelemetria filtros={filtros} />}
        {tab === 'anomalias' && <IotAnomalias filtros={filtros} />}
        {tab === 'dataset' && <IotDataset filtros={filtros} />}
      </main>
    </div>
  );
}
