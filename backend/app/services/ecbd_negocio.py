"""Analítica de negocio del marketplace para el ECBD de Zaas.

Este módulo implementa consultas de **solo lectura** sobre las tablas OLTP
(contratos, pagos, liberaciones, disputas, incidencias, entregables, ofertas,
postulaciones y tecnologías). No modifica la ingesta de telemetría del
ESP32-S3 ni el ETL de ``telemetria_ecbd``.

La capa se reutiliza desde:

- el servidor MCP (``backend/mcp_server/zaas_mcp.py``), y
- el agente determinista del ECBD (``app/services/agente_service.py``).
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from datetime import datetime
from math import isfinite

from sqlalchemy import case
from sqlalchemy.orm import selectinload

from app.catalogo.models import (
    Categoria,
    CategoriaProyecto,
    OfertaTrabajo,
    Postulacion,
    Proyecto,
    SolicitudDemo,
    Tecnologia,
    TecnologiaProyecto,
)
from app.comunicacion.models import Calificacion, Incidencia
from app.contratos.models import Contrato, Entregable
from app.extensions import db
from app.pagos.models import Disputa, Liberacion, Pago

ESTADOS_CONTRATO_ACTIVO = (
    'pendiente', 'aceptado', 'en_progreso', 'entregado',
)
ESTADOS_DISPUTA_ABIERTA = ('abierta', 'en_revision')
ESTADOS_INCIDENCIA_ABIERTA = ('abierta', 'en_proceso')
TIPOS_DATASET = ('contratos', 'contratos_riesgo', 'demanda_tecnologias')


def _ahora():
    return datetime.utcnow()


def _numero(valor):
    if valor is None:
        return 0.0
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return 0.0
    return numero if isfinite(numero) else 0.0


def _redondear(valor, decimales=2):
    return round(_numero(valor), decimales)


def _promedio(valores):
    limpios = [_numero(valor) for valor in valores if valor is not None]
    if not limpios:
        return None
    return round(sum(limpios) / len(limpios), 2)


def _promedio_horas(pares):
    """Promedio de horas entre pares ``(inicio, fin)`` ya resueltos."""
    horas = []
    for inicio, fin in pares:
        if inicio is None or fin is None:
            continue
        segundos = (fin - inicio).total_seconds()
        if segundos >= 0:
            horas.append(segundos / 3600)
    return round(sum(horas) / len(horas), 2) if horas else None


def _fecha_iso(valor):
    return valor.isoformat() if valor is not None else None


def _normalizar_texto(texto):
    base = unicodedata.normalize('NFKD', texto or '')
    sin_acentos = ''.join(c for c in base if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', sin_acentos.lower()).strip()


def _coincide_tecnologia(nombre, texto_normalizado):
    clave = _normalizar_texto(nombre)
    if not clave or not texto_normalizado:
        return False
    # Evita que "R" coincida dentro de "react" y permite nombres como
    # "Node.js" o "C++" sin depender de los límites de palabra de regex.
    patron = rf'(?<![a-z0-9]){re.escape(clave)}(?![a-z0-9])'
    return re.search(patron, texto_normalizado) is not None


# ---------------------------------------------------------------------------
# Contratos y escrow
# ---------------------------------------------------------------------------


def _metricas_contratos():
    total = db.session.scalar(db.select(db.func.count(Contrato.id))) or 0

    por_estado = {
        str(estado): int(cantidad or 0)
        for estado, cantidad in db.session.execute(
            db.select(Contrato.estado, db.func.count(Contrato.id))
            .group_by(Contrato.estado)
        ).all()
    }

    activos = db.session.scalar(
        db.select(db.func.count(Contrato.id)).where(
            Contrato.estado.in_(ESTADOS_CONTRATO_ACTIVO),
            Contrato.rechazado.is_not(True),
        )
    ) or 0
    rechazados = db.session.scalar(
        db.select(db.func.count(Contrato.id)).where(Contrato.rechazado.is_(True))
    ) or 0

    finalizados = por_estado.get('finalizado', 0)
    cancelados = por_estado.get('cancelado', 0)
    resueltos = finalizados + cancelados

    return {
        'total': int(total),
        'activos': int(activos),
        'rechazados': int(rechazados),
        'finalizados': finalizados,
        'cancelados': cancelados,
        'por_estado': por_estado,
        'tasa_finalizacion_pct': (
            round(finalizados / resueltos * 100, 2) if resueltos else 0.0
        ),
        'tasa_cancelacion_pct': (
            round(cancelados / resueltos * 100, 2) if resueltos else 0.0
        ),
    }


def _metricas_escrow():
    pagos = db.session.execute(
        db.select(Pago.id, Pago.monto, Pago.estado_escrow)
    ).all()
    liberaciones = dict(db.session.execute(
        db.select(Liberacion.id_pago, db.func.sum(Liberacion.monto_liberado))
        .group_by(Liberacion.id_pago)
    ).all())

    retenido_bruto = 0.0
    retenido_actual = 0.0
    liberado_total = 0.0
    reembolsado_total = 0.0
    por_estado = {}

    for id_pago, monto_pago, estado_pago in pagos:
        monto = _numero(monto_pago)
        estado = str(estado_pago or 'pendiente')
        liberado_pago = _numero(liberaciones.get(id_pago))
        por_estado[estado] = por_estado.get(estado, 0) + 1

        if estado == 'retenido':
            liberado_pago = min(liberado_pago, monto)
            retenido_bruto += monto
            liberado_total += liberado_pago
            retenido_actual += max(monto - liberado_pago, 0.0)
        elif estado == 'liberado':
            # Compatibilidad con datos históricos sin fila en ``liberacion``:
            # el estado del pago sigue siendo la fuente de verdad.
            liberado_total += liberado_pago if liberado_pago > 0 else monto
        elif estado == 'dividido':
            liberado_total += liberado_pago
        elif estado == 'reembolsado':
            reembolsado_total += monto

    retenido_actual = _redondear(retenido_actual)
    liberado_total = _redondear(liberado_total)
    denominador = retenido_actual + liberado_total

    return {
        'monto_retenido_bruto': _redondear(retenido_bruto),
        'monto_retenido_actual': retenido_actual,
        'monto_liberado_total': liberado_total,
        'monto_reembolsado_total': _redondear(reembolsado_total),
        'tasa_liberacion_pct': (
            round(liberado_total / denominador * 100, 2) if denominador else 0.0
        ),
        'pagos_por_estado': por_estado,
    }


# ---------------------------------------------------------------------------
# Disputas e incidencias
# ---------------------------------------------------------------------------


def _metricas_disputas(total_contratos):
    por_estado = {
        str(estado): int(cantidad or 0)
        for estado, cantidad in db.session.execute(
            db.select(Disputa.estado, db.func.count(Disputa.id))
            .group_by(Disputa.estado)
        ).all()
    }
    abiertas = sum(por_estado.get(estado, 0) for estado in ESTADOS_DISPUTA_ABIERTA)

    contratos_con_disputa_abierta = db.session.scalar(
        db.select(db.func.count(db.distinct(Disputa.id_contrato))).where(
            Disputa.estado.in_(ESTADOS_DISPUTA_ABIERTA)
        )
    ) or 0

    pares = db.session.execute(
        db.select(Disputa.fecha_hora_publicacion, Disputa.fecha_hora_resolucion)
        .where(Disputa.fecha_hora_resolucion.is_not(None))
    ).all()

    return {
        'total': sum(por_estado.values()),
        'abiertas': abiertas,
        'resueltas': (
            por_estado.get('resuelta', 0) + por_estado.get('cerrada', 0)
        ),
        'por_estado': por_estado,
        'contratos_con_disputa_abierta': int(contratos_con_disputa_abierta),
        'tasa_conflictividad_pct': (
            round(contratos_con_disputa_abierta / total_contratos * 100, 2)
            if total_contratos else 0.0
        ),
        'tiempo_promedio_resolucion_horas': _promedio_horas(pares),
    }


def _metricas_incidencias():
    por_estado = {
        str(estado): int(cantidad or 0)
        for estado, cantidad in db.session.execute(
            db.select(Incidencia.estado, db.func.count(Incidencia.id))
            .group_by(Incidencia.estado)
        ).all()
    }
    pares = db.session.execute(
        db.select(Incidencia.fecha_hora, Incidencia.fecha_resolucion)
        .where(Incidencia.fecha_resolucion.is_not(None))
    ).all()

    return {
        'total': sum(por_estado.values()),
        'abiertas': sum(
            por_estado.get(estado, 0) for estado in ESTADOS_INCIDENCIA_ABIERTA
        ),
        'resueltas': (
            por_estado.get('resuelta', 0) + por_estado.get('cerrada', 0)
        ),
        'por_estado': por_estado,
        'tiempo_promedio_resolucion_horas': _promedio_horas(pares),
    }


# ---------------------------------------------------------------------------
# Demanda tecnológica
# ---------------------------------------------------------------------------


def _demanda_tecnologias(limite=5):
    tecnologias = db.session.scalars(
        db.select(Tecnologia).order_by(Tecnologia.nombre)
    ).all()
    ofertas = db.session.execute(
        db.select(
            OfertaTrabajo.id,
            OfertaTrabajo.titulo,
            OfertaTrabajo.descripcion_requerimientos,
            OfertaTrabajo.presupuesto,
        )
    ).all()
    postulaciones = dict(db.session.execute(
        db.select(Postulacion.id_oferta, db.func.count(Postulacion.id))
        .group_by(Postulacion.id_oferta)
    ).all())

    presupuestos = [
        _numero(fila[3]) for fila in ofertas if fila[3] is not None
    ]
    demandadas = []

    for tecnologia in tecnologias:
        ofertas_coincidentes = 0
        postulaciones_coincidentes = 0
        presupuestos_coincidentes = []

        for fila in ofertas:
            texto = _normalizar_texto(
                f'{fila[1] or ""} {fila[2] or ""}'
            )
            if not _coincide_tecnologia(tecnologia.nombre, texto):
                continue
            ofertas_coincidentes += 1
            postulaciones_coincidentes += int(postulaciones.get(fila[0], 0) or 0)
            if fila[3] is not None:
                presupuestos_coincidentes.append(_numero(fila[3]))

        if not ofertas_coincidentes:
            continue

        demandadas.append({
            'tecnologia': tecnologia.nombre,
            'ofertas': ofertas_coincidentes,
            'postulaciones': postulaciones_coincidentes,
            'presupuesto_promedio': _promedio(presupuestos_coincidentes),
        })

    demandadas.sort(
        key=lambda item: (
            -item['ofertas'],
            -item['postulaciones'],
            item['tecnologia'],
        )
    )

    return {
        'top_5': demandadas[:max(1, int(limite))],
        'total_ofertas': len(ofertas),
        'total_postulaciones': sum(int(valor or 0) for valor in postulaciones.values()),
        'presupuesto_promedio_oferta': _promedio(presupuestos),
        'metodo': (
            'Coincidencia del catálogo de tecnologías con el título y los '
            'requerimientos de cada oferta; las postulaciones se suman por oferta.'
        ),
    }


# ---------------------------------------------------------------------------
# Riesgo de contratos
# ---------------------------------------------------------------------------


def detectar_riesgo_contratos(dias_umbral=5, limite=50):
    """Alerta sobre contratos activos con entregables vencidos o sin revisar.

    ``dias_umbral`` es la ventana (en días) para considerar que un entregable
    pendiente está atrasado o que la fecha comprometida de la oferta está
    próxima. Se analiza ``entregable.fecha_subida`` contra
    ``entregable.fecha_revision`` y la ``fecha_entrega`` del encargo.
    """
    try:
        dias_umbral = max(0, int(dias_umbral))
    except (TypeError, ValueError):
        dias_umbral = 5
    try:
        limite = max(1, min(int(limite), 5000))
    except (TypeError, ValueError):
        limite = 50

    ahora = _ahora()
    contratos = db.session.scalars(
        db.select(Contrato)
        .where(
            Contrato.estado.in_(ESTADOS_CONTRATO_ACTIVO),
            Contrato.rechazado.is_not(True),
        )
        .options(
            selectinload(Contrato.entregables),
            selectinload(Contrato.encargo),
        )
        .order_by(Contrato.fecha_creacion.asc())
    ).all()

    alertas = []
    total_pendientes = 0

    for contrato in contratos:
        entregables = list(contrato.entregables or [])
        pendientes = [
            entregable for entregable in entregables
            if entregable.estado == 'pendiente'
            and entregable.fecha_revision is None
        ]
        total_pendientes += len(pendientes)

        antiguedad = (
            (ahora - contrato.fecha_creacion).days
            if contrato.fecha_creacion else 0
        )
        dias_sin_revision = max(
            (
                (ahora - entregable.fecha_subida).days
                for entregable in pendientes
                if entregable.fecha_subida is not None
            ),
            default=None,
        )
        fecha_entrega = contrato.encargo.fecha_entrega if contrato.encargo else None
        dias_para_entrega = (
            (fecha_entrega - ahora).days if fecha_entrega is not None else None
        )

        motivos = []
        nivel = None

        if not entregables and antiguedad >= dias_umbral:
            motivos.append(
                f'Sin entregables registrados ({antiguedad} días de antigüedad)'
            )
            nivel = 'alto' if antiguedad >= dias_umbral * 2 else 'medio'

        if dias_sin_revision is not None and dias_sin_revision >= dias_umbral:
            motivos.append(
                f'{len(pendientes)} entregable(s) sin revisión desde hace '
                f'{dias_sin_revision} días'
            )
            if dias_sin_revision >= dias_umbral * 2 or nivel == 'alto':
                nivel = 'alto'
            else:
                nivel = 'medio'

        if dias_para_entrega is not None and pendientes:
            if dias_para_entrega < 0:
                motivos.append(
                    f'Fecha de entrega vencida hace {abs(dias_para_entrega)} días '
                    f'con {len(pendientes)} entregable(s) pendiente(s)'
                )
                nivel = 'alto'
            elif dias_para_entrega <= dias_umbral:
                motivos.append(
                    f'Entrega comprometida en {dias_para_entrega} días con '
                    f'{len(pendientes)} entregable(s) pendiente(s)'
                )
                if nivel != 'alto':
                    nivel = 'medio'

        if not motivos:
            continue

        alertas.append({
            'id_contrato': contrato.id,
            'estado': contrato.estado,
            'costo_acordado': _redondear(contrato.costo_acordado),
            'fecha_creacion': _fecha_iso(contrato.fecha_creacion),
            'antiguedad_dias': antiguedad,
            'entregables_total': len(entregables),
            'entregables_pendientes': len(pendientes),
            'dias_max_sin_revision': dias_sin_revision,
            'fecha_entrega_comprometida': _fecha_iso(fecha_entrega),
            'dias_para_entrega': dias_para_entrega,
            'nivel_riesgo': nivel or 'medio',
            'motivos': motivos,
        })

    alertas.sort(key=lambda item: (
        0 if item['nivel_riesgo'] == 'alto' else 1,
        item['dias_para_entrega']
        if item['dias_para_entrega'] is not None else 9999,
        item['id_contrato'],
    ))

    return {
        'resumen': {
            'activos_analizados': len(contratos),
            'en_riesgo': len(alertas),
            'alto': sum(1 for item in alertas if item['nivel_riesgo'] == 'alto'),
            'medio': sum(1 for item in alertas if item['nivel_riesgo'] == 'medio'),
            'entregables_pendientes': total_pendientes,
        },
        'parametros': {'dias_umbral': dias_umbral, 'limite': limite},
        'contratos': alertas[:limite],
    }


# ---------------------------------------------------------------------------
# Métricas consolidadas
# ---------------------------------------------------------------------------


def obtener_metricas_marketplace(limite_tecnologias=5, dias_umbral=5):
    """KPIs de negocio del marketplace para el agente y el servidor MCP."""
    contratos = _metricas_contratos()
    escrow = _metricas_escrow()
    disputas = _metricas_disputas(contratos['total'])
    incidencias = _metricas_incidencias()
    demanda = _demanda_tecnologias(limite_tecnologias)
    riesgo = detectar_riesgo_contratos(dias_umbral=dias_umbral, limite=5000)

    # Alias estables para consumidores externos (MCP, exportaciones o BI).
    escrow['monto_total_retenido'] = escrow['monto_retenido_actual']
    escrow['monto_total_liberado'] = escrow['monto_liberado_total']
    disputas['tasa_disputas_pct'] = disputas['tasa_conflictividad_pct']
    demanda['tecnologias_mas_demandadas'] = demanda['top_5']
    demanda['presupuesto_promedio_por_oferta'] = (
        demanda['presupuesto_promedio_oferta']
    )

    return {
        'contratos': contratos,
        'escrow': escrow,
        'disputas': disputas,
        'incidencias': incidencias,
        'demanda_tecnologias': demanda,
        'riesgo_contratos': riesgo['resumen'],
        'generado_en': _ahora().isoformat() + 'Z',
    }


# ---------------------------------------------------------------------------
# Datasets de negocio
# ---------------------------------------------------------------------------


def _normalizar_tipo_dataset(tipo):
    clave = _normalizar_texto(str(tipo or '')).replace('-', '_').replace(' ', '_')
    alias = {
        'contratos': 'contratos',
        'contrato': 'contratos',
        'contratos_riesgo': 'contratos_riesgo',
        'riesgo': 'contratos_riesgo',
        'contratos_en_riesgo': 'contratos_riesgo',
        'demanda_tecnologias': 'demanda_tecnologias',
        'demanda_de_tecnologias': 'demanda_tecnologias',
        'demanda': 'demanda_tecnologias',
        'tecnologias': 'demanda_tecnologias',
    }
    return alias.get(clave)


def _dataset_contratos(limite, dias_umbral):
    contratos = db.session.scalars(
        db.select(Contrato)
        .options(selectinload(Contrato.encargo))
        .order_by(Contrato.fecha_creacion.desc())
    ).all()

    entregables = {
        fila[0]: {
            'total': int(fila[1] or 0),
            'aprobados': int(fila[2] or 0),
            'pendientes': int(fila[3] or 0),
            'rechazados': int(fila[4] or 0),
            'ultima_subida': fila[5],
            'ultima_revision': fila[6],
        }
        for fila in db.session.execute(
            db.select(
                Entregable.id_contrato,
                db.func.count(Entregable.id),
                db.func.sum(case((Entregable.estado == 'aprobado', 1), else_=0)),
                db.func.sum(case((Entregable.estado == 'pendiente', 1), else_=0)),
                db.func.sum(case((Entregable.estado == 'rechazado', 1), else_=0)),
                db.func.max(Entregable.fecha_subida),
                db.func.max(Entregable.fecha_revision),
            ).group_by(Entregable.id_contrato)
        ).all()
    }

    incidencias = dict(db.session.execute(
        db.select(Incidencia.id_contrato, db.func.count(Incidencia.id))
        .where(Incidencia.id_contrato.is_not(None))
        .group_by(Incidencia.id_contrato)
    ).all())
    disputas = dict(db.session.execute(
        db.select(Disputa.id_contrato, db.func.count(Disputa.id))
        .group_by(Disputa.id_contrato)
    ).all())
    calificaciones = {
        fila[0]: {
            'promedio': round(_numero(fila[1]), 2) if fila[1] is not None else None,
            'total': int(fila[2] or 0),
        }
        for fila in db.session.execute(
            db.select(
                Calificacion.id_contrato,
                db.func.avg(Calificacion.puntaje),
                db.func.count(Calificacion.id),
            ).group_by(Calificacion.id_contrato)
        ).all()
    }

    riesgo = detectar_riesgo_contratos(
        dias_umbral=dias_umbral, limite=5000,
    )
    riesgos = {
        item['id_contrato']: item for item in riesgo['contratos']
    }

    ahora = _ahora()
    filas = []

    for contrato in contratos:
        entrega = entregables.get(contrato.id, {
            'total': 0,
            'aprobados': 0,
            'pendientes': 0,
            'rechazados': 0,
            'ultima_subida': None,
            'ultima_revision': None,
        })
        calificacion = calificaciones.get(contrato.id, {})
        alerta = riesgos.get(contrato.id)

        if contrato.estado in ESTADOS_CONTRATO_ACTIVO:
            fin = ahora
        else:
            fechas = [
                valor for valor in (
                    contrato.fecha_creacion,
                    entrega['ultima_subida'],
                    entrega['ultima_revision'],
                ) if valor is not None
            ]
            fin = max(fechas) if fechas else ahora

        duracion = (
            max((fin - contrato.fecha_creacion).days, 0)
            if contrato.fecha_creacion else None
        )

        filas.append({
            'id_contrato': contrato.id,
            'estado': contrato.estado,
            'rechazado': bool(contrato.rechazado),
            'costo_acordado': _redondear(contrato.costo_acordado),
            'duracion_dias': duracion,
            'entregables_total': entrega['total'],
            'entregables_aprobados': entrega['aprobados'],
            'entregables_pendientes': entrega['pendientes'],
            'entregables_rechazados': entrega['rechazados'],
            'numero_incidencias': int(incidencias.get(contrato.id, 0) or 0),
            'numero_disputas': int(disputas.get(contrato.id, 0) or 0),
            'calificacion_final': calificacion.get('promedio'),
            'calificaciones_registradas': calificacion.get('total', 0),
            'en_riesgo': alerta is not None,
            'nivel_riesgo': alerta['nivel_riesgo'] if alerta else None,
            'motivos_riesgo': (
                '; '.join(alerta['motivos']) if alerta else None
            ),
            'fecha_creacion': _fecha_iso(contrato.fecha_creacion),
            '_orden_fecha': contrato.fecha_creacion or datetime.min,
        })

    # Primero los contratos en riesgo y, dentro de cada grupo, los más recientes.
    filas.sort(key=lambda item: item['_orden_fecha'], reverse=True)
    filas.sort(key=lambda item: 0 if item['en_riesgo'] else 1)
    for fila in filas:
        fila.pop('_orden_fecha', None)

    return filas[:limite]


def _dataset_demanda_tecnologias(limite):
    proyectos = db.session.scalars(
        db.select(Proyecto).order_by(
            Proyecto.fecha_publicacion.desc(), Proyecto.id.desc(),
        )
    ).all()

    categorias = {}
    for id_proyecto, nombre in db.session.execute(
        db.select(CategoriaProyecto.id_proyecto, Categoria.nombre)
        .join(Categoria, Categoria.id == CategoriaProyecto.id_categoria)
    ).all():
        categorias.setdefault(id_proyecto, []).append(nombre)

    tecnologias = {}
    for id_proyecto, nombre in db.session.execute(
        db.select(TecnologiaProyecto.id_proyecto, Tecnologia.nombre)
        .join(Tecnologia, Tecnologia.id == TecnologiaProyecto.id_tecnologia)
    ).all():
        tecnologias.setdefault(id_proyecto, []).append(nombre)

    demos = dict(db.session.execute(
        db.select(SolicitudDemo.id_producto, db.func.count(SolicitudDemo.id))
        .group_by(SolicitudDemo.id_producto)
    ).all())
    contratos = dict(db.session.execute(
        db.select(Contrato.id_producto, db.func.count(Contrato.id))
        .where(Contrato.id_producto.is_not(None))
        .group_by(Contrato.id_producto)
    ).all())

    filas = [
        {
            'id_proyecto': proyecto.id,
            'titulo': proyecto.titulo,
            'categoria': ', '.join(sorted(categorias.get(proyecto.id, []))),
            'stack': ', '.join(sorted(tecnologias.get(proyecto.id, []))),
            'precio': _redondear(proyecto.precio),
            'precio_negociable': bool(proyecto.precio_negociable),
            'solicitudes_demo': int(demos.get(proyecto.id, 0) or 0),
            'contratos_generados': int(contratos.get(proyecto.id, 0) or 0),
            'demo_habilitada': bool(proyecto.demo_habilitada),
            'fecha_publicacion': _fecha_iso(proyecto.fecha_publicacion),
        }
        for proyecto in proyectos
    ]

    filas.sort(key=lambda item: (
        item['solicitudes_demo'],
        item['contratos_generados'],
        item['precio'],
    ), reverse=True)
    return filas[:limite]


def _celda_csv(valor):
    if valor is None:
        return ''
    if isinstance(valor, bool):
        return 'true' if valor else 'false'
    if isinstance(valor, datetime):
        return valor.isoformat()
    texto = str(valor)
    if texto.startswith(('=', '+', '-', '@')):
        return "'" + texto
    return texto


def _csv_desde_filas(filas):
    if not filas:
        return ''
    columnas = list(filas[0].keys())
    salida = io.StringIO()
    escritor = csv.DictWriter(
        salida, fieldnames=columnas, extrasaction='ignore',
    )
    escritor.writeheader()
    for fila in filas:
        escritor.writerow({
            columna: _celda_csv(fila.get(columna)) for columna in columnas
        })
    return salida.getvalue()


def exportar_dataset_negocio(tipo='contratos_riesgo', limite=500,
                             formato='json', dias_umbral=5):
    """Devuelve un dataset limpio de negocio en JSON o CSV.

    Tipos admitidos:

    - ``contratos`` / ``contratos_riesgo``: cruza contratos, entregables,
      incidencias, disputas y calificaciones. Incluye la etiqueta ``en_riesgo``
      para usarse en clasificación o regresión.
    - ``demanda_tecnologias``: categoría, stack, precio y solicitudes de demo
      por proyecto publicado.
    """
    tipo_normalizado = _normalizar_tipo_dataset(tipo)
    if tipo_normalizado is None:
        raise ValueError(
            f"Tipo de dataset no válido: {tipo!r}. "
            f"Usa uno de: {', '.join(TIPOS_DATASET)}."
        )

    try:
        limite = max(1, min(int(limite), 5000))
    except (TypeError, ValueError):
        limite = 500
    try:
        dias_umbral = max(0, int(dias_umbral))
    except (TypeError, ValueError):
        dias_umbral = 5

    if tipo_normalizado == 'demanda_tecnologias':
        filas = _dataset_demanda_tecnologias(limite)
    else:
        filas = _dataset_contratos(limite, dias_umbral)

    if str(formato or '').strip().lower() == 'csv':
        return _csv_desde_filas(filas)
    return filas


def exportar_dataset_contratos(tipo='contratos', limite=500,
                               formato='json', dias_umbral=5):
    """Alias de compatibilidad para la herramienta MCP de contratos."""
    return exportar_dataset_negocio(
        tipo=tipo,
        limite=limite,
        formato=formato,
        dias_umbral=dias_umbral,
    )


def consultar_kpis_negocio(limite_tecnologias=5, dias_umbral=5):
    """Alias semántico de :func:`obtener_metricas_marketplace`."""
    return obtener_metricas_marketplace(
        limite_tecnologias=limite_tecnologias,
        dias_umbral=dias_umbral,
    )


def generar_dataset_negocio(tipo='contratos_riesgo', limite=500,
                            formato='json', dias_umbral=5):
    """Alias semántico de :func:`exportar_dataset_negocio`."""
    return exportar_dataset_negocio(
        tipo=tipo,
        limite=limite,
        formato=formato,
        dias_umbral=dias_umbral,
    )
