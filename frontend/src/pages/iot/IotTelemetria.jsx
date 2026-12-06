import { useState } from 'react';
import { useIotResource } from '../../hooks/useIotResource';
import { construirQuery, formatearFecha, formatearNumero } from './iotUtils';

export default function IotTelemetria({ filtros }) {
  const [pagina, setPagina] = useState(0);
  const [soloAnomalias, setSoloAnomalias] = useState(false);
  const limite = 20;
  const query = construirQuery({
    ...filtros,
    limite,
    offset: pagina * limite,
    solo_anomalias: soloAnomalias,
  });
  const { result, loading, error, reload } = useIotResource(`/ecbd/telemetria?${query}`);
  const registros = result?.registros || [];
  const total = result?.total || 0;
  const paginas = Math.max(1, Math.ceil(total / limite));

  return (
    <section className="card iot-panel">
      <div className="iot-panel-heading">
        <div>
          <h2>Telemetría</h2>
          <p>{total} registros en el periodo. Sin payload crudo.</p>
        </div>
        <div className="iot-inline-actions">
          <label className="iot-check">
            <input
              type="checkbox"
              checked={soloAnomalias}
              onChange={(event) => { setSoloAnomalias(event.target.checked); setPagina(0); }}
            />
            Solo anomalías
          </label>
          <button type="button" className="btn btn-secondary" onClick={reload} disabled={loading}>
            Actualizar
          </button>
        </div>
      </div>
      {error && <div className="alert alert-danger" role="alert">{error}</div>}
      {!loading && !registros.length && <p className="iot-empty">No hay telemetría para estos filtros.</p>}
      {registros.length > 0 && (
        <>
          <div className="catalogo-table-wrapper">
            <table>
              <thead>
                <tr>
                  <th scope="col">Fecha</th>
                  <th scope="col">Dispositivo</th>
                  <th scope="col">Módulo</th>
                  <th scope="col">Tipo</th>
                  <th scope="col">Latencia</th>
                  <th scope="col">Memoria</th>
                  <th scope="col">Anomalía</th>
                  <th scope="col">Resumen</th>
                </tr>
              </thead>
              <tbody>
                {registros.map((registro) => (
                  <tr key={registro.id_registro}>
                    <td>{formatearFecha(registro.fecha_captura)}</td>
                    <td>{registro.dispositivo || `#${registro.id_dispositivo}`}</td>
                    <td>{registro.modulo_evaluado || 'general'}</td>
                    <td>{registro.tipo_evento}</td>
                    <td>{registro.latencia_ms == null ? '—' : `${registro.latencia_ms} ms`}</td>
                    <td>{registro.memoria_libre_kb == null ? '—' : `${formatearNumero(registro.memoria_libre_kb)} KB`}</td>
                    <td>{registro.anomalia_detectada ? 'Sí' : 'No'}</td>
                    <td>{registro.resumen_agente || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="iot-pagination">
            <button
              type="button"
              className="btn btn-secondary"
              disabled={pagina === 0}
              onClick={() => setPagina((actual) => Math.max(0, actual - 1))}
            >
              Anterior
            </button>
            <span>Página {pagina + 1} de {paginas}</span>
            <button
              type="button"
              className="btn btn-secondary"
              disabled={pagina + 1 >= paginas}
              onClick={() => setPagina((actual) => actual + 1)}
            >
              Siguiente
            </button>
          </div>
        </>
      )}
    </section>
  );
}
