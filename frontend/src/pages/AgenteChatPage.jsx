import { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import VisualizacionMensaje from '../components/iot/VisualizacionMensaje';
import { useCatalogo } from '../context/CatalogoContext';
import { confirmarEtl, enviarMensaje } from '../services/agenteApi';
import './agente.css';

const ACCIONES_RAPIDAS = [
  { id: 'estado', etiqueta: 'Estado del ECBD', texto: '¿Cuál es el estado del ECBD?' },
  { id: 'plataforma', etiqueta: 'Plataforma', texto: '¿Cómo va la plataforma?' },
  { id: 'marketplace', etiqueta: 'Salud del marketplace', texto: '¿Cuál es la salud financiera del marketplace?' },
  { id: 'riesgo', etiqueta: 'Contratos en riesgo', texto: '¿Qué contratos están en riesgo?' },
  { id: 'dataset-contratos', etiqueta: 'Dataset contratos', texto: 'Genera un dataset de contratos en riesgo' },
  { id: 'tendencia', etiqueta: 'Latencia 7 días', texto: 'Muéstrame la tendencia de latencia de los últimos 7 días' },
  { id: 'dispositivos', etiqueta: 'Dispositivos sin ping', texto: '¿Qué dispositivos están sin ping?' },
  { id: 'anomalias', etiqueta: 'Anomalías', texto: '¿Qué anomalías hay esta semana?' },
  { id: 'hallazgos', etiqueta: '¿Qué descubriste?', texto: '¿Qué descubriste en los últimos 30 días?' },
  { id: 'calidad', etiqueta: 'Calidad de datos', texto: '¿Qué tan confiables son los datos?' },
  { id: 'evaluacion', etiqueta: 'Evaluar detector', texto: 'Evalúa el detector' },
  { id: 'glosario', etiqueta: 'Explícame latencia', texto: 'Explícame la latencia promedio' },
  { id: 'etl', etiqueta: 'Ejecutar ETL', texto: 'Ejecuta el ETL', soloAdmin: true },
  { id: 'dataset', etiqueta: 'Dataset (50)', texto: 'Genera un dataset de 50 registros' },
];

const MENSAJE_INICIAL = {
  rol: 'agente',
  texto:
    'Hola, soy el copiloto analítico del ECBD de Zaas. Puedo consultar la ' +
    'telemetría del ESP32-S3 y la salud financiera y operativa del marketplace: ' +
    'Escrow, disputas, contratos en riesgo, demanda de tecnologías, calidad de ' +
    'datos, ETL y exportación de datasets. ¿Qué necesitas?',
  accion: null,
};

function etiquetaAccion(accion) {
  switch (accion) {
    case 'kpis_ecbd':
      return 'Estado del ECBD';
    case 'resumen_plataforma':
      return 'Resumen de plataforma';
    case 'metricas_marketplace':
      return 'Salud del marketplace';
    case 'riesgo_contratos':
      return 'Riesgo de contratos';
    case 'dataset_negocio':
      return 'Dataset de negocio';
    case 'tendencia_latencia':
      return 'Tendencia de latencia';
    case 'anomalias_recientes':
      return 'Anomalías';
    case 'estado_dispositivos':
      return 'Dispositivos';
    case 'comparar_periodos':
      return 'Comparación';
    case 'explicar_metrica':
      return 'Glosario';
    case 'consultar_telemetria':
      return 'Telemetría';
    case 'hallazgos_ecbd':
      return 'Hallazgos';
    case 'calidad_datos':
      return 'Calidad de datos';
    case 'detectar_anomalias':
      return 'Detección robusta';
    case 'evaluar_detector':
      return 'Evaluación del detector';
    case 'dataset':
      return 'Dataset';
    case 'etl_confirmacion':
      return 'Confirmar ETL';
    case 'etl':
      return 'ETL ejecutado';
    case 'denegado':
      return 'Permiso insuficiente';
    case 'ayuda':
      return 'Ayuda';
    default:
      return null;
  }
}

export default function AgenteChatPage() {
  const { usuario } = useCatalogo();
  const esAdmin = usuario?.tipo_usuario === 'admin';
  const [mensajes, setMensajes] = useState([MENSAJE_INICIAL]);
  const [borrador, setBorrador] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [confirmando, setConfirmando] = useState(false);
  const [usadas, setUsadas] = useState([]);
  const finRef = useRef(null);

  useEffect(() => {
    finRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [mensajes, enviando, confirmando]);

  const enviar = useCallback(
    async (texto) => {
      const limpio = texto.trim();
      if (!limpio || enviando) return;

      setMensajes((actuales) => [...actuales, { rol: 'usuario', texto: limpio }]);
      setBorrador('');
      setEnviando(true);

      try {
        const resultado = await enviarMensaje(limpio);
        setMensajes((actuales) => [
          ...actuales,
          {
            rol: 'agente',
            texto: resultado.respuesta,
            accion: resultado.accion,
            datos: resultado.datos,
          },
        ]);
      } catch (error) {
        setMensajes((actuales) => [
          ...actuales,
          {
            rol: 'agente',
            texto:
              error?.status === 401
                ? 'Tu sesión expiró. Vuelve a iniciar sesión para hablar con el agente.'
                : error?.message || 'No pude completar la acción. Inténtalo de nuevo.',
            accion: 'error',
            error: true,
          },
        ]);
      } finally {
        setEnviando(false);
      }
    },
    [enviando],
  );

  async function manejarConfirmacion(mensaje) {
    const confirmacion = mensaje.datos?.confirmacion;
    if (!confirmacion?.id || confirmando || usadas.includes(confirmacion.id)) return;
    setConfirmando(true);
    try {
      const resultado = await confirmarEtl(confirmacion.id);
      setUsadas((actuales) => [...actuales, confirmacion.id]);
      setMensajes((actuales) => [
        ...actuales,
        {
          rol: 'agente',
          texto: resultado.respuesta,
          accion: resultado.accion,
          datos: resultado.datos,
        },
      ]);
    } catch (error) {
      setMensajes((actuales) => [
        ...actuales,
        {
          rol: 'agente',
          texto: error?.message || 'No pude confirmar el ETL.',
          accion: 'error',
          error: true,
        },
      ]);
    } finally {
      setConfirmando(false);
    }
  }

  function manejarEnvio(event) {
    event.preventDefault();
    enviar(borrador);
  }

  function manejarTecla(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      enviar(borrador);
    }
  }

  return (
    <section className="agente-page" aria-labelledby="agente-titulo">
      <header className="agente-encabezado">
        <div>
          <span className="agente-eyebrow">Asistente del sistema</span>
          <h1 id="agente-titulo">Agente ECBD</h1>
          <p className="agente-descripcion">
            Consulta la telemetría del ECBD y la salud financiera y operativa del
            marketplace (Escrow, disputas, contratos y demanda tecnológica), revisa
            dispositivos y ejecuta acciones administrativas con confirmación. El
            agente es determinista, no usa un LLM y reutiliza la capa analítica.
          </p>
        </div>
        <span className={`agente-rol ${esAdmin ? 'agente-rol--admin' : ''}`}>
          {esAdmin ? 'Administrador' : 'Usuario'}
        </span>
      </header>

      <div className="agente-chat card">
        <div className="agente-mensajes" role="log" aria-live="polite" aria-label="Conversación con el agente">
          {mensajes.map((mensaje, indice) => {
            const confirmacion = mensaje.datos?.confirmacion;
            const yaUsada = confirmacion?.id && usadas.includes(confirmacion.id);
            return (
              <article
                key={`${mensaje.rol}-${indice}`}
                className={`agente-mensaje agente-mensaje--${mensaje.rol} ${
                  mensaje.error ? 'agente-mensaje--error' : ''
                }`}
              >
                <div className="agente-burbuja">
                  {mensaje.rol === 'agente' && etiquetaAccion(mensaje.accion) && (
                    <span className="agente-accion">{etiquetaAccion(mensaje.accion)}</span>
                  )}
                  <p className="agente-texto">{mensaje.texto}</p>

                  <VisualizacionMensaje visualizaciones={mensaje.datos?.visualizaciones} />

                  {mensaje.datos?.enlaces?.length > 0 && (
                    <div className="agente-enlaces">
                      {mensaje.datos.enlaces.map((enlace) => (
                        <Link key={enlace.to} to={enlace.to}>{enlace.etiqueta} →</Link>
                      ))}
                    </div>
                  )}

                  {mensaje.accion === 'etl_confirmacion' && confirmacion && (
                    <div className="agente-confirmacion">
                      <p>
                        Se procesarán <strong>{confirmacion.total_procesados ?? confirmacion.pendientes}</strong> registros.
                      </p>
                      <button
                        type="button"
                        className="btn btn-primary"
                        disabled={confirmando || yaUsada}
                        onClick={() => manejarConfirmacion(mensaje)}
                      >
                        {yaUsada ? 'ETL confirmado' : confirmando ? 'Ejecutando…' : 'Confirmar ETL'}
                      </button>
                    </div>
                  )}
                </div>
              </article>
            );
          })}

          {enviando && (
            <div className="agente-mensaje agente-mensaje--agente">
              <div className="agente-burbuja agente-typing" role="status">
                <span className="agente-punto" />
                <span className="agente-punto" />
                <span className="agente-punto" />
                <span className="agente-typing-texto">El agente está analizando…</span>
              </div>
            </div>
          )}
          <div ref={finRef} />
        </div>

        <div className="agente-sugerencias" aria-label="Acciones rápidas">
          {ACCIONES_RAPIDAS.map((accion) => {
            const bloqueada = accion.soloAdmin && !esAdmin;
            return (
              <button
                key={accion.id}
                type="button"
                className="agente-chip"
                onClick={() => enviar(accion.texto)}
                disabled={enviando || bloqueada}
                title={bloqueada ? 'Solo disponible para administradores' : undefined}
              >
                {accion.etiqueta}
              </button>
            );
          })}
        </div>

        <form className="agente-form" onSubmit={manejarEnvio}>
          <label className="agente-label" htmlFor="agente-input">
            Escribe tu mensaje
          </label>
          <div className="agente-form-fila">
            <textarea
              id="agente-input"
              className="agente-input"
              value={borrador}
              onChange={(event) => setBorrador(event.target.value)}
              onKeyDown={manejarTecla}
              placeholder="Ej. Muéstrame la latencia de los últimos 7 días"
              rows={2}
              maxLength={500}
              disabled={enviando}
            />
            <button
              type="submit"
              className="btn btn-primary agente-enviar"
              disabled={enviando || !borrador.trim()}
            >
              {enviando ? 'Enviando…' : 'Enviar'}
            </button>
          </div>
          <p className="agente-ayuda-texto">
            Enter para enviar · Shift + Enter para salto de línea
          </p>
        </form>
      </div>
    </section>
  );
}
