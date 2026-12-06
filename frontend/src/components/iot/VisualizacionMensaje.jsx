import KpiCard from './KpiCard';
import SerieChart from './SerieChart';

function Barras({ items = [], titulo }) {
  const maximo = Math.max(1, ...items.map((item) => Number(item.valor) || 0));
  if (!items.length) return null;
  return (
    <div className="iot-bars">
      {titulo && <h3>{titulo}</h3>}
      {items.map((item) => (
        <div className="iot-bar-row" key={item.etiqueta}>
          <span>{item.etiqueta}</span>
          <div className="iot-bar-track" aria-hidden="true">
            <i style={{ width: `${(Number(item.valor) || 0) / maximo * 100}%` }} />
          </div>
          <strong>{Number(item.valor || 0).toLocaleString('es-MX')}</strong>
        </div>
      ))}
    </div>
  );
}

function Tabla({ columnas = [], filas = [], titulo }) {
  if (!filas.length) return <p className="iot-empty">No hay filas para mostrar.</p>;
  return (
    <div className="catalogo-table-wrapper iot-chat-table">
      <table>
        {titulo && <caption>{titulo}</caption>}
        <thead>
          <tr>{columnas.map((columna) => <th scope="col" key={columna}>{columna}</th>)}</tr>
        </thead>
        <tbody>
          {filas.map((fila, indice) => (
            <tr key={indice}>
              {fila.map((celda, posicion) => (
                <td key={posicion}>{celda == null ? '—' : String(celda)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function VisualizacionMensaje({ visualizaciones }) {
  if (!Array.isArray(visualizaciones) || !visualizaciones.length) return null;
  return (
    <div className="iot-chat-visualizaciones">
      {visualizaciones.map((visualizacion, indice) => {
        if (visualizacion.tipo === 'kpi') {
          return (
            <div className="iot-kpi-grid iot-kpi-grid--chat" key={`kpi-${indice}`}>
              {visualizacion.titulo && <h3>{visualizacion.titulo}</h3>}
              {visualizacion.items.map((item) => (
                <KpiCard
                  key={item.etiqueta}
                  etiqueta={item.etiqueta}
                  valor={item.valor}
                  unidad={item.unidad}
                />
              ))}
            </div>
          );
        }
        if (visualizacion.tipo === 'linea') {
          return (
            <div className="iot-chart-card" key={`linea-${indice}`}>
              <h3>{visualizacion.titulo || 'Tendencia'}</h3>
              <SerieChart
                series={visualizacion.series || []}
                titulo={visualizacion.titulo || 'Tendencia'}
                alto={190}
              />
            </div>
          );
        }
        if (visualizacion.tipo === 'barras') {
          return (
            <div className="iot-chart-card" key={`barras-${indice}`}>
              <Barras items={visualizacion.items || []} titulo={visualizacion.titulo} />
            </div>
          );
        }
        if (visualizacion.tipo === 'tabla') {
          return (
            <Tabla
              key={`tabla-${indice}`}
              columnas={visualizacion.columnas}
              filas={visualizacion.filas}
              titulo={visualizacion.titulo}
            />
          );
        }
        if (visualizacion.tipo === 'lista') {
          return (
            <div className="iot-list-card" key={`lista-${indice}`}>
              {visualizacion.titulo && <h3>{visualizacion.titulo}</h3>}
              <ul>{visualizacion.items.map((item, posicion) => (
                <li key={posicion}>{item}</li>
              ))}</ul>
            </div>
          );
        }
        return null;
      })}
    </div>
  );
}
