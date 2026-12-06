"""Consultas analíticas del ECBD con filtros por periodo, módulo y dispositivo.

Este módulo es la fuente única para el agente conversacional y para la consola
administrativa. No escribe en la base de datos: el ETL y la exportación viven en
``ecbd_service``.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import case

from app.extensions import db
from app.models.iot import DispositivoIoT, TelemetriaECBD
from app.services.periodos import (
    periodo_anterior,
    resolver_periodo,
    serializar_periodo,
)

MINUTOS_SIN_PING = 5


def _ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _condiciones(info: dict, modulo=None, id_dispositivo=None) -> list:
    condiciones = [
        TelemetriaECBD.fecha_captura >= info['desde'],
        TelemetriaECBD.fecha_captura <= info['hasta'],
    ]
    if modulo:
        condiciones.append(TelemetriaECBD.modulo_evaluado == modulo)
    if id_dispositivo:
        condiciones.append(TelemetriaECBD.id_dispositivo == id_dispositivo)
    return condiciones


def _numero(valor, decimales=2):
    if valor is None:
        return 0.0
    return round(float(valor), decimales)


def _entero(valor):
    return int(valor or 0)


def serializar_registro(registro, nombre_dispositivo=None, incluir_payload=False):
    datos = {
        'id_registro': registro.id_registro,
        'id_dispositivo': registro.id_dispositivo,
        'dispositivo': nombre_dispositivo,
        'tipo_evento': registro.tipo_evento,
        'modulo_evaluado': registro.modulo_evaluado,
        'latencia_ms': registro.latencia_ms,
        'memoria_libre_kb': registro.memoria_libre_kb,
        'anomalia_detectada': bool(registro.anomalia_detectada),
        'resumen_agente': registro.resumen_agente,
        'procesado_etl': bool(registro.procesado_etl),
        'fecha_captura': (
            registro.fecha_captura.isoformat() + 'Z'
            if registro.fecha_captura is not None
            else None
        ),
    }
    if incluir_payload:
        datos['payload_crudo'] = registro.payload_crudo
    return datos


def _metricas_rango(info: dict, modulo=None, id_dispositivo=None) -> dict:
    condiciones = _condiciones(info, modulo, id_dispositivo)
    total = db.session.scalar(
        db.select(db.func.count(TelemetriaECBD.id_registro)).where(*condiciones)
    ) or 0
    anomalias = db.session.scalar(
        db.select(db.func.count(TelemetriaECBD.id_registro)).where(
            *condiciones, TelemetriaECBD.anomalia_detectada.is_(True)
        )
    ) or 0
    latencia_promedio = db.session.scalar(
        db.select(db.func.avg(TelemetriaECBD.latencia_ms)).where(*condiciones)
    )
    latencia_maxima = db.session.scalar(
        db.select(db.func.max(TelemetriaECBD.latencia_ms)).where(*condiciones)
    )
    return {
        'total_registros': _entero(total),
        'total_anomalias': _entero(anomalias),
        'latencia_promedio_ms': _numero(latencia_promedio),
        'latencia_maxima_ms': _numero(latencia_maxima),
    }


def obtener_kpis_ecbd(periodo='semana', desde=None, hasta=None,
                      modulo=None, id_dispositivo=None) -> dict:
    """KPIs agregados y filtrados del ECBD."""
    info = resolver_periodo(periodo, desde, hasta)
    condiciones = _condiciones(info, modulo, id_dispositivo)

    total = db.session.scalar(
        db.select(db.func.count(TelemetriaECBD.id_registro)).where(*condiciones)
    ) or 0
    anomalias = db.session.scalar(
        db.select(db.func.count(TelemetriaECBD.id_registro)).where(
            *condiciones, TelemetriaECBD.anomalia_detectada.is_(True)
        )
    ) or 0
    latencia_promedio = db.session.scalar(
        db.select(db.func.avg(TelemetriaECBD.latencia_ms)).where(*condiciones)
    )
    latencia_maxima = db.session.scalar(
        db.select(db.func.max(TelemetriaECBD.latencia_ms)).where(*condiciones)
    )
    memoria_promedio = db.session.scalar(
        db.select(db.func.avg(TelemetriaECBD.memoria_libre_kb)).where(*condiciones)
    )

    filas_modulo = db.session.execute(
        db.select(
            TelemetriaECBD.modulo_evaluado,
            db.func.count(TelemetriaECBD.id_registro),
        ).where(*condiciones).group_by(TelemetriaECBD.modulo_evaluado)
    ).all()
    eventos_por_modulo = {
        (modulo_db or 'sin_modulo'): int(cantidad)
        for modulo_db, cantidad in filas_modulo
    }

    dispositivos = listar_dispositivos()
    return {
        'total_registros': _entero(total),
        'total_anomalias': _entero(anomalias),
        'latencia_promedio_ms': _numero(latencia_promedio),
        'latencia_maxima_ms': _numero(latencia_maxima),
        'memoria_promedio_kb': _numero(memoria_promedio, 0),
        'eventos_por_modulo': eventos_por_modulo,
        'dispositivos_activos': dispositivos['resumen']['en_linea'],
        'dispositivos_sin_ping': dispositivos['resumen']['sin_ping'],
        'total_dispositivos': dispositivos['resumen']['total'],
        'periodo': serializar_periodo(info),
    }


def _cubetas_tendencia(info: dict) -> list[tuple[str, str]]:
    """Devuelve pares (clave de agrupación, etiqueta de fecha)."""
    cubetas = []
    if info['granularidad'] == 'mes':
        cursor = date(info['desde'].year, info['desde'].month, 1)
        final = date(info['hasta'].year, info['hasta'].month, 1)
        while cursor <= final:
            cubetas.append((cursor.strftime('%Y-%m'), cursor.isoformat()))
            cursor = (
                date(cursor.year + 1, 1, 1)
                if cursor.month == 12
                else date(cursor.year, cursor.month + 1, 1)
            )
    else:
        cursor = info['desde'].date()
        final = info['hasta'].date()
        while cursor <= final:
            cubetas.append((cursor.isoformat(), cursor.isoformat()))
            cursor += timedelta(days=1)
    return cubetas


def obtener_tendencia_latencia(periodo='semana', desde=None, hasta=None,
                               modulo=None, id_dispositivo=None) -> dict:
    """Serie temporal de latencia, registros y anomalías."""
    info = resolver_periodo(periodo, desde, hasta)
    condiciones = _condiciones(info, modulo, id_dispositivo)
    filas = db.session.execute(
        db.select(
            db.func.date(TelemetriaECBD.fecha_captura).label('fecha'),
            db.func.avg(TelemetriaECBD.latencia_ms).label('latencia'),
            db.func.count(TelemetriaECBD.latencia_ms).label('latencia_registros'),
            db.func.count(TelemetriaECBD.id_registro).label('registros'),
            db.func.sum(
                case(
                    (TelemetriaECBD.anomalia_detectada.is_(True), 1),
                    else_=0,
                )
            ).label('anomalias'),
        )
        .where(*condiciones)
        .group_by(db.func.date(TelemetriaECBD.fecha_captura))
        .order_by(db.func.date(TelemetriaECBD.fecha_captura))
    ).all()

    agrupado = {}
    for fila in filas:
        clave = str(fila.fecha)[:10]
        if info['granularidad'] == 'mes':
            clave = clave[:7]
        actual = agrupado.setdefault(clave, {
            'latencia_suma': 0.0,
            'latencia_registros': 0,
            'registros': 0,
            'anomalias': 0,
        })
        actual['registros'] += int(fila.registros or 0)
        actual['anomalias'] += int(fila.anomalias or 0)
        if fila.latencia is not None:
            con_latencia = int(fila.latencia_registros or 0)
            actual['latencia_suma'] += float(fila.latencia) * con_latencia
            actual['latencia_registros'] += con_latencia

    puntos = []
    for clave, etiqueta in _cubetas_tendencia(info):
        acumulado = agrupado.get(clave)
        if acumulado is None:
            latencia = 0.0
            registros = 0
            anomalias = 0
        else:
            registros = acumulado['registros']
            anomalias = acumulado['anomalias']
            latencia = (
                acumulado['latencia_suma'] / acumulado['latencia_registros']
                if acumulado['latencia_registros']
                else 0.0
            )
        puntos.append({
            'fecha': etiqueta,
            'latencia_promedio_ms': round(latencia, 2),
            'registros': registros,
            'anomalias': anomalias,
        })

    total_registros = sum(punto['registros'] for punto in puntos)
    total_anomalias = sum(punto['anomalias'] for punto in puntos)
    promedio = (
        sum(punto['latencia_promedio_ms'] * punto['registros'] for punto in puntos)
        / total_registros
        if total_registros
        else 0.0
    )
    return {
        'periodo': serializar_periodo(info),
        'puntos': puntos,
        'resumen': {
            'total_registros': total_registros,
            'total_anomalias': total_anomalias,
            'latencia_promedio_ms': round(promedio, 2),
        },
        'series': [
            {
                'nombre': 'Latencia promedio',
                'unidad': 'ms',
                'puntos': [
                    {'x': punto['fecha'], 'y': punto['latencia_promedio_ms']}
                    for punto in puntos
                ],
            },
            {
                'nombre': 'Registros',
                'unidad': 'registros',
                'puntos': [
                    {'x': punto['fecha'], 'y': punto['registros']}
                    for punto in puntos
                ],
            },
            {
                'nombre': 'Anomalías',
                'unidad': 'registros',
                'puntos': [
                    {'x': punto['fecha'], 'y': punto['anomalias']}
                    for punto in puntos
                ],
            },
        ],
    }


def consultar_telemetria(periodo='semana', desde=None, hasta=None,
                         modulo=None, id_dispositivo=None,
                         solo_anomalias=False, limite=20, offset=0) -> dict:
    info = resolver_periodo(periodo, desde, hasta)
    condiciones = _condiciones(info, modulo, id_dispositivo)
    if solo_anomalias:
        condiciones.append(TelemetriaECBD.anomalia_detectada.is_(True))

    try:
        limite = max(1, min(int(limite), 200))
        offset = max(0, int(offset))
    except (TypeError, ValueError):
        limite, offset = 20, 0

    total = db.session.scalar(
        db.select(db.func.count(TelemetriaECBD.id_registro)).where(*condiciones)
    ) or 0
    filas = db.session.execute(
        db.select(TelemetriaECBD, DispositivoIoT.nombre)
        .join(DispositivoIoT, TelemetriaECBD.id_dispositivo == DispositivoIoT.id_dispositivo)
        .where(*condiciones)
        .order_by(TelemetriaECBD.fecha_captura.desc(), TelemetriaECBD.id_registro.desc())
        .limit(limite)
        .offset(offset)
    ).all()
    return {
        'periodo': serializar_periodo(info),
        'total': _entero(total),
        'limite': limite,
        'offset': offset,
        'registros': [
            serializar_registro(registro, nombre)
            for registro, nombre in filas
        ],
    }


def listar_anomalias(periodo='semana', desde=None, hasta=None,
                     modulo=None, id_dispositivo=None, limite=20) -> dict:
    resultado = consultar_telemetria(
        periodo=periodo,
        desde=desde,
        hasta=hasta,
        modulo=modulo,
        id_dispositivo=id_dispositivo,
        solo_anomalias=True,
        limite=limite,
    )
    resultado['anomalias'] = resultado.pop('registros')
    return resultado


def _estado_dispositivo(dispositivo, ultimo_ping, ahora) -> tuple[str, int | None]:
    if not dispositivo.activo:
        return 'inactivo', None
    if ultimo_ping is None:
        return 'nunca_reporto', None
    minutos = max(0, int((ahora - ultimo_ping).total_seconds() // 60))
    if minutos > MINUTOS_SIN_PING:
        return 'sin_ping', minutos
    return 'en_linea', minutos


def listar_dispositivos(incluir_inactivos=True) -> dict:
    ahora = _ahora()
    consulta = db.select(DispositivoIoT).order_by(
        DispositivoIoT.activo.desc(), DispositivoIoT.nombre.asc()
    )
    if not incluir_inactivos:
        consulta = consulta.where(DispositivoIoT.activo.is_(True))
    dispositivos = db.session.scalars(consulta).all()

    agregados = {
        fila[0]: {
            'total_registros': int(fila[1] or 0),
            'ultima_telemetria': fila[2],
        }
        for fila in db.session.execute(
            db.select(
                TelemetriaECBD.id_dispositivo,
                db.func.count(TelemetriaECBD.id_registro),
                db.func.max(TelemetriaECBD.fecha_captura),
            ).group_by(TelemetriaECBD.id_dispositivo)
        ).all()
    }

    resultado = []
    resumen = {
        'total': 0, 'en_linea': 0, 'sin_ping': 0,
        'inactivos': 0, 'nunca_reporto': 0,
    }
    for dispositivo in dispositivos:
        datos = agregados.get(dispositivo.id_dispositivo, {})
        ultimo_ping = dispositivo.ultimo_ping
        estado, minutos = _estado_dispositivo(dispositivo, ultimo_ping, ahora)
        resumen['total'] += 1
        resumen[estado] += 1
        resultado.append({
            'id_dispositivo': dispositivo.id_dispositivo,
            'nombre': dispositivo.nombre,
            'modelo_hardware': dispositivo.modelo_hardware,
            'activo': bool(dispositivo.activo),
            'estado': estado,
            'ultimo_ping': (
                ultimo_ping.isoformat() + 'Z' if ultimo_ping else None
            ),
            'minutos_sin_ping': minutos,
            'total_registros': datos.get('total_registros', 0),
            'ultima_telemetria': (
                datos['ultima_telemetria'].isoformat() + 'Z'
                if datos.get('ultima_telemetria')
                else None
            ),
            'fecha_registro': (
                dispositivo.fecha_registro.isoformat() + 'Z'
                if dispositivo.fecha_registro
                else None
            ),
        })
    return {'resumen': resumen, 'dispositivos': resultado}


def _variacion(actual, anterior):
    if anterior in (None, 0):
        return None if actual in (None, 0) else 100.0
    return round(((actual - anterior) / anterior) * 100, 2)


def comparar_periodos(periodo='semana', desde=None, hasta=None,
                      modulo=None, id_dispositivo=None) -> dict:
    info = resolver_periodo(periodo, desde, hasta)
    anterior_info = periodo_anterior(info)
    actual = _metricas_rango(info, modulo, id_dispositivo)
    anterior = _metricas_rango(anterior_info, modulo, id_dispositivo)
    return {
        'periodo_actual': serializar_periodo(info),
        'periodo_anterior': serializar_periodo(anterior_info),
        'actual': actual,
        'anterior': anterior,
        'variacion': {
            'total_registros_pct': _variacion(
                actual['total_registros'], anterior['total_registros']
            ),
            'total_anomalias_pct': _variacion(
                actual['total_anomalias'], anterior['total_anomalias']
            ),
            'latencia_promedio_pct': _variacion(
                actual['latencia_promedio_ms'], anterior['latencia_promedio_ms']
            ),
        },
    }


def obtener_resumen_plataforma(periodo='semana', desde=None, hasta=None) -> dict:
    """Métricas de plataforma reutilizando la actividad del dashboard."""
    from app.auth.models import Usuario
    from app.catalogo.models import SolicitudDemo
    from app.comunicacion.dashboard import actividad_dashboard
    from app.comunicacion.models import Incidencia
    from app.contratos.models import Contrato

    info = resolver_periodo(periodo, desde, hasta)
    indicadores = db.session.execute(db.select(
        db.select(db.func.count(Usuario.id)).scalar_subquery().label('usuarios'),
        db.select(db.func.count(SolicitudDemo.id)).scalar_subquery().label('demos'),
        db.select(db.func.count(Contrato.id)).where(
            Contrato.estado.in_(('aceptado', 'en_progreso', 'entregado')),
            Contrato.rechazado.is_(False),
        ).scalar_subquery().label('contratos_activos'),
        db.select(db.func.count(Incidencia.id)).where(
            Incidencia.estado.in_(('abierta', 'en_proceso')),
        ).scalar_subquery().label('incidencias_pendientes'),
    )).mappings().one()

    periodo_actividad = info['clave'] if info['clave'] in ('semana', 'mes', 'anio') else 'mes'
    return {
        'periodo': serializar_periodo(info),
        'indicadores': dict(indicadores),
        'actividad': actividad_dashboard(periodo_actividad),
        'ecbd': obtener_kpis_ecbd(
            periodo, info['desde'], info['hasta']
        ),
    }


def modulos_conocidos() -> list[str]:
    """Módulos presentes en la base; vacío si aún no hay telemetría."""
    try:
        filas = db.session.scalars(
            db.select(TelemetriaECBD.modulo_evaluado)
            .where(TelemetriaECBD.modulo_evaluado.is_not(None))
            .distinct()
            .order_by(TelemetriaECBD.modulo_evaluado)
        ).all()
    except Exception:
        return []
    return [modulo for modulo in filas if modulo]
