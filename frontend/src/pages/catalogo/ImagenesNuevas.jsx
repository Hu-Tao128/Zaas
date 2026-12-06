import { useEffect, useRef, useState } from 'react';
import { AlertaError } from '../../components/catalogo/CatalogoUI';

const MAX_IMAGENES = 8;
const MAX_MB = 5;

export default function ImagenesNuevas({ archivos, onChange, deshabilitado }) {
  const inputRef = useRef(null);
  const [error, setError] = useState('');
  const [previews, setPreviews] = useState([]);

  useEffect(() => {
    const urls = archivos.map((a) => URL.createObjectURL(a));
    setPreviews(urls);
    return () => urls.forEach((u) => URL.revokeObjectURL(u));
  }, [archivos]);

  function agregar(event) {
    const nuevos = Array.from(event.target.files);
    event.target.value = '';
    if (!nuevos.length) return;
    setError('');
    if (archivos.length + nuevos.length > MAX_IMAGENES) {
      setError(`Máximo ${MAX_IMAGENES} imágenes por proyecto.`);
      return;
    }
    if (nuevos.some((a) => !a.type.startsWith('image/') || a.size > MAX_MB * 1024 * 1024)) {
      setError(`Solo imágenes de hasta ${MAX_MB} MB.`);
      return;
    }
    onChange([...archivos, ...nuevos]);
  }

  const quitar = (i) => onChange(archivos.filter((_, n) => n !== i));
  const hacerPortada = (i) => onChange([archivos[i], ...archivos.filter((_, n) => n !== i)]);

  return (
    <section className="galeria-proyecto">
      <h3>Imágenes</h3>
      <AlertaError>{error}</AlertaError>

      <div className="galeria-grid">
        {previews.map((src, i) => (
          <figure key={src} className="galeria-item">
            <img src={src} alt="Vista previa" />
            {i === 0 && <span className="galeria-badge">Portada</span>}
            <figcaption>
              {i !== 0 && (
                <button type="button" className="btn btn-secondary" disabled={deshabilitado} onClick={() => hacerPortada(i)}>
                  Hacer portada
                </button>
              )}
              <button type="button" className="btn btn-secondary" disabled={deshabilitado} onClick={() => quitar(i)}>
                Quitar
              </button>
            </figcaption>
          </figure>
        ))}
      </div>

      {archivos.length < MAX_IMAGENES && (
        <>
          <input ref={inputRef} type="file" accept="image/*" multiple hidden onChange={agregar} />
          <button type="button" className="btn btn-secondary" disabled={deshabilitado} onClick={() => inputRef.current.click()}>
            Agregar imágenes
          </button>
        </>
      )}
      <p className="hint">Opcional. Hasta {MAX_IMAGENES} imágenes de {MAX_MB} MB; la primera es la portada.</p>
    </section>
  );
}
