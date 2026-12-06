import { useEffect, useRef } from 'react';

const COLORES = ['#991b1b', '#374151', '#b45309', '#0369a1'];

function numero(valor) {
  return Number.isFinite(Number(valor)) ? Number(valor) : 0;
}

export default function SerieChart({ series = [], alto = 240, titulo = 'Serie' }) {
  const canvasRef = useRef(null);
  const puntos = series[0]?.puntos || [];

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !series.length) return undefined;

    function dibujar() {
      const ancho = canvas.clientWidth;
      const altura = canvas.clientHeight;
      if (!ancho || !altura) return;
      const escala = window.devicePixelRatio || 1;
      canvas.width = ancho * escala;
      canvas.height = altura * escala;
      const ctx = canvas.getContext('2d');
      ctx.setTransform(escala, 0, 0, escala, 0, 0);
      ctx.clearRect(0, 0, ancho, altura);

      const margenIzq = 42;
      const margenDer = 12;
      const margenSup = 14;
      const margenInf = 30;
      const anchoUtil = Math.max(1, ancho - margenIzq - margenDer);
      const altoUtil = Math.max(1, altura - margenSup - margenInf);
      const maximo = Math.max(
        1,
        ...series.flatMap((serie) => serie.puntos.map((punto) => numero(punto.y))),
      );
      const escalaY = altoUtil / maximo;
      ctx.font = '11px Arial, sans-serif';

      for (let i = 0; i <= 4; i += 1) {
        const y = margenSup + (altoUtil * i) / 4;
        ctx.strokeStyle = '#eceef0';
        ctx.beginPath();
        ctx.moveTo(margenIzq, y);
        ctx.lineTo(ancho - margenDer, y);
        ctx.stroke();
        ctx.fillStyle = '#777';
        ctx.textAlign = 'right';
        ctx.fillText(
          String(Math.round((maximo * (4 - i)) / 4)),
          margenIzq - 7,
          y + 4,
        );
      }

      series.forEach((serie, indice) => {
        const color = COLORES[indice % COLORES.length];
        const datos = serie.puntos || [];
        if (!datos.length) return;
        const coordenadas = datos.map((punto, posicion) => ({
          x: margenIzq + (anchoUtil * posicion) / Math.max(1, datos.length - 1),
          y: margenSup + altoUtil - numero(punto.y) * escalaY,
        }));
        ctx.beginPath();
        coordenadas.forEach((punto, posicion) => {
          if (posicion === 0) ctx.moveTo(punto.x, punto.y);
          else ctx.lineTo(punto.x, punto.y);
        });
        ctx.strokeStyle = color;
        ctx.lineWidth = 2.4;
        ctx.stroke();

        if (datos.length <= 31) {
          ctx.fillStyle = color;
          coordenadas.forEach((punto) => {
            ctx.beginPath();
            ctx.arc(punto.x, punto.y, 2.4, 0, Math.PI * 2);
            ctx.fill();
          });
        }
      });

      const etiquetas = [0, Math.floor((puntos.length - 1) / 2), puntos.length - 1]
        .filter((indice, posicion, lista) => indice >= 0 && lista.indexOf(indice) === posicion);
      ctx.fillStyle = '#777';
      ctx.textAlign = 'center';
      etiquetas.forEach((indice) => {
        const punto = puntos[indice];
        if (!punto) return;
        const x = margenIzq + (anchoUtil * indice) / Math.max(1, puntos.length - 1);
        ctx.fillText(String(punto.x).slice(5), x, altura - 8);
      });
    }

    const observer = new ResizeObserver(dibujar);
    observer.observe(canvas);
    dibujar();
    return () => observer.disconnect();
  }, [series, puntos]);

  if (!series.length || !puntos.length) {
    return <p className="iot-empty">Sin datos para graficar en este periodo.</p>;
  }

  return (
    <div className="iot-chart">
      <div className="iot-chart-plot" style={{ height: alto }}>
        <canvas
          ref={canvasRef}
          role="img"
          aria-label={`${titulo}. Datos disponibles en la tabla siguiente.`}
        />
      </div>
      <div className="iot-chart-legend" aria-hidden="true">
        {series.map((serie, indice) => (
          <span key={serie.nombre}>
            <i style={{ background: COLORES[indice % COLORES.length] }} />
            {serie.nombre}
          </span>
        ))}
      </div>
      <details className="iot-chart-data">
        <summary>Ver datos de la gráfica</summary>
        <div className="catalogo-table-wrapper">
          <table>
            <caption>{titulo}</caption>
            <thead>
              <tr>
                <th scope="col">Fecha</th>
                {series.map((serie) => (
                  <th scope="col" key={serie.nombre}>{serie.nombre}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {puntos.map((punto, indice) => (
                <tr key={`${punto.x}-${indice}`}>
                  <th scope="row">{punto.x}</th>
                  {series.map((serie) => (
                    <td key={serie.nombre}>{serie.puntos[indice]?.y ?? 0}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}
