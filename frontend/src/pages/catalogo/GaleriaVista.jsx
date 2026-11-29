import { useState } from 'react';
import { grande, miniatura } from '../../services/cloudinary';

export default function GaleriaVista({ imagenes }) {
  const [actual, setActual] = useState(0);
  if (!imagenes?.length) return null;

  // La portada va primero.
  const ordenadas = [...imagenes].sort((a, b) => Number(b.es_portada) - Number(a.es_portada));
  const principal = ordenadas[actual] ?? ordenadas[0];

  return (
    <div className="galeria-vista">
      <a href={principal.url} target="_blank" rel="noopener noreferrer" className="galeria-principal">
        <img src={grande(principal.url)} alt="Imagen del proyecto" />
      </a>
      {ordenadas.length > 1 && (
        <div className="galeria-miniaturas">
          {ordenadas.map((img, i) => (
            <button
              key={img.id}
              type="button"
              className={`galeria-mini ${i === actual ? 'galeria-mini-activa' : ''}`}
              aria-label={`Ver imagen ${i + 1}`}
              aria-pressed={i === actual}
              onClick={() => setActual(i)}
            >
              <img src={miniatura(img.url, 120, 80)} alt="" loading="lazy" />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
