import { useState } from 'react';
import { Link } from 'react-router-dom';
import ConfirmDialog from '../../components/ConfirmDialog';
import ApiKeyModal from '../../components/iot/ApiKeyModal';
import EstadoBadge from '../../components/iot/EstadoBadge';
import { useIotResource } from '../../hooks/useIotResource';
import { guardarIot } from '../../services/iotApi';
import { formatearFecha, formatearNumero } from './iotUtils';

export default function IotDispositivos() {
  const { result, loading, error, reload } = useIotResource('/dispositivos');
  const [nombre, setNombre] = useState('');
  const [modelo, setModelo] = useState('ESP32-S3');
  const [creando, setCreando] = useState(false);
  const [mensaje, setMensaje] = useState('');
  const [fallo, setFallo] = useState('');
  const [clave, setClave] = useState(null);
  const [confirmacion, setConfirmacion] = useState(null);
  const [procesando, setProcesando] = useState(false);

  async function crear(event) {
    event.preventDefault();
    setCreando(true);
    setFallo('');
    setMensaje('');
    try {
      const respuesta = await guardarIot('/dispositivos', {
        nombre,
        modelo_hardware: modelo,
      });
      setClave({
        apiKey: respuesta.data.api_key,
        nombre: respuesta.data.dispositivo.nombre,
      });
      setNombre('');
      setModelo('ESP32-S3');
      reload();
    } catch (err) {
      setFallo(err.message);
    } finally {
      setCreando(false);
    }
  }

  async function ejecutarConfirmacion() {
    if (!confirmacion) return;
    setProcesando(true);
    setFallo('');
    setMensaje('');
    try {
      const { tipo, dispositivo } = confirmacion;
      if (tipo === 'rotar') {
        const respuesta = await guardarIot(
          `/dispositivos/${dispositivo.id_dispositivo}/rotar-clave`,
        );
        setClave({
          apiKey: respuesta.data.api_key,
          nombre: dispositivo.nombre,
        });
        setMensaje(`Clave rotada para ${dispositivo.nombre}.`);
      } else {
        await guardarIot(
          `/dispositivos/${dispositivo.id_dispositivo}`,
          { activo: !dispositivo.activo },
          'PATCH',
        );
        setMensaje(
          `${dispositivo.nombre} ${dispositivo.activo ? 'desactivado' : 'activado'}.`,
        );
      }
      setConfirmacion(null);
      reload();
    } catch (err) {
      setFallo(err.message);
    } finally {
      setProcesando(false);
    }
  }

  const dispositivos = result?.dispositivos || [];
  const resumen = result?.resumen;

  return (
    <div className="iot-stack">
      <section className="card iot-panel">
        <div className="iot-panel-heading">
          <div>
            <h2>Registrar dispositivo</h2>
            <p>La API key se muestra una sola vez.</p>
          </div>
        </div>
        <form className="iot-form" onSubmit={crear}>
          <label>
            Nombre
            <input
              value={nombre}
              onChange={(event) => setNombre(event.target.value)}
              placeholder="ESP-Claw laboratorio"
              maxLength={100}
              required
            />
          </label>
          <label>
            Modelo
            <input
              value={modelo}
              onChange={(event) => setModelo(event.target.value)}
              maxLength={50}
            />
          </label>
          <button type="submit" className="btn btn-primary" disabled={creando}>
            {creando ? 'Registrando…' : 'Registrar dispositivo'}
          </button>
        </form>
        {fallo && <div className="alert alert-danger" role="alert">{fallo}</div>}
        {mensaje && <div className="alert alert-success" role="status">{mensaje}</div>}
      </section>

      <section className="card iot-panel">
        <div className="iot-panel-heading">
          <div>
            <h2>Dispositivos</h2>
            <p>
              {resumen
                ? `${resumen.total} totales · ${resumen.en_linea} en línea · ${resumen.sin_ping} sin ping`
                : 'Cargando…'}
            </p>
          </div>
          <button type="button" className="btn btn-secondary" onClick={reload} disabled={loading}>
            Actualizar
          </button>
        </div>
        {error && <div className="alert alert-danger" role="alert">{error}</div>}
        {!loading && !dispositivos.length && <p className="iot-empty">No hay dispositivos registrados.</p>}
        {dispositivos.length > 0 && (
          <div className="catalogo-table-wrapper">
            <table>
              <thead>
                <tr>
                  <th scope="col">ID</th>
                  <th scope="col">Nombre</th>
                  <th scope="col">Modelo</th>
                  <th scope="col">Estado</th>
                  <th scope="col">Último ping</th>
                  <th scope="col">Registros</th>
                  <th scope="col">Acciones</th>
                </tr>
              </thead>
              <tbody>
                {dispositivos.map((dispositivo) => (
                  <tr key={dispositivo.id_dispositivo}>
                    <td>#{dispositivo.id_dispositivo}</td>
                    <td>
                      <Link to={`/admin/iot/dispositivos/${dispositivo.id_dispositivo}`}>
                        {dispositivo.nombre}
                      </Link>
                    </td>
                    <td>{dispositivo.modelo_hardware}</td>
                    <td><EstadoBadge estado={dispositivo.estado} /></td>
                    <td>{formatearFecha(dispositivo.ultimo_ping)}</td>
                    <td>{formatearNumero(dispositivo.total_registros)}</td>
                    <td>
                      <div className="iot-actions">
                        <button
                          type="button"
                          className="btn btn-secondary iot-btn-small"
                          onClick={() => setConfirmacion({ tipo: 'rotar', dispositivo })}
                        >
                          Rotar clave
                        </button>
                        <button
                          type="button"
                          className={`btn iot-btn-small ${dispositivo.activo ? 'btn-secondary' : 'btn-primary'}`}
                          onClick={() => setConfirmacion({ tipo: 'estado', dispositivo })}
                        >
                          {dispositivo.activo ? 'Desactivar' : 'Activar'}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <ConfirmDialog
        abierto={Boolean(confirmacion)}
        titulo={confirmacion?.tipo === 'rotar' ? 'Rotar API key' : 'Cambiar estado'}
        mensaje={
          confirmacion?.tipo === 'rotar'
            ? `La clave anterior de ${confirmacion.dispositivo.nombre} dejará de funcionar inmediatamente. ¿Continuar?`
            : `¿${confirmacion?.dispositivo?.activo ? 'Desactivar' : 'Activar'} ${confirmacion?.dispositivo?.nombre}?`
        }
        textoConfirmar={confirmacion?.tipo === 'rotar' ? 'Rotar clave' : 'Confirmar'}
        procesando={procesando}
        onConfirmar={ejecutarConfirmacion}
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
