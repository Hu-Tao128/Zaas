import KpiCard from '../../components/iot/KpiCard';
import { useIotResource } from '../../hooks/useIotResource';
import { construirQuery, formatearFecha, formatearNumero } from './iotUtils';

const SEVERIDADES = {
  alta: 'Alta',
  media: 'Media',
  baja: 'Baja',
  info: 'Info',
};

function CalidadPanel({ calidad }) {
  return (
    <section className="card iot-panel">
      <div className="iot-panel-heading">
        <div>
          <h2>Calidad de los datos</h2>
          <p>¿Podemos confiar en estas lecturas para concluir algo?</p>
        </div>
        <span className={`iot-quality iot-quality--${calidad.fiabilidad}`}>
          {calidad.puntuacion}/100 · {calidad.fiabilidad}
        </span>
      </div>
      <div className="iot-quality-bar" aria-hidden="true">
        <i style={{ width: `${calidad.puntuacion}%` }} />
      </div>
      <ul className="iot-insights">
        {calidad.alertas.map((alerta) => (
          <li key={alerta.codigo} className={`iot-insight iot-insight--${alerta.severidad}`}>
            <span className={`iot-severity iot-severity--${alerta.severidad}`}>
              {SEVERIDADES[alerta.severidad] || alerta.severidad}
            </span>
            <div>
              <strong>{alerta.mensaje}</strong>
              <p>Código: {alerta.codigo}</p>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function IotHallazgos({ filtros }) {
  const query = construirQuery(filtros);
  const { result, loading, error, reload } = useIotResource(`/ecbd/hallazgos?${query}`);

  if (loading && !result) return <p className="iot-empty">Analizando el periodo…</p>;
  if (error) {
    return (
      <div className="alert alert-danger" role="alert">
        <p>{error}</p>
        <button type="button" className="btn btn-secondary" onClick={reload}>Reintentar</button>
      </div>
    );
  }
  if (!result) return null;

  const { resumen, calidad, deteccion, tendencia, insights } = result;

  return (
    <div className="iot-stack">
      <section className="iot-kpi-grid" aria-label="Resumen de hallazgos">
        <KpiCard etiqueta="Calidad" valor={resumen.puntuacion_calidad} detalle="Sobre 100" />
        <KpiCard etiqueta="Anomalías" valor={resumen.anomalias_detectadas} detalle="Detector robusto" />
        <KpiCard etiqueta="Tendencia" valor={resumen.tendencia} detalle={tendencia.descripcion} />
        <KpiCard etiqueta="Hallazgos" valor={resumen.hallazgos} detalle="Acciones sugeridas" />
      </section>

      <CalidadPanel calidad={calidad} />

      <section className="card iot-panel">
        <div className="iot-panel-heading">
          <div>
            <h2>Hallazgos accionables</h2>
            <p>Conocimiento derivado del análisis, ordenado por severidad.</p>
          </div>
          <button type="button" className="btn btn-secondary" onClick={reload}>Recalcular</button>
        </div>
        {insights.length ? (
          <ul className="iot-insights">
            {insights.map((insight, indice) => (
              <li key={`${insight.tipo}-${indice}`} className={`iot-insight iot-insight--${insight.severidad}`}>
                <span className={`iot-severity iot-severity--${insight.severidad}`}>
                  {SEVERIDADES[insight.severidad] || insight.severidad}
                </span>
                <div>
                  <strong>{insight.titulo}</strong>
                  <p>{insight.detalle}</p>
                  <small>Acción: {insight.accion}</small>
                </div>
              </li>
            ))}
          </ul>
        ) : <p className="iot-empty">No hay hallazgos en el periodo.</p>}
      </section>

      <div className="iot-grid-2">
        <section className="card iot-panel">
          <div className="iot-panel-heading">
            <div>
              <h2>Detección robusta</h2>
              <p>{deteccion.metodo} · umbral {deteccion.umbral}</p>
            </div>
          </div>
          <div className="iot-inline-stats">
            <span><strong>{formatearNumero(deteccion.total_evaluados)}</strong> evaluados</span>
            <span><strong>{formatearNumero(deteccion.total_anomalias)}</strong> anomalías</span>
            <span><strong>{deteccion.porcentaje_anomalias}%</strong> del total</span>
          </div>
          {deteccion.anomalias.length ? (
            <div className="catalogo-table-wrapper">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Score</th>
                    <th scope="col">Módulo</th>
                    <th scope="col">Fecha</th>
                    <th scope="col">Latencia</th>
                    <th scope="col">Memoria</th>
                    <th scope="col">Motivo</th>
                  </tr>
                </thead>
                <tbody>
                  {deteccion.anomalias.map((item) => (
                    <tr key={`${item.id_registro}-${item.score}`}>
                      <td>{item.score}</td>
                      <td>{item.modulo}</td>
                      <td>{formatearFecha(item.fecha_captura)}</td>
                      <td>{item.latencia_ms} ms</td>
                      <td>{item.memoria_libre_kb} KB</td>
                      <td>{item.motivos.join('; ')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="iot-empty">
              No se encontraron valores atípicos con el umbral actual.
            </p>
          )}
          {deteccion.advertencias.length > 0 && (
            <ul className="iot-warnings">
              {deteccion.advertencias.map((advertencia) => (
                <li key={advertencia}>{advertencia}</li>
              ))}
            </ul>
          )}
        </section>

        <section className="card iot-panel">
          <div className="iot-panel-heading">
            <div>
              <h2>Tendencia</h2>
              <p>Regresión lineal sobre la latencia promedio.</p>
            </div>
          </div>
          <div className="iot-trend">
            <span className={`iot-trend-arrow iot-trend-arrow--${tendencia.direccion}`} aria-hidden="true">
              {tendencia.direccion === 'sube' ? '↑' : tendencia.direccion === 'baja' ? '↓' : '→'}
            </span>
            <div>
              <strong>{tendencia.direccion}</strong>
              <p>{tendencia.descripcion}</p>
              <small>
                Cambio: {tendencia.cambio_pct}% · R²: {tendencia.r2} ·
                puntos: {tendencia.puntos_usados}
              </small>
            </div>
          </div>
          <div className="iot-inline-stats">
            <span><strong>{tendencia.primero_ms} ms</strong> primero</span>
            <span><strong>{tendencia.ultimo_ms} ms</strong> último</span>
            <span><strong>{tendencia.pendiente_ms_por_periodo}</strong> ms/periodo</span>
          </div>
        </section>
      </div>
    </div>
  );
}
