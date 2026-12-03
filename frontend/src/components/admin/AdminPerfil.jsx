import { useState } from 'react';
import { Link } from 'react-router-dom';
import { catalogoApi } from '../../services/catalogoApi';
import { formatFecha } from '../../pages/catalogo/catalogoUtils';
import './adminPerfil.css';

const campos = [
  ['nombres', 'Nombres', true],
  ['apellido_paterno', 'Apellido paterno', true],
  ['apellido_materno', 'Apellido materno', false],
];

export default function AdminPerfil({ usuario, perfil = {}, esPropio, onGuardado }) {
  const [editando, setEditando] = useState(false);
  const [datos, setDatos] = useState(() => Object.fromEntries(campos.map(([campo]) => [campo, usuario[campo] || ''])));
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState('');
  const [mensaje, setMensaje] = useState('');
  const nombre = campos.map(([campo]) => usuario[campo]).filter(Boolean).join(' ');

  async function guardar(event) {
    event.preventDefault();
    if (guardando) return;
    setError('');
    setMensaje('');
    if (!datos.nombres.trim() || !datos.apellido_paterno.trim()) {
      setError('Escribe tu nombre y apellido paterno.');
      return;
    }
    setGuardando(true);
    try {
      await catalogoApi.actualizarPerfil({
        ...Object.fromEntries(Object.entries(datos).map(([campo, valor]) => [campo, valor.trim()])),
        empresa: perfil.empresa || '',
        descripcion: perfil.descripcion || '',
        enlaces: perfil.enlaces || '',
        habilidades: (perfil.habilidades || []).map(item => item.nombre),
        tecnologias: (perfil.tecnologias || []).map(item => item.nombre),
      });
      setEditando(false);
      setMensaje('Datos personales actualizados.');
      onGuardado();
    } catch (err) {
      setError(Object.values(err.errores || {}).join(' ') || err.message || 'No se pudieron guardar los cambios.');
    } finally {
      setGuardando(false);
    }
  }

  function comenzarEdicion() {
    setDatos(Object.fromEntries(campos.map(([campo]) => [campo, usuario[campo] || ''])));
    setError('');
    setMensaje('');
    setEditando(true);
  }

  return <div className="zaas-profile-container admin-profile">
    <header className="card zaas-profile-header">
      <div className="zaas-profile-header-main">
        <div className="zaas-profile-avatar" aria-hidden="true">{usuario.nombres?.charAt(0)?.toUpperCase() || 'A'}</div>
        <div className="zaas-profile-title-block">
          <p className="admin-profile-eyebrow">Zaas · Administración</p>
          <div className="zaas-profile-name-row">
            <h1 className="zaas-profile-name">{nombre}</h1>
            <span className="navbar-role-badge navbar-role-badge--admin">Administrador</span>
          </div>
          <p className="catalogo-muted">Cuenta de administración de la plataforma.</p>
          <p className="zaas-profile-joined">Miembro desde {formatFecha(usuario.fecha_registro)}</p>
        </div>
      </div>
    </header>

    {mensaje && <p className="alert alert-success" role="status">{mensaje}</p>}
    {error && <p className="alert alert-danger" role="alert">{error}</p>}

    <section className="card zaas-profile-section" aria-labelledby="admin-perfil-cuenta">
      <div className="admin-profile-section-heading">
        <h2 id="admin-perfil-cuenta" className="zaas-section-heading">Datos de la cuenta</h2>
        {esPropio && !editando && <button type="button" className="btn btn-secondary" onClick={comenzarEdicion}>Editar datos personales</button>}
      </div>
      {editando ? <form onSubmit={guardar} aria-label="Editar datos personales del administrador">
        <fieldset disabled={guardando} className="zaas-form-fieldset">
          <legend className="zaas-form-legend">Datos personales</legend>
          <div className="zaas-form-grid-3">{campos.map(([campo, etiqueta, obligatorio]) =>
            <div className="form-group" key={campo}>
              <label htmlFor={`admin-perfil-${campo}`}>{etiqueta}{obligatorio ? ' *' : ''}</label>
              <input id={`admin-perfil-${campo}`} name={campo} value={datos[campo]} required={obligatorio} maxLength={100}
                onChange={event => setDatos(actual => ({ ...actual, [campo]: event.target.value }))} />
            </div>)}
          </div>
          <div className="admin-profile-actions">
            <button type="submit" className="btn btn-primary">{guardando ? 'Guardando...' : 'Guardar cambios'}</button>
            <button type="button" className="btn btn-secondary" onClick={() => { setEditando(false); setError(''); }}>Cancelar</button>
          </div>
        </fieldset>
      </form> : <dl className="admin-profile-details">
        <div><dt>Nombre completo</dt><dd>{nombre}</dd></div>
        {esPropio && <div><dt>Correo electrónico</dt><dd>{usuario.email}</dd></div>}
        <div><dt>Rol</dt><dd>Administrador</dd></div>
        <div><dt>Fecha de registro</dt><dd>{formatFecha(usuario.fecha_registro)}</dd></div>
      </dl>}
      {esPropio && <p className="catalogo-muted">El correo está vinculado a tu cuenta de acceso. El rol se muestra como información de la cuenta.</p>}
    </section>

    {esPropio && <section className="card zaas-profile-section" aria-labelledby="admin-perfil-accesos">
      <h2 id="admin-perfil-accesos" className="zaas-section-heading">Tu espacio de administración</h2>
      <p className="catalogo-muted">Consulta la actividad de Zaas y accede a las herramientas de tu cuenta.</p>
      <div className="admin-profile-shortcuts">
        {[
          ['/dashboard', 'Dashboard', 'Indicadores y actividad reciente de la plataforma.'],
          ['/admin', 'Panel administrativo', 'Consultas globales, incidencias y acceso a disputas.'],
          ['/notificaciones', 'Notificaciones', 'Avisos relacionados con tu cuenta y la plataforma.'],
          ['/agente', 'Agente', 'Consulta los análisis y herramientas del agente ECBD.'],
        ].map(([to, titulo, descripcion]) => <Link key={to} to={to} className="admin-profile-shortcut">
          <strong>{titulo} <span aria-hidden="true">→</span></strong><span>{descripcion}</span>
        </Link>)}
      </div>
    </section>}
  </div>;
}
