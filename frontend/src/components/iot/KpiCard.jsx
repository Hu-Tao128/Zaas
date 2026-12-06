export default function KpiCard({ etiqueta, valor, unidad, detalle }) {
  return (
    <article className="card iot-kpi">
      <span className="iot-kpi-label">{etiqueta}</span>
      <strong className="iot-kpi-value">
        {typeof valor === 'number' ? valor.toLocaleString('es-MX') : valor}
        {unidad && <small>{unidad}</small>}
      </strong>
      {detalle && <p className="iot-kpi-detail">{detalle}</p>}
    </article>
  );
}
