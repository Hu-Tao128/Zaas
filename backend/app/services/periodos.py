"""Utilidades compartidas para resolver periodos de consulta.

Todas las fechas se manejan como UTC naive para que coincidan con
``UTCDateTime`` y con el resto de consultas del panel administrativo.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

PERIODOS_VALIDOS = ('hoy', 'ayer', 'semana', 'mes', 'anio', 'personalizado')
MAX_DIAS = 366


def _ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _como_datetime(valor, fin_del_dia=False) -> datetime:
    if isinstance(valor, datetime):
        return valor.replace(tzinfo=None) if valor.tzinfo else valor
    if isinstance(valor, date):
        return datetime.combine(
            valor,
            time.max if fin_del_dia else time.min,
        )
    if isinstance(valor, str):
        texto = valor.strip()
        if not texto:
            raise ValueError('La fecha no puede estar vacía.')
        try:
            if len(texto) == 10:
                dia = date.fromisoformat(texto)
                return datetime.combine(dia, time.max if fin_del_dia else time.min)
            return datetime.fromisoformat(texto).replace(tzinfo=None)
        except ValueError as error:
            raise ValueError(
                'Usa fechas en formato ISO (YYYY-MM-DD o YYYY-MM-DDTHH:MM).'
            ) from error
    raise ValueError('La fecha debe ser un texto ISO, una fecha o un datetime.')


def _normalizar_clave(periodo) -> str:
    texto = str(periodo or 'semana').strip().lower()
    if texto == 'año':
        texto = 'anio'
    if texto not in PERIODOS_VALIDOS:
        raise ValueError(
            'Periodo inválido. Usa hoy, ayer, semana, mes, anio o personalizado.'
        )
    return texto


def _cubetas(desde: datetime, hasta: datetime) -> tuple[str, int]:
    dias = max(1, (hasta.date() - desde.date()).days + 1)
    if dias <= 62:
        return 'dia', dias
    meses = (hasta.year - desde.year) * 12 + (hasta.month - desde.month) + 1
    return 'mes', max(1, meses)


def resolver_periodo(periodo='semana', desde=None, hasta=None) -> dict:
    """Resuelve un periodo a un rango UTC naive con etiqueta y granularidad."""
    clave = _normalizar_clave(periodo)
    ahora = _ahora()

    if clave == 'personalizado' or desde is not None or hasta is not None:
        if desde is None or hasta is None:
            raise ValueError('El periodo personalizado requiere desde y hasta.')
        inicio = _como_datetime(desde)
        fin = _como_datetime(hasta, fin_del_dia=True)
        clave = 'personalizado'
        etiqueta = f'{inicio.date().isoformat()} a {fin.date().isoformat()}'
    elif clave == 'hoy':
        inicio = datetime.combine(ahora.date(), time.min)
        fin = ahora
        etiqueta = 'Hoy'
    elif clave == 'ayer':
        dia = ahora.date() - timedelta(days=1)
        inicio = datetime.combine(dia, time.min)
        fin = datetime.combine(dia, time.max)
        etiqueta = 'Ayer'
    elif clave == 'semana':
        inicio = datetime.combine(ahora.date() - timedelta(days=6), time.min)
        fin = ahora
        etiqueta = 'Últimos 7 días'
    elif clave == 'mes':
        inicio = datetime.combine(ahora.date() - timedelta(days=29), time.min)
        fin = ahora
        etiqueta = 'Últimos 30 días'
    else:  # anio
        inicio = datetime.combine(ahora.date() - timedelta(days=364), time.min)
        fin = ahora
        etiqueta = 'Últimos 12 meses'

    if inicio > fin:
        raise ValueError('La fecha inicial no puede ser posterior a la final.')
    if (fin.date() - inicio.date()).days + 1 > MAX_DIAS:
        raise ValueError(f'El periodo no puede superar {MAX_DIAS} días.')

    granularidad, cubetas = _cubetas(inicio, fin)
    return {
        'clave': clave,
        'desde': inicio,
        'hasta': fin,
        'etiqueta': etiqueta,
        'granularidad': granularidad,
        'cubetas': cubetas,
    }


def periodo_anterior(info: dict) -> dict:
    """Devuelve el periodo inmediatamente anterior con la misma duración."""
    duracion = info['hasta'] - info['desde']
    anterior_hasta = info['desde'] - timedelta(microseconds=1)
    anterior_desde = anterior_hasta - duracion
    return {
        'clave': 'anterior',
        'desde': anterior_desde,
        'hasta': anterior_hasta,
        'etiqueta': 'Periodo anterior',
        'granularidad': info['granularidad'],
        'cubetas': info['cubetas'],
    }


def serializar_periodo(info: dict) -> dict:
    return {
        'clave': info['clave'],
        'desde': info['desde'].isoformat() + 'Z',
        'hasta': info['hasta'].isoformat() + 'Z',
        'etiqueta': info['etiqueta'],
        'granularidad': info['granularidad'],
        'cubetas': info['cubetas'],
    }
