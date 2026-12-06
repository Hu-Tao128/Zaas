import { useState } from 'react';
import { Link, Navigate, useParams } from 'react-router-dom';
import ConfirmDialog from '../../components/ConfirmDialog';
import Navbar from '../../components/Navbar';
import ApiKeyModal from '../../components/iot/ApiKeyModal';
import EstadoBadge from '../../components/iot/EstadoBadge';
import { Cargando } from '../../components/catalogo/CatalogoUI';
import { useAuth } from '../../context/AuthContext';
import { useIotResource } from '../../hooks/useIotResource';
import { guardarIot } from '../../services/iotApi';
import { formatearFecha, formatearNumero } from './iotUtils';
import './iot.css';
import '../catalogo/catalogo.css';
import '../admin.css';

export default function DispositivoDetallePage() {
  const { id } = useParams();
  const { usuario } = useAuth();
  const { result, loading, error, status, reload } = useIotResource(`/dispositivos/${id}`);
  const [confirmacion, setConfirmacion] = useState(null);
  const [clave, setClave] = useState(null);
  const [procesando, setProcesando] = useState(false);
  const [mensaje, setMensaje] = useState('');
  const [fallo, setFallo] = useState('');

  if (status === 401) return <Navigate to="/login" replace />;
  if (status === 403 || (usuario && usuario.tipo_usuario !== 'admin')) {
    return <Navigate to="/" replace />;
  }

  const dispositivo = result?.data?.dispositivo;
  const registros = result?.data?.telemetria?.registros || [];

  async function ejecutar() {
    if (!confirmacion) return;
    setProcesando(true);
    setFallo('');
    setMensaje('');
    try {
      if (confirmacion === 'rotar') {
        const respuesta = await guardarIot(`/dispositivos/${id}/rotar-clave`);
        setClave({ apiKey: respuesta.data.api_key, nombre: dispositivo.nombre });
        setMensaje('Clave rotada. La anterior ya no funciona.');
      } else {
        const activo = !dispositivo.activo;
        await guardarIot(`/dispositivos/${id}`, { activo }, 'PATCH');
        setMensaje(`Dispositivo ${activo ? 'activado' : 'desactivado'}.`);
      }
      setConfirmacion(null);
      reload();
    } catch (err) {
      setFallo(err.message);
    } finally {
      setProcesando(false);
    }
  }

  return (
    <div className="catalogo-app admin-app iot-app">
      <Navbar usuario={usuario} />
      <main className="catalogo-container iot-container" id="contenido-principal">
        <p className="iot-breadcrumb"><Link to="/admin/iot?tab=dispositivos">← Volver a dispositivos</Link></p>
        {loading && <Cargando />}
        {error && <div className="alert alert-danger" role="alert">{error}</div>}
        {dispositivo && (
          <>
            <header className="iot-heading">
              <div>
                <span className="admin-eyebrow">Dispositivo #{dispositivo.id_dispositivo}</span>
                <h1>{dispositivo.nombre}</h1>
                <p>{dispositivo.modelo_hardware} · <EstadoBadge estado={dispositivo.estado} /></p>
              </div>
              <div className="iot-heading-actions">
                <button type="button" className="btn btn-secondary" onClick={() => setConfirmacion('rotar')}>
                  Rotar clave
                </button>
                <button type="button" className="btn btn-primary" onClick={() => setConfirmacion('estado')}>
                  {dispositivo.activo ? 'Desactivar' : 'Activar'}
                </button>
              </div>
            </header>

            {fallo && <div className="alert alert-danger" role="alert">{fallo}</div>}
            {mensaje && <div className="alert alert-success" role="status">{mensaje}</div>}

            <section className="iot-kpi-grid">
              <div className="card iot-kpi"><span className="iot-kpi-label">Estado</span><strong className="iot-kpi-value">{dispositivo.estado.replaceAll('_', ' ')}</strong></div>
              <div className="card iot-kpi"><span className="iot-kpi-label">Último ping</span><strong className="iot-kpi-value iot-kpi-value--small">{formatearFecha(dispositivo.ultimo_ping)}</strong></div>
              <div className="card iot-kpi"><span className="iot-kpi-label">Registros</span><strong className="iot-kpi-value">{formatearNumero(dispositivo.total_registros)}</strong></div>
              <div className="card iot-kpi"><span className="iot-kpi-label">Registrado</span><strong className="iot-kpi-value iot-kpi-value--small">{formatearFecha(dispositivo.fecha_registro)}</strong></div>
            </section>

            <section className="card iot-panel">
              <div className="iot-panel-heading">
                <div>
                  <h2>Últimas lecturas</h2>
                  <p>Telemetría de los últimos 30 días, sin payload crudo.</p>
                </div>
                <button type="button" className="btn btn-secondary" onClick={reload}>Actualizar</button>
              </div>
              {registros.length ? (
                <div className="catalogo-table-wrapper">
                  <table>
                    <thead>
                      <tr>
                        <th scope="col">Fecha</th>
                        <th scope="col">Módulo</th>
                        <th scope="col">Tipo</th>
                        <th scope="col">Latencia</th>
                        <th scope="col">Memoria</th>
                        <th scope="col">Anomalía</th>
                        <th scope="col">Resumen</th>
                      </tr>
                    </thead>
                    <tbody>
                      {registros.map((registro) => (
                        <tr key={registro.id_registro}>
                          <td>{formatearFecha(registro.fecha_captura)}</td>
                          <td>{registro.modulo_evaluado || 'general'}</td>
                          <td>{registro.tipo_evento}</td>
                          <td>{registro.latencia_ms} ms</td>
                          <td>{registro.memoria_libre_kb} KB</td>
                          <td>{registro.anomalia_detectada ? 'Sí' : 'No'}</td>
                          <td>{registro.resumen_agente || '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : <p className="iot-empty">Este dispositivo aún no ha reportado telemetría.</p>}
            </section>
          </>
        )}
      </main>

      <ConfirmDialog
        abierto={Boolean(confirmacion)}
        titulo={confirmacion === 'rotar' ? 'Rotar API key' : 'Cambiar estado'}
        mensaje={
          confirmacion === 'rotar'
            ? 'La clave anterior dejará de funcionar inmediatamente. ¿Continuar?'
            : `¿${dispositivo?.activo ? 'Desactivar' : 'Activar'} este dispositivo?`
        }
        procesando={procesando}
        onConfirmar={ejecutar}
        onCancelar={() => setConfirmacion(null)}
      />
      <ApiKeyModal
        abierto={Boolean(clave)}
        apiKey={clave?.apiKey}
        nombre={clave?.nombre}
        onCerrar={() => setClave(null)}
      />
    </div>
  );
}
