const ETIQUETAS = {
  en_linea: 'En línea',
  sin_ping: 'Sin ping',
  inactivo: 'Inactivo',
  nunca_reporto: 'Nunca reportó',
};

export default function EstadoBadge({ estado }) {
  return (
    <span className={`iot-badge iot-badge--${estado || 'desconocido'}`}>
      {ETIQUETAS[estado] || estado || 'Desconocido'}
    </span>
  );
}
