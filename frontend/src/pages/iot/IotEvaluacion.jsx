import KpiCard from '../../components/iot/KpiCard';
import { useIotResource } from '../../hooks/useIotResource';

function porcentaje(valor) {
  return `${(Number(valor || 0) * 100).toFixed(1)}%`;
}

export default function IotEvaluacion() {
  const { result, loading, error, reload } = useIotResource('/ecbd/evaluacion');
  const datos = result?.data;

  if (loading && !datos) return <p className="iot-empty">Evaluando el detector…</p>;
  if (error) {
    return (
      <div className="alert alert-danger" role="alert">
        <p>{error}</p>
        <button type="button" className="btn btn-secondary" onClick={reload}>Reintentar</button>
      </div>
    );
  }
  if (!datos) return null;

  const { metricas, matriz_confusion: matriz, dataset, limitaciones } = datos;

  return (
    <div className="iot-stack">
      <section className="iot-kpi-grid" aria-label="Métricas del detector">
        <KpiCard etiqueta="Precisión" valor={porcentaje(metricas.precision)} detalle="De lo marcado, cuánto era real" />
        <KpiCard etiqueta="Recall" valor={porcentaje(metricas.recall)} detalle="De lo real, cuánto se detectó" />
        <KpiCard etiqueta="F1" valor={porcentaje(metricas.f1)} detalle="Equilibrio precisión/recall" />
        <KpiCard etiqueta="Exactitud" valor={porcentaje(metricas.exactitud)} detalle="Aciertos totales" />
      </section>

      <section className="card iot-panel">
        <div className="iot-panel-heading">
          <div>
            <h2>Evaluación del detector</h2>
            <p>
              Dataset {dataset.tipo} · {dataset.total} registros ·{' '}
              {dataset.anomalias_reales} anomalías etiquetadas · semilla {dataset.semilla}
            </p>
          </div>
          <button type="button" className="btn btn-secondary" onClick={reload}>Recalcular</button>
        </div>

        <div className="iot-eval-grid">
          <div>
            <h3>Matriz de confusión</h3>
            <div className="catalogo-table-wrapper">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Real \ Predicho</th>
                    <th scope="col">Positivo</th>
                    <th scope="col">Negativo</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <th scope="row">Positivo</th>
                    <td className="iot-cell-ok">{matriz.verdaderos_positivos}</td>
                    <td className="iot-cell-bad">{matriz.falsos_negativos}</td>
                  </tr>
                  <tr>
                    <th scope="row">Negativo</th>
                    <td className="iot-cell-bad">{matriz.falsos_positivos}</td>
                    <td className="iot-cell-ok">{matriz.verdaderos_negativos}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
          <div>
            <h3>Qué significa</h3>
            <ul className="iot-eval-list">
              <li><strong>Precisión:</strong> cuando el detector marca una anomalía, ¿qué probabilidad hay de que sea real?</li>
              <li><strong>Recall:</strong> de todas las anomalías reales, ¿cuántas logra encontrar?</li>
              <li><strong>F1:</strong> media armónica entre precisión y recall.</li>
              <li><strong>Falsos positivos:</strong> picos normales que el detector marcó como anomalía.</li>
              <li><strong>Falsos negativos:</strong> anomalías reales que el detector no vio.</li>
            </ul>
          </div>
        </div>

        <p className="iot-note">
          El umbral usado fue {dataset.umbral}. El dataset es sintético y etiquetado:
          sirve para comparar el método, no para afirmar el desempeño en producción.
        </p>
      </section>

      <section className="card iot-panel">
        <div className="iot-panel-heading">
          <div>
            <h2>Limitaciones</h2>
            <p>Lo que esta evaluación no demuestra.</p>
          </div>
        </div>
        <ul className="iot-eval-list">
          {limitaciones.map((limitacion) => <li key={limitacion}>{limitacion}</li>)}
        </ul>
      </section>
    </div>
  );
}
