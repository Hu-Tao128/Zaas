import { Link } from 'react-router-dom';
import EstadoBadge from '../../components/iot/EstadoBadge';
import KpiCard from '../../components/iot/KpiCard';
import SerieChart from '../../components/iot/SerieChart';
import { formatearFecha, formatearNumero } from './iotUtils';

function BarrasModulo({ eventos = {} }) {
  const items = Object.entries(eventos).sort((a, b) => b[1] - a[1]);
  const maximo = Math.max(1, ...items.map(([, valor]) => valor));
  if (!items.length) return <p className="iot-empty">Aún no hay eventos por módulo.</p>;
  return (
    <div className="iot-bars">
      {items.map(([modulo, valor]) => (
        <div className="iot-bar-row" key={modulo}>
          <span>{modulo}</span>
          <div className="iot-bar-track" aria-hidden="true">
            <i style={{ width: `${(valor / maximo) * 100}%` }} />
          </div>
          <strong>{formatearNumero(valor)}</strong>
        </div>
      ))}
    </div>
  );
}

export default function IotResumen({ data }) {
  const kpis = data.kpis;
  const tendencia = data.tendencia;
  const dispositivos = data.dispositivos?.dispositivos || [];
  const anomalias = data.anomalias?.anomalias || [];
  const serieLatencia = tendencia?.series?.[0]
    ? [{ ...tendencia.series[0], nombre: 'Latencia promedio (ms)' }]
    : [];

  return (
    <div className="iot-stack">
      <section className="iot-kpi-grid" aria-label="Indicadores del ECBD">
        <KpiCard etiqueta="Registros" valor={kpis.total_registros} detalle={kpis.periodo?.etiqueta} />
        <KpiCard etiqueta="Anomalías" valor={kpis.total_anomalias} detalle="Eventos marcados" />
        <KpiCard etiqueta="Latencia promedio" valor={kpis.latencia_promedio_ms} unidad="ms" detalle={`Máxima: ${kpis.latencia_maxima_ms} ms`} />
        <KpiCard etiqueta="Dispositivos en línea" valor={kpis.dispositivos_activos} detalle={`${kpis.total_dispositivos} registrados`} />
        <KpiCard etiqueta="Dispositivos sin ping" valor={kpis.dispositivos_sin_ping} detalle="Más de 5 minutos" />
      </section>

      <div className="iot-grid-2">
        <section className="card iot-panel">
          <div className="iot-panel-heading">
            <div>
              <h2>Tendencia de latencia</h2>
              <p>{tendencia?.periodo?.etiqueta}</p>
            </div>
          </div>
          <SerieChart series={serieLatencia} titulo="Latencia promedio" alto={250} />
        </section>

        <section className="card iot-panel">
          <div className="iot-panel-heading">
            <div>
              <h2>Eventos por módulo</h2>
              <p>Distribución del periodo</p>
            </div>
          </div>
          <BarrasModulo eventos={kpis.eventos_por_modulo} />
        </section>
      </div>

      <section className="card iot-panel">
        <div className="iot-panel-heading">
          <div>
            <h2>Salud de dispositivos</h2>
            <p>Estado calculado con el último ping.</p>
          </div>
          <Link to="/admin/iot?tab=dispositivos" className="btn btn-secondary">Gestionar</Link>
        </div>
        {dispositivos.length ? (
          <div className="catalogo-table-wrapper">
            <table>
              <thead>
                <tr>
                  <th scope="col">Dispositivo</th>
                  <th scope="col">Modelo</th>
                  <th scope="col">Estado</th>
                  <th scope="col">Último ping</th>
                  <th scope="col">Registros</th>
                </tr>
              </thead>
              <tbody>
                {dispositivos.map((dispositivo) => (
                  <tr key={dispositivo.id_dispositivo}>
                    <td>
                      <Link to={`/admin/iot/dispositivos/${dispositivo.id_dispositivo}`}>
                        {dispositivo.nombre}
                      </Link>
                    </td>
                    <td>{dispositivo.modelo_hardware}</td>
                    <td><EstadoBadge estado={dispositivo.estado} /></td>
                    <td>{formatearFecha(dispositivo.ultimo_ping)}</td>
                    <td>{formatearNumero(dispositivo.total_registros)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <p className="iot-empty">Aún no hay dispositivos registrados.</p>}
      </section>

      <section className="card iot-panel">
        <div className="iot-panel-heading">
          <div>
            <h2>Anomalías recientes</h2>
            <p>Últimos eventos marcados como anomalía.</p>
          </div>
          <Link to="/admin/iot?tab=anomalias" className="btn btn-secondary">Ver todas</Link>
        </div>
        {anomalias.length ? (
          <div className="catalogo-table-wrapper">
            <table>
              <thead>
                <tr>
                  <th scope="col">Fecha</th>
                  <th scope="col">Dispositivo</th>
                  <th scope="col">Módulo</th>
                  <th scope="col">Latencia</th>
                  <th scope="col">Resumen</th>
                </tr>
              </thead>
              <tbody>
                {anomalias.map((item) => (
                  <tr key={item.id_registro}>
                    <td>{formatearFecha(item.fecha_captura)}</td>
                    <td>{item.dispositivo || `#${item.id_dispositivo}`}</td>
                    <td>{item.modulo_evaluado || 'general'}</td>
                    <td>{item.latencia_ms} ms</td>
                    <td>{item.resumen_agente || 'Sin descripción'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <p className="iot-empty">No hay anomalías en el periodo.</p>}
      </section>
    </div>
  );
}
