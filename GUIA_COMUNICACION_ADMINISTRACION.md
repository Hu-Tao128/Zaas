# Guía y reporte de Comunicación y Administración de Zaas

**Responsable:** Gael · **Rama:** `Gael` · **Destino de revisión:** `develop`.

Este documento reúne y sustituye `CAMBIOS_COMUNICACION.md` y
`CAMBIOS_ADMINISTRACION.md`. Describe el estado actual de las actividades,
su uso, las reglas compartidas, las pruebas y los límites de la entrega 1.0.
Las versiones anteriores se conservan en el historial de Git.

## 1. Alcance y distribución del trabajo

Las actividades de Gael abarcan mensajes, notificaciones, solicitudes de demo,
calificaciones, atención de incidencias e integración del panel administrativo.
El panel consume los módulos de autenticación, catálogo, contratos, entregables,
pagos y disputas del equipo; su integración no transfiere la responsabilidad
de las reglas de negocio de esos módulos.

| Área | Resultado actual |
|---|---|
| Interacciones | Mensajes, solicitudes de demo y calificaciones en un mismo apartado. |
| Notificaciones | Campana, listado propio y marcado individual o conjunto de lectura. |
| Incidencias | Registro, consulta y resolución administrativa con aviso al reportante. |
| Dashboard | Indicadores reales, gráfica por periodo y actividad reciente. |
| Panel administrativo | Consultas globales y acceso a incidencias y arbitraje existentes. |
| Perfil administrativo | Datos de cuenta, edición personal y accesos del rol. |
| Agente | Acceso a la pantalla y API reservado al administrador. |

La entrega mantiene las rutas `/comunicacion` y `/api/comunicacion` para conservar
los enlaces existentes. El nombre visible para clientes y desarrolladores es
**Interacciones**. Notificaciones e incidencias tienen pantallas independientes.

## 2. Arquitectura y modelos

```text
React → servicios HTTP con cookie y CSRF → API Flask
      → servicios compartidos → SQLAlchemy → base configurada del proyecto
```

| Modelo | Archivo | Función |
|---|---|---|
| Conversacion | `backend/app/comunicacion/models.py` | Conversación asociada a un contrato. |
| Mensaje | Mismo archivo | Emisor, receptor, contenido, fecha y lectura. |
| Notificacion | Mismo archivo | Aviso para un destinatario con enlace interno. |
| Calificacion | Mismo archivo | Evaluación de la contraparte por contrato. |
| Incidencia | Mismo archivo | Reporte, estado, resolución y administrador. |
| SolicitudDemo | `backend/app/catalogo/models.py` | Contacto del cliente interesado en un proyecto. |

Se reutilizan los modelos existentes. El rediseño de Interacciones y del perfil
administrativo no introduce tablas, dependencias ni migraciones. Las migraciones
del proyecto se administran por el procedimiento del equipo descrito en el
[README](README.md); esta guía no sustituye ese procedimiento.

## 3. Guía de Interacciones

Iniciar sesión como cliente o desarrollador y abrir **Interacciones** en la barra
superior, o visitar `/comunicacion`. Las tres opciones permanecen en el mismo
apartado y su selección se conserva en `?tab=mensajes`, `?tab=demos` o
`?tab=calificaciones`.

### 3.1 Mensajes

1. Elegir una conversación de la lista lateral o seleccionar un contrato y
   pulsar **Abrir conversación**. Se reutiliza la conversación existente del contrato.
2. Escribir y enviar el mensaje. El receptor se obtiene del contrato en el servidor.
3. La otra parte abre el mismo contrato y pulsa **Recargar** para consultar novedades.
4. **Marcar recibidos como leídos** confirma la lectura de los mensajes recibidos.

La búsqueda lateral filtra las conversaciones de la página actual por número
de contrato o nombre de la contraparte. No busca dentro de los mensajes ni
entre contratos que todavía no tienen conversación. La paginación permite
consultar las demás conversaciones.

Reglas y presentación:

- Solo el cliente y el desarrollador participantes pueden consultar o escribir.
- Cada mensaje debe tener contenido y admite hasta 5,000 caracteres.
- El envío genera una notificación a la contraparte dentro de la misma transacción.
- El historial llega del servidor desde el mensaje más reciente; la interfaz
  invierte cada página para presentarla cronológicamente.
- Consultar el chat no marca automáticamente los mensajes como leídos.
- Se distinguen mensajes propios y recibidos, fechas y estado de lectura.
- El chat funciona por recarga manual; no incorpora Socket.IO ni actualizaciones automáticas.

### 3.2 Solicitudes de demo

**Cliente:** elegir un proyecto activo con demo habilitada, revisar nombre y
correo de contacto y enviar la solicitud. Su autor recibe una notificación.

**Desarrollador:** consultar las solicitudes recibidas sobre sus proyectos y
utilizar el contacto registrado para coordinar la demostración. La tabla permite
consultar el proyecto, el contacto, la fecha y si la solicitud fue enviada o recibida.

- Solo un cliente puede solicitar una demo de otro usuario.
- El nombre y el correo son obligatorios, con máximo de 150 caracteres.
- Se comprueba el formato del correo, sin verificar la existencia del buzón.
- Se rechaza una solicitud repetida del mismo cliente para el mismo proyecto.
- Cada usuario solo consulta sus solicitudes o las de sus proyectos.
- El contador usa el total devuelto por la API, independiente de la página visible.

El modelo no tiene estados de aceptación o aprobación ni agenda de reuniones.
La interfaz no presenta esos estados como si existieran. La solicitud registra
el interés y el contacto; no envía una demo ni un correo automáticamente.

### 3.3 Calificaciones

Cuando el contrato alcanza el estado **finalizado**, cada participante puede
valorar una sola vez a su contraparte. La opción también aparece en el detalle
del contrato. Aprobar un entregable por sí solo no equivale a finalizar el contrato.

1. Seleccionar un contrato finalizado propio.
2. Elegir de una a cinco estrellas y escribir un comentario opcional.
3. Publicar la calificación y comprobar el historial.
4. La contraparte recibe una notificación y puede publicar su propia valoración.

El cliente valora al desarrollador y el desarrollador al cliente; el servidor
determina al evaluado. El comentario admite hasta 2,000 caracteres. Se rechazan
puntajes inválidos, cuentas ajenas, administradores y contratos sin finalizar.
Después de calificar, el detalle del contrato deja de ofrecer la acción a ese usuario.

El resumen de reputación de Interacciones muestra el promedio de las calificaciones
**recibidas en la página visible**, con su cantidad. No representa el promedio
global del perfil. Las tarjetas identifican al evaluador, destinatario, contrato,
puntaje, comentario y fecha.

## 4. Notificaciones e incidencias

### Notificaciones

Los avisos se consultan desde la campana y `/notificaciones`. Solo su destinatario
puede leerlos o modificar su estado. El contador `no_leidas` abarca todos sus avisos,
independientemente de la página y del filtro seleccionado.

Marcar una notificación como leída y marcar mensajes como leídos son operaciones
separadas. No existe una API pública para crear avisos arbitrarios a otros usuarios.

La función compartida para el equipo es:

```python
from app.comunicacion.services import crear_notificacion

crear_notificacion(usuario, texto, link=None)
```

Acepta un usuario o su ID, valida que exista, exige texto de hasta 5,000 caracteres
y admite un enlace interno de hasta 500 caracteres. Los primeros 200 caracteres
forman el asunto. Rechaza enlaces externos, rutas `//`, barras invertidas y
caracteres de control. Agrega el aviso a la sesión **sin hacer commit**.

El módulo que genera el evento debe confirmar o revertir su operación y el aviso
en la misma transacción. Ejemplo genérico, una vez validado el evento:

```python
from app.extensions import db
from app.comunicacion.services import crear_notificacion

try:
    # Guardar primero la operación autorizada del módulo responsable.
    crear_notificacion(destinatario, 'La operación se completó.', '/notificaciones')
    db.session.commit()
except Exception:
    db.session.rollback()
    raise
```

Los mensajes, solicitudes de demo, calificaciones y eventos de incidencias
integrados usan este servicio. Los avisos de contratos, pagos, entregables o
disputas requieren que sus respectivos responsables conecten sus eventos.
La campana no implica que todos los eventos del proyecto ya estén conectados.

### Incidencias

Desde `/incidencias` se registran y consultan reportes. Los administradores pueden
consultar todos y registrar una resolución; el reportante recibe un aviso.

- Tipos: acoso, fraude, incumplimiento, bug y otro.
- Descripción: de 10 a 1,000 caracteres después de recortar espacios exteriores.
- Fraude e incumplimiento requieren un contrato del reportante.
- El tipo otro requiere un detalle de hasta 100 caracteres.
- La resolución exige administrador y texto válido; se guarda responsable y fecha.
- El sistema rechaza resolver un reporte ya resuelto o cerrado.

## 5. Guía de Administración

### 5.1 Navegación y acceso

El administrador inicia en `/dashboard`. La barra contiene **Dashboard**, **Panel
administrativo** y **Agente**, además de la campana y el menú de perfil. Mensajes
se retiró tanto de la barra como de las tarjetas del panel. Un administrador que
abre Interacciones directamente es redirigido al Dashboard.

El rol del backend se conserva en `AuthContext`, ligado al UID de Firebase. La
barra espera a conocer el rol antes de mostrar enlaces, evitando el parpadeo del
menú general. Al cambiar de cuenta se reinician las vistas protegidas. El servidor
continúa validando los permisos en cada operación; el menú no concede permisos.

Las pantallas conectadas a `PageLoadingProvider` utilizan la animación compartida
de carga completa mientras concluyen las consultas registradas. El contenido
permanece montado para completar las peticiones y reaparece al terminar; los
fallos finalizan la espera y presentan el error correspondiente.

### 5.2 Dashboard

| Indicador | Criterio |
|---|---|
| Usuarios registrados | Total de cuentas registradas. La tarjeta no muestra porcentaje de variación. |
| Demos solicitadas | Total de solicitudes registradas. |
| Contratos activos | Aceptados, en progreso o entregados; excluye rechazados. |
| Incidencias pendientes | Abiertas o en proceso; con cero muestra «¡Todo al día!». |

La gráfica presenta nuevos usuarios y contratos por fecha persistida: últimos
siete días, últimos treinta días o últimos doce meses de calendario. Los límites
se calculan en UTC y los intervalos sin registros muestran cero. Incluye detalle
por punto y una tabla de datos. La variación que conserve la tarjeta de demos
compara registros nuevos entre periodos, no el total acumulado.

Actividad reciente reúne hasta seis registros de usuarios, proyectos, ofertas,
contratos, demos, incidencias y disputas, ordenados por fecha de creación o
publicación. No simula inicios de sesión ni cambia la fecha de un registro antiguo
solo porque fue editado. Los enlaces abren los recursos relacionados cuando existen.

### 5.3 Panel administrativo

| Apartado | Uso actual |
|---|---|
| Incidencias | Consultar reportes y resolverlos mediante el flujo disponible. |
| Usuarios y roles | Consultar cuentas y filtrar por rol; no edita permisos. |
| Catálogo y ofertas | Consultar publicaciones globales, incluyendo sus estados. |
| Contratos y entregables | Consultar acuerdos, participantes y avance de entregas. |
| Pagos y disputas | Consultar pagos y acceder al flujo de arbitraje del equipo. |
| Agente ECBD | Abrir las herramientas del agente para el administrador. |

Los listados cuentan con filtros y paginación. La consulta administrativa de un
contrato no convierte al administrador en cliente ni desarrollador, ni le permite
crear entregables, contratar, solicitar demos o emitir calificaciones.

### 5.4 Perfil del administrador

En `/perfil`, una cuenta administradora tiene una vista específica con nombre,
rol y fecha de registro. En su propia cuenta puede consultar correo, editar
nombre y apellidos y acceder a Dashboard, Panel, Notificaciones y Agente.

No presenta métricas de contratos comerciales, calificaciones, ofertas publicadas
ni portafolio. Reutiliza la actualización de perfil existente y conserva los otros
campos del perfil. El correo y el rol no se editan desde este formulario. La vista
propia y la de otra cuenta se diferencian; los perfiles de clientes y desarrolladores
mantienen su presentación.

### 5.5 Agente exclusivo para administradores

**Tanto `/agente` como la API `/api/agente` requieren rol administrador.**
La ruta React comprueba el rol y el `before_request` del backend rechaza cuentas
sin autorización, incluidas las que intentan llamar a la API sin pasar por el menú.

| Caso | Resultado esperado |
|---|---|
| API del Agente sin sesión | HTTP 401. |
| API del Agente con cliente o desarrollador | HTTP 403. |
| Consulta del Agente con administrador | Permitida. |
| Escritura del Agente sin CSRF válido | Rechazada. |

La restricción de acceso se integró con el trabajo existente del equipo. El
motor del agente se amplió con herramientas de solo lectura para KPIs
filtrados, tendencias, anomalías, salud de dispositivos, comparación de
periodos y glosario de métricas. El ETL ahora se simula y se confirma en dos
pasos, y las acciones administrativas quedan en `auditoria_agente`.

La consola de IoT y ECBD vive en `/admin/iot` y permite consultar el resumen,
gestionar dispositivos, revisar telemetría y anomalías, descargar datasets sin
`payload_crudo` y ejecutar el ETL con confirmación. También incluye el flujo
KDD de calidad de datos, detección robusta de anomalías, tendencia, hallazgos
accionables y evaluación del detector con un dataset sintético etiquetado. La
guía de conexión del ESP32-S3 con ESP-Claw está en
[`docs/GUIA_ESP_CLAW.md`](docs/GUIA_ESP_CLAW.md), la referencia técnica en
[`docs/IOT_ECBD.md`](docs/IOT_ECBD.md) y la metodología KDD en
[`docs/ECBD_KDD.md`](docs/ECBD_KDD.md).

## 6. API y archivos para mantenimiento

La API de Comunicación usa `/api/comunicacion`, cookie de Flask y `X-CSRFToken`
en escrituras. `GET /sesion` entrega la cuenta y el token actual. Las respuestas
de listas incluyen `data` y `meta`; las rutas rechazan solicitudes sin sesión,
sin permisos o con datos inválidos. Consultar los detalles y formatos en la
[referencia técnica](backend/docs/COMUNICACION_API.md).

| Recurso | Rutas principales bajo `/api/comunicacion` |
|---|---|
| Administración | `/admin/dashboard`, `/admin/resumen`, `/admin/catalogo`, `/admin/usuarios`, `/admin/contratos`, `/admin/pagos`, `/admin/disputas`. |
| Mensajes | `/contratos`, `/conversaciones`, `/contratos/<id>/conversacion`, `/conversaciones/<id>/mensajes`, `/conversaciones/<id>/leer`. |
| Demos | `/proyectos-demo`, `/solicitudes-demo`, `/proyectos/<id>/solicitudes-demo`. |
| Calificaciones | `/calificaciones`, `/contratos/<id>/calificaciones`. |
| Notificaciones | `/notificaciones`, `/notificaciones/<id>/leer`, `/notificaciones/leer`. |
| Incidencias | `/incidencias`, `/incidencias/<id>`, `/incidencias/<id>/resolver`. |

| Archivo o grupo | Responsabilidad |
|---|---|
| `backend/app/comunicacion/api.py` | API, permisos, filtros y serialización. |
| `backend/app/comunicacion/services.py` | Reglas compartidas y generación de avisos sin commit. |
| `backend/app/comunicacion/dashboard.py` | Agregados, periodos y actividad reciente. |
| `backend/app/routes/agente.py` | Autorización administrativa de la API del Agente. |
| `frontend/src/pages/ComunicacionPage.jsx` y `comunicacion.css` | Diseño adaptable y consumo de las tres secciones de Interacciones. |
| `frontend/src/pages/AdminDashboard.jsx`, `AdminPage.jsx`, `AdminCatalogo.jsx`, `AdminRegistros.jsx` | Dashboard y listados administrativos. |
| `frontend/src/components/admin/` | Gráfica, perfil administrativo y estilos del perfil. |
| `frontend/src/context/AuthContext.jsx` y `PageLoadingContext.jsx` | Identidad confirmada y coordinación de carga. |
| `frontend/src/hooks/useComunicacionResource.js` | Consultas, errores y estado de carga. |
| `frontend/src/components/Navbar.jsx` y `frontend/src/App.jsx` | Navegación, rutas y redirecciones según el rol. |
| `backend/tests/test_comunicacion.py` | Permisos y recorridos de Administración y Comunicación. |

## 7. Reporte consolidado de cambios

1. Se prepararon servicios compartidos y API JSON de mensajes, notificaciones,
   demos, calificaciones e incidencias para su consumo desde React.
2. Se centralizó la generación de notificaciones sin commit interno y se
   compartieron reglas con las rutas anteriores.
3. Se reforzó la sincronización de identidades, el rechazo de tokens no verificados
   y la conservación del rol existente frente a reintentos del registro.
4. Se integraron las consultas globales del panel conforme estuvieron disponibles
   los módulos del equipo; se limitaron las acciones comerciales del administrador.
5. Se agregaron Dashboard, navegación por rol sin parpadeo y carga completa.
6. Se restringió el Agente al administrador en frontend y backend.
7. Se retiró Mensajes de la experiencia administrativa y se agregó su perfil específico.
8. Se eliminó el porcentaje de la tarjeta de usuarios y se renombró «Usuarios y permisos»
   a «Usuarios y roles», coherente con las funciones de consulta disponibles.
9. Comunicación pasó a llamarse Interacciones: lista lateral con búsqueda,
   chat con mensajes diferenciados, demos en tabla y calificaciones mediante estrellas.
10. Se retiró la insignia duplicada de perfil del encabezado de Interacciones.
11. Se integró `develop` en Gael mediante `1222b5e`, conservando las mejoras de pagos
    y confirmaciones del equipo sin reescribir sus reglas.
12. Se consolidaron los dos informes anteriores en esta guía y se agregaron pruebas
    reproducibles de perfil administrativo y cierre de encargo con evaluación mutua.

## 8. Validación final

Las verificaciones usan SQLite temporal y cuentas de prueba; no ejecutan seed,
no crean identidades Firebase ni modifican registros de trabajo del equipo.

| Conjunto | Pruebas aprobadas |
|---|---:|
| Comunicación, Dashboard, Agente y perfil administrativo | 29 |
| Catálogo administrativo | 2 |
| Sincronización y conservación de roles | 10 |
| Incidencias y relación con contratos | 6 |
| Pagos y disputas integrados desde develop | 41 |
| **Total backend verificado** | **88** |
| Servicios HTTP y sincronización del frontend | **8** |

La compilación de producción terminó correctamente. Vite mantiene el aviso de
tamaño del paquete JavaScript; Python presenta avisos de fechas y de cierre de
algunas conexiones temporales. No hicieron fallar los conjuntos ejecutados.

Las cuatro pruebas nuevas comprueban:

- Edición de la identidad propia del administrador conservando su rol y sin alterar otra cuenta.
- Rechazo de nombres inválidos sin sobrescribir los datos previos.
- Identificación de un perfil ajeno como no editable desde la vista propia.
- Cierre de un encargo con liberación del saldo, calificación de cada participante,
  rechazo de repetición, ocultación de la acción y notificaciones para ambos.

En la revisión visual del rediseño se utilizó una vista aislada con datos ficticios:
se abrió un chat, se envió un mensaje, se solicitó una demo y se publicó una
calificación mediante estrellas. Se verificaron el estado vacío del desarrollador
y la distribución móvil de calificaciones. Estas comprobaciones no sustituyen
la aceptación con cuentas reales, Firebase y la base compartida, ni verifican
todo el motor del Agente o todos los módulos ajenos.

### Repetir las pruebas

Desde `backend`, con el entorno del proyecto disponible:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_comunicacion.py -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_admin_catalogo.py -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_auth_sync.py -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_incidencias_contratos_backend.py -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_pagos*.py' -v
```

Desde `frontend`:

```powershell
node --test tests/authBackend.test.js tests/comunicacionService.test.js
pnpm build
```

## 9. Recorrido de aceptación para el equipo

Iniciar backend y frontend siguiendo el [README](README.md), con las variables
privadas configuradas localmente. Las contraseñas deben obtenerse de los responsables
de las cuentas; no están en el seed ni en este documento.

### Administrador

1. Ingresar con una cuenta administradora y comprobar su llegada al Dashboard.
2. Revisar indicadores, periodos, actividad reciente y enlaces del panel.
3. Confirmar «Usuarios y roles», filtros y consultas de los módulos integrados.
4. Abrir su perfil, editar nombre/apellidos y verificar la conservación del rol.
5. Consultar notificaciones e incidencias y probar una resolución con datos de prueba.
6. Abrir el Agente y comprobar la sesión autorizada.
7. Confirmar que no se muestra Mensajes y que `/comunicacion` redirige al Dashboard.

### Cliente y desarrollador

1. Usar perfiles de navegador separados y cuentas que compartan un contrato.
2. Intercambiar mensajes, recargar y confirmar lectura; comprobar el aviso recibido.
3. Buscar la conversación por nombre o número y revisar otras páginas si existen.
4. Como cliente, solicitar una demo disponible; como autor, consultar sus datos.
5. Finalizar un contrato por el flujo del módulo responsable y valorar mutuamente.
6. Comprobar el rechazo de una segunda calificación y del acceso a un contrato ajeno.
7. Intentar abrir `/admin`, `/dashboard` y `/agente` con estos roles y comprobar
   que no se obtienen las funciones ni los datos reservados.

No es necesario ejecutar `seed.py` para utilizar los módulos. Antes de generar
datos se debe revisar el procedimiento y la base de destino con el equipo; el
seed no es un mecanismo para crear o recuperar contraseñas de Firebase.

## 10. Límites de la versión 1.0 y coordinación pendiente

La entrega cubre el alcance reducido acordado: consultas administrativas,
incidencias, acceso al arbitraje existente, Agente exclusivo para admin e
Interacciones para clientes y desarrolladores. El SRS menciona moderación y gestión
de forma más amplia; esas funciones no se consideran cumplidas por los listados.

| Tema | Estado o coordinación necesaria |
|---|---|
| Moderación de cuentas/publicaciones, edición de roles y borrado global | Fuera del alcance reducido; acordar su entrega posterior con el equipo. |
| Chat administrativo unido a disputas | Mejora futura; requiere participantes, permisos y relación persistente con el caso. |
| Mensajería en tiempo real | Mejora futura; la versión actual requiere recarga manual. |
| Unicidad bajo solicitudes simultáneas de demos/calificaciones | Hay validación secuencial; endurecer concurrencia requiere una migración coordinada y revisión de duplicados. |
| Avisos de eventos externos | Cada responsable debe conectar sus operaciones al servicio central. No hay garantía de correo o push por estos cambios. |
| Alcance de fondos en arbitraje | Coordinar con Pagos: las disputas sin pago específico pueden afectar todos los pagos retenidos del contrato. |
| Justificación y responsable de arbitraje | Coordinar con Pagos las reglas de obligatoriedad y de quién puede cerrar el caso. |
| Reparto del 0 % desde el contrato | Incidencia detectada en la ruta de Contratos; coordinar con Contratos/Pagos. |
| Notificaciones de resolución de disputas | Conexión pendiente del evento del módulo responsable; el servicio central está disponible. |
| Aceptación completa en entorno compartido | Revisar con el líder y las cuentas reales, incluyendo documentos, motor del Agente y escenarios de los otros módulos. |

Los puntos de arbitraje se detectaron durante la revisión y se dejaron sin
modificar por acuerdo de responsabilidades. Que las pruebas existentes pasen no
significa que esos casos estén corregidos. Este reporte no declara terminado
todo el sistema ni sustituye la aprobación del líder mediante el pull request.

## 11. Entrega y revisión

La entrega se publica en `Gael` para revisión mediante PR hacia `develop`.
La revisión y la aprobación final corresponden al líder; crear el PR no lo fusiona.
La configuración privada, `.env` y credenciales no forman parte de la entrega.

Las referencias técnicas complementarias permanecen en `backend/docs/`.
Este documento es la guía principal de uso y el reporte consolidado de las
actividades de Comunicación y Administración.
