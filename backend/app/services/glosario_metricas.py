"""Glosario de métricas del ECBD.

El agente usa este catálogo para explicar qué significa cada indicador, cómo se
calcula y cuáles son sus limitaciones. Mantener las definiciones junto al
código evita que la documentación y las respuestas del agente se separen.
"""

from __future__ import annotations

import re
import unicodedata


class MetricaDesconocida(ValueError):
    """Se lanza cuando se pide una métrica que no está en el glosario."""


def _normalizar(texto: str) -> str:
    base = unicodedata.normalize('NFKD', texto or '')
    sin_acentos = ''.join(c for c in base if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', sin_acentos.lower()).strip()


GLOSARIO = {
    'registros': {
        'nombre': 'Registros totales',
        'definicion': 'Cantidad de lecturas o eventos recibidos en el periodo.',
        'formula': 'COUNT(telemetria_ecbd.id_registro)',
        'unidad': 'registros',
        'fuente': 'telemetria_ecbd',
        'caveat': 'Incluye telemetría y eventos de anomalía.',
        'alias': ('total_registros', 'registros', 'lecturas', 'eventos'),
    },
    'anomalias': {
        'nombre': 'Anomalías detectadas',
        'definicion': 'Registros marcados con anomalia_detectada = true.',
        'formula': 'COUNT(*) WHERE anomalia_detectada = true',
        'unidad': 'registros',
        'fuente': 'telemetria_ecbd',
        'caveat': (
            'El endpoint /api/v1/dispositivos/evento marca la anomalía '
            'automáticamente; no es un modelo de detección.'
        ),
        'alias': ('total_anomalias', 'anomalias', 'alertas'),
    },
    'latencia_promedio': {
        'nombre': 'Latencia promedio',
        'definicion': 'Promedio aritmético de latencia_ms de los registros del periodo.',
        'formula': 'AVG(telemetria_ecbd.latencia_ms)',
        'unidad': 'ms',
        'fuente': 'telemetria_ecbd',
        'caveat': (
            'El ETL convierte valores inválidos en 0; revisa las anomalías antes '
            'de concluir que el sistema mejoró.'
        ),
        'alias': ('latencia_promedio_ms', 'latencia', 'latencia promedio'),
    },
    'latencia_maxima': {
        'nombre': 'Latencia máxima',
        'definicion': 'Valor máximo de latencia_ms registrado en el periodo.',
        'formula': 'MAX(telemetria_ecbd.latencia_ms)',
        'unidad': 'ms',
        'fuente': 'telemetria_ecbd',
        'caveat': 'Un solo registro atípico puede elevar el máximo.',
        'alias': ('latencia_maxima_ms', 'maxima', 'pico de latencia'),
    },
    'memoria_libre': {
        'nombre': 'Memoria libre promedio',
        'definicion': 'Promedio de memoria_libre_kb reportada por los dispositivos.',
        'formula': 'AVG(telemetria_ecbd.memoria_libre_kb)',
        'unidad': 'KB',
        'fuente': 'telemetria_ecbd',
        'caveat': 'No todos los dispositivos reportan memoria; los nulos no cuentan.',
        'alias': ('memoria_libre_kb', 'memoria', 'ram libre'),
    },
    'dispositivos_sin_ping': {
        'nombre': 'Dispositivos sin ping',
        'definicion': (
            'Dispositivos activos cuyo último ping tiene más de 5 minutos o que '
            'nunca han reportado.'
        ),
        'formula': 'COUNT(*) WHERE activo = true AND ultimo_ping desactualizado',
        'unidad': 'dispositivos',
        'fuente': 'dispositivo_iot',
        'caveat': 'El umbral de 5 minutos es una constante de la aplicación.',
        'alias': ('sin_ping', 'dispositivos sin ping', 'desconectados'),
    },
    'eventos_por_modulo': {
        'nombre': 'Eventos por módulo',
        'definicion': 'Conteo de registros agrupados por modulo_evaluado.',
        'formula': 'GROUP BY telemetria_ecbd.modulo_evaluado',
        'unidad': 'registros',
        'fuente': 'telemetria_ecbd',
        'caveat': 'El ETL normaliza el módulo a minúsculas y usa "general" si falta.',
        'alias': ('modulos', 'por modulo', 'eventos por modulo'),
    },
}


def _indice_alias() -> dict:
    indice = {}
    for clave, ficha in GLOSARIO.items():
        indice[_normalizar(clave)] = clave
        for alias in ficha.get('alias', ()):
            indice[_normalizar(alias)] = clave
    return indice


def listar_metricas() -> list[dict]:
    return [
        {
            'clave': clave,
            'nombre': ficha['nombre'],
            'definicion': ficha['definicion'],
            'unidad': ficha['unidad'],
        }
        for clave, ficha in GLOSARIO.items()
    ]


def obtener_metrica(nombre: str) -> dict:
    texto = _normalizar(nombre)
    if not texto:
        raise MetricaDesconocida('Indica qué métrica quieres que explique.')
    indice = _indice_alias()
    clave = indice.get(texto)
    if clave is None:
        # Coincidencia parcial: "explícame la latencia" o "memoria libre".
        candidatos = [
            valor for alias, valor in indice.items()
            if texto in alias or alias in texto
        ]
        if candidatos:
            clave = candidatos[0]
    if clave is None:
        opciones = ', '.join(ficha['nombre'] for ficha in GLOSARIO.values())
        raise MetricaDesconocida(
            f'No tengo esa métrica en el glosario. Puedo explicar: {opciones}.'
        )
    ficha = dict(GLOSARIO[clave])
    ficha['clave'] = clave
    ficha.pop('alias', None)
    return ficha
