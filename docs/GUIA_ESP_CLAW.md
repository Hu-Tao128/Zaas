# Guía: conectar un ESP32-S3 con ESP-Claw a Zaas

**Objetivo:** que un dispositivo con ESP-Claw envíe telemetría y eventos al
ECBD de Zaas usando la API de ingesta, con una API key por dispositivo.

**Alcance:** integración por HTTP. No se conecta el dispositivo al servidor MCP
de Zaas en producción porque ese servidor todavía no tiene autenticación.

---

## 1. Arquitectura de la integración

```text
┌─────────────────────────┐
│ ESP32-S3 + ESP-Claw     │
│  • WiFi 2.4 GHz         │
│  • Lua / scheduler      │
│  • http_request         │
└───────────┬─────────────┘
            │ HTTPS POST
            │ X-Device-API-Key: <key>
            ▼
┌─────────────────────────┐
│ nginx / proxy           │
│  /api/v1/iot/...        │
└───────────┬─────────────┘
            ▼
┌─────────────────────────┐
│ Flask                   │
│  routes/iot.py          │
│  dispositivo_iot        │
│  telemetria_ecbd        │
└───────────┬─────────────┘
            ▼
┌─────────────────────────┐
│ PostgreSQL / Supabase   │
└─────────────────────────┘
```

El dispositivo **no firma** las peticiones todavía: usa una API key de alta
entropía como bearer. Por eso es obligatorio usar HTTPS en producción.

---

## 2. Requisitos

### Hardware

- ESP32-S3 con **≥ 8 MB de Flash y ≥ 8 MB de PSRAM**. ESP-Claw también soporta
  ESP32-P4, ESP32-C5 y ESP32-S31 según su documentación.
- Cable USB de datos.
- WiFi de **2.4 GHz** (excepto ESP32-C5, que también soporta 5 GHz).

### Software

- Chrome o Edge para el flasheo web.
- Acceso a la consola web de ESP-Claw en la misma red.
- Backend de Zaas accesible desde la red del dispositivo.
- Una cuenta administradora de Zaas para registrar el dispositivo.

### Referencias de ESP-Claw

- Documentación: <https://esp-claw.com/en/tutorial/>
- Flasheo web: <https://esp-claw.com/en/flash/>
- Repositorio: <https://github.com/espressif/esp-claw>
- Capacidad HTTP: <https://esp-claw.com/en/reference-cap/cap-http-request/>
- Lua: <https://esp-claw.com/en/reference-cap/cap-lua/>
- MCP: <https://esp-claw.com/en/reference-cap/cap-mcp/>

---

## 3. Registrar el dispositivo en Zaas

La API key se muestra **una sola vez** y en la base de datos solo se guarda su
hash SHA-256.

### Opción A: script (disponible hoy)

```bash
cd backend
python scripts/registrar_dispositivo.py \
  --nombre "ESP-Claw Lab" \
  --modelo "ESP32-S3"
```

En Docker:

```bash
docker compose exec backend python scripts/registrar_dispositivo.py \
  --nombre "ESP-Claw Lab" --modelo "ESP32-S3"
```

Salida esperada:

```text
Dispositivo registrado correctamente.
ID dispositivo: 1
API Key (guárdala, no se volverá a mostrar): <API_KEY>
```

### Opción B: consola web (después de desplegar la consola IoT)

1. Entra como administrador a `/admin/iot`.
2. Abre la pestaña **Dispositivos**.
3. Pulsa **Registrar dispositivo**.
4. Copia la API key del modal y guárdala en un lugar seguro.

> Si pierdes la clave, no se puede recuperar: hay que rotarla desde la consola
> o con el endpoint `POST /api/v1/admin/dispositivos/<id>/rotar-clave`.

---

## 4. Flashear ESP-Claw

1. Conecta la placa por el puerto **UART** con un cable de datos.
2. Abre <https://esp-claw.com/en/flash/> en Chrome o Edge.
3. Pulsa **Connect** y selecciona el puerto.
4. Elige la placa compatible.
5. Pulsa **Flash** y espera a que termine.
6. Configura la WiFi (SSID y contraseña de 2.4 GHz).
7. Abre la consola web:
   - `http://esp-claw.local/`
   - o `http://<IP-del-dispositivo>/`

Si no abre, revisa la IP en los logs seriales o en la lista de clientes DHCP
del router.

### LLM opcional

Para enviar telemetría determinista por Lua **no necesitas configurar un LLM**.
El LLM solo hace falta si quieres hablarle al dispositivo en lenguaje natural
o usar sus funciones de *chat coding*.

---

## 5. Permitir el host de Zaas en ESP-Claw

La capacidad `http_request` rechaza cualquier host que no esté en la allowlist.

En la consola web:

**Network & Search → HTTP Requests → Allowlist**

Agrega solo el host del backend:

```text
zaas.example.com
```

En un laboratorio con IP local:

```text
192.168.1.50
```

Notas:

- La lista se separa por comas y tiene un máximo de 320 caracteres.
- La documentación la llama `http_allowlist`; algunos builds muestran
  `search_http_allowlist` en el mensaje de error. Es la misma configuración.
- No uses `*` salvo en una red de laboratorio aislada.
- Si usas un subdominio, basta con permitir el dominio principal:
  `example.com` también permite `api.example.com`.

---

## 6. Probar la API desde una laptop

Antes de programar el dispositivo, valida la key y la ruta:

```bash
curl -i -X POST "https://zaas.example.com/api/v1/iot/telemetria" \
  -H "Content-Type: application/json" \
  -H "X-Device-API-Key: <API_KEY>" \
  -d '{
    "modulo": "camara",
    "latencia_ms": 42.5,
    "memoria_libre_kb": 180000,
    "anomalia": false,
    "resumen_agente": "prueba desde laptop"
  }'
```

Respuesta esperada:

```http
HTTP/1.1 201 CREATED
{"status":"ok","id_registro":1}
```

### Códigos de error

| Código | Causa |
|---|---|
| `401` | Falta `X-Device-API-Key` |
| `403` | Key inválida o dispositivo inactivo |
| `400` | JSON inválido o `Content-Type` incorrecto |
| `413` | Cuerpo mayor a 8 KB |
| `422` | Campo inválido (módulo, latencia, memoria, anomalía) |

---

## 7. Enviar telemetría desde ESP-Claw con Lua

### 7.1 Crear el script

Abre la consola web, entra a **File Management** (activa *Admin Mode* si hace
falta escribir) y crea `scripts/zaas_telemetry.lua`:

```lua
local capability = require("capability")
local json = require("json")
local system = require("system")
local delay = require("delay")

local URL = "https://zaas.example.com/api/v1/iot/telemetria"
local API_KEY = "<API_KEY>"

local function enviar()
  local info = system.info()
  local memoria = math.floor((info.sram_free or 0) / 1024)

  -- Si puedes medir la captura real, usa la diferencia de system.millis()
  -- alrededor de la captura/encode. Para una demo, simula variación:
  local latencia = 30 + math.random(0, 70)
  local anomalia = latencia > 90 or memoria < 100

  local body = json.encode({
    modulo = "camara",
    latencia_ms = latencia,
    memoria_libre_kb = memoria,
    anomalia = anomalia,
    resumen_agente = "telemetria periodica ESP-Claw"
  })

  local ok, out, err = capability.call("http_request", {
    url = URL,
    method = "POST",
    headers = {
      ["Content-Type"] = "application/json",
      ["X-Device-API-Key"] = API_KEY
    },
    body = body,
    timeout_ms = 15000
  })

  print(ok, out, err)
end

while true do
  enviar()
  delay.delay_ms(30000)
end
```

> La API key queda almacenada en el dispositivo. Usa una clave exclusiva para
> este equipo y rótala si sospechas que se filtró.

> **No dejes `latencia_ms` fijo.** Si todos los registros envían `42.5`, el
> ECBD marca `latencia_constante` y la puntuación de calidad baja. Para una
> prueba de la capa KDD, simula variación; para producción, mide la latencia
> real de captura/procesamiento y envía `anomalia = true` cuando supere tu
> umbral operativo.

### 7.2 Ejecutar en segundo plano

```text
cap call lua_run_script_async '{"path":"zaas_telemetry.lua","name":"zaas_telemetry","timeout_ms":0}'
```

### 7.3 Detener

```text
cap call lua_stop_async_job '{"name":"zaas_telemetry"}'
```

### 7.4 Persistencia tras reinicio

El loop anterior se detiene al reiniciar el dispositivo. Para que arranque
solo, usa el **scheduler** de ESP-Claw o una regla de arranque del Event Router.
La forma exacta del JSON depende de la versión de ESP-Claw; consúltala con:

```text
scheduler --list
router --rules
```

La documentación de scheduler y reglas está en
<https://esp-claw.com/en/reference-project/dataflow-and-automation/>.

---

## 8. Enviar una anomalía o evento

```lua
local capability = require("capability")
local json = require("json")

local body = json.encode({
  modulo = "camara",
  descripcion = "sin respuesta durante 10 s",
  latencia_ms = 900
})

local ok, out, err = capability.call("http_request", {
  url = "https://zaas.example.com/api/v1/dispositivos/evento",
  method = "POST",
  headers = {
    ["Content-Type"] = "application/json",
    ["X-Device-API-Key"] = "<API_KEY>"
  },
  body = body,
  timeout_ms = 15000
})

print(ok, out, err)
```

Este endpoint marca `anomalia_detectada = true` automáticamente y aparece en la
pestaña **Anomalías** de la consola IoT.

---

## 9. Verificar en Zaas

1. Entra a `/admin/iot` como administrador.
2. En **Resumen**, comprueba que aumentaron los registros y que el dispositivo
   aparece **En línea**.
3. En **Telemetría**, verifica módulo, latencia y memoria.
4. En **Anomalías**, revisa los eventos.
5. En **Dataset y ETL**, ejecuta primero la simulación y luego confirma el ETL.
6. En `/agente`, pregunta: “¿Qué dispositivos están sin ping?” o “Muéstrame la
   tendencia de latencia de los últimos 7 días”.

---

## 10. MCP: qué no hacer todavía

El servidor MCP de Zaas (`backend/mcp_server/zaas_mcp.py`) expone:

- `obtener_estado_ecbd`
- `ejecutar_pipeline_etl`
- `generar_dataset_analitico`
- `obtener_metricas_marketplace` (solo lectura: Escrow, disputas, contratos,
  incidencias, tecnologías demandadas y riesgo)
- `exportar_dataset_contratos` (CSV limpio de contratos/entregas/calificaciones
  o de demanda tecnológica; también admite `formato="json"`)

**No conectes el ESP-Claw como cliente MCP a Zaas en producción.** El servidor
no tiene autenticación y expone el ETL y los datasets completos, incluidos los
KPIs de negocio. Si se ejecuta con `MCP_TRANSPORT=sse` en `0.0.0.0:8001`,
cualquier equipo de la red podría ejecutar el ETL o extraer datos del
marketplace.

Ruta recomendada:

1. Mantener `MCP_TRANSPORT=stdio` y `MCP_HOST=127.0.0.1`.
2. Si se necesita SSE, agregar token de autenticación.
3. Agregar una tool de solo lectura `registrar_telemetria` con auth por
   dispositivo.
4. Recién entonces evaluar MCP entre ESP-Claw y Zaas.

ESP-Claw sí puede exponer sus propias capacidades por MCP en la LAN; eso es
independiente y no se usa en esta integración.

---

## 11. Problemas comunes

| Síntoma | Solución |
|---|---|
| `Error: host '...' is not in allowlist` | Agrega el host en Network & Search → HTTP Requests |
| `HTTP 401` | Falta la cabecera `X-Device-API-Key` |
| `HTTP 403` | Key inválida o dispositivo desactivado |
| `HTTP 400` | JSON mal formado o falta `Content-Type` |
| `HTTP 413` | Payload demasiado grande; reduce campos o cadenas |
| `require("delay")` falla | El firmware no incluye `lua_module_delay`; usa scheduler o recompila |
| `http_request` no aparece | Habilita `cap_http_request` en Capabilities |
| No hay datos en el panel | Verifica que el POST llegue y que el dispositivo esté activo |
| La hora del dispositivo está mal | No afecta: `fecha_captura` la pone el servidor |
| `ask` falla | El LLM no está configurado; no es necesario para Lua/telemetría |
| La consola web no abre | Usa la IP del dispositivo o revisa DHCP; no expongas el puerto a Internet |

---

## 12. Checklist de seguridad

- [ ] Una API key por dispositivo, nunca compartida.
- [ ] HTTPS en producción; HTTP solo en laboratorio aislado.
- [ ] Allowlist limitada al host de Zaas.
- [ ] SoftAP desactivado después del aprovisionamiento.
- [ ] Consola web nunca expuesta a Internet.
- [ ] API key fuera del repositorio y de capturas.
- [ ] Rotación de clave ante cualquier sospecha.
- [ ] Firmware y credenciales de LLM separados de las credenciales de Zaas.
- [ ] Firma HMAC y timestamp como trabajo futuro.
- [ ] No conectar el dispositivo al MCP con ETL hasta que exista auth.

---

## 13. Contrato de ingesta (resumen)

### `POST /api/v1/iot/telemetria`

Cabecera obligatoria: `X-Device-API-Key`.

```json
{
  "modulo": "camara",
  "latencia_ms": 42.5,
  "memoria_libre_kb": 180000,
  "anomalia": false,
  "resumen_agente": "lectura periódica"
}
```

- `modulo`: 1–50 caracteres, letras/números/guion/guion bajo.
- `latencia_ms`: 0–600000.
- `memoria_libre_kb`: 0–16777216.
- `anomalia`: booleano o `"true"`/`"false"`/`"si"`/`"no"`.
- `resumen_agente`: máximo 500 caracteres.
- Cuerpo máximo: 8 KB.

> El `42.5` del ejemplo es solo ilustrativo. Si tu firmware lo envía fijo, el
> ECBD lo detectará como `latencia_constante` y la calidad bajará. Para probar
> la minería usa `backend/scripts/simular_telemetria.py` o varía la latencia.

### `POST /api/v1/dispositivos/evento`

Mismos campos; `descripcion` se usa como resumen y la anomalía se marca
automáticamente.
