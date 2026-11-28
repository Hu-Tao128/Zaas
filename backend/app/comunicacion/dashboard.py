"""Actividad administrativa calculada a partir de fechas persistidas."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import literal, union_all

from app.auth.models import Usuario
from app.catalogo.models import OfertaTrabajo, Proyecto, SolicitudDemo
from app.comunicacion.models import Incidencia
from app.contratos.models import Contrato
from app.extensions import db
from app.pagos.models import Disputa


def actividad_dashboard(periodo):
    ahora = datetime.now(timezone.utc).replace(tzinfo=None)
    hoy = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
    if periodo == 'anio':
        mes_inicial = hoy.year * 12 + hoy.month - 12
        inicio = hoy.replace(year=mes_inicial // 12, month=mes_inicial % 12 + 1, day=1)
        anterior = inicio.replace(year=inicio.year - 1)
        fechas = [inicio.replace(year=(mes_inicial + i) // 12, month=(mes_inicial + i) % 12 + 1)
                  for i in range(12)]
    else:
        dias = 7 if periodo == 'semana' else 30
        inicio = hoy - timedelta(days=dias - 1)
        anterior = inicio - timedelta(days=dias)
        fechas = [inicio + timedelta(days=i) for i in range(dias)]

    serie = {dia.strftime('%Y-%m-%d'): {'fecha': dia.strftime('%Y-%m-%d'), 'usuarios': 0, 'contratos': 0}
             for dia in fechas}
    variacion = {}
    for nombre, modelo, columna in (
        ('usuarios', Usuario, Usuario.fecha_registro),
        ('contratos', Contrato, Contrato.fecha_creacion),
        ('demos', SolicitudDemo, SolicitudDemo.fecha_solicitud),
    ):
        registros = db.session.execute(db.select(db.func.date(columna), db.func.count(modelo.id)).where(
            columna >= anterior, columna <= ahora,
        ).group_by(db.func.date(columna))).all()
        actual, previo = 0, 0
        for dia, cantidad in registros:
            fecha_dia = str(dia)[:10]
            if fecha_dia < inicio.strftime('%Y-%m-%d'):
                previo += cantidad
                continue
            actual += cantidad
            clave = fecha_dia[:7] + '-01' if periodo == 'anio' else fecha_dia
            if nombre in ('usuarios', 'contratos') and clave in serie:
                serie[clave][nombre] += cantidad
        variacion[nombre] = {'actual': actual, 'anterior': previo}

    eventos = []
    for tipo, modelo, columna, detalle in (
        ('usuario', Usuario, Usuario.fecha_registro, Usuario.nombres),
        ('proyecto', Proyecto, Proyecto.fecha_publicacion, Proyecto.titulo),
        ('oferta', OfertaTrabajo, OfertaTrabajo.fecha_publicacion, OfertaTrabajo.titulo),
        ('contrato', Contrato, Contrato.fecha_creacion, Contrato.estado),
        ('demo', SolicitudDemo, SolicitudDemo.fecha_solicitud, SolicitudDemo.nombre_contacto),
        ('incidencia', Incidencia, Incidencia.fecha_hora, Incidencia.tipo),
        ('disputa', Disputa, Disputa.fecha_hora_publicacion, Disputa.tipo),
    ):
        eventos.append(db.select(
            literal(tipo).label('tipo'), modelo.id.label('id'),
            columna.label('fecha'), detalle.label('detalle'),
        ).where(columna <= ahora))
    actividad = union_all(*eventos).subquery()
    recientes = db.session.execute(db.select(actividad).order_by(
        actividad.c.fecha.desc(), actividad.c.tipo, actividad.c.id.desc(),
    ).limit(6)).mappings().all()
    return {
        'periodo': periodo,
        'serie': list(serie.values()),
        'variacion': variacion,
        'recientes': [dict(item) | {'fecha': item['fecha'].isoformat() + 'Z'} for item in recientes],
        'actualizado': ahora.isoformat() + 'Z',
    }
