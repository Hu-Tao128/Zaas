# Cambios de Administración, Dashboard y acceso al Agente

**Proyecto Zaas**  
**Fecha de la sesión — 24 de noviembre de 2026**  
**Rama de trabajo — Gael**

Este documento describe los ajustes realizados durante la sesión para adaptar
la experiencia al rol administrador, mejorar la navegación y presentar el estado
de la plataforma mediante un dashboard conectado a datos reales.

## 1. Navegación del administrador

La navegación principal del administrador quedó organizada en cuatro apartados.

| Apartado | Función |
|---|---|
| Dashboard | Pantalla de aterrizaje con indicadores, gráfica y actividad reciente. |
| Panel administrativo | Consulta y gestión global de los módulos integrados. |
| Mensajes | Acceso a las conversaciones de la cuenta. |
| Agente | Consulta del ECBD, ejecución del ETL y generación de datasets. |

La barra utiliza esta distribución tanto en escritorio como en el menú móvil.
Los accesos de cuenta y notificaciones conservan su ubicación en los controles
correspondientes de la barra.

Al iniciar sesión como administrador y llegar a la raíz de la aplicación, React
redirige a `/dashboard`. Los accesos directos a los listados generales de ofertas
y contratos llevan a sus secciones administrativas.

El panel conserva los accesos globales a incidencias, usuarios y roles, catálogo
y ofertas, contratos y entregables, pagos y disputas, mensajes y Agente.

## 2. Agente exclusivo para administradores

**El uso de la pantalla del Agente y de su API HTTP requiere una cuenta con
`tipo_usuario = 'admin'`.**

Esta restricción se implementó en la navegación, en la ruta de React y en el
servidor Flask.

### Navegación y ruta de React

- El enlace Agente se muestra en la navegación del administrador.
- La ruta `/agente` utiliza `RoleRoute` con el rol permitido `admin`.
- Una cuenta cliente o desarrollador que intenta abrir la dirección directamente
  se redirige al inicio.
- Una sesión ausente debe pasar por el inicio de sesión para entrar al área privada.

### Validación del backend

El control se encuentra en `backend/app/routes/agente.py`, dentro del
`before_request` del blueprint `agente_api`.

| Solicitud | Resultado esperado |
|---|---|
| Consultar `GET /api/agente/sesion` sin sesión | HTTP 401. |
| Consultar la sesión del Agente como cliente o desarrollador | HTTP 403. |
| Enviar `POST /api/agente/chat` como cliente o desarrollador | HTTP 403. |
| Consultar la sesión del Agente como administrador | HTTP 200. |
| Enviar un mensaje válido como administrador con CSRF | HTTP 200. |
| Enviar un mensaje como administrador sin el token CSRF requerido | HTTP 400. |

El servidor comprueba el rol persistido del usuario autenticado mediante
`current_user.tipo_usuario`. La misma comprobación se aplica antes de atender
las solicitudes de la API, incluidas las consultas que ejecuta el Agente.

Las funciones disponibles para el administrador siguen siendo consultar el
estado del ECBD, ejecutar el ETL de saneamiento y generar datasets analíticos.

## 3. Comunicación adaptada al administrador

La pantalla de Comunicación presenta el título Mensajes cuando la cuenta es
administradora y oculta las pestañas de solicitudes de demo y calificaciones.

Si el administrador abre un enlace antiguo a una de esas pestañas, la pantalla
lo redirige a `/comunicacion?tab=mensajes`.

También se reforzó el servicio compartido de calificaciones para rechazar
operaciones de administradores. Las solicitudes de demo conservan su validación
de rol cliente y la creación de contratos exige el rol cliente.

La mensajería conserva su relación con los contratos. Cada cuenta puede consultar
y escribir en las conversaciones de los contratos en los que participa. El rol
administrador mantiene esa regla de privacidad, por lo que una cuenta sin
contratos asociados puede encontrar el listado de mensajes vacío.

## 4. Corrección del parpadeo del menú y optimización del acceso

Antes del ajuste, el rol dependía de la respuesta particular de cada pantalla.
Durante esa espera podía aparecer brevemente la navegación general.

Se realizaron los siguientes cambios.

- `AuthContext` conserva en memoria el usuario devuelto por el backend durante
  la sincronización con Firebase, asociado al UID de la cuenta.
- `Navbar` reutiliza ese usuario mientras llega la información del apartado.
  Cuando el rol todavía está pendiente, espera para mostrar los enlaces.
- El registro entrega al contexto los datos de la cuenta confirmados por el servidor.
- Las vistas protegidas se reinician cuando cambia el UID de Firebase.
- El inicio del administrador redirige al Dashboard antes de cargar las opciones
  del catálogo.
- Los listados administrativos consultan su información directamente y evitan
  volver a solicitar el resumen completo del panel.
- La consulta de incidencias recientes precarga las relaciones necesarias
  para serializar sus contratos y publicaciones.

Los servicios del backend continúan comprobando los permisos de las solicitudes.
El usuario conservado en memoria permite presentar la navegación de inmediato.

## 5. Pantalla de carga completa

Se reutilizó la animación de `Cargando` que ya aparecía al entrar al Agente.
Dashboard, Panel administrativo y Mensajes ahora muestran esa pantalla hasta
que terminan las consultas del apartado.

El comportamiento final incluye lo siguiente.

- La pantalla de carga ocupa toda la vista.
- El menú y el contenido permanecen ocultos durante la espera.
- Las consultas secundarias, como los listados del panel o las conversaciones,
  también participan en el estado de carga.
- La vista reaparece cuando todas las consultas registradas terminan.
- Si una solicitud falla, la carga termina y la vista muestra el tratamiento
  de errores correspondiente.

Se agregó `PageLoadingProvider` y se conectó con
`useComunicacionResource`. Los componentes permanecen montados durante la
espera para permitir que sus consultas concluyan.

## 6. Nuevo diseño del Dashboard

Se creó y después se rediseñó la pantalla `/dashboard` siguiendo la referencia
visual proporcionada.

El diseño incluye cuatro tarjetas superiores, accesos de consulta, un botón para
abrir el panel administrativo, una gráfica de actividad y un listado de registros
recientes. La distribución se adapta a escritorio y móvil.

### Indicadores

| Indicador | Criterio |
|---|---|
| Usuarios registrados | Total de cuentas en la tabla de usuarios. |
| Demos solicitadas | Total de solicitudes de demostración. |
| Contratos activos | Contratos aceptados, en progreso o entregados, excluyendo los rechazados. |
| Incidencias pendientes | Incidencias abiertas o en proceso. |

Cuando las incidencias pendientes son cero, la tarjeta muestra el estado
«¡Todo al día!».

### Gráfica y periodos

La gráfica compara usuarios registrados y contratos creados durante el periodo
seleccionado.

| Filtro | Agrupación |
|---|---|
| Semanal | Últimos siete días, incluido el día actual, con puntos diarios. |
| Mensual | Últimos treinta días, incluido el día actual, con puntos diarios. |
| Anual | Últimos doce meses de calendario, incluido el mes actual, con puntos mensuales. |

Los límites de las consultas se calculan en UTC. Los puntos sin registros tienen
valor cero. El usuario puede consultar el detalle al pasar el cursor sobre la
gráfica y desplegar una tabla con sus valores.

Las tarjetas de usuarios y demos incluyen una variación de los registros nuevos
frente al periodo anterior. Los totales principales siguen representando el
acumulado de la plataforma. Cuando el periodo anterior tiene cero registros,
la interfaz utiliza «Nuevo» o «Sin cambios».

### Actividad reciente coherente con Zaas

El listado muestra hasta seis registros ordenados por sus fechas persistidas.

| Registro | Fecha utilizada | Acceso relacionado |
|---|---|---|
| Usuario registrado | Fecha de registro. | Directorio administrativo de usuarios. |
| Proyecto publicado | Fecha de publicación. | Detalle del proyecto. |
| Oferta publicada | Fecha de publicación. | Detalle de la oferta. |
| Contrato creado | Fecha de creación. | Detalle del contrato. |
| Demo solicitada | Fecha de solicitud. | Información de la solicitud en el listado. |
| Incidencia reportada | Fecha del reporte. | Pantalla de incidencias. |
| Disputa abierta | Fecha de publicación. | Detalle de la disputa. |

Los tiempos relativos y las descripciones se obtienen de esos registros.
El listado presenta actividad de creación o publicación; un registro antiguo
que se modifica conserva su fecha de creación en esta vista.

Durante la comprobación en Supabase, la actividad reciente correspondía a
registros de usuarios. Los otros tipos aparecerán conforme existan operaciones
registradas en esa base.

## 7. API y archivos principales

Se agregó `GET /api/comunicacion/admin/dashboard`, reservado al rol administrador.
Acepta `periodo=semana`, `periodo=mes` o `periodo=anio`.

La respuesta agrupa el usuario, los indicadores, la serie temporal, las
variaciones, los registros recientes y la fecha de actualización.

| Archivo | Responsabilidad |
|---|---|
| `backend/app/routes/agente.py` | Control del rol administrador para la API del Agente. |
| `backend/app/comunicacion/api.py` | Dashboard administrativo y precarga de relaciones del resumen. |
| `backend/app/comunicacion/dashboard.py` | Periodos, agregados y actividad reciente. |
| `backend/app/comunicacion/services.py` | Restricción de calificaciones para administradores. |
| `backend/tests/test_comunicacion.py` | Pruebas de indicadores, fechas y permisos. |
| `frontend/src/App.jsx` | Rutas, redirecciones y acceso al Agente por rol. |
| `frontend/src/components/Navbar.jsx` | Navegación por rol en escritorio y móvil. |
| `frontend/src/context/AuthContext.jsx` | Usuario validado y vinculado a la identidad de Firebase. |
| `frontend/src/context/PageLoadingContext.jsx` | Coordinación de la carga de todo el apartado. |
| `frontend/src/hooks/useComunicacionResource.js` | Consultas y comunicación del estado de carga. |
| `frontend/src/pages/AdminDashboard.jsx` | Tarjetas, filtros y actividad reciente. |
| `frontend/src/components/admin/ActividadChart.jsx` | Gráfica, detalle por punto y tabla de datos. |
| `frontend/src/pages/dashboard.css` | Diseño adaptable del Dashboard. |
| `frontend/src/pages/AdminPage.jsx` | Integración del panel y carga del resumen. |
| `frontend/src/pages/AdminCatalogo.jsx` | Carga del catálogo administrativo. |
| `frontend/src/pages/AdminRegistros.jsx` | Carga de los listados administrativos. |
| `frontend/src/pages/ComunicacionPage.jsx` | Mensajes y presentación según el rol. |
| `frontend/src/pages/RegisterPage.jsx` | Entrega al contexto de la cuenta confirmada. |
| `frontend/src/pages/catalogo/catalogo.css` | Cobertura completa de la pantalla de carga. |

## 8. Validación realizada

- Pasaron las 25 pruebas del archivo `test_comunicacion.py`, incluidas las
  verificaciones del Dashboard y del acceso al Agente.
- Pasaron las ocho pruebas existentes del frontend para sincronización de
  sesión y servicios de Comunicación durante la sesión de trabajo.
- La compilación del frontend terminó correctamente después del rediseño.
- Se consultaron los periodos semanal, mensual y anual contra Supabase.
- Se comprobaron con sesiones de prueba los permisos de administrador,
  cliente y desarrollador para el Dashboard y el Agente.
- Una prueba de navegador con respuestas lentas verificó la estabilidad del menú,
  el acceso directo a listados y el cambio de cuenta.
- Se comprobó que la pantalla de carga espera también las consultas secundarias.
- El Dashboard se revisó en escritorio y móvil, incluidos los filtros mensual
  y anual, sin errores de ejecución ni desbordamiento horizontal en la prueba.

Vite conserva el aviso sobre el tamaño del archivo JavaScript generado.
Las pruebas automatizadas y las sesiones de prueba complementan la revisión
manual que puede realizar el equipo con sus cuentas de Firebase.

## 9. Comprobación manual para el equipo

1. Iniciar el backend y el frontend.
2. Ingresar con una cuenta administradora vinculada a Firebase.
3. Verificar que la entrada al área privada lleva al Dashboard.
4. Comprobar las cuatro opciones principales en escritorio y móvil.
5. Abrir el Panel administrativo y Mensajes para revisar la pantalla de carga.
6. Cambiar entre los filtros Semanal, Mensual y Anual del Dashboard.
7. Comprobar que los enlaces de actividad reciente abren el registro relacionado.
8. Entrar al Agente como administrador y enviar un saludo o consultar el estado.
9. Cerrar sesión e ingresar como cliente o desarrollador.
10. Intentar abrir `/agente` directamente y verificar la redirección.
11. Verificar que una petición autenticada de esos roles a `/api/agente/sesion`
    recibe HTTP 403.

## 10. Estado de la entrega

Los cambios de esta sesión están en el espacio de trabajo local de `Gael`,
pendientes de registrar en un commit y publicar en GitHub.

La edición administrativa de roles y la conexión de notificaciones de pagos
continúan como pendientes de la entrega anterior. Esta sesión se concentró en
la experiencia del administrador, el acceso al Agente y la presentación del
Dashboard.
