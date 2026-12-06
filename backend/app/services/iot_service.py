"""Registro y administración de dispositivos IoT.

La API key se genera con alta entropía y solo se guarda su hash SHA-256. La
clave en claro se devuelve una única vez al registrar o rotar el dispositivo.
"""

from __future__ import annotations

import hashlib
import re
import secrets

from app.extensions import db
from app.models.iot import DispositivoIoT

NOMBRE_MAX = 100
MODELO_MAX = 50
_PATRON_MODELO = re.compile(r'^[A-Za-z0-9._ -]+$')


def hash_api_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode('utf-8')).hexdigest()


def generar_api_key() -> str:
    return secrets.token_urlsafe(32)


def _validar_nombre(nombre: str) -> str:
    texto = (nombre or '').strip()
    if not texto:
        raise ValueError('El nombre del dispositivo es obligatorio.')
    if len(texto) > NOMBRE_MAX:
        raise ValueError(f'El nombre admite hasta {NOMBRE_MAX} caracteres.')
    return texto


def _validar_modelo(modelo: str) -> str:
    texto = (modelo or 'ESP32-S3').strip()
    if not texto:
        texto = 'ESP32-S3'
    if len(texto) > MODELO_MAX:
        raise ValueError(f'El modelo admite hasta {MODELO_MAX} caracteres.')
    if not _PATRON_MODELO.match(texto):
        raise ValueError('El modelo solo admite letras, números, espacios, punto, guion y guion bajo.')
    return texto


def registrar_dispositivo(nombre, modelo_hardware='ESP32-S3'):
    api_key = generar_api_key()
    dispositivo = DispositivoIoT(
        nombre=_validar_nombre(nombre),
        modelo_hardware=_validar_modelo(modelo_hardware),
        api_key_hash=hash_api_key(api_key),
        activo=True,
    )
    db.session.add(dispositivo)
    db.session.commit()
    return dispositivo, api_key


def rotar_api_key(id_dispositivo: int):
    dispositivo = db.session.get(DispositivoIoT, int(id_dispositivo))
    if dispositivo is None:
        return None, None
    api_key = generar_api_key()
    dispositivo.api_key_hash = hash_api_key(api_key)
    db.session.commit()
    return dispositivo, api_key


def cambiar_estado(id_dispositivo: int, activo: bool):
    dispositivo = db.session.get(DispositivoIoT, int(id_dispositivo))
    if dispositivo is None:
        return None
    dispositivo.activo = bool(activo)
    db.session.commit()
    return dispositivo


def obtener_dispositivo(id_dispositivo: int):
    return db.session.get(DispositivoIoT, int(id_dispositivo))


def serializar_dispositivo(dispositivo):
    return {
        'id_dispositivo': dispositivo.id_dispositivo,
        'nombre': dispositivo.nombre,
        'modelo_hardware': dispositivo.modelo_hardware,
        'activo': bool(dispositivo.activo),
        'ultimo_ping': (
            dispositivo.ultimo_ping.isoformat() + 'Z'
            if dispositivo.ultimo_ping else None
        ),
        'fecha_registro': (
            dispositivo.fecha_registro.isoformat() + 'Z'
            if dispositivo.fecha_registro else None
        ),
    }
