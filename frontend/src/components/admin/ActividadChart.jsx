import { useEffect, useRef, useState } from 'react';

const fecha = new Intl.DateTimeFormat('es-MX', { day: 'numeric', month: 'short', timeZone: 'UTC' });
const mes = new Intl.DateTimeFormat('es-MX', { month: 'short', timeZone: 'UTC' });

export default function ActividadChart({ serie, anual }) {
  const canvasRef = useRef(null);
  const [seleccion, setSeleccion] = useState(null);
  const total = serie.reduce((suma, punto) => suma + punto.usuarios + punto.contratos, 0);
  const etiqueta = punto => (anual ? mes : fecha).format(new Date(punto.fecha + 'T00:00:00Z'));

  useEffect(() => {
    const canvas = canvasRef.current;
    function dibujar() {
      const width = canvas.clientWidth;
      const height = canvas.clientHeight;
      const escala = window.devicePixelRatio || 1;
      canvas.width = width * escala;
      canvas.height = height * escala;
      const ctx = canvas.getContext('2d');
      ctx.scale(escala, escala);
      const ancho = Math.max(1, width - 42);
      const alto = height - 32;
      const maximo = Math.max(4, Math.ceil(Math.max(...serie.flatMap(p => [p.usuarios, p.contratos])) / 4) * 4);
      ctx.font = '11px Arial, sans-serif';
      ctx.textAlign = 'right';
      for (let i = 0; i <= 4; i++) {
        const y = 16 + alto * i / 4;
        ctx.strokeStyle = '#eceef0';
        ctx.beginPath();
        ctx.moveTo(30, y);
        ctx.lineTo(width - 12, y);
        ctx.stroke();
        ctx.fillStyle = '#777';
        ctx.fillText(String(maximo * (4 - i) / 4), 22, y + 4);
      }
      for (const clave of ['contratos', 'usuarios']) {
        const puntos = serie.map((punto, i) => ({
          x: 30 + ancho * i / Math.max(1, serie.length - 1),
          y: 16 + alto * (1 - punto[clave] / maximo),
        }));
        const degradado = ctx.createLinearGradient(0, 16, 0, height - 16);
        degradado.addColorStop(0, clave === 'usuarios' ? '#dc262665' : '#737b8345');
        degradado.addColorStop(1, clave === 'usuarios' ? '#dc262604' : '#737b8304');
        ctx.beginPath();
        puntos.forEach((p, i) => { if (i === 0) ctx.moveTo(p.x, p.y); else ctx.lineTo(p.x, p.y); });
        ctx.lineTo(puntos[puntos.length - 1].x, height - 16);
        ctx.lineTo(puntos[0].x, height - 16);
        ctx.closePath();
        ctx.fillStyle = degradado;
        ctx.fill();
        ctx.beginPath();
        puntos.forEach((p, i) => { if (i === 0) ctx.moveTo(p.x, p.y); else ctx.lineTo(p.x, p.y); });
        ctx.strokeStyle = clave === 'usuarios' ? '#dc2626' : '#737b83';
        ctx.lineWidth = 2.5;
        ctx.stroke();
      }
    }
    const observer = new ResizeObserver(dibujar);
    observer.observe(canvas);
    dibujar();
    return () => observer.disconnect();
  }, [serie]);

  return <>
    <div className="dashboard-plot">
      <canvas ref={canvasRef} role="img" aria-label="Usuarios registrados y contratos creados. Datos disponibles en la tabla."
        onPointerLeave={() => setSeleccion(null)}
        onPointerMove={event => {
          const rect = event.currentTarget.getBoundingClientRect();
          const indice = Math.round((event.clientX - rect.left - 30) / Math.max(1, rect.width - 42) * (serie.length - 1));
          setSeleccion(serie[Math.max(0, Math.min(serie.length - 1, indice))]);
        }} />
      {!total && <p className="dashboard-plot-empty">Sin registros durante este periodo.</p>}
      {seleccion && <div className="dashboard-chart-tooltip" role="status">
        <strong>{etiqueta(seleccion)}</strong>
        <span>{seleccion.usuarios} usuarios · {seleccion.contratos} contratos</span>
      </div>}
    </div>
    <div className="dashboard-chart-labels" aria-hidden="true">{serie.map((punto, i) =>
      (i === 0 || i === serie.length - 1 || i % Math.ceil(serie.length / 6) === 0) &&
        <span key={punto.fecha} style={{ left: `${i / Math.max(1, serie.length - 1) * 100}%` }}>{etiqueta(punto)}</span>)}</div>
    <details className="dashboard-chart-data">
      <summary>Ver datos de la gráfica</summary>
      <div className="catalogo-table-wrapper"><table>
        <caption>Registros por periodo</caption>
        <thead><tr><th scope="col">Fecha</th><th scope="col">Usuarios</th><th scope="col">Contratos</th></tr></thead>
        <tbody>{serie.map(p => <tr key={p.fecha}><th scope="row">{p.fecha}</th><td>{p.usuarios}</td><td>{p.contratos}</td></tr>)}</tbody>
      </table></div>
    </details>
  </>;
}
