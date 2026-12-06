"""Registro de auditoría para acciones administrativas.

Nunca guarda payloads crudos, API keys ni tokens. Los parámetros se sanean de
forma recursiva antes de persistirse.
"""

from __future__ import annotations

from flask import has_request_context, request
from flask_login import current_user

from app.extensions import db
from app.models.auditoria import AuditoriaAgente

_CLAVES_SENSIBLES = ('key', 'token', 'secret', 'password', 'payload_crudo', 'firma')


def _sanear(valor, profundidad=0):
    if profundidad > 3:
        return '[omitido]'
    if isinstance(valor, dict):
        return {
            str(clave): _sanear(dato, profundidad + 1)
            for clave, dato in valor.items()
            if not any(sensible in str(clave).lower() for sensible in _CLAVES_SENSIBLES)
        }
    if isinstance(valor, (list, tuple)):
        return [_sanear(dato, profundidad + 1) for dato in valor[:20]]
    if isinstance(valor, str):
        return valor[:500]
    if isinstance(valor, (int, float, bool)) or valor is None:
        return valor
    return str(valor)[:500]


def registrar_auditoria(accion, resultado='ok', parametros=None, detalle=None,
                        usuario=None):
    if usuario is None:
        usuario = current_user if getattr(current_user, 'is_authenticated', False) else None
    if usuario is None:
        return None

    ip = None
    user_agent = None
    if has_request_context():
        ip = request.headers.get('X-Forwarded-For', request.remote_addr or '')
        ip = ip.split(',')[0].strip()[:45] or None
        user_agent = (request.user_agent.string or '')[:255] or None

    registro = AuditoriaAgente(
        id_usuario=usuario.id,
        accion=accion,
        parametros=_sanear(parametros or {}),
        resultado=resultado,
        detalle=(detalle or '')[:2000] or None,
        ip=ip,
        user_agent=user_agent,
    )
    try:
        db.session.add(registro)
        db.session.commit()
    except Exception:
        db.session.rollback()
        return None
    return registro


def listar_auditoria(limite=100):
    try:
        limite = max(1, min(int(limite), 500))
    except (TypeError, ValueError):
        limite = 100
    filas = db.session.scalars(
        db.select(AuditoriaAgente)
        .order_by(AuditoriaAgente.fecha.desc(), AuditoriaAgente.id.desc())
        .limit(limite)
    ).all()
    return [
        {
            'id': fila.id,
            'id_usuario': fila.id_usuario,
            'accion': fila.accion,
            'parametros': fila.parametros,
            'resultado': fila.resultado,
            'detalle': fila.detalle,
            'ip': fila.ip,
            'fecha': fila.fecha.isoformat() + 'Z' if fila.fecha else None,
        }
        for fila in filas
    ]
