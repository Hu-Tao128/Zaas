const fecha = new Intl.DateTimeFormat('es-MX', {
  dateStyle: 'medium',
  timeStyle: 'short',
});

export function formatearFecha(valor) {
  if (!valor) return '—';
  const fechaValor = new Date(valor);
  return Number.isNaN(fechaValor.getTime()) ? '—' : fecha.format(fechaValor);
}

export function formatearNumero(valor) {
  return Number(valor || 0).toLocaleString('es-MX');
}

export function estadoLegible(valor) {
  return (valor || 'desconocido').replaceAll('_', ' ');
}

export function construirQuery({ periodo, desde, hasta, modulo, id_dispositivo, limite, offset, solo_anomalias } = {}) {
  const params = new URLSearchParams();
  if (periodo) params.set('periodo', periodo);
  if (desde) params.set('desde', desde);
  if (hasta) params.set('hasta', hasta);
  if (modulo) params.set('modulo', modulo);
  if (id_dispositivo) params.set('id_dispositivo', id_dispositivo);
  if (limite) params.set('limite', limite);
  if (offset) params.set('offset', offset);
  if (solo_anomalias) params.set('solo_anomalias', 'true');
  return params.toString();
}
