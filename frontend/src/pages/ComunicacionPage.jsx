import { useEffect, useState } from 'react';
import { Link, Navigate, useSearchParams } from 'react-router-dom';
import { guardar } from '../services/comunicacionService';
import { useComunicacionResource as useResource } from '../hooks/useComunicacionResource';
import Navbar from '../components/Navbar';
import { Cargando } from '../components/catalogo/CatalogoUI';
import './catalogo/catalogo.css';
import './comunicacion.css';

const TABS = {
  mensajes: 'Mensajes', demos: 'Solicitudes de demo', calificaciones: 'Calificaciones',
};
const date = value => value ? new Date(value).toLocaleString('es-MX') : '';
const estado = value => value?.replaceAll('_', ' ') || 'Sin estado';

function Icon({ type = 'mensajes', size = 20 }) {
  const paths = {
    mensajes: <><path d="M21 11.5a8.4 8.4 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.4 8.4 0 0 1-3.8-.9L3 21l1.9-5.7a8.4 8.4 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.4 8.4 0 0 1 3.8-.9h.5a8.5 8.5 0 0 1 8 8v.5Z" /><path d="M8 11h8M8 15h5" /></>,
    demos: <><rect x="3" y="5" width="18" height="15" rx="3" /><path d="M7 3v4m10-4v4M3 10h18m-12 3 5 2.5L9 18z" /></>,
    calificaciones: <path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2-5.6-3-5.6 3 1.1-6.2L3 9.6l6.2-.9L12 3Z" />,
    buscar: <><circle cx="10.5" cy="10.5" r="6.5" /><path d="m16 16 4 4" /></>,
  };
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{paths[type]}</svg>;
}

function EmptyState({ type, title, children }) {
  return <div className="comm-empty-state">
    <div className="comm-empty-art" aria-hidden="true"><span /><Icon type={type} size={48} /><i>✦</i></div>
    <h3>{title}</h3><div className="comm-muted">{children}</div>
  </div>;
}

function Avatar({ name }) {
  return <span className="comm-avatar" aria-hidden="true">{name?.charAt(0)?.toUpperCase() || 'U'}</span>;
}

function Stars({ score }) {
  return <span className="comm-stars" aria-label={`${score} de 5 estrellas`}>{[1, 2, 3, 4, 5].map(n =>
    <span aria-hidden="true" className={n <= score ? 'filled' : ''} key={n}>★</span>)}</span>;
}

function useList(path) {
  const [page, setPage] = useState(1);
  const resource = useResource(`${path}${path.includes('?') ? '&' : '?'}page=${page}`);
  return { ...resource, page, setPage };
}

function useAction() {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  async function run(action, message, after) {
    if (pending) return;
    setPending(true); setError(''); setSuccess('');
    try {
      const result = await action();
      setSuccess(message);
      after?.(result);
    } catch (err) { setError(err.message); }
    finally { setPending(false); }
  }
  return { pending, error, success, run };
}

function Feedback({ action }) {
  return <div aria-live="polite">
    {action.error && <p className="comm-error" role="alert">{action.error}</p>}
    {action.success && <p className="comm-success">{action.success}</p>}
  </div>;
}

function Collection({ resource, empty, children }) {
  return <>
    <div className="comm-list-toolbar">
      <span>{resource.result ? `${resource.result.meta.total} ${resource.result.meta.total === 1 ? 'registro' : 'registros'}` : ''}</span>
      <button type="button" onClick={resource.reload} disabled={resource.loading}>Recargar</button>
    </div>
    {resource.loading && <Cargando />}
    {resource.error && <p className="comm-error" role="alert">{resource.error}</p>}
    {!resource.loading && resource.result && (
      resource.result.data.length ? children(resource.result.data) : <div className="comm-empty">{empty}</div>
    )}
    {resource.result && resource.result.meta.pages > 1 && <div className="comm-pagination">
      <button type="button" disabled={resource.page <= 1 || resource.loading}
        onClick={() => resource.setPage(p => p - 1)}>Anterior</button>
      <span>Página {resource.page} de {resource.result.meta.pages}</span>
      <button type="button" disabled={!resource.result.meta.has_next || resource.loading}
        onClick={() => resource.setPage(p => p + 1)}>Siguiente</button>
    </div>}
  </>;
}

function ContractSelector({ value, onChange, finalized = false }) {
  const resource = useList('/contratos');
  return <div className="comm-contract-selector">
    <label>Contrato
      <select value={value} onChange={e => onChange(e.target.value)} disabled={resource.loading}>
        <option value="">Selecciona un contrato</option>
        {value && !resource.result?.data.some(c => String(c.id) === value) &&
          <option value={value}>Contrato #{value}</option>}
        {resource.result?.data.filter(c => !finalized || c.estado === 'finalizado').map(c =>
          <option key={c.id} value={c.id}>#{c.id} · {c.contraparte.nombre} · {c.estado}</option>)}
      </select>
    </label>
    {resource.loading && <Cargando />}
    {resource.error && <p className="comm-error" role="alert">{resource.error}
      <button type="button" onClick={resource.reload}>Reintentar</button></p>}
    {resource.result?.data.length === 0 && <p className="comm-empty">Todavía no tienes contratos.</p>}
    {finalized && resource.result?.data.length > 0 &&
      !resource.result.data.some(c => c.estado === 'finalizado') &&
      <p className="comm-empty">No hay contratos finalizados en esta página.</p>}
    {resource.result?.meta.pages > 1 && <div className="comm-pagination">
      <button type="button" disabled={resource.page <= 1 || resource.loading}
        onClick={() => resource.setPage(p => p - 1)}>Contratos anteriores</button>
      <span>{resource.page} / {resource.result.meta.pages}</span>
      <button type="button" disabled={!resource.result.meta.has_next || resource.loading}
        onClick={() => resource.setPage(p => p + 1)}>Más contratos</button>
    </div>}
  </div>;
}

function Chat({ conversation, me, onRead }) {
  const resource = useList(`/conversaciones/${conversation.id}/mensajes`);
  const action = useAction();
  const [text, setText] = useState('');
  function send(e) {
    e.preventDefault();
    action.run(() => guardar(`/conversaciones/${conversation.id}/mensajes`, { contenido: text }),
      'Mensaje enviado.', () => { setText(''); resource.setPage(1); resource.reload(); });
  }
  return <section className="comm-panel comm-chat" aria-label="Conversación">
    <div className="comm-chat-heading"><Avatar name={conversation.contrato.contraparte.nombre} /><div>
      <h2>{conversation.contrato.contraparte.nombre}</h2>
      <Link to={`/contratos/${conversation.contrato.id}`}>Ver contrato #{conversation.contrato.id} →</Link>
    </div><span className="comm-status">{estado(conversation.contrato.estado)}</span></div>
    <p className="comm-muted comm-caption">Conversación privada · Recarga para consultar mensajes nuevos.</p>
    <Feedback action={action} />
    <Collection resource={resource} empty={<EmptyState type="mensajes" title="La conversación empieza contigo"><p>Envía el primer mensaje para coordinar este contrato.</p></EmptyState>}>
      {items => <ol className="comm-messages">{[...items].reverse().map(m =>
        <li key={m.id} className={m.id_emisor === me.id ? 'comm-message mine' : 'comm-message'}>
          <strong>{m.id_emisor === me.id ? 'Tú' : conversation.contrato.contraparte.nombre}</strong>
          <p>{m.contenido}</p><small>{date(m.fecha_hora)} · {m.leido ? 'Leído' : 'Sin leer'}</small>
        </li>)}</ol>}
    </Collection>
    <button type="button" disabled={action.pending} onClick={() => action.run(
      () => guardar(`/conversaciones/${conversation.id}/leer`), 'Mensajes recibidos marcados como leídos.', () => { resource.reload(); onRead(); }
    )}>Marcar recibidos como leídos</button>
    <form onSubmit={send} className="comm-form">
      <label>Tu mensaje<textarea value={text} onChange={e => setText(e.target.value)}
        required maxLength={5000} rows={3} placeholder="Escribe al otro participante del contrato" /></label>
      <div className="comm-composer-footer"><small>{text.length.toLocaleString('es-MX')} / 5,000</small>
        <button className="comm-primary" disabled={action.pending || !text.trim()}>
          {action.pending ? 'Enviando…' : 'Enviar mensaje →'}</button></div>
    </form>
  </section>;
}

function Messages({ me, initialContract }) {
  const [contract, setContract] = useState(initialContract);
  const [conversation, setConversation] = useState(null);
  const list = useList('/conversaciones');
  const action = useAction();
  const [requestedContract, setRequestedContract] = useState('');
  const [search, setSearch] = useState('');
  function open(id) {
    setRequestedContract(id);
    action.run(() => guardar(`/contratos/${id}/conversacion`), '', ({ data }) => {
      setConversation(data); list.reload();
    });
  }
  return <div className="comm-message-layout">
    <aside className="comm-panel comm-conversation-sidebar" aria-label="Conversaciones por contrato">
      <div className="comm-section-title"><Icon /><h2>Conversaciones</h2></div>
      <label className="comm-search"><Icon type="buscar" size={17} /><span className="catalogo-sr-only">Buscar conversaciones de esta página</span>
        <input value={search} onChange={e => setSearch(e.target.value)} placeholder="Nombre o número de contrato" /></label>
      <p className="comm-caption comm-muted">Búsqueda en la página actual.</p>
      <Collection resource={list} empty="Tus conversaciones aparecerán aquí.">
        {items => {
          const matches = items.filter(item => `${item.contrato.id} ${item.contrato.contraparte.nombre}`.toLocaleLowerCase('es').includes(search.trim().toLocaleLowerCase('es')));
          return matches.length ? <ul className="comm-conversation-list">{matches.map(item => <li key={item.id}>
            <button type="button" className={`comm-conversation ${conversation?.id === item.id ? 'selected' : ''}`}
              aria-pressed={conversation?.id === item.id} disabled={action.pending} onClick={() => {
                setContract(String(item.contrato.id)); open(String(item.contrato.id));
              }}>
              <Avatar name={item.contrato.contraparte.nombre} /><span><strong>{item.contrato.contraparte.nombre}</strong>
                <small>Contrato #{item.contrato.id}</small><span className="comm-status">{estado(item.contrato.estado)}</span>
                {item.no_leidos > 0 && <span className="comm-unread">{item.no_leidos} sin leer</span>}
              </span>
            </button>
          </li>)}</ul> : <p className="comm-muted">No hay coincidencias en esta página.</p>;
        }}
      </Collection>
    </aside>
    <div className="comm-conversation-main">
      <section className="comm-panel comm-open-conversation">
        <div className="comm-section-title"><Icon /><h2>Mensajería por contrato</h2></div>
        <p className="comm-muted">Coordina avances y entregas con la otra parte de tu contrato.</p>
        <div className="comm-open-controls"><ContractSelector value={contract} onChange={setContract} />
          <button className="comm-primary" type="button" disabled={!contract || action.pending}
            onClick={() => open(contract)}>{action.pending ? 'Abriendo…' : 'Abrir conversación'}</button></div>
        <Feedback action={action} />
        {!conversation && <EmptyState type="mensajes" title="Un espacio para cada contrato">
          <p>Selecciona un contrato y abre su conversación, o elige una de la lista.</p>
          <small>Solo tú y la otra parte del contrato pueden participar.</small>
        </EmptyState>}
      </section>
      {conversation && <Chat key={`${conversation.id}-${requestedContract}`} conversation={conversation} me={me} onRead={list.reload} />}
    </div>
  </div>;
}

function DemoForm({ me, onSaved }) {
  const projects = useList('/proyectos-demo');
  const action = useAction();
  const [project, setProject] = useState('');
  const [name, setName] = useState(me.nombre);
  const [email, setEmail] = useState(me.email);
  useEffect(() => { setProject(''); }, [projects.page]);
  function submit(e) {
    e.preventDefault();
    action.run(() => guardar(`/proyectos/${project}/solicitudes-demo`,
      { nombre_contacto: name, correo_contacto: email }), 'Solicitud de demo enviada.',
    () => { setProject(''); onSaved(); });
  }
  return <section className="comm-panel comm-demo-form">
    <div className="comm-section-title"><Icon type="demos" /><h2>Conoce el proyecto antes de contratar</h2></div>
    <p className="comm-muted">Elige un proyecto con demo y comparte tus datos de contacto con su desarrollador.</p>
    <Feedback action={action} />
    <form className="comm-form" onSubmit={submit}>
      <label>Proyecto<select required value={project} onChange={e => setProject(e.target.value)}>
        <option value="">Selecciona un proyecto con demo</option>
        {projects.result?.data.map(p => <option key={p.id} value={p.id}>{p.titulo} · {p.autor.nombre}</option>)}
      </select></label>
      <Collection resource={projects} empty="No hay proyectos con demo disponible.">
        {() => <p className="comm-muted">Selecciona un proyecto de esta página.</p>}
      </Collection>
      <label>Nombre de contacto<input required maxLength={150} value={name} onChange={e => setName(e.target.value)} /></label>
      <label>Correo de contacto<input required type="email" maxLength={150} value={email}
        onChange={e => setEmail(e.target.value)} /></label>
      <button className="comm-primary" disabled={action.pending || projects.loading || !project}>{action.pending ? 'Enviando…' : 'Solicitar demostración →'}</button>
    </form>
  </section>;
}

function Demos({ me }) {
  const resource = useList('/solicitudes-demo');
  const cliente = me.tipo_usuario === 'cliente';
  return <>
    <div className="comm-demo-summary">
      <article className="comm-summary-card"><Icon type="demos" /><div><span>{cliente ? 'Solicitudes enviadas' : 'Solicitudes recibidas'}</span><strong>{resource.result?.meta.total ?? '—'}</strong></div></article>
      <article className="comm-summary-card"><Icon /><div><span>Contacto para la demostración</span><strong className="comm-summary-text">Por correo electrónico</strong><small>Usa los datos registrados en cada solicitud.</small></div></article>
    </div>
    <div className={`comm-demo-layout ${cliente ? 'with-form' : ''}`}>
      {cliente && <DemoForm me={me} onSaved={() => { resource.setPage(1); resource.reload(); }} />}
      <section className="comm-panel comm-demo-history">
        <h2>{cliente ? 'Tus solicitudes de demo' : 'Personas interesadas en tus proyectos'}</h2>
        <p className="comm-muted">Las solicitudes registran el interés y los datos de contacto; la demostración se coordina con el desarrollador.</p>
        <Collection resource={resource} empty={<EmptyState type="demos" title={cliente ? 'Tu próxima demo está por descubrir' : 'Aún no has recibido solicitudes'}>
          <p>{cliente ? 'Explora los proyectos y solicita una demostración para conocerlos mejor.' : 'Las solicitudes de los clientes aparecerán aquí cuando tus proyectos tengan demos habilitadas.'}</p>
          <Link className="comm-text-link" to={cliente ? '/' : '/mis-productos'}>{cliente ? 'Explorar catálogo' : 'Ver mis proyectos'} →</Link>
        </EmptyState>}>
          {items => <div className="comm-table-scroll"><table className="comm-demo-table"><thead><tr>
            <th>Proyecto</th><th>Contacto</th><th>Fecha</th><th>Solicitud</th>
          </tr></thead><tbody>{items.map(d => <tr key={d.id}>
            <td><Link to={`/proyecto/${d.id_producto}`}>{d.proyecto}</Link><small>Solicitud #{d.id}</small></td>
            <td><strong>{d.nombre_contacto}</strong><a href={`mailto:${d.correo_contacto}`}>{d.correo_contacto}</a></td>
            <td>{date(d.fecha_solicitud)}</td><td><span className="comm-status">{d.id_cliente === me.id ? 'Enviada' : 'Recibida'}</span></td>
          </tr>)}</tbody></table></div>}
        </Collection>
      </section>
    </div>
  </>;
}

function Ratings({ me, initialContract }) {
  const resource = useList('/calificaciones');
  const action = useAction();
  const [contract, setContract] = useState(initialContract);
  const [score, setScore] = useState('5');
  const [comment, setComment] = useState('');
  const recibidas = resource.result?.data.filter(c => c.id_evaluado === me.id) || [];
  const promedio = recibidas.length ? (recibidas.reduce((sum, c) => sum + c.puntaje, 0) / recibidas.length).toFixed(1) : null;
  function submit(e) {
    e.preventDefault();
    action.run(() => guardar(`/contratos/${contract}/calificaciones`,
      { puntaje: Number(score), comentarios: comment }), 'Calificación enviada.',
    () => { setComment(''); setContract(''); resource.setPage(1); resource.reload(); });
  }
  return <div className="comm-ratings-layout">
    <section className="comm-panel comm-rating-form">
      <div className="comm-section-title"><Icon type="calificaciones" /><h2>Comparte tu experiencia</h2></div>
      <p className="comm-muted">Valora a la otra parte de un contrato finalizado. Cada participante puede calificar una sola vez.</p>
      <Feedback action={action} />
      <form className="comm-form" onSubmit={submit}>
        <ContractSelector value={contract} onChange={setContract} finalized />
        <fieldset className="comm-score-picker"><legend>Tu calificación</legend><div>
          {[1, 2, 3, 4, 5].map(n => <label key={n} className={n <= Number(score) ? 'filled' : ''}>
            <input type="radio" name="puntaje" value={n} checked={Number(score) === n} onChange={e => setScore(e.target.value)} />
            <span aria-hidden="true">★</span><span className="catalogo-sr-only">{n} de 5 estrellas</span>
          </label>)}
        </div><small>{score} de 5 estrellas</small></fieldset>
        <label>Comentarios (opcional)<textarea maxLength={2000} rows={3} value={comment}
          onChange={e => setComment(e.target.value)} placeholder="¿Cómo fue trabajar con la otra parte?" /></label>
        <button className="comm-primary" disabled={action.pending || !contract}>{action.pending ? 'Enviando…' : 'Publicar calificación →'}</button>
      </form>
    </section>
    <section className="comm-panel comm-rating-history">
      <h2>Calificaciones enviadas y recibidas</h2>
      <div className="comm-reputation"><div><span>Promedio recibido en esta página</span>
        <strong>{promedio ? `${promedio} / 5` : 'Sin valoraciones'}</strong>
        <small>{recibidas.length} {recibidas.length === 1 ? 'calificación recibida' : 'calificaciones recibidas'}</small></div>
        <Icon type="calificaciones" size={34} /></div>
      <Collection resource={resource} empty={<EmptyState type="calificaciones" title="Cada colaboración cuenta">
        <p>Al finalizar un contrato, ambos participantes podrán compartir su experiencia.</p>
      </EmptyState>}>
        {items => <ul className="comm-review-list">{items.map(c => <li key={c.id}>
          <div className="comm-review-heading"><Avatar name={c.evaluador.nombre} /><div><strong>{c.evaluador.nombre}</strong><small>{date(c.fecha_hora)}</small></div><Stars score={c.puntaje} /></div>
          <p>{c.comentarios || 'Sin comentarios.'}</p>
          <div className="comm-review-footer"><span className="comm-status">{c.id_evaluador === me.id ? 'Enviada' : 'Recibida'}</span>
            <span>Para {c.evaluado.nombre}</span><Link to={`/contratos/${c.id_contrato}`}>Contrato #{c.id_contrato} →</Link></div>
        </li>)}</ul>}
      </Collection>
    </section>
  </div>;
}

export default function ComunicacionPage() {
  const [params, setParams] = useSearchParams();
  const requestedTab = params.get('tab');
  if (requestedTab === 'incidencias' || requestedTab === 'notificaciones') {
    return <Navigate to={`/${requestedTab}`} replace />;
  }
  const tab = Object.hasOwn(TABS, requestedTab) ? requestedTab : 'mensajes';
  const contract = /^\d+$/.test(params.get('contrato') || '') ? params.get('contrato') : '';
  return <Comunicacion tab={tab} contract={contract} onChangeTab={id => setParams({ tab: id })} />;
}

function Comunicacion({ tab, contract, onChangeTab }) {
  const session = useResource('/sesion');
  const me = session.result?.data;
  const esAdmin = me?.tipo_usuario === 'admin';
  if (esAdmin) return <Navigate to="/dashboard" replace />;
  return <div className="catalogo-app comm-page">
    <Navbar usuario={me} />
    <header className="comm-header"><div><Link className="comm-back" to="/">← Inicio de Zaas</Link>
      <span className="comm-eyebrow">TU ESPACIO DE COLABORACIÓN</span><h1>Interacciones</h1>
      <p>Conversa, descubre proyectos y comparte tu experiencia en Zaas.</p></div>
    </header>
    {me && !esAdmin && <nav className="comm-tabs" aria-label="Secciones de Interacciones">{Object.entries(TABS).map(([id, label]) =>
      <button key={id} type="button" aria-current={tab === id ? 'page' : undefined}
        onClick={() => onChangeTab(id)}><Icon type={id} size={18} />{label}</button>)}</nav>}
    <main className="comm-content">
      {session.loading && <Cargando />}
      {session.error && <section className="comm-panel"><p className="comm-error" role="alert">{session.error}</p>
        <button type="button" onClick={session.reload}>Reintentar</button> <Link to="/login">Ir a iniciar sesión</Link></section>}
      {me && <div key={`${tab}-${contract}`}>
        {tab === 'mensajes' && <Messages me={me} initialContract={contract} />}
        {tab === 'demos' && <Demos me={me} />}
        {tab === 'calificaciones' && <Ratings me={me} initialContract={contract} />}
      </div>}
    </main>
  </div>;
}
