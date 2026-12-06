from math import isfinite

from app.extensions import db
from app.models.iot import TelemetriaECBD
from app.services.periodos import resolver_periodo


def _normalizar_float(valor):
    if valor is None:
        return None
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    if not isfinite(numero) or numero < 0:
        return None
    return numero


def _normalizar_entero(valor):
    if valor is None:
        return None
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        return None
    if numero < 0:
        return None
    return numero


def _serializar(registro, incluir_payload=False):
    datos = {
        'id_registro': registro.id_registro,
        'id_dispositivo': registro.id_dispositivo,
        'tipo_evento': registro.tipo_evento,
        'modulo_evaluado': registro.modulo_evaluado,
        'latencia_ms': registro.latencia_ms,
        'memoria_libre_kb': registro.memoria_libre_kb,
        'anomalia_detectada': bool(registro.anomalia_detectada),
        'resumen_agente': registro.resumen_agente,
        'procesado_etl': bool(registro.procesado_etl),
        'fecha_captura': (
            registro.fecha_captura.isoformat()
            if registro.fecha_captura is not None
            else None
        ),
    }
    if incluir_payload:
        datos['payload_crudo'] = registro.payload_crudo
    return datos


def _clasificar(registro):
    """Devuelve (saneado, descartado) sin modificar el registro."""
    latencia = _normalizar_float(registro.latencia_ms)
    memoria = _normalizar_entero(registro.memoria_libre_kb)
    payload_valido = isinstance(registro.payload_crudo, dict)
    descartado = not payload_valido or (latencia is None and memoria is None)
    return not descartado, descartado


def simular_etl_saneamiento():
    """Calcula el resultado del ETL sin escribir en la base de datos."""
    pendientes = db.session.scalars(
        db.select(TelemetriaECBD).where(TelemetriaECBD.procesado_etl.is_(False))
    ).all()
    saneados = 0
    descartados = 0
    for registro in pendientes:
        saneado, descartado = _clasificar(registro)
        if saneado:
            saneados += 1
        if descartado:
            descartados += 1
    return {
        'saneados': saneados,
        'descartados': descartados,
        'total_procesados': saneados + descartados,
        'simulacion': True,
    }


def ejecutar_etl_saneamiento():
    """Sanea telemetrías pendientes y marca cada registro como procesado."""
    pendientes = db.session.scalars(
        db.select(TelemetriaECBD).where(TelemetriaECBD.procesado_etl.is_(False))
    ).all()

    saneados = 0
    descartados = 0

    for registro in pendientes:
        latencia = _normalizar_float(registro.latencia_ms)
        memoria = _normalizar_entero(registro.memoria_libre_kb)
        payload_valido = isinstance(registro.payload_crudo, dict)

        if not payload_valido or (latencia is None and memoria is None):
            descartados += 1
        else:
            saneados += 1

        registro.latencia_ms = latencia if latencia is not None else 0.0
        registro.memoria_libre_kb = memoria if memoria is not None else 0
        modulo = (registro.modulo_evaluado or '').strip().lower()
        registro.modulo_evaluado = modulo or 'general'
        registro.payload_crudo = registro.payload_crudo if payload_valido else {}
        registro.procesado_etl = True

    db.session.commit()

    return {
        'saneados': saneados,
        'descartados': descartados,
        'total_procesados': saneados + descartados,
        'simulacion': False,
    }


def _condiciones_dataset(desde=None, hasta=None, modulo=None, id_dispositivo=None):
    condiciones = [TelemetriaECBD.procesado_etl.is_(True)]
    if desde is not None or hasta is not None:
        info = resolver_periodo('personalizado', desde, hasta)
        condiciones.extend([
            TelemetriaECBD.fecha_captura >= info['desde'],
            TelemetriaECBD.fecha_captura <= info['hasta'],
        ])
    if modulo:
        condiciones.append(TelemetriaECBD.modulo_evaluado == modulo)
    if id_dispositivo:
        condiciones.append(TelemetriaECBD.id_dispositivo == id_dispositivo)
    return condiciones


def exportar_dataset_limpio(limite=500, desde=None, hasta=None, modulo=None,
                            id_dispositivo=None, incluir_payload=False):
    """Devuelve registros procesados como diccionarios planos para modelado.

    Por defecto excluye ``payload_crudo`` para no exponer datos crudos de los
    dispositivos en el agente, la consola o el servidor MCP.
    """
    try:
        limite = int(limite)
    except (TypeError, ValueError):
        limite = 500
    limite = max(1, min(limite, 5000))

    registros = db.session.scalars(
        db.select(TelemetriaECBD)
        .where(*_condiciones_dataset(desde, hasta, modulo, id_dispositivo))
        .order_by(TelemetriaECBD.fecha_captura.desc(), TelemetriaECBD.id_registro.desc())
        .limit(limite)
    ).all()

    return [
        _serializar(registro, incluir_payload=incluir_payload)
        for registro in registros
    ]


def obtener_kpis_dashboard():
    """Alias compatible de ``ecbd_analitica.obtener_kpis_ecbd``."""
    from app.services.ecbd_analitica import obtener_kpis_ecbd

    return obtener_kpis_ecbd()
