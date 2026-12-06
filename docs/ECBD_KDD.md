# ECBD: Extracción de Conocimientos de Bases de Datos

Este documento explica cómo el módulo ECBD de Zaas implementa un proceso KDD
real sobre telemetría de dispositivos IoT, qué algoritmos usa y cómo se evalúa.

---

## 1. Problema

Zaas recibe telemetría de dispositivos del borde (ESP32-S3 con ESP-Claw). Los
datos crudos no son conocimiento: hay que seleccionarlos, limpiarlos,
transformarlos, minarlos, evaluarlos y convertirlos en hallazgos accionables.

La pregunta que responde el ECBD es:

> ¿El servicio IoT está sano, qué dispositivos se degradan, qué datos no son
> confiables y qué acción debería tomar el administrador?

---

## 2. Flujo KDD implementado

```text
Selección        → registros del periodo, módulo y dispositivo
Calidad          → valores constantes, nulos, frecuencia y puntuación
Transformación   → series diarias/mensuales, medianas y líneas base
Minería          → z-score robusto por módulo + regresión de tendencia
Evaluación       → dataset sintético etiquetado: precisión, recall, F1
Conocimiento     → hallazgos priorizados con acción sugerida
Acción           → dashboard, chat del agente, ETL y futuras incidencias
```

Código principal:

- `backend/app/services/ecbd_mineria.py`
- `backend/app/services/ecbd_analitica.py`
- `backend/app/routes/iot_admin.py`
- `backend/app/services/agente_service.py`
- `frontend/src/pages/iot/IotHallazgos.jsx`
- `frontend/src/pages/iot/IotEvaluacion.jsx`

---

## 3. Calidad de datos

Antes de minar, el sistema verifica si los datos permiten concluir algo.

| Indicador | Qué detecta |
|---|---|
| `valores_unicos` | Si la latencia solo toma uno o pocos valores |
| `ratio_constante` | Porcentaje de lecturas que repiten el valor más frecuente |
| `nulos` | Campos que el dispositivo no reporta |
| `puntuación` | 0–100 con penalizaciones por datos constantes, nulos o muestras insuficientes |
| `fiabilidad` | `alta`, `media`, `baja` o `sin_datos` |

Ejemplo real del proyecto: 38 lecturas con `latencia_ms = 42.5` producen
`valores_unicos = 1`, `ratio_constante = 1.0`, puntuación 60 y la alerta
`latencia_constante`. El sistema no finge que hay conocimiento: avisa que el
sensor parece simulado o bloqueado.

---

## 4. Detección de anomalías

### Método

Para cada módulo se calcula una línea base robusta:

- **Mediana** de la latencia y de la memoria.
- **MAD** (desviación absoluta mediana).
- **IQR** como respaldo si el MAD es cero.
- **Desviación estándar** como último respaldo.
- Si la serie es totalmente constante, cualquier valor distinto se marca como
  atípico con score 99.

El score es:

```text
score = 0.6745 * |x - mediana| / escala
```

Se aplica a dos colas:

- **Latencia alta**: solo valores por encima de la mediana.
- **Memoria baja**: solo valores por debajo de la mediana.

Una lectura se marca como anomalía si `score >= umbral` (por defecto 3.5).
El umbral es configurable entre 1 y 10.

### Por qué z-score robusto

La media y la desviación estándar se contaminan con los propios outliers. La
mediana y el MAD son resistentes: un pico extremo no desplaza la línea base.
Es un método explicable, reproducible y adecuado para un proyecto académico
antes de introducir modelos más complejos.

### Salida

Cada anomalía incluye:

- `score`
- `modulo`
- `id_registro`
- `fecha_captura`
- `latencia_ms`
- `memoria_libre_kb`
- `motivos`
- `baseline` (mediana y fuente global/módulo)

---

## 5. Tendencia

Sobre la serie de latencia promedio por día o mes se ajusta una regresión
lineal simple:

```text
y = intercepto + pendiente * x
```

Se reporta:

- `direccion`: `sube`, `baja`, `estable` o `insuficiente`.
- `cambio_pct` entre el primer y el último punto.
- `pendiente_ms_por_periodo`.
- `r2` para saber qué tanto explica la recta.
- `puntos_usados`.

El criterio de “estable” es ±5%. Si hay menos de dos puntos con datos, el
resultado es `insuficiente` y no se inventa una tendencia.

---

## 6. Evaluación del detector

### Dataset sintético etiquetado

`generar_dataset_sintetico()` crea lecturas con:

- Tres módulos con perfiles distintos: `camara`, `sensor`, `audio`.
- Latencia y memoria con distribución normal.
- Un porcentaje de anomalías fuertes: latencia 4–8× o memoria 5–25%.
- Un porcentaje de **ruido normal** (picos altos no etiquetados) para medir
  falsos positivos de forma realista.
- Semilla configurable para reproducibilidad.

### Métricas

- **Precisión**: de lo que el detector marcó, cuánto era anomalía real.
- **Recall**: de las anomalías reales, cuántas detectó.
- **F1**: media armónica de precisión y recall.
- **Exactitud**: aciertos totales.
- **Matriz de confusión**: TP, FP, FN, TN.

### Resultado de referencia

Con `n=400`, `contaminacion=0.05`, `ruido=0.01`, `semilla=42`, `umbral=3.5`:

| Métrica | Valor |
|---|---|
| Precisión | ~0.85 |
| Recall | ~1.00 |
| F1 | ~0.92 |
| Exactitud | ~0.99 |

Los valores exactos pueden variar si se cambian los parámetros. La evaluación
es reproducible con la misma semilla.

### Limitaciones

- Es un dataset sintético, no una validación con datos reales etiquetados por
  especialistas.
- El detector es univariado por métrica y módulo; no modela correlaciones.
- Un cambio de carga o firmware puede requerir recalcular la línea base.
- El ruido normal genera falsos positivos; el umbral permite ajustar el
  equilibrio entre precisión y recall.

---

## 7. Conocimiento accionable

El módulo convierte las métricas anteriores en hallazgos con severidad y acción:

| Hallazgo | Severidad | Acción sugerida |
|---|---|---|
| Latencia sin variación | Alta | Medir latencia real o simular variación; revisar firmware |
| Datos poco confiables | Alta | Revisar sensor, frecuencia y nulos |
| Anomalías estadísticas | Alta/Media | Revisar lecturas y estado del dispositivo |
| Latencia en aumento | Media | Revisar carga, WiFi y temperatura |
| Dispositivos sin ping | Alta | Revisar energía, red y credenciales |
| Sin anomalías | Info | Mantener monitoreo |
| Calidad mejorable | Media | Completar campos y revisar alertas |

Estos hallazgos se muestran en `/admin/iot?tab=hallazgos` y el agente los
responde con la frase “¿Qué descubriste?”.

---

## 8. Cómo reproducirlo

### Insertar datos realistas

```bash
cd backend
python scripts/simular_telemetria.py --registros 400 --dias 7 --contaminacion 0.05
```

Esto inserta telemetría variada y etiquetada. No borra los datos existentes.

### Ejecutar el ETL

Desde `/admin/iot` o el agente, o por API:

```bash
curl -X POST https://zaas.example.com/api/v1/admin/ecbd/etl \
  -H "Content-Type: application/json" \
  -H "X-CSRFToken: <token>" \
  -d '{"confirmar": true}'
```

### Ver hallazgos

```text
GET /api/v1/admin/ecbd/hallazgos?periodo=mes
GET /api/v1/admin/ecbd/calidad?periodo=mes
GET /api/v1/admin/ecbd/evaluacion
```

### Preguntar al agente

- “¿Qué descubriste?”
- “¿Qué tan confiables son los datos?”
- “Detecta anomalías”
- “Evalúa el detector”
- “¿Cuál es la salud financiera del marketplace?”
- “¿Qué contratos están en riesgo?”
- “¿Qué tecnologías son más demandadas?”
- “Genera un dataset de contratos en riesgo”

### Conocimiento de negocio (OLTP)

Además de la telemetría, el ECBD consulta las tablas transaccionales del
marketplace sin modificarlas:

| Fuente | Conocimiento extraído |
|---|---|
| `contrato`, `pago`, `liberacion` | Monto retenido en Escrow vs. liberado y tasa de finalización/cancelación. |
| `disputa`, `incidencia` | Tasa de conflictividad y tiempo promedio de resolución. |
| `oferta_trabajo`, `postulacion`, `tecnologia` | Top 5 de tecnologías demandadas y presupuesto promedio por oferta. |
| `entregable`, `contrato` | Contratos activos con entregables vencidos, sin revisar o sin registrar. |
| `contrato`, `entregable`, `calificacion` | Dataset `contratos_riesgo` para clasificación/regresión. |
| `proyecto`, `categoria`, `tecnologia`, `solicitud_demo` | Dataset `demanda_tecnologias` para análisis de mercado. |

Las herramientas MCP asociadas son `obtener_metricas_marketplace` y
`exportar_dataset_contratos`. El agente determinista las expone como
`metricas_marketplace`, `riesgo_contratos` y `dataset_negocio`.

---

## 9. Valor para Zaas

El ECBD no compite con el dashboard: lo explica y lo convierte en decisiones.

- **SLA**: detectar latencia por encima de lo pactado.
- **Incidencias**: adjuntar evidencia de telemetría.
- **Disputas**: demostrar si el servicio se degradó.
- **Mantenimiento**: anticipar dispositivos con memoria baja o latencia creciente.
- **Calidad**: saber cuándo los datos no permiten concluir nada.

El siguiente paso natural es conectar un hallazgo de severidad alta con una
incidencia y una notificación al administrador.
