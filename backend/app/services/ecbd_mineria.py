"""Capa de minería y evaluación del ECBD.

El módulo implementa un flujo KDD acotado y auditable:

1. Selección: lecturas del periodo y filtros.
2. Calidad: valores constantes, nulos y frecuencia.
3. Minería: z-score robusto (mediana/MAD) por módulo y tendencia lineal.
4. Evaluación: dataset sintético etiquetado con precisión, recall y F1.
5. Conocimiento: hallazgos accionables para el administrador.

No usa LLM ni servicios externos. Las decisiones son reproducibles y se pueden
explicar con las fórmulas y los parámetros expuestos en cada respuesta.
"""

from __future__ import annotations

import random
import statistics
from collections import Counter
from datetime import datetime, timedelta

from app.extensions import db
from app.models.iot import TelemetriaECBD
from app.services.ecbd_analitica import (
    listar_dispositivos,
    obtener_kpis_ecbd,
    obtener_tendencia_latencia,
)
from app.services.periodos import resolver_periodo, serializar_periodo

METODO_ANOMALIAS = 'z-score robusto (mediana/MAD, respaldo IQR/desviación)'
UMBRAL_POR_DEFECTO = 3.5
MIN_MUESTRAS_POR_DEFECTO = 20


def _numero(valor, decimales=2):
    if valor is None:
        return 0.0
    return round(float(valor), decimales)


def _percentil(valores, proporcion):
    if not valores:
        return 0.0
    ordenados = sorted(valores)
    if len(ordenados) == 1:
        return float(ordenados[0])
    posicion = (len(ordenados) - 1) * proporcion
    inferior = int(posicion)
    superior = min(inferior + 1, len(ordenados) - 1)
    peso = posicion - inferior
    return float(ordenados[inferior] * (1 - peso) + ordenados[superior] * peso)


def estadisticas_robustas(valores):
    """Mediana, MAD, IQR y desviación de una muestra."""
    limpios = [float(valor) for valor in valores if valor is not None]
    if not limpios:
        return {
            'n': 0, 'mediana': 0.0, 'mad': 0.0, 'q1': 0.0, 'q3': 0.0,
            'iqr': 0.0, 'desviacion': 0.0, 'minimo': 0.0, 'maximo': 0.0,
        }
    mediana = statistics.median(limpios)
    desviaciones = [abs(valor - mediana) for valor in limpios]
    mad = statistics.median(desviaciones)
    q1 = _percentil(limpios, 0.25)
    q3 = _percentil(limpios, 0.75)
    return {
        'n': len(limpios),
        'mediana': round(mediana, 3),
        'mad': round(mad, 3),
        'q1': round(q1, 3),
        'q3': round(q3, 3),
        'iqr': round(q3 - q1, 3),
        'desviacion': round(statistics.pstdev(limpios), 3),
        'minimo': round(min(limpios), 3),
        'maximo': round(max(limpios), 3),
    }


def _escala_robusta(stats):
    if stats['mad'] > 0:
        return stats['mad'], 'mad'
    if stats['iqr'] > 0:
        return stats['iqr'] / 1.349, 'iqr'
    if stats['desviacion'] > 0:
        return stats['desviacion'], 'desviacion'
    return 0.0, 'constante'


def _score_robusto(valor, stats, direccion):
    """Devuelve un score >= 0; solo penaliza la cola indicada."""
    if valor is None or stats['n'] == 0:
        return 0.0
    mediana = stats['mediana']
    if direccion == 'alta' and valor <= mediana:
        return 0.0
    if direccion == 'baja' and valor >= mediana:
        return 0.0
    escala, origen = _escala_robusta(stats)
    if escala == 0:
        return 0.0 if valor == mediana else 99.0
    score = 0.6745 * abs(float(valor) - mediana) / escala
    return round(score, 3)


def _clave_modulo(registro):
    return (registro.get('modulo') or registro.get('modulo_evaluado') or 'general')


def _baseline_por_modulo(registros):
    grupos = {}
    for registro in registros:
        grupos.setdefault(_clave_modulo(registro), []).append(registro)
    return grupos


def detectar_anomalias_robustas(registros, umbral=UMBRAL_POR_DEFECTO,
                                min_muestras=MIN_MUESTRAS_POR_DEFECTO):
    """Detecta outliers de latencia alta y memoria baja por módulo."""
    try:
        umbral = float(umbral)
    except (TypeError, ValueError):
        umbral = UMBRAL_POR_DEFECTO
    umbral = max(1.0, min(umbral, 10.0))
    try:
        min_muestras = max(3, int(min_muestras))
    except (TypeError, ValueError):
        min_muestras = MIN_MUESTRAS_POR_DEFECTO

    grupos = _baseline_por_modulo(registros)
    global_latencia = estadisticas_robustas(
        [r.get('latencia_ms') for r in registros]
    )
    global_memoria = estadisticas_robustas(
        [r.get('memoria_libre_kb') for r in registros if r.get('memoria_libre_kb') is not None]
    )

    por_modulo = {}
    anomalias = []
    advertencias = []
    for modulo, filas in grupos.items():
        latencias = [r.get('latencia_ms') for r in filas]
        memorias = [r.get('memoria_libre_kb') for r in filas if r.get('memoria_libre_kb') is not None]
        stats_latencia = estadisticas_robustas(latencias)
        stats_memoria = estadisticas_robustas(memorias)
        usa_global = stats_latencia['n'] < min_muestras
        baseline_latencia = global_latencia if usa_global else stats_latencia
        baseline_memoria = global_memoria if usa_global else stats_memoria
        if baseline_latencia['n'] < min_muestras:
            advertencias.append(
                f'El módulo {modulo} tiene {baseline_latencia["n"]} muestras; '
                f'se requieren al menos {min_muestras} para una línea base estable.'
            )
        por_modulo[modulo] = {
            'muestras': len(filas),
            'usa_baseline_global': usa_global,
            'latencia': stats_latencia,
            'memoria': stats_memoria,
        }

        for indice, registro in enumerate(filas):
            score_latencia = _score_robusto(
                registro.get('latencia_ms'), baseline_latencia, 'alta'
            )
            score_memoria = _score_robusto(
                registro.get('memoria_libre_kb'), baseline_memoria, 'baja'
            )
            score = max(score_latencia, score_memoria)
            if score < umbral:
                continue
            motivos = []
            if score_latencia >= umbral:
                motivos.append(
                    f'latencia {registro.get("latencia_ms")} ms por encima de '
                    f'la mediana {baseline_latencia["mediana"]} ms'
                )
            if score_memoria >= umbral:
                motivos.append(
                    f'memoria {registro.get("memoria_libre_kb")} KB por debajo '
                    f'de la mediana {baseline_memoria["mediana"]} KB'
                )
            anomalias.append({
                'indice': registro.get('indice', indice),
                'id_registro': registro.get('id_registro'),
                'id_dispositivo': registro.get('id_dispositivo'),
                'modulo': modulo,
                'fecha_captura': registro.get('fecha_captura'),
                'latencia_ms': registro.get('latencia_ms'),
                'memoria_libre_kb': registro.get('memoria_libre_kb'),
                'score': score,
                'motivos': motivos,
                'baseline': {
                    'latencia_mediana_ms': baseline_latencia['mediana'],
                    'memoria_mediana_kb': baseline_memoria['mediana'],
                    'fuente': 'global' if usa_global else 'modulo',
                },
            })

    anomalias.sort(key=lambda item: item['score'], reverse=True)
    return {
        'metodo': METODO_ANOMALIAS,
        'umbral': umbral,
        'min_muestras': min_muestras,
        'total_evaluados': len(registros),
        'total_anomalias': len(anomalias),
        'porcentaje_anomalias': round(
            (len(anomalias) / len(registros)) * 100, 2
        ) if registros else 0.0,
        'por_modulo': por_modulo,
        'anomalias': anomalias,
        'advertencias': advertencias,
    }


def _generar_registros_sinteticos(n=400, contaminacion=0.05, semilla=42,
                                  ruido_normal=0.01):
    try:
        n = max(30, min(int(n), 5000))
    except (TypeError, ValueError):
        n = 400
    try:
        contaminacion = max(0.01, min(float(contaminacion), 0.4))
    except (TypeError, ValueError):
        contaminacion = 0.05
    try:
        ruido_normal = max(0.0, min(float(ruido_normal), 0.2))
    except (TypeError, ValueError):
        ruido_normal = 0.01
    rng = random.Random(int(semilla) if semilla is not None else 42)

    perfiles = {
        'camara': {'latencia': 45.0, 'sd_latencia': 6.0, 'memoria': 180000.0, 'sd_memoria': 12000.0},
        'sensor': {'latencia': 18.0, 'sd_latencia': 3.0, 'memoria': 220000.0, 'sd_memoria': 10000.0},
        'audio': {'latencia': 80.0, 'sd_latencia': 12.0, 'memoria': 150000.0, 'sd_memoria': 15000.0},
    }
    modulos = list(perfiles)
    inicio = datetime(2026, 1, 1, 0, 0, 0)
    registros = []
    for indice in range(n):
        modulo = rng.choice(modulos)
        perfil = perfiles[modulo]
        latencia = max(1.0, rng.gauss(perfil['latencia'], perfil['sd_latencia']))
        memoria = max(1000.0, rng.gauss(perfil['memoria'], perfil['sd_memoria']))
        anomalia_real = rng.random() < contaminacion
        tipo_anomalia = None
        if anomalia_real:
            if rng.random() < 0.7:
                latencia *= rng.uniform(4.0, 8.0)
                tipo_anomalia = 'latencia_alta'
            else:
                memoria *= rng.uniform(0.05, 0.25)
                tipo_anomalia = 'memoria_baja'
        elif rng.random() < ruido_normal:
            # Picos altos no etiquetados como anomalía: sirven para medir
            # falsos positivos del detector en la evaluación.
            if rng.random() < 0.7:
                latencia *= rng.uniform(1.8, 2.8)
            else:
                memoria *= rng.uniform(0.4, 0.6)
        registros.append({
            'indice': indice,
            'id_registro': indice + 1,
            'id_dispositivo': 1,
            'modulo': modulo,
            'latencia_ms': round(latencia, 2),
            'memoria_libre_kb': int(memoria),
            'fecha_captura': (inicio + timedelta(minutes=5 * indice)).isoformat() + 'Z',
            'anomalia_real': anomalia_real,
            'tipo_anomalia': tipo_anomalia,
        })

    if not any(registro['anomalia_real'] for registro in registros):
        registros[0]['anomalia_real'] = True
        registros[0]['tipo_anomalia'] = 'latencia_alta'
        registros[0]['latencia_ms'] = round(registros[0]['latencia_ms'] * 5, 2)
    return registros


def generar_dataset_sintetico(n=400, contaminacion=0.05, semilla=42,
                              ruido_normal=0.01):
    """Genera un dataset etiquetado para evaluar el detector."""
    return _generar_registros_sinteticos(n, contaminacion, semilla, ruido_normal)


def _ratio(numerador, denominador):
    return round(numerador / denominador, 4) if denominador else 0.0


def evaluar_detector(dataset=None, umbral=UMBRAL_POR_DEFECTO,
                     min_muestras=MIN_MUESTRAS_POR_DEFECTO,
                     n=400, contaminacion=0.05, semilla=42,
                     ruido_normal=0.01):
    """Evalúa el detector contra un dataset sintético con etiquetas conocidas."""
    if dataset is None:
        dataset = _generar_registros_sinteticos(
            n, contaminacion, semilla, ruido_normal
        )
    resultado = detectar_anomalias_robustas(
        dataset, umbral=umbral, min_muestras=min_muestras
    )
    detectados = {item['indice'] for item in resultado['anomalias']}
    verdaderos_positivos = 0
    falsos_positivos = 0
    falsos_negativos = 0
    verdaderos_negativos = 0
    for posicion, registro in enumerate(dataset):
        real = bool(registro.get('anomalia_real'))
        predicho = posicion in detectados or registro.get('indice') in detectados
        if real and predicho:
            verdaderos_positivos += 1
        elif real and not predicho:
            falsos_negativos += 1
        elif not real and predicho:
            falsos_positivos += 1
        else:
            verdaderos_negativos += 1

    precision = _ratio(verdaderos_positivos, verdaderos_positivos + falsos_positivos)
    recall = _ratio(verdaderos_positivos, verdaderos_positivos + falsos_negativos)
    f1 = _ratio(2 * precision * recall, precision + recall)
    exactitud = _ratio(
        verdaderos_positivos + verdaderos_negativos, len(dataset)
    )
    return {
        'dataset': {
            'tipo': 'sintetico_etiquetado',
            'total': len(dataset),
            'anomalias_reales': verdaderos_positivos + falsos_negativos,
            'contaminacion_objetivo': contaminacion,
            'ruido_normal': ruido_normal,
            'semilla': semilla,
            'umbral': resultado['umbral'],
        },
        'metodo': resultado['metodo'],
        'matriz_confusion': {
            'verdaderos_positivos': verdaderos_positivos,
            'falsos_positivos': falsos_positivos,
            'falsos_negativos': falsos_negativos,
            'verdaderos_negativos': verdaderos_negativos,
        },
        'metricas': {
            'precision': precision,
            'recall': recall,
            'f1': f1,
            'exactitud': exactitud,
        },
        'anomalias_detectadas': resultado['total_anomalias'],
        'ejemplos': resultado['anomalias'][:5],
        'limitaciones': [
            'La evaluación usa datos sintéticos etiquetados; no sustituye una validación con datos reales etiquetados por especialistas.',
            'El detector es univariado por métrica y módulo; no modela correlaciones entre latencia, memoria y otros sensores.',
            'Un cambio de carga o de firmware puede requerir recalcular la línea base.',
        ],
    }


def calcular_calidad_datos(registros):
    """Puntúa la confiabilidad de los datos y explica las alertas."""
    total = len(registros)
    if not total:
        return {
            'total': 0,
            'puntuacion': 0,
            'fiabilidad': 'sin_datos',
            'alertas': [{
                'codigo': 'sin_datos',
                'severidad': 'alta',
                'mensaje': 'No hay registros en el periodo seleccionado.',
            }],
            'latencia': {'con_dato': 0, 'nulos': 0, 'valores_unicos': 0, 'ratio_constante': 0.0},
            'memoria': {'con_dato': 0, 'nulos': 0, 'valores_unicos': 0},
        }

    latencias = [r.get('latencia_ms') for r in registros if r.get('latencia_ms') is not None]
    memorias = [r.get('memoria_libre_kb') for r in registros if r.get('memoria_libre_kb') is not None]
    conteo_latencia = Counter(round(float(valor), 3) for valor in latencias)
    maximo_conteo = max(conteo_latencia.values()) if conteo_latencia else 0
    ratio_constante = _ratio(maximo_conteo, len(latencias)) if latencias else 0.0
    valores_unicos = len(conteo_latencia)
    nulos_latencia = total - len(latencias)
    nulos_memoria = total - len(memorias)

    puntuacion = 100
    alertas = []
    if nulos_latencia:
        penalizacion = min(25, round((nulos_latencia / total) * 40))
        puntuacion -= penalizacion
        alertas.append({
            'codigo': 'latencia_nula',
            'severidad': 'media' if nulos_latencia / total < 0.3 else 'alta',
            'mensaje': f'{nulos_latencia} registros no reportan latencia.',
        })
    if latencias and valores_unicos <= 1:
        puntuacion -= 40
        alertas.append({
            'codigo': 'latencia_constante',
            'severidad': 'alta',
            'mensaje': 'Todos los registros tienen la misma latencia; el sensor puede estar simulado o bloqueado.',
        })
    elif ratio_constante >= 0.9:
        puntuacion -= 20
        alertas.append({
            'codigo': 'latencia_casi_constante',
            'severidad': 'media',
            'mensaje': f'El {round(ratio_constante * 100)}% de las lecturas repite el mismo valor de latencia.',
        })
    if nulos_memoria:
        porcentaje = nulos_memoria / total
        if porcentaje >= 0.5:
            puntuacion -= 10
            alertas.append({
                'codigo': 'memoria_incompleta',
                'severidad': 'media',
                'mensaje': f'{nulos_memoria} registros no reportan memoria.',
            })
    if total < 20:
        puntuacion -= 20
        alertas.append({
            'codigo': 'muestras_insuficientes',
            'severidad': 'media',
            'mensaje': f'Solo hay {total} registros; se recomiendan al menos 20 para una línea base estable.',
        })

    puntuacion = max(0, min(100, puntuacion))
    fiabilidad = 'alta' if puntuacion >= 80 else 'media' if puntuacion >= 50 else 'baja'
    if latencias and valores_unicos <= 1:
        fiabilidad = 'baja'
    if not alertas:
        alertas.append({
            'codigo': 'sin_alertas',
            'severidad': 'info',
            'mensaje': 'La calidad de los datos es adecuada para el análisis.',
        })
    return {
        'total': total,
        'puntuacion': puntuacion,
        'fiabilidad': fiabilidad,
        'alertas': alertas,
        'latencia': {
            'con_dato': len(latencias),
            'nulos': nulos_latencia,
            'valores_unicos': valores_unicos,
            'ratio_constante': ratio_constante,
            'mediana_ms': _numero(statistics.median(latencias)) if latencias else 0.0,
        },
        'memoria': {
            'con_dato': len(memorias),
            'nulos': nulos_memoria,
            'valores_unicos': len({int(valor) for valor in memorias}),
        },
    }


def analizar_tendencia(puntos):
    """Ajusta una recta simple sobre la serie de latencia."""
    validos = [
        (indice, float(punto['latencia_promedio_ms']))
        for indice, punto in enumerate(puntos)
        if punto.get('latencia_promedio_ms') is not None
        and punto.get('registros', 0) > 0
    ]
    if len(validos) < 2:
        return {
            'direccion': 'insuficiente',
            'pendiente_ms_por_periodo': 0.0,
            'cambio_pct': 0.0,
            'r2': 0.0,
            'descripcion': 'No hay suficientes puntos con datos para estimar una tendencia.',
        }

    xs = [item[0] for item in validos]
    ys = [item[1] for item in validos]
    media_x = sum(xs) / len(xs)
    media_y = sum(ys) / len(ys)
    varianza_x = sum((x - media_x) ** 2 for x in xs)
    covarianza = sum((x - media_x) * (y - media_y) for x, y in zip(xs, ys))
    pendiente = covarianza / varianza_x if varianza_x else 0.0
    intercepto = media_y - pendiente * media_x
    predicciones = [intercepto + pendiente * x for x in xs]
    ss_total = sum((y - media_y) ** 2 for y in ys)
    ss_residual = sum((y - pred) ** 2 for y, pred in zip(ys, predicciones))
    r2 = 1 - (ss_residual / ss_total) if ss_total else 0.0

    primero = ys[0]
    ultimo = ys[-1]
    cambio_pct = ((ultimo - primero) / primero * 100) if primero else 0.0
    if abs(cambio_pct) < 5:
        direccion = 'estable'
    elif cambio_pct > 0:
        direccion = 'sube'
    else:
        direccion = 'baja'
    descripcion = {
        'estable': 'La latencia se mantiene estable dentro de ±5%.',
        'sube': f'La latencia subió {round(cambio_pct, 1)}% entre el primer y el último punto.',
        'baja': f'La latencia bajó {round(abs(cambio_pct), 1)}% entre el primer y el último punto.',
    }[direccion]
    return {
        'direccion': direccion,
        'pendiente_ms_por_periodo': round(pendiente, 4),
        'cambio_pct': round(cambio_pct, 2),
        'r2': round(r2, 3),
        'descripcion': descripcion,
        'primero_ms': round(primero, 2),
        'ultimo_ms': round(ultimo, 2),
        'puntos_usados': len(validos),
    }


def _insight(tipo, severidad, titulo, detalle, accion, evidencia=None):
    return {
        'tipo': tipo,
        'severidad': severidad,
        'titulo': titulo,
        'detalle': detalle,
        'accion': accion,
        'evidencia': evidencia or {},
    }


def generar_insights(calidad, deteccion, tendencia, dispositivos, kpis):
    """Convierte métricas en hallazgos accionables y priorizados."""
    insights = []

    if calidad['puntuacion'] < 50:
        insights.append(_insight(
            'calidad', 'alta',
            'Datos poco confiables para concluir',
            f"La calidad de los datos es {calidad['puntuacion']}/100 con fiabilidad {calidad['fiabilidad']}.",
            'Revisa el sensor, la frecuencia de envío y los valores nulos antes de tomar decisiones.',
            {'puntuacion_calidad': calidad['puntuacion'], 'alertas': calidad['alertas']},
        ))
    elif calidad['puntuacion'] < 80:
        insights.append(_insight(
            'calidad', 'media',
            'Calidad de datos mejorable',
            f"La calidad de los datos es {calidad['puntuacion']}/100.",
            'Revisa las alertas de calidad y completa los campos faltantes.',
            {'alertas': calidad['alertas']},
        ))

    if any(alerta['codigo'] in ('latencia_constante', 'latencia_casi_constante')
           for alerta in calidad['alertas']):
        insights.append(_insight(
            'calidad', 'alta',
            'Latencia sin variación',
            'Las lecturas repiten el mismo valor; el análisis de tendencia y anomalías pierde valor.',
            'Mide la latencia real o simula variación controlada; no dejes un valor fijo en el firmware.',
            calidad['latencia'],
        ))

    if deteccion['total_anomalias']:
        modulos = {}
        for anomalia in deteccion['anomalias']:
            modulos[anomalia['modulo']] = modulos.get(anomalia['modulo'], 0) + 1
        principal = max(modulos, key=modulos.get) if modulos else 'general'
        insights.append(_insight(
            'anomalia', 'alta' if deteccion['porcentaje_anomalias'] >= 5 else 'media',
            f"{deteccion['total_anomalias']} anomalías estadísticas detectadas",
            f"El módulo con más anomalías es {principal}. El detector usó {deteccion['metodo']} con umbral {deteccion['umbral']}.",
            'Revisa las lecturas marcadas y compara con el estado del dispositivo y la red.',
            {'porcentaje': deteccion['porcentaje_anomalias'], 'por_modulo': modulos},
        ))
    else:
        insights.append(_insight(
            'anomalia', 'info',
            'Sin anomalías estadísticas',
            f'El detector no encontró valores atípicos en {deteccion["total_evaluados"]} registros.',
            'Mantén el monitoreo; si esperabas anomalías, revisa el umbral o la calidad de los datos.',
            {'umbral': deteccion['umbral']},
        ))

    if tendencia['direccion'] == 'sube' and tendencia['cambio_pct'] >= 20:
        insights.append(_insight(
            'tendencia', 'media',
            'Latencia en aumento',
            tendencia['descripcion'],
            'Revisa carga del dispositivo, WiFi y temperatura antes de que se degrade el servicio.',
            tendencia,
        ))
    elif tendencia['direccion'] == 'baja' and tendencia['cambio_pct'] <= -20:
        insights.append(_insight(
            'tendencia', 'info',
            'Latencia en descenso',
            tendencia['descripcion'],
            'Confirma que la mejora sea real y no un efecto de menos tráfico o datos incompletos.',
            tendencia,
        ))

    resumen_dispositivos = dispositivos.get('resumen', {})
    if resumen_dispositivos.get('sin_ping', 0) or resumen_dispositivos.get('inactivos', 0):
        insights.append(_insight(
            'dispositivo', 'alta',
            'Dispositivos sin reportar',
            f"{resumen_dispositivos.get('sin_ping', 0)} sin ping y {resumen_dispositivos.get('inactivos', 0)} inactivos.",
            'Revisa energía, WiFi y estado del dispositivo; rota la clave si sospechas un problema de autenticación.',
            resumen_dispositivos,
        ))

    if kpis.get('total_registros', 0) and kpis.get('total_anomalias', 0) == 0:
        insights.append(_insight(
            'conocimiento', 'info',
            'El dispositivo reporta sin alertas explícitas',
            'No hay eventos marcados por el dispositivo; esto no descarta anomalías estadísticas.',
            'Combina esta señal con el detector robusto y con la calidad de los datos.',
            {'total_registros': kpis['total_registros']},
        ))

    orden = {'alta': 0, 'media': 1, 'baja': 2, 'info': 3}
    insights.sort(key=lambda item: orden.get(item['severidad'], 9))
    return insights


def _registros_periodo(info, modulo=None, id_dispositivo=None, limite=10000):
    condiciones = [
        TelemetriaECBD.fecha_captura >= info['desde'],
        TelemetriaECBD.fecha_captura <= info['hasta'],
    ]
    if modulo:
        condiciones.append(TelemetriaECBD.modulo_evaluado == modulo)
    if id_dispositivo:
        condiciones.append(TelemetriaECBD.id_dispositivo == id_dispositivo)
    try:
        limite = max(1, min(int(limite), 20000))
    except (TypeError, ValueError):
        limite = 10000
    filas = db.session.scalars(
        db.select(TelemetriaECBD)
        .where(*condiciones)
        .order_by(TelemetriaECBD.fecha_captura.desc(), TelemetriaECBD.id_registro.desc())
        .limit(limite)
    ).all()
    registros = []
    for indice, fila in enumerate(filas):
        registros.append({
            'indice': indice,
            'id_registro': fila.id_registro,
            'id_dispositivo': fila.id_dispositivo,
            'modulo': fila.modulo_evaluado or 'general',
            'latencia_ms': fila.latencia_ms,
            'memoria_libre_kb': fila.memoria_libre_kb,
            'fecha_captura': (
                fila.fecha_captura.isoformat() + 'Z'
                if fila.fecha_captura else None
            ),
            'anomalia_dispositivo': bool(fila.anomalia_detectada),
        })
    return registros


def calidad_periodo(periodo='mes', desde=None, hasta=None, modulo=None,
                    id_dispositivo=None, limite=10000):
    """Calcula solo la calidad de datos para consultas rápidas."""
    info = resolver_periodo(periodo, desde, hasta)
    registros = _registros_periodo(info, modulo, id_dispositivo, limite)
    return {
        'periodo': serializar_periodo(info),
        'calidad': calcular_calidad_datos(registros),
    }


def analizar_periodo(periodo='mes', desde=None, hasta=None, modulo=None,
                     id_dispositivo=None, umbral=UMBRAL_POR_DEFECTO,
                     limite=10000):
    """Ejecuta el flujo KDD sobre el periodo y devuelve hallazgos."""
    info = resolver_periodo(periodo, desde, hasta)
    registros = _registros_periodo(info, modulo, id_dispositivo, limite)
    calidad = calcular_calidad_datos(registros)
    deteccion = detectar_anomalias_robustas(registros, umbral=umbral)
    tendencia_datos = obtener_tendencia_latencia(
        info['clave'], info['desde'], info['hasta'],
        modulo=modulo, id_dispositivo=id_dispositivo,
    )
    tendencia = analizar_tendencia(tendencia_datos['puntos'])
    dispositivos = listar_dispositivos()
    kpis = obtener_kpis_ecbd(
        info['clave'], info['desde'], info['hasta'],
        modulo=modulo, id_dispositivo=id_dispositivo,
    )
    insights = generar_insights(calidad, deteccion, tendencia, dispositivos, kpis)
    return {
        'periodo': serializar_periodo(info),
        'resumen': {
            'total_registros': len(registros),
            'modulos': sorted({r['modulo'] for r in registros}),
            'puntuacion_calidad': calidad['puntuacion'],
            'anomalias_detectadas': deteccion['total_anomalias'],
            'tendencia': tendencia['direccion'],
            'hallazgos': len(insights),
        },
        'calidad': calidad,
        'deteccion': {
            'metodo': deteccion['metodo'],
            'umbral': deteccion['umbral'],
            'total_evaluados': deteccion['total_evaluados'],
            'total_anomalias': deteccion['total_anomalias'],
            'porcentaje_anomalias': deteccion['porcentaje_anomalias'],
            'por_modulo': deteccion['por_modulo'],
            'anomalias': deteccion['anomalias'][:20],
            'advertencias': deteccion['advertencias'],
        },
        'tendencia': tendencia,
        'insights': insights,
        'kpis': kpis,
    }
