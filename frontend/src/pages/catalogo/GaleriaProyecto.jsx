import { useRef, useState } from 'react';
import { catalogoApi } from '../../services/catalogoApi';
import { subirImagen, miniatura } from '../../services/cloudinary';
import { AlertaError } from '../../components/catalogo/CatalogoUI';

const MAX_IMAGENES = 8;
const MAX_MB = 5;

export default function GaleriaProyecto({ proyectoId, inicial }) {
  const [imagenes, setImagenes] = useState(inicial || []);
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState('');
  const inputRef = useRef(null);

  async function alElegir(event) {
    const archivos = Array.from(event.target.files);
    event.target.value = '';
    if (!archivos.length) return;
    setError('');

    if (imagenes.length + archivos.length > MAX_IMAGENES) {
      setError(`Máximo ${MAX_IMAGENES} imágenes por proyecto.`);
      return;
    }
    if (archivos.some((a) => !a.type.startsWith('image/') || a.size > MAX_MB * 1024 * 1024)) {
      setError(`Solo imágenes de hasta ${MAX_MB} MB.`);
      return;
    }

    setOcupado(true);
    try {
      const subidas = await Promise.all(archivos.map(subirImagen));
      const respuesta = await catalogoApi.agregarImagenes(proyectoId, subidas);
      setImagenes(respuesta.proyecto.imagenes);
    } catch (err) {
      setError(err.message);
    } finally {
      setOcupado(false);
    }
  }

  async function ejecutar(accion) {
    setError('');
    setOcupado(true);
    try {
      const respuesta = await accion();
      setImagenes(respuesta.proyecto.imagenes);
    } catch (err) {
      setError(err.message);
    } finally {
      setOcupado(false);
    }
  }

  return (
    <section className="galeria-proyecto">
      <h3>Galería</h3>
      <AlertaError>{error}</AlertaError>

      <div className="galeria-grid">
        {imagenes.map((img) => (
          <figure key={img.id} className="galeria-item">
            <img src={miniatura(img.url)} alt="Imagen del proyecto" loading="lazy" />
            {img.es_portada && <span className="galeria-badge">Portada</span>}
            <figcaption>
              {!img.es_portada && (
                <button
                  type="button"
                  className="btn btn-secondary"
                  disabled={ocupado}
                  onClick={() => ejecutar(() => catalogoApi.marcarPortada(proyectoId, img.id))}
                >
                  Hacer portada
                </button>
              )}
              <button
                type="button"
                className="btn btn-secondary"
                disabled={ocupado}
                onClick={() => ejecutar(() => catalogoApi.eliminarImagen(proyectoId, img.id))}
              >
                Eliminar
              </button>
            </figcaption>
          </figure>
        ))}
      </div>

      {imagenes.length < MAX_IMAGENES && (
        <>
          <input
            ref={inputRef}
            type="file"
            accept="image/*"
            multiple
            hidden
            onChange={alElegir}
          />
          <button
            type="button"
            className="btn btn-primary"
            disabled={ocupado}
            onClick={() => inputRef.current.click()}
          >
            {ocupado ? 'Procesando...' : 'Agregar imágenes'}
          </button>
        </>
      )}
      <p className="hint">Hasta {MAX_IMAGENES} imágenes de {MAX_MB} MB. Los cambios se guardan al instante.</p>
    </section>
  );
}
