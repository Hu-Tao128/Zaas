# Módulo IoT y ECBD

Documentación técnica del módulo de telemetría, analítica y agente del ECBD de
Zaas.

---

## 1. Componentes

| Componente | Ubicación | Función |
|---|---|---|
| Ingesta | `backend/app/routes/iot.py` | Recibe telemetría y eventos con API key por dispositivo |
| Administración | `backend/app/routes/iot_admin.py` | Consultas, dispositivos, dataset, ETL y auditoría |
| Analítica | `backend/app/services/ecbd_analitica.py` | KPIs, series, anomalías, salud y comparaciones |
| ETL | `backend/app/services/ecbd_service.py` | Saneamiento y exportación |
| Dispositivos | `backend/app/services/iot_service.py` | Registro, rotación y activación |
| Glosario | `backend/app/services/glosario_metricas.py` | Definiciones de métricas para el agente |
| Auditoría | `backend/app/services/auditoria_service.py` | Registro de acciones administrativas |
| Agente | `backend/app/services/agente_service.py` | Intenciones y respuestas deterministas |
| Consola web | `frontend/src/pages/iot/` | Dashboard, dispositivos, telemetría, anomalías y dataset |
| Guía de hardware | `docs/GUIA_ESP_CLAW.md` | Conexión de un ESP32-S3 con ESP-Claw |

---

## 2. Modelos

### `dispositivo_iot`

| Campo | Tipo | Descripción |
|---|---|---|
| `id_dispositivo` | BIGINT | PK |
| `nombre` | VARCHAR(100) | Nombre visible |
| `modelo_hardware` | VARCHAR(50) | Por defecto `ESP32-S3` |
| `api_key_hash` | VARCHAR(256) | SHA-256 de la API key; nunca se guarda en claro |
| `activo` | BOOLEAN | Si es `false`, la ingesta devuelve 403 |
| `ultimo_ping` | TIMESTAMPTZ | Se actualiza al recibir telemetría |
| `fecha_registro` | TIMESTAMPTZ | Alta del dispositivo |

### `telemetria_ecbd`

| Campo | Tipo | Descripción |
|---|---|---|
| `id_registro` | BIGINT | PK |
| `id_dispositivo` | BIGINT | FK a `dispositivo_iot` |
| `tipo_evento` | VARCHAR(50) | `telemetria` o `evento_anomalia` |
| `modulo_evaluado` | VARCHAR(50) | Módulo reportado |
| `latencia_ms` | FLOAT | Latencia reportada |
| `memoria_libre_kb` | INTEGER | Memoria libre reportada |
| `anomalia_detectada` | BOOLEAN | Marca de anomalía |
| `payload_crudo` | JSON | Datos originales; **no se exponen en la API** |
| `resumen_agente` | TEXT | Descripción legible |
| `procesado_etl` | BOOLEAN | Estado del ETL |
| `fecha_captura` | TIMESTAMPTZ | Puesta por el servidor |

### `auditoria_agente`

Registra usuario, acción, parámetros saneados, resultado, IP y fecha. Se usa en
ETL, exportación CSV y administración de dispositivos.

---

## 3. API de ingesta

### `POST /api/v1/iot/telemetria`

```http
X-Device-API-Key: <key>
Content-Type: application/json
```

```json
{
  "modulo": "camara",
  "latencia_ms": 42.5,
  "memoria_libre_kb": 180000,
  "anomalia": false,
  "resumen_agente": "lectura periódica"
}
```

Respuesta `201`:

```json
{ "status": "ok", "id_registro": 123 }
```

### `POST /api/v1/dispositivos/evento`

```json
{
  "modulo": "camara",
  "descripcion": "sin respuesta durante 10 s",
  "latencia_ms": 900
}
```

Respuesta `201`:

```json
{ "status": "alerta_registrada", "id_registro": 124 }
```

La anomalía se marca automáticamente.

### Validación

- Cuerpo máximo: 8 KB.
- Máximo 20 campos.
- `modulo`: 1–50 caracteres, letras/números/guion/guion bajo (incluye acentos).
- `latencia_ms`: finito, 0–600000.
- `memoria_libre_kb`: 0–16777216.
- `resumen_agente`: máximo 500 caracteres.

---

## 4. API administrativa

Todas las rutas viven bajo `/api/v1/admin`, exigen rol `admin` y las escrituras
requieren `X-CSRFToken`.

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/sesion` | Usuario y token CSRF |
| GET | `/ecbd/resumen` | KPIs, tendencia, dispositivos y anomalías recientes |
| GET | `/ecbd/kpis` | KPIs filtrados |
| GET | `/ecbd/tendencia` | Series de latencia, registros y anomalías |
| GET | `/ecbd/anomalias` | Anomalías paginadas |
| GET | `/ecbd/telemetria` | Telemetría paginada y sanitizada |
| GET | `/ecbd/calidad` | Calidad de datos del periodo |
| GET | `/ecbd/hallazgos` | Flujo KDD: calidad, detección, tendencia e insights |
| GET | `/ecbd/evaluacion` | Evaluación del detector con dataset sintético |
| GET | `/ecbd/dataset` | Vista previa de registros procesados |
| GET | `/ecbd/dataset.csv` | Descarga CSV sin payload crudo |
| POST | `/ecbd/etl` | Simulación (`dry_run`) o ejecución (`confirmar`) |
| GET | `/dispositivos` | Lista y salud |
| POST | `/dispositivos` | Crea dispositivo y devuelve API key una vez |
| GET | `/dispositivos/<id>` | Detalle y últimas lecturas |
| PATCH | `/dispositivos/<id>` | Activa o desactiva |
| POST | `/dispositivos/<id>/rotar-clave` | Rota la API key |
| GET | `/auditoria` | Últimas acciones |

### Parámetros de consulta

- `periodo`: `hoy`, `ayer`, `semana`, `mes`, `anio`, `personalizado`.
- `desde`, `hasta`: ISO `YYYY-MM-DD` para periodo personalizado.
- `modulo`: filtra por módulo.
- `id_dispositivo`: filtra por dispositivo.
- `limite`, `offset`: paginación.
- `solo_anomalias`: `true` o `false`.

---

## 5. Analítica

### KPIs

- Total de registros.
- Total de anomalías.
- Latencia promedio y máxima.
- Memoria libre promedio.
- Eventos por módulo.
- Dispositivos en línea y sin ping.
- Periodo consultado.

### Salud de dispositivos

| Estado | Regla |
|---|---|
| `en_linea` | Activo y último ping ≤ 5 minutos |
| `sin_ping` | Activo y último ping > 5 minutos |
| `inactivo` | `activo = false` |
| `nunca_reporto` | Sin `ultimo_ping` |

### Comparación de periodos

Compara el periodo actual con el inmediatamente anterior de la misma duración
para registros, anomalías y latencia promedio.

### Capa KDD

El módulo incluye un flujo de Extracción de Conocimientos de Bases de Datos:

1. **Calidad de datos:** valores únicos, ratio constante, nulos y puntuación
   0–100. Detecta telemetría sintética o sensores bloqueados.
2. **Detección robusta:** z-score basado en mediana/MAD por módulo, con
   respaldo IQR y desviación. Umbral configurable (3.5 por defecto).
3. **Tendencia:** regresión lineal sobre la latencia promedio, con dirección,
   cambio porcentual y R².
4. **Evaluación:** dataset sintético etiquetado con anomalías fuertes y ruido
   normal; calcula precisión, recall, F1 y matriz de confusión.
5. **Conocimiento:** hallazgos priorizados con severidad y acción sugerida.

La metodología completa está en [`ECBD_KDD.md`](./ECBD_KDD.md).

---

## 6. Agente ECBD

El agente es **determinista, sin LLM y exclusivo de administradores**. Combina
la telemetría del ESP32-S3 con conocimiento de negocio extraído de las tablas
OLTP del marketplace. Las tools son:

| Tool | Acción | Escritura |
|---|---|---|
| `resumen_plataforma` | Métricas de plataforma + ECBD | No |
| `metricas_marketplace` | Escrow, disputas, contratos, incidencias y demanda tecnológica | No |
| `riesgo_contratos` | Contratos activos con entregables vencidos o sin revisar | No |
| `dataset_negocio` | Dataset OLTP de contratos o demanda tecnológica | No |
| `kpis_ecbd` | KPIs filtrados | No |
| `tendencia_latencia` | Serie temporal | No |
| `anomalias_recientes` | Anomalías | No |
| `estado_dispositivos` | Salud de dispositivos | No |
| `comparar_periodos` | Actual vs anterior | No |
| `explicar_metrica` | Glosario | No |
| `consultar_telemetria` | Filas sanitizadas | No |
| `calidad_datos` | Puntuación y alertas de calidad | No |
| `hallazgos_ecbd` | Calidad, anomalías, tendencia e insights | No |
| `detectar_anomalias` | Detección robusta con score | No |
| `evaluar_detector` | Precisión, recall, F1 y matriz de confusión | No |
| `ejecutar_etl` | Saneamiento con confirmación | Sí |
| `exportar_dataset` | Dataset sin payload crudo | No |

### Confirmación del ETL

1. El agente simula y responde `etl_confirmacion`.
2. El frontend muestra un botón de confirmación.
3. `POST /api/agente/confirmar` con el nonce de sesión ejecuta el ETL.
4. La acción queda en `auditoria_agente`.

El nonce expira en 120 segundos y solo sirve para el usuario que lo solicitó.

---

## 7. Consola web

Rutas:

- `/admin/iot`: resumen, hallazgos, evaluación, dispositivos, telemetría,
  anomalías y dataset.
- `/admin/iot/dispositivos/:id`: detalle del dispositivo.

Características:

- Filtros por periodo, módulo y dispositivo.
- Gráfica de latencia con tabla accesible.
- Barras de eventos por módulo.
- Panel de hallazgos con calidad de datos y anomalías estadísticas.
- Panel de evaluación con precisión, recall, F1 y matriz de confusión.
- Registro de dispositivos con API key de una sola visualización.
- Rotación y activación/desactivación con confirmación.
- Descarga CSV sin `payload_crudo`.
- ETL con simulación y confirmación.
- Enlaces profundos desde el chat del agente.

---

## 8. Seguridad

Implementado:

- API key por dispositivo, solo hash SHA-256 en base de datos.
- Endpoints administrativos con 401/403 y CSRF.
- Agente exclusivo de admin.
- `payload_crudo` fuera de las respuestas y del CSV.
- Auditoría de ETL, exportación y administración de dispositivos.
- Validación de tamaño, tipo y rango de los campos de ingesta.
- Escape de fórmulas en CSV.
- Cookies `HttpOnly` y configurables `Secure`/`SameSite`.

Pendiente / trabajo futuro:

- Firma HMAC con timestamp y nonce para evitar replay.
- Rotación automática y scopes por dispositivo.
- Rate limiting por dispositivo y por administrador.
- Propiedad de dispositivos por usuario (`id_usuario`).
- ETL programado.
- Dashboard ECBD con más visualizaciones.
- Autenticación del servidor MCP si se expone por SSE.

---

## 9. Pruebas

```bash
cd backend
.venv/bin/python -m unittest discover -s tests
```

Archivos relevantes:

- `tests/test_iot_ecbd.py`: ingesta, ETL, KPIs.
- `tests/test_iot_admin.py`: API admin, dispositivos, CSV, auditoría.
- `tests/test_ecbd_mineria.py`: calidad, detección, tendencia, evaluación.
- `tests/test_ecbd_negocio.py`: Escrow, disputas, demanda tecnológica,
  riesgo de contratos y datasets OLTP.
- `tests/test_agente_tools.py`: intenciones, dataset, confirmación ETL.

Simulador de telemetría realista:

```bash
cd backend
python scripts/simular_telemetria.py --registros 400 --dias 7 --contaminacion 0.05
```

Frontend:

```bash
cd frontend
npm run build
```

---

## 10. Estado y roadmap

| Elemento | Estado |
|---|---|
| Ingesta HTTP | Implementado |
| API key con hash | Implementado |
| KPIs y series | Implementado |
| Consola IoT | Implementado |
| Agente con tools analíticas | Implementado |
| Calidad de datos y hallazgos | Implementado |
| Detección robusta y tendencia | Implementado |
| Evaluación con dataset etiquetado | Implementado |
| Simulador de telemetría | Implementado |
| ETL con confirmación y auditoría | Implementado |
| Firmware ESP32 / ESP-Claw | Guía lista; firmware no incluido en el repo |
| HMAC / anti-replay | Pendiente |
| Rate limiting | Pendiente |
| ETL programado | Pendiente |
| MCP autenticado | Pendiente |

La guía de conexión del dispositivo está en
[`GUIA_ESP_CLAW.md`](./GUIA_ESP_CLAW.md).
