import { useEffect, useState } from 'react';

export default function ApiKeyModal({ abierto, apiKey, nombre, onCerrar }) {
  const [copiada, setCopiada] = useState(false);

  useEffect(() => {
    if (abierto) setCopiada(false);
  }, [abierto, apiKey]);

  if (!abierto || !apiKey) return null;

  async function copiar() {
    try {
      await navigator.clipboard.writeText(apiKey);
      setCopiada(true);
    } catch {
      setCopiada(false);
    }
  }

  return (
    <div
      className="iot-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="API key del dispositivo"
      onClick={onCerrar}
    >
      <div className="card iot-modal" onClick={(event) => event.stopPropagation()}>
        <span className="admin-eyebrow">Dispositivo listo</span>
        <h2>Guarda esta API key</h2>
        <p>
          {nombre ? `Dispositivo: ${nombre}. ` : ''}
          Esta clave se muestra una sola vez. Si la pierdes, deberás rotarla.
        </p>
        <code className="iot-api-key">{apiKey}</code>
        <div className="iot-modal-actions">
          <button type="button" className="btn btn-secondary" onClick={copiar}>
            {copiada ? 'Copiada' : 'Copiar clave'}
          </button>
          <button type="button" className="btn btn-primary" onClick={onCerrar}>
            Ya la guardé
          </button>
        </div>
        <p className="iot-warning">
          No la publiques en el repositorio ni en capturas. Úsala solo en el
          dispositivo y rótala si sospechas que se filtró.
        </p>
      </div>
    </div>
  );
}
