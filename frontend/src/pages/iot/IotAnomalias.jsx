import { useIotResource } from '../../hooks/useIotResource';
import { construirQuery, formatearFecha } from './iotUtils';

export default function IotAnomalias({ filtros }) {
  const query = construirQuery({ ...filtros, limite: 50 });
  const { result, loading, error, reload } = useIotResource(`/ecbd/anomalias?${query}`);
  const anomalias = result?.anomalias || [];

  return (
    <section className="card iot-panel">
      <div className="iot-panel-heading">
        <div>
          <h2>Anomalías</h2>
          <p>{result?.total || 0} eventos marcados en el periodo.</p>
        </div>
        <button type="button" className="btn btn-secondary" onClick={reload} disabled={loading}>
          Actualizar
        </button>
      </div>
      {error && <div className="alert alert-danger" role="alert">{error}</div>}
      {!loading && !anomalias.length && <p className="iot-empty">No hay anomalías en el periodo.</p>}
      {anomalias.length > 0 && (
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
      )}
    </section>
  );
}
