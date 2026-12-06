"""Motor conversacional del agente ECBD de Zaas (basado en reglas, sin LLM).

Traduce mensajes en lenguaje natural a consultas analíticas y acciones
administrativas. El emparejamiento es determinista y auditable: no depende de
un proveedor de IA externo ni de una API key.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta

from app.services.ecbd_analitica import (
    comparar_periodos,
    consultar_telemetria,
    listar_anomalias,
    listar_dispositivos,
    modulos_conocidos,
    obtener_kpis_ecbd,
    obtener_resumen_plataforma,
    obtener_tendencia_latencia,
)
from app.services.ecbd_mineria import (
    analizar_periodo,
    calidad_periodo,
    evaluar_detector,
)
from app.services.ecbd_negocio import (
    detectar_riesgo_contratos,
    exportar_dataset_negocio,
    obtener_metricas_marketplace,
)
from app.services.ecbd_service import (
    exportar_dataset_limpio,
    simular_etl_saneamiento,
)
from app.services.glosario_metricas import MetricaDesconocida, obtener_metrica
from app.services.periodos import resolver_periodo, serializar_periodo

PROMPT_SISTEMA = (
    'Eres el copiloto analítico del ECBD de Zaas. Combinas la telemetría del '
    'ESP32-S3 (latencia, memoria, anomalías y calidad de datos) con el '
    'conocimiento de negocio del marketplace: contratos, pagos en Escrow, '
    'liberaciones, disputas, incidencias, entregables, ofertas, postulaciones '
    'y tecnologías. Respondes con métricas verificables, explicas su origen y, '
    'cuando aplica, su fórmula; señalas cuándo los datos no permiten concluir. '
    'No inventas cifras: toda '
    'cifra proviene de las consultas analíticas del ECBD.'
)

MENSAJE_AYUDA = (
    PROMPT_SISTEMA + '\n\nPuedo ayudarte con:\n'
    '• "¿Cuál es el estado del ECBD?" → KPIs, latencia y anomalías.\n'
    '• "¿Cuál es la salud financiera del marketplace?" → Escrow, disputas y '
    'contratos.\n'
    '• "¿Qué contratos están en riesgo?" → entregables y vencimientos.\n'
    '• "¿Qué tecnologías son más demandadas?" → ofertas y presupuesto.\n'
    '• "Muéstrame la tendencia de latencia de los últimos 7 días".\n'
    '• "¿Qué anomalías hay esta semana?" → alertas recientes.\n'
    '• "¿Qué dispositivos están sin ping?" → salud de dispositivos.\n'
    '• "Compara el ECBD con el periodo anterior".\n'
    '• "Explícame la latencia promedio" → glosario de métricas.\n'
    '• "¿Qué descubriste?" → hallazgos, calidad y anomalías estadísticas.\n'
    '• "¿Qué tan confiables son los datos?" → calidad del dataset.\n'
    '• "Evalúa el detector" → precisión, recall y F1.\n'
    '• "Ejecuta el ETL" → saneamiento con confirmación.\n'
    '• "Genera un dataset de 50 registros" → exportación limpia de telemetría.\n'
    '• "Genera un dataset de contratos en riesgo" → exportación OLTP.\n'
    'Escribe una de esas frases o usa los accesos rápidos.'
)

_REGLAS = [
    {
        'id': 'exportar_dataset_negocio',
        'prioridad': 103,
        'patrones': (
            r'\bdataset\b.*\bcontrat', r'\bcontrat.*\bdataset\b',
            r'\bcsv\b.*\bcontrat', r'\bcontrat.*\bcsv\b',
            r'\bexporta.*\bcontrat', r'\bcontrat.*\bexporta\b',
            r'\bdataset\b.*\btecnolog', r'\btecnolog.*\bdataset\b',
            r'\bdataset\b.*\bdemanda\b', r'\bdemanda\b.*\bdataset\b',
            r'\bcsv\b.*\btecnolog', r'\btecnolog.*\bcsv\b',
            r'\bcsv\b.*\bdemanda\b', r'\bdemanda\b.*\bcsv\b',
            r'\bexporta.*\btecnolog', r'\btecnolog.*\bexporta\b',
            r'\bexporta.*\bdemanda\b', r'\bdemanda.*\bexporta\b',
            r'\bcontratos_riesgo\b', r'\bdemanda_tecnologias\b',
        ),
    },
    {
        'id': 'riesgo_contratos',
        'prioridad': 102,
        'patrones': (
            r'\briesgo\b', r'\bentregable', r'\bvenc', r'\batrasad',
            r'\bretras', r'\bproxim.*\bentrega', r'\bsin revision\b',
        ),
    },
    {
        'id': 'metricas_marketplace',
        'prioridad': 101,
        'patrones': (
            r'\bescrow\b', r'\bmarketplace\b', r'\bfinancier',
            r'\bretenid', r'\bliberad', r'\bdisputa', r'\bconflictividad\b',
            r'\btecnolog', r'\bdemandad', r'\bpresupuesto', r'\bnegocio\b',
            r'\boperativ', r'\bcontratos?\b', r'\bpagos?\b', r'\bdinero\b',
            r'\bsalud\b.*\b(?:negocio|financier|marketplace|operativ)',
        ),
    },
    {
        'id': 'explicar_metrica',
        'prioridad': 100,
        'patrones': (r'\bexplica', r'\bqué es\b', r'\bque es\b', r'\bcómo se calcula\b',
                     r'\bcomo se calcula\b', r'\bdefinición\b', r'\bdefinicion\b'),
    },
    {
        'id': 'evaluar_detector',
        'prioridad': 99,
        'patrones': (r'\beval[uú]a', r'\bevaluar\b', r'\bprecisi[oó]n\b',
                     r'\brecall\b', r'\bf1\b', r'\bdetector\b'),
    },
    {
        'id': 'calidad_datos',
        'prioridad': 98,
        'patrones': (r'\bcalidad\b', r'\bconfiable', r'\bconstante',
                     r'\bsint[eé]tic', r'\bfiable', r'\bdatos raros\b'),
    },
    {
        'id': 'hallazgos_ecbd',
        'prioridad': 97,
        'patrones': (r'\bhallazgo', r'\bdescubr', r'\binsight', r'\bpatr[oó]n',
                     r'\bqu[eé] encontraste', r'\bconocimiento', r'\bminer[ií]a'),
    },
    {
        'id': 'detectar_anomalias',
        'prioridad': 96,
        'patrones': (r'\bdetect', r'\boutlier', r'\bat[ií]pic'),
    },
    {
        'id': 'estado_dispositivos',
        'prioridad': 95,
        'patrones': (r'\bdispositiv', r'\bsin ping\b', r'\bconectad', r'\bonline\b',
                     r'\bnunca report'),
    },
    {
        'id': 'comparar_periodos',
        'prioridad': 90,
        'patrones': (r'\bcompar', r'\bvs\b', r'\bmes pasado\b', r'\bsemana pasada\b',
                     r'\bperiodo anterior\b'),
    },
    {
        'id': 'tendencia_latencia',
        'prioridad': 85,
        'patrones': (r'\btendencia', r'\bevolución\b', r'\bevolucion\b', r'\bsubió\b',
                     r'\bsubio\b', r'\bbajó\b', r'\bbajo\b', r'\bhistóric', r'\bhistoric',
                     r'\bserie\b'),
    },
    {
        'id': 'anomalias_recientes',
        'prioridad': 80,
        'patrones': (r'\banomal', r'\balert', r'\berror'),
    },
    {
        'id': 'resumen_plataforma',
        'prioridad': 70,
        'patrones': (r'\bplataforma', r'\busuarios', r'\bcontratos', r'\bdemos',
                     r'\bincidencias', r'\bdashboard'),
    },
    {
        'id': 'kpis_ecbd',
        'prioridad': 60,
        'patrones': (r'\bestado\b', r'\bkpi', r'\blatencia', r'\bresumen\b',
                     r'\bsalud\b', r'\btelemetría\b', r'\btelemetria\b'),
    },
    {
        'id': 'consultar_telemetria',
        'prioridad': 65,
        'patrones': (r'\búltim', r'\bultim', r'\bregistros\b'),
    },
    {
        'id': 'exportar_dataset',
        'prioridad': 75,
        'patrones': (r'\bdataset', r'\bexporta', r'\bcsv\b', r'\bdescarg'),
    },
    {
        'id': 'ejecutar_etl',
        'prioridad': 40,
        'patrones': (r'\betl\b', r'\bsanea', r'\bpendientes\b', r'\bpipeline'),
    },
]

_MODULOS_COMUNES = (
    'camara', 'cámara', 'sensor', 'audio', 'sistema', 'general',
    'red', 'memoria', 'pantalla', 'display',
)


def _normalizar(texto: str) -> str:
    base = unicodedata.normalize('NFKD', texto or '')
    sin_acentos = ''.join(c for c in base if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', sin_acentos.lower()).strip()


def _coincide(patron: str, texto: str) -> bool:
    return re.search(patron, texto, flags=re.IGNORECASE) is not None


def detectar_intencion(mensaje: str) -> dict:
    """Devuelve la intención dominante y sus parámetros extraídos."""
    texto = _normalizar(mensaje)
    if not texto:
        return {'intencion': 'ayuda', 'parametros': {}, 'limite': 20}

    intencion = 'ayuda'
    for regla in sorted(_REGLAS, key=lambda item: item['prioridad'], reverse=True):
        if any(_coincide(patron, texto) for patron in regla['patrones']):
            intencion = regla['id']
            break

    parametros = _extraer_parametros(texto, intencion)
    return {
        'intencion': intencion,
        'parametros': parametros,
        'limite': parametros.get('limite', 20),
    }


def _extraer_periodo(texto: str, intencion: str) -> dict:
    rango = re.search(
        r'desde\s+(\d{4}-\d{2}-\d{2})\s+(?:hasta|a)\s+(\d{4}-\d{2}-\d{2})',
        texto,
    )
    if rango:
        return {'periodo': 'personalizado', 'desde': rango.group(1), 'hasta': rango.group(2)}

    dias = re.search(r'(?:ultimos?|últimos?)\s+(\d{1,3})\s+dias', texto)
    if dias:
        cantidad = max(1, min(int(dias.group(1)), 366))
        hoy = date.today()
        return {
            'periodo': 'personalizado',
            'desde': (hoy - timedelta(days=cantidad - 1)).isoformat(),
            'hasta': hoy.isoformat(),
        }

    if re.search(r'\bayer\b', texto):
        return {'periodo': 'ayer'}
    if re.search(r'\bhoy\b', texto):
        return {'periodo': 'hoy'}
    if re.search(r'\b(?:este\s+)?a[nñ]o\b', texto):
        return {'periodo': 'anio'}
    if re.search(r'\b(?:este\s+)?mes\b', texto):
        return {'periodo': 'mes'}
    if re.search(r'\b(?:esta\s+)?semana\b', texto):
        return {'periodo': 'semana'}

    if intencion == 'exportar_dataset':
        return {'periodo': 'mes'}
    return {'periodo': 'semana'}


def _extraer_modulo(texto: str):
    # Primero los módulos reales de la base para conservar su escritura
    # (por ejemplo "cámara" con acento) y luego los nombres comunes.
    candidatos = list(modulos_conocidos() or []) + list(_MODULOS_COMUNES)
    normalizados = []
    for candidato in candidatos:
        clave = _normalizar(candidato)
        if clave and clave not in [item[0] for item in normalizados]:
            normalizados.append((clave, candidato))
    for clave, original in normalizados:
        if re.search(rf'\b{re.escape(clave)}\b', texto):
            return original
    return None


def _extraer_dispositivo(texto: str):
    coincidencia = re.search(r'(?:dispositivo|#)\s*(\d{1,9})', texto)
    return int(coincidencia.group(1)) if coincidencia else None


def _extraer_limite(texto: str, intencion: str) -> int:
    coincidencia = re.search(r'(\d{1,4})', texto)
    if coincidencia:
        return max(1, min(int(coincidencia.group(1)), 5000))
    if intencion == 'exportar_dataset':
        return 50
    if intencion in ('anomalias_recientes', 'consultar_telemetria'):
        return 20
    return 20


def _extraer_parametros(texto: str, intencion: str) -> dict:
    parametros = _extraer_periodo(texto, intencion)
    modulo = _extraer_modulo(texto)
    if modulo:
        parametros['modulo'] = modulo
    dispositivo = _extraer_dispositivo(texto)
    if dispositivo:
        parametros['id_dispositivo'] = dispositivo
    parametros['limite'] = _extraer_limite(texto, intencion)
    if intencion == 'explicar_metrica':
        parametros['nombre_metrica'] = texto
    if intencion == 'exportar_dataset_negocio':
        if re.search(r'\btecnolog|\bdemanda\b', texto):
            parametros['tipo_dataset'] = 'demanda_tecnologias'
        else:
            parametros['tipo_dataset'] = 'contratos_riesgo'
    if intencion == 'riesgo_contratos':
        parametros['dias_umbral'] = 5
    return parametros


def _kwargs_periodo(parametros: dict) -> dict:
    return {
        'periodo': parametros.get('periodo', 'semana'),
        'desde': parametros.get('desde'),
        'hasta': parametros.get('hasta'),
    }


def _visualizaciones(*items):
    return [item for item in items if item]


def _kpi(etiqueta, valor, unidad=None):
    return {'etiqueta': etiqueta, 'valor': valor, 'unidad': unidad}


def _tabla(columnas, filas):
    return {'tipo': 'tabla', 'columnas': columnas, 'filas': filas}


def _linea(series, titulo='Tendencia'):
    return {'tipo': 'linea', 'titulo': titulo, 'series': series}


def _barras(items, titulo='Distribución'):
    return {'tipo': 'barras', 'titulo': titulo, 'items': items}


def _formatear_horas(valor):
    return 'sin datos' if valor is None else f'{valor} h'


def _formatear_monto(valor):
    return f"${float(valor or 0):,.2f}"


def _respuesta_kpis(datos: dict) -> dict:
    lineas = [
        f"Registros: {datos['total_registros']}",
        f"Anomalías: {datos['total_anomalias']}",
        f"Latencia promedio: {datos['latencia_promedio_ms']} ms",
        f"Latencia máxima: {datos['latencia_maxima_ms']} ms",
        f"Dispositivos en línea: {datos['dispositivos_activos']} · "
        f"sin ping: {datos['dispositivos_sin_ping']}",
    ]
    modulos = datos.get('eventos_por_modulo') or {}
    if modulos:
        detalle = ', '.join(
            f'{modulo}: {cantidad}' for modulo, cantidad in sorted(modulos.items())
        )
        lineas.append(f'Eventos por módulo: {detalle}')
    visualizaciones = _visualizaciones(
        {
            'tipo': 'kpi',
            'titulo': 'Estado del ECBD',
            'items': [
                _kpi('Registros', datos['total_registros']),
                _kpi('Anomalías', datos['total_anomalias']),
                _kpi('Latencia promedio', datos['latencia_promedio_ms'], 'ms'),
                _kpi('Dispositivos sin ping', datos['dispositivos_sin_ping']),
            ],
        },
        _barras(
            [{'etiqueta': modulo, 'valor': cantidad}
             for modulo, cantidad in sorted(modulos.items())],
            'Eventos por módulo',
        ) if modulos else None,
    )
    return {
        'accion': 'kpis_ecbd',
        'respuesta': 'Este es el estado del ECBD:\n' + '\n'.join(lineas),
        'datos': {
            **datos,
            'visualizaciones': visualizaciones,
            'enlaces': [{'etiqueta': 'Abrir consola IoT', 'to': '/admin/iot'}],
        },
    }


def _respuesta_plataforma(datos: dict) -> dict:
    indicadores = datos['indicadores']
    ecbd = datos['ecbd']
    return {
        'accion': 'resumen_plataforma',
        'respuesta': (
            'Resumen de la plataforma:\n'
            f"Usuarios: {indicadores['usuarios']}\n"
            f"Demos: {indicadores['demos']}\n"
            f"Contratos activos: {indicadores['contratos_activos']}\n"
            f"Incidencias pendientes: {indicadores['incidencias_pendientes']}\n"
            f"ECBD: {ecbd['total_registros']} registros, "
            f"{ecbd['total_anomalias']} anomalías."
        ),
        'datos': {
            **datos,
            'visualizaciones': _visualizaciones({
                'tipo': 'kpi',
                'titulo': 'Plataforma',
                'items': [
                    _kpi('Usuarios', indicadores['usuarios']),
                    _kpi('Demos', indicadores['demos']),
                    _kpi('Contratos activos', indicadores['contratos_activos']),
                    _kpi('Incidencias pendientes', indicadores['incidencias_pendientes']),
                ],
            }),
            'enlaces': [
                {'etiqueta': 'Ver dashboard', 'to': '/dashboard'},
                {'etiqueta': 'Ver consola IoT', 'to': '/admin/iot'},
            ],
        },
    }


def _respuesta_metricas_negocio(datos: dict) -> dict:
    contratos = datos['contratos']
    escrow = datos['escrow']
    disputas = datos['disputas']
    incidencias = datos['incidencias']
    demanda = datos['demanda_tecnologias']
    riesgo = datos['riesgo_contratos']
    top_tecnologias = demanda.get('top_5') or []

    lineas = [
        f"Contratos: {contratos['total']} totales · {contratos['activos']} activos",
        f"Finalizados: {contratos['finalizados']} · cancelados: "
        f"{contratos['cancelados']} · tasa de finalización: "
        f"{contratos['tasa_finalizacion_pct']}%",
        f"Escrow: {_formatear_monto(escrow['monto_retenido_actual'])} retenido · "
        f"{_formatear_monto(escrow['monto_liberado_total'])} liberado · "
        f"{_formatear_monto(escrow['monto_reembolsado_total'])} reembolsado",
        f"Disputas: {disputas['total']} totales · {disputas['abiertas']} abiertas · "
        f"conflictividad: {disputas['tasa_conflictividad_pct']}% · "
        f"resolución promedio: "
        f"{_formatear_horas(disputas['tiempo_promedio_resolucion_horas'])}",
        f"Incidencias: {incidencias['total']} totales · {incidencias['abiertas']} "
        f"abiertas · resolución promedio: "
        f"{_formatear_horas(incidencias['tiempo_promedio_resolucion_horas'])}",
        f"Ofertas: {demanda['total_ofertas']} · presupuesto promedio: "
        f"{_formatear_monto(demanda['presupuesto_promedio_oferta'])}",
    ]
    if top_tecnologias:
        lineas.append(
            'Tecnologías más demandadas: ' + ', '.join(
                f"{item['tecnologia']} ({item['ofertas']} ofertas)"
                for item in top_tecnologias
            )
        )
    if riesgo.get('en_riesgo'):
        lineas.append(
            f"Contratos activos en riesgo: {riesgo['en_riesgo']} "
            f"({riesgo.get('alto', 0)} de nivel alto)"
        )

    return {
        'accion': 'metricas_marketplace',
        'respuesta': 'Salud financiera y operativa del marketplace:\n' + '\n'.join(lineas),
        'datos': {
            **datos,
            'visualizaciones': _visualizaciones(
                {
                    'tipo': 'kpi',
                    'titulo': 'Marketplace Zaas',
                    'items': [
                        _kpi('Contratos activos', contratos['activos']),
                        _kpi('Retenido en Escrow',
                             escrow['monto_retenido_actual'], 'MXN'),
                        _kpi('Liberado',
                             escrow['monto_liberado_total'], 'MXN'),
                        _kpi('Disputas abiertas', disputas['abiertas']),
                        _kpi('Conflictividad',
                             disputas['tasa_conflictividad_pct'], '%'),
                    ],
                },
                _barras(
                    [
                        {'etiqueta': item['tecnologia'], 'valor': item['ofertas']}
                        for item in top_tecnologias
                    ],
                    'Tecnologías más demandadas (ofertas)',
                ) if top_tecnologias else None,
                _tabla(
                    ['Tecnología', 'Ofertas', 'Postulaciones', 'Presupuesto promedio'],
                    [
                        [
                            item['tecnologia'],
                            item['ofertas'],
                            item['postulaciones'],
                            _formatear_monto(item['presupuesto_promedio']),
                        ]
                        for item in top_tecnologias
                    ],
                ) if top_tecnologias else None,
            ),
            'enlaces': [
                {'etiqueta': 'Ver dashboard', 'to': '/dashboard'},
                {'etiqueta': 'Ver contratos', 'to': '/contratos'},
            ],
        },
    }


def _respuesta_riesgo(datos: dict) -> dict:
    resumen = datos['resumen']
    filas = [
        [
            item['id_contrato'],
            item['estado'].replace('_', ' '),
            _formatear_monto(item['costo_acordado']),
            item['entregables_pendientes'],
            item['dias_max_sin_revision'] if item['dias_max_sin_revision'] is not None else '—',
            item['nivel_riesgo'],
            '; '.join(item['motivos']),
        ]
        for item in datos['contratos'][:10]
    ]
    return {
        'accion': 'riesgo_contratos',
        'respuesta': (
            'Riesgo de contratos activos:\n'
            f"Analizados: {resumen['activos_analizados']}\n"
            f"En riesgo: {resumen['en_riesgo']} "
            f"({resumen['alto']} alto · {resumen['medio']} medio)\n"
            f"Entregables pendientes de revisión: {resumen['entregables_pendientes']}"
        ),
        'datos': {
            **datos,
            'visualizaciones': _visualizaciones(
                {
                    'tipo': 'kpi',
                    'titulo': 'Riesgo de contratos',
                    'items': [
                        _kpi('Activos analizados', resumen['activos_analizados']),
                        _kpi('En riesgo', resumen['en_riesgo']),
                        _kpi('Riesgo alto', resumen['alto']),
                        _kpi('Entregables pendientes',
                             resumen['entregables_pendientes']),
                    ],
                },
                _tabla(
                    ['Contrato', 'Estado', 'Monto', 'Pendientes',
                     'Días sin revisión', 'Nivel', 'Motivos'],
                    filas,
                ) if filas else None,
            ),
            'enlaces': [{'etiqueta': 'Ver contratos', 'to': '/contratos'}],
        },
    }


def _respuesta_dataset_negocio(filas: list, parametros: dict) -> dict:
    tipo = parametros.get('tipo_dataset', 'contratos_riesgo')
    if tipo == 'demanda_tecnologias':
        etiqueta = 'demanda de tecnologías'
        columnas = ['ID', 'Proyecto', 'Categoría', 'Stack', 'Precio',
                    'Demos', 'Contratos']
        tabla = [
            [
                fila['id_proyecto'], fila['titulo'], fila['categoria'],
                fila['stack'], _formatear_monto(fila['precio']),
                fila['solicitudes_demo'], fila['contratos_generados'],
            ]
            for fila in filas[:10]
        ]
        enlaces = [{'etiqueta': 'Ver catálogo', 'to': '/catalogo/ofertas'}]
    else:
        etiqueta = 'contratos y riesgo'
        columnas = ['ID', 'Estado', 'Monto', 'Duración', 'Entregables',
                    'Incidencias', 'Disputas', 'Calificación', 'Riesgo']
        tabla = [
            [
                fila['id_contrato'], fila['estado'].replace('_', ' '),
                _formatear_monto(fila['costo_acordado']),
                f"{fila['duracion_dias']} d" if fila['duracion_dias'] is not None else '—',
                fila['entregables_total'], fila['numero_incidencias'],
                fila['numero_disputas'],
                fila['calificacion_final'] if fila['calificacion_final'] is not None else '—',
                fila['nivel_riesgo'] or 'sin riesgo',
            ]
            for fila in filas[:10]
        ]
        enlaces = [{'etiqueta': 'Ver contratos', 'to': '/contratos'}]

    return {
        'accion': 'dataset_negocio',
        'respuesta': (
            f'Preparé {len(filas)} filas del dataset de {etiqueta}.\n'
            'Incluye datos limpios de las tablas OLTP, sin payload de '
            'telemetría. La misma consulta está disponible en el servidor MCP '
            'como CSV.'
        ),
        'datos': {
            'tipo': tipo,
            'total': len(filas),
            'muestra': filas[:5],
            'visualizaciones': _visualizaciones(
                _tabla(columnas, tabla) if tabla else None
            ),
            'enlaces': enlaces,
        },
    }


def _respuesta_tendencia(datos: dict) -> dict:
    resumen = datos['resumen']
    series = [
        {
            'nombre': serie['nombre'],
            'unidad': serie['unidad'],
            'puntos': serie['puntos'],
        }
        for serie in datos['series']
    ]
    # La latencia y los conteos tienen escalas distintas; el chat grafica la
    # latencia y deja los conteos en la tabla/consola para no distorsionar el eje.
    series_chat = [serie for serie in series if serie['nombre'] == 'Latencia promedio']
    return {
        'accion': 'tendencia_latencia',
        'respuesta': (
            f"Tendencia del periodo ({datos['periodo']['etiqueta']}):\n"
            f"Registros: {resumen['total_registros']}\n"
            f"Anomalías: {resumen['total_anomalias']}\n"
            f"Latencia promedio: {resumen['latencia_promedio_ms']} ms"
        ),
        'datos': {
            **datos,
            'visualizaciones': _visualizaciones(_linea(series_chat, 'Latencia promedio')),
            'enlaces': [{'etiqueta': 'Abrir consola IoT', 'to': '/admin/iot'}],
        },
    }


def _respuesta_anomalias(datos: dict) -> dict:
    filas = [
        [
            item['fecha_captura'],
            item['dispositivo'] or f"#{item['id_dispositivo']}",
            item['modulo_evaluado'] or 'general',
            f"{item['latencia_ms']} ms",
            item['resumen_agente'] or 'Sin descripción',
        ]
        for item in datos['anomalias']
    ]
    return {
        'accion': 'anomalias_recientes',
        'respuesta': (
            f"Anomalías del periodo ({datos['periodo']['etiqueta']}): "
            f"{datos['total']} en total. Mostrando {len(filas)}."
        ),
        'datos': {
            **datos,
            'visualizaciones': _visualizaciones(
                _tabla(['Fecha', 'Dispositivo', 'Módulo', 'Latencia', 'Resumen'], filas)
            ),
            'enlaces': [{'etiqueta': 'Ver anomalías', 'to': '/admin/iot'}],
        },
    }


def _respuesta_dispositivos(datos: dict) -> dict:
    filas = [
        [
            f"#{item['id_dispositivo']}",
            item['nombre'],
            item['modelo_hardware'],
            item['estado'].replace('_', ' '),
            item['ultimo_ping'] or 'Nunca',
            item['total_registros'],
        ]
        for item in datos['dispositivos']
    ]
    resumen = datos['resumen']
    return {
        'accion': 'estado_dispositivos',
        'respuesta': (
            f"Dispositivos: {resumen['total']} totales · "
            f"{resumen['en_linea']} en línea · {resumen['sin_ping']} sin ping · "
            f"{resumen['inactivos']} inactivos."
        ),
        'datos': {
            **datos,
            'visualizaciones': _visualizaciones(
                {
                    'tipo': 'kpi',
                    'titulo': 'Salud de dispositivos',
                    'items': [
                        _kpi('Total', resumen['total']),
                        _kpi('En línea', resumen['en_linea']),
                        _kpi('Sin ping', resumen['sin_ping']),
                        _kpi('Inactivos', resumen['inactivos']),
                    ],
                },
                _tabla(
                    ['ID', 'Nombre', 'Modelo', 'Estado', 'Último ping', 'Registros'],
                    filas,
                ),
            ),
            'enlaces': [{'etiqueta': 'Gestionar dispositivos', 'to': '/admin/iot'}],
        },
    }


def _respuesta_comparacion(datos: dict) -> dict:
    variacion = datos['variacion']
    return {
        'accion': 'comparar_periodos',
        'respuesta': (
            f"Comparación ({datos['periodo_actual']['etiqueta']} vs. periodo anterior):\n"
            f"Registros: {datos['actual']['total_registros']} "
            f"({variacion['total_registros_pct']}%)\n"
            f"Anomalías: {datos['actual']['total_anomalias']} "
            f"({variacion['total_anomalias_pct']}%)\n"
            f"Latencia promedio: {datos['actual']['latencia_promedio_ms']} ms "
            f"({variacion['latencia_promedio_pct']}%)"
        ),
        'datos': {
            **datos,
            'visualizaciones': _visualizaciones({
                'tipo': 'kpi',
                'titulo': 'Periodo actual vs. anterior',
                'items': [
                    _kpi('Registros', datos['actual']['total_registros']),
                    _kpi('Anomalías', datos['actual']['total_anomalias']),
                    _kpi('Latencia promedio', datos['actual']['latencia_promedio_ms'], 'ms'),
                ],
            }),
            'enlaces': [{'etiqueta': 'Abrir consola IoT', 'to': '/admin/iot'}],
        },
    }


def _respuesta_glosario(ficha: dict) -> dict:
    return {
        'accion': 'explicar_metrica',
        'respuesta': (
            f"{ficha['nombre']}\n"
            f"Definición: {ficha['definicion']}\n"
            f"Fórmula: {ficha['formula']}\n"
            f"Unidad: {ficha['unidad']}\n"
            f"Fuente: {ficha['fuente']}\n"
            f"Ojo: {ficha['caveat']}"
        ),
        'datos': {
            'metrica': ficha,
            'visualizaciones': _visualizaciones({
                'tipo': 'lista',
                'titulo': ficha['nombre'],
                'items': [
                    ficha['definicion'],
                    f"Fórmula: {ficha['formula']}",
                    f"Unidad: {ficha['unidad']}",
                    f"Fuente: {ficha['fuente']}",
                    ficha['caveat'],
                ],
            }),
        },
    }


def _respuesta_calidad(datos: dict) -> dict:
    calidad = datos['calidad']
    filas = [
        [alerta['severidad'], alerta['codigo'], alerta['mensaje']]
        for alerta in calidad['alertas']
    ]
    return {
        'accion': 'calidad_datos',
        'respuesta': (
            f"Calidad de datos ({datos['periodo']['etiqueta']}): "
            f"{calidad['puntuacion']}/100 · fiabilidad {calidad['fiabilidad']}.\n"
            f"Latencia: {calidad['latencia']['valores_unicos']} valores únicos "
            f"en {calidad['latencia']['con_dato']} lecturas."
        ),
        'datos': {
            **datos,
            'visualizaciones': _visualizaciones(
                {
                    'tipo': 'kpi',
                    'titulo': 'Calidad de datos',
                    'items': [
                        _kpi('Puntuación', calidad['puntuacion']),
                        _kpi('Latencia única', calidad['latencia']['valores_unicos']),
                        _kpi('Nulos de latencia', calidad['latencia']['nulos']),
                        _kpi('Nulos de memoria', calidad['memoria']['nulos']),
                    ],
                },
                _tabla(['Severidad', 'Código', 'Mensaje'], filas),
            ),
            'enlaces': [{'etiqueta': 'Ver hallazgos', 'to': '/admin/iot?tab=hallazgos'}],
        },
    }


def _respuesta_hallazgos(datos: dict) -> dict:
    resumen = datos['resumen']
    insights = datos['insights']
    filas = [
        [item['severidad'], item['titulo'], item['detalle'], item['accion']]
        for item in insights[:8]
    ]
    return {
        'accion': 'hallazgos_ecbd',
        'respuesta': (
            f"Hallazgos del periodo ({datos['periodo']['etiqueta']}):\n"
            f"Registros analizados: {resumen['total_registros']}\n"
            f"Calidad: {resumen['puntuacion_calidad']}/100\n"
            f"Anomalías estadísticas: {resumen['anomalias_detectadas']}\n"
            f"Tendencia: {resumen['tendencia']}\n"
            f"Hallazgos: {resumen['hallazgos']}"
        ),
        'datos': {
            **datos,
            'visualizaciones': _visualizaciones(
                {
                    'tipo': 'kpi',
                    'titulo': 'Hallazgos del ECBD',
                    'items': [
                        _kpi('Calidad', resumen['puntuacion_calidad']),
                        _kpi('Anomalías', resumen['anomalias_detectadas']),
                        _kpi('Tendencia', resumen['tendencia']),
                        _kpi('Hallazgos', resumen['hallazgos']),
                    ],
                },
                _tabla(['Severidad', 'Hallazgo', 'Detalle', 'Acción'], filas),
            ),
            'enlaces': [{'etiqueta': 'Abrir hallazgos', 'to': '/admin/iot?tab=hallazgos'}],
        },
    }


def _respuesta_deteccion(datos: dict) -> dict:
    deteccion = datos['deteccion']
    filas = [
        [
            item['score'],
            item['modulo'],
            item['fecha_captura'],
            f"{item['latencia_ms']} ms",
            f"{item['memoria_libre_kb']} KB",
            '; '.join(item['motivos']),
        ]
        for item in deteccion['anomalias'][:10]
    ]
    return {
        'accion': 'detectar_anomalias',
        'respuesta': (
            f"Detección robusta ({datos['periodo']['etiqueta']}): "
            f"{deteccion['total_anomalias']} anomalías en "
            f"{deteccion['total_evaluados']} registros "
            f"({deteccion['porcentaje_anomalias']}%).\n"
            f"Método: {deteccion['metodo']} · umbral {deteccion['umbral']}."
        ),
        'datos': {
            **datos,
            'visualizaciones': _visualizaciones(
                {
                    'tipo': 'kpi',
                    'titulo': 'Detección de anomalías',
                    'items': [
                        _kpi('Anomalías', deteccion['total_anomalias']),
                        _kpi('Evaluados', deteccion['total_evaluados']),
                        _kpi('Porcentaje', deteccion['porcentaje_anomalias'], '%'),
                        _kpi('Umbral', deteccion['umbral']),
                    ],
                },
                _tabla(
                    ['Score', 'Módulo', 'Fecha', 'Latencia', 'Memoria', 'Motivo'],
                    filas,
                ),
            ),
            'enlaces': [{'etiqueta': 'Ver hallazgos', 'to': '/admin/iot?tab=hallazgos'}],
        },
    }


def _respuesta_evaluacion(datos: dict) -> dict:
    metricas = datos['metricas']
    matriz = datos['matriz_confusion']
    filas = [
        ['Positivo', matriz['verdaderos_positivos'], matriz['falsos_positivos']],
        ['Negativo', matriz['falsos_negativos'], matriz['verdaderos_negativos']],
    ]
    return {
        'accion': 'evaluar_detector',
        'respuesta': (
            'Evaluación del detector sobre un dataset sintético etiquetado:\n'
            f"Precisión: {metricas['precision']}\n"
            f"Recall: {metricas['recall']}\n"
            f"F1: {metricas['f1']}\n"
            f"Exactitud: {metricas['exactitud']}\n"
            'No es una validación con datos reales etiquetados.'
        ),
        'datos': {
            **datos,
            'visualizaciones': _visualizaciones(
                {
                    'tipo': 'kpi',
                    'titulo': 'Evaluación del detector',
                    'items': [
                        _kpi('Precisión', metricas['precision']),
                        _kpi('Recall', metricas['recall']),
                        _kpi('F1', metricas['f1']),
                        _kpi('Exactitud', metricas['exactitud']),
                    ],
                },
                _tabla(
                    ['Real \\ Predicho', 'Positivo', 'Negativo'],
                    filas,
                ),
            ),
            'enlaces': [{'etiqueta': 'Ver evaluación', 'to': '/admin/iot?tab=evaluacion'}],
        },
    }


def _respuesta_telemetria(datos: dict) -> dict:
    filas = [
        [
            item['fecha_captura'],
            item['dispositivo'] or f"#{item['id_dispositivo']}",
            item['modulo_evaluado'] or 'general',
            item['tipo_evento'],
            item['latencia_ms'],
            'Sí' if item['anomalia_detectada'] else 'No',
        ]
        for item in datos['registros']
    ]
    return {
        'accion': 'consultar_telemetria',
        'respuesta': (
            f"Últimos registros ({datos['periodo']['etiqueta']}): "
            f"{datos['total']} en total. Mostrando {len(filas)}."
        ),
        'datos': {
            **datos,
            'visualizaciones': _visualizaciones(
                _tabla(
                    ['Fecha', 'Dispositivo', 'Módulo', 'Tipo', 'Latencia', 'Anomalía'],
                    filas,
                )
            ),
            'enlaces': [{'etiqueta': 'Ver telemetría', 'to': '/admin/iot'}],
        },
    }


def _respuesta_dataset(filas: list, parametros: dict) -> dict:
    info = resolver_periodo(
        parametros.get('periodo', 'semana'),
        parametros.get('desde'),
        parametros.get('hasta'),
    )
    tabla = [
        [
            fila['id_registro'],
            fila['modulo_evaluado'] or 'general',
            fila['latencia_ms'],
            'Sí' if fila['anomalia_detectada'] else 'No',
            fila['fecha_captura'],
        ]
        for fila in filas[:10]
    ]
    return {
        'accion': 'dataset',
        'respuesta': (
            f'Exporté {len(filas)} registros limpios del periodo '
            f'"{info["etiqueta"]}".\n'
            'La vista previa no incluye payload_crudo.'
        ),
        'datos': {
            'periodo': serializar_periodo(info),
            'total': len(filas),
            'muestra': filas[:5],
            'visualizaciones': _visualizaciones(
                _tabla(
                    ['ID', 'Módulo', 'Latencia', 'Anomalía', 'Fecha'],
                    tabla,
                )
            ),
            'enlaces': [{'etiqueta': 'Descargar dataset', 'to': '/admin/iot'}],
        },
    }


def _respuesta_etl_confirmacion(datos: dict) -> dict:
    return {
        'accion': 'etl_confirmacion',
        'respuesta': (
            'Voy a ejecutar el ETL de saneamiento.\n'
            f"Pendientes: {datos['total_procesados']}\n"
            f"Saneables: {datos['saneados']}\n"
            f"Descartables: {datos['descartados']}\n"
            '¿Confirmas la ejecución?'
        ),
        'datos': {
            'resumen': datos,
            'confirmacion': {
                'pendientes': datos['total_procesados'],
                'saneados': datos['saneados'],
                'descartados': datos['descartados'],
            },
            'visualizaciones': _visualizaciones({
                'tipo': 'kpi',
                'titulo': 'ETL pendiente',
                'items': [
                    _kpi('Pendientes', datos['total_procesados']),
                    _kpi('Saneables', datos['saneados']),
                    _kpi('Descartables', datos['descartados']),
                ],
            }),
        },
    }


def construir_respuesta_etl(datos: dict) -> dict:
    return {
        'accion': 'etl',
        'respuesta': (
            'Pipeline ETL ejecutado.\n'
            f"Saneados: {datos.get('saneados', 0)}\n"
            f"Descartados: {datos.get('descartados', 0)}\n"
            f"Total procesados: {datos.get('total_procesados', 0)}"
        ),
        'datos': {
            **datos,
            'visualizaciones': _visualizaciones({
                'tipo': 'kpi',
                'titulo': 'Resultado del ETL',
                'items': [
                    _kpi('Saneados', datos.get('saneados', 0)),
                    _kpi('Descartados', datos.get('descartados', 0)),
                    _kpi('Total', datos.get('total_procesados', 0)),
                ],
            }),
        },
    }


def responder(mensaje: str, es_admin: bool = False) -> dict:
    """Resuelve un mensaje del usuario y devuelve la respuesta del agente."""
    if not es_admin:
        return {
            'accion': 'denegado',
            'respuesta': 'El agente ECBD solo está disponible para administradores.',
            'datos': None,
        }

    deteccion = detectar_intencion(mensaje)
    intencion = deteccion['intencion']
    parametros = deteccion['parametros']
    periodo_kwargs = _kwargs_periodo(parametros)
    modulo = parametros.get('modulo')
    id_dispositivo = parametros.get('id_dispositivo')

    if intencion == 'metricas_marketplace':
        return _respuesta_metricas_negocio(obtener_metricas_marketplace())

    if intencion == 'riesgo_contratos':
        return _respuesta_riesgo(detectar_riesgo_contratos(
            dias_umbral=parametros.get('dias_umbral', 5),
            limite=parametros.get('limite', 20),
        ))

    if intencion == 'exportar_dataset_negocio':
        filas = exportar_dataset_negocio(
            tipo=parametros.get('tipo_dataset', 'contratos_riesgo'),
            limite=parametros.get('limite', 50),
            formato='json',
        )
        return _respuesta_dataset_negocio(filas, parametros)

    if intencion == 'hallazgos_ecbd':
        datos = analizar_periodo(
            **periodo_kwargs, modulo=modulo, id_dispositivo=id_dispositivo
        )
        return _respuesta_hallazgos(datos)

    if intencion == 'calidad_datos':
        datos = calidad_periodo(
            **periodo_kwargs, modulo=modulo, id_dispositivo=id_dispositivo
        )
        return _respuesta_calidad(datos)

    if intencion == 'detectar_anomalias':
        datos = analizar_periodo(
            **periodo_kwargs, modulo=modulo, id_dispositivo=id_dispositivo
        )
        return _respuesta_deteccion(datos)

    if intencion == 'evaluar_detector':
        return _respuesta_evaluacion(evaluar_detector())

    if intencion == 'kpis_ecbd':
        datos = obtener_kpis_ecbd(
            **periodo_kwargs, modulo=modulo, id_dispositivo=id_dispositivo
        )
        return _respuesta_kpis(datos)

    if intencion == 'resumen_plataforma':
        datos = obtener_resumen_plataforma(**periodo_kwargs)
        return _respuesta_plataforma(datos)

    if intencion == 'tendencia_latencia':
        datos = obtener_tendencia_latencia(
            **periodo_kwargs, modulo=modulo, id_dispositivo=id_dispositivo
        )
        return _respuesta_tendencia(datos)

    if intencion == 'anomalias_recientes':
        datos = listar_anomalias(
            **periodo_kwargs,
            modulo=modulo,
            id_dispositivo=id_dispositivo,
            limite=parametros.get('limite', 20),
        )
        return _respuesta_anomalias(datos)

    if intencion == 'estado_dispositivos':
        datos = listar_dispositivos()
        return _respuesta_dispositivos(datos)

    if intencion == 'comparar_periodos':
        datos = comparar_periodos(
            **periodo_kwargs, modulo=modulo, id_dispositivo=id_dispositivo
        )
        return _respuesta_comparacion(datos)

    if intencion == 'explicar_metrica':
        try:
            ficha = obtener_metrica(parametros.get('nombre_metrica', mensaje))
        except MetricaDesconocida as error:
            return {
                'accion': 'explicar_metrica',
                'respuesta': str(error),
                'datos': None,
            }
        return _respuesta_glosario(ficha)

    if intencion == 'consultar_telemetria':
        datos = consultar_telemetria(
            **periodo_kwargs,
            modulo=modulo,
            id_dispositivo=id_dispositivo,
            limite=parametros.get('limite', 20),
        )
        return _respuesta_telemetria(datos)

    if intencion == 'exportar_dataset':
        info = resolver_periodo(**periodo_kwargs)
        filas = exportar_dataset_limpio(
            limite=parametros.get('limite', 50),
            desde=info['desde'],
            hasta=info['hasta'],
            modulo=modulo,
            id_dispositivo=id_dispositivo,
            incluir_payload=False,
        )
        return _respuesta_dataset(filas, parametros)

    if intencion == 'ejecutar_etl':
        datos = simular_etl_saneamiento()
        return _respuesta_etl_confirmacion(datos)

    return {'accion': 'ayuda', 'respuesta': MENSAJE_AYUDA, 'datos': None}
