import { useState } from 'react';
import ConfirmDialog from '../../components/ConfirmDialog';
import { useIotResource } from '../../hooks/useIotResource';
import { descargarIot, guardarIot } from '../../services/iotApi';
import { construirQuery, formatearFecha } from './iotUtils';

export default function IotDataset({ filtros }) {
  const query = construirQuery({ ...filtros, limite: 100 });
  const queryDescarga = construirQuery({ ...filtros, limite: 5000 });
  const { result, loading, error, reload } = useIotResource(`/ecbd/dataset?${query}`);
  const [confirmacion, setConfirmacion] = useState(null);
  const [procesando, setProcesando] = useState(false);
  const [mensaje, setMensaje] = useState('');
  const [fallo, setFallo] = useState('');
  const registros = result?.data?.registros || [];

  async function prepararEtl() {
    setFallo('');
    setMensaje('');
    try {
      const respuesta = await guardarIot('/ecbd/etl', { dry_run: true });
      setConfirmacion(respuesta.data);
    } catch (err) {
      setFallo(err.message);
    }
  }

  async function ejecutarEtl() {
    setProcesando(true);
    setFallo('');
    try {
      const respuesta = await guardarIot('/ecbd/etl', { confirmar: true });
      setMensaje(
        `ETL ejecutado: ${respuesta.data.saneados} saneados, ` +
        `${respuesta.data.descartados} descartados.`,
      );
      setConfirmacion(null);
      reload();
    } catch (err) {
      setFallo(err.message);
    } finally {
      setProcesando(false);
    }
  }

  async function descargar() {
    setFallo('');
    try {
      await descargarIot(`/ecbd/dataset.csv?${queryDescarga}`, 'zaas-ecbd.csv');
    } catch (err) {
      setFallo(err.message);
    }
  }

  return (
    <div className="iot-stack">
      <section className="card iot-panel">
        <div className="iot-panel-heading">
          <div>
            <h2>Dataset limpio</h2>
            <p>Registros procesados por el ETL. No incluye payload crudo.</p>
          </div>
          <div className="iot-inline-actions">
            <button type="button" className="btn btn-secondary" onClick={descargar}>
              Descargar CSV
            </button>
            <button type="button" className="btn btn-secondary" onClick={reload} disabled={loading}>
              Actualizar
            </button>
          </div>
        </div>
        {error && <div className="alert alert-danger" role="alert">{error}</div>}
        {!loading && !registros.length && (
          <p className="iot-empty">No hay registros procesados. Ejecuta primero el ETL.</p>
        )}
        {registros.length > 0 && (
          <div className="catalogo-table-wrapper">
            <table>
              <thead>
                <tr>
                  <th scope="col">ID</th>
                  <th scope="col">Módulo</th>
                  <th scope="col">Latencia</th>
                  <th scope="col">Memoria</th>
                  <th scope="col">Anomalía</th>
                  <th scope="col">Fecha</th>
                </tr>
              </thead>
              <tbody>
                {registros.map((registro) => (
                  <tr key={registro.id_registro}>
                    <td>#{registro.id_registro}</td>
                    <td>{registro.modulo_evaluado || 'general'}</td>
                    <td>{registro.latencia_ms} ms</td>
                    <td>{registro.memoria_libre_kb} KB</td>
                    <td>{registro.anomalia_detectada ? 'Sí' : 'No'}</td>
                    <td>{formatearFecha(registro.fecha_captura)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {result?.data?.truncado && <p className="iot-note">Vista previa limitada a 100 filas. Descarga el CSV para el resto.</p>}
      </section>

      <section className="card iot-panel">
        <div className="iot-panel-heading">
          <div>
            <h2>Pipeline ETL</h2>
            <p>Primero se simula; después se confirma la ejecución.</p>
          </div>
          <button type="button" className="btn btn-primary" onClick={prepararEtl}>
            Ejecutar ETL
          </button>
        </div>
        {fallo && <div className="alert alert-danger" role="alert">{fallo}</div>}
        {mensaje && <div className="alert alert-success" role="status">{mensaje}</div>}
      </section>

      <ConfirmDialog
        abierto={Boolean(confirmacion)}
        titulo="Confirmar ETL"
        mensaje={
          confirmacion
            ? `Se procesarán ${confirmacion.total_procesados} registros: ` +
              `${confirmacion.saneados} saneables y ${confirmacion.descartados} descartables. ` +
              'Esta acción marca los registros como procesados. ¿Continuar?'
            : ''
        }
        textoConfirmar="Ejecutar ETL"
        procesando={procesando}
        onConfirmar={ejecutarEtl}
        onCancelar={() => setConfirmacion(null)}
      />
    </div>
  );
}
