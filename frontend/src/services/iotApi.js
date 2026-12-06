// Cliente de la API administrativa de IoT/ECBD (`/api/v1/admin`).
// Usa la cookie de Flask-Login y el token CSRF de Flask-WTF.
const BASE = '/api/v1/admin';

let csrfToken = null;

export class IotApiError extends Error {
  constructor(mensaje, status = 0, codigo = null) {
    super(mensaje);
    this.status = status;
    this.codigo = codigo;
  }
}

export async function obtenerSesionIot() {
  const respuesta = await fetch(`${BASE}/sesion`, { credentials: 'include' });
  const datos = await respuesta.json().catch(() => null);
  if (!respuesta.ok) {
    throw new IotApiError(
      datos?.error || 'No se pudo iniciar la sesión administrativa.',
      respuesta.status,
      datos?.codigo,
    );
  }
  csrfToken = datos.csrf_token;
  return datos;
}

async function obtenerCsrf() {
  if (!csrfToken) await obtenerSesionIot();
  return csrfToken;
}

export async function consultarIot(path) {
  let respuesta;
  try {
    respuesta = await fetch(`${BASE}${path}`, {
      credentials: 'include',
      headers: { Accept: 'application/json' },
    });
  } catch {
    throw new IotApiError('No se pudo conectar con el servidor.', 0);
  }
  const datos = await respuesta.json().catch(() => null);
  if (!respuesta.ok) {
    throw new IotApiError(
      datos?.error || `No se pudo completar la solicitud (${respuesta.status}).`,
      respuesta.status,
      datos?.codigo,
    );
  }
  return datos;
}

export async function guardarIot(path, data = {}, method = 'POST') {
  const csrf = await obtenerCsrf();
  let respuesta;
  try {
    respuesta = await fetch(`${BASE}${path}`, {
      method,
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': csrf,
      },
      body: JSON.stringify(data ?? {}),
    });
  } catch {
    throw new IotApiError('No se pudo conectar con el servidor.', 0);
  }
  const cuerpo = await respuesta.json().catch(() => null);
  if (!respuesta.ok) {
    throw new IotApiError(
      cuerpo?.error || `No se pudo completar la solicitud (${respuesta.status}).`,
      respuesta.status,
      cuerpo?.codigo,
    );
  }
  return cuerpo;
}

export async function descargarIot(path, nombre = 'zaas-ecbd.csv') {
  let respuesta;
  try {
    respuesta = await fetch(`${BASE}${path}`, { credentials: 'include' });
  } catch {
    throw new IotApiError('No se pudo conectar con el servidor.', 0);
  }
  if (!respuesta.ok) {
    const cuerpo = await respuesta.json().catch(() => null);
    throw new IotApiError(
      cuerpo?.error || 'No se pudo descargar el archivo.',
      respuesta.status,
    );
  }
  const blob = await respuesta.blob();
  const url = URL.createObjectURL(blob);
  const enlace = document.createElement('a');
  enlace.href = url;
  enlace.download = nombre;
  document.body.appendChild(enlace);
  enlace.click();
  enlace.remove();
  URL.revokeObjectURL(url);
}

export function olvidarCsrfIot() {
  csrfToken = null;
}
