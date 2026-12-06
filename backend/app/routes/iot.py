import hashlib
import json
import math
import re
from datetime import datetime, timezone
from functools import wraps

from flask import Blueprint, g, jsonify, request

from app.extensions import db
from app.models.iot import DispositivoIoT, TelemetriaECBD

iot_bp = Blueprint('iot', __name__, url_prefix='/api/v1')

MAX_CUERPO_BYTES = 8192
MAX_LATENCIA_MS = 600000.0
MAX_MEMORIA_KB = 16_777_216
MAX_RESUMEN = 500
_PATRON_MODULO = re.compile(r'^[a-z0-9_\-áéíóúüñ]{1,50}$')


class PayloadInvalido(ValueError):
    """El cuerpo de la petición no cumple el contrato de ingesta."""


@iot_bp.errorhandler(PayloadInvalido)
def error_payload(error):
    return jsonify({'error': str(error), 'codigo': 'payload_invalido'}), 422


def require_device_api_key(vista):
    @wraps(vista)
    def decorada(*args, **kwargs):
        api_key = (request.headers.get('X-Device-API-Key') or '').strip()
        if not api_key:
            return jsonify({'error': 'Falta la cabecera X-Device-API-Key.'}), 401

        key_hash = hashlib.sha256(api_key.encode('utf-8')).hexdigest()
        dispositivo = db.session.scalar(
            db.select(DispositivoIoT).where(
                DispositivoIoT.api_key_hash == key_hash,
                DispositivoIoT.activo.is_(True),
            )
        )
        if dispositivo is None:
            return jsonify({'error': 'API Key inválida o dispositivo inactivo.'}), 403

        # Se confirma junto con la telemetría para no abrir una transacción extra.
        dispositivo.ultimo_ping = datetime.now(timezone.utc)
        g.dispositivo = dispositivo
        return vista(*args, **kwargs)

    return decorada


def _json_dict():
    if request.content_length is not None and request.content_length > MAX_CUERPO_BYTES:
        raise PayloadInvalido(
            f'El cuerpo supera el máximo de {MAX_CUERPO_BYTES} bytes.'
        )
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict):
        raise PayloadInvalido('Envía un objeto JSON válido.')
    try:
        tamano = len(json.dumps(datos, ensure_ascii=False).encode('utf-8'))
    except (TypeError, ValueError) as error:
        raise PayloadInvalido('El JSON contiene valores no serializables.') from error
    if tamano > MAX_CUERPO_BYTES:
        raise PayloadInvalido(
            f'El cuerpo supera el máximo de {MAX_CUERPO_BYTES} bytes.'
        )
    if len(datos) > 20:
        raise PayloadInvalido('El payload admite como máximo 20 campos.')
    return datos


def _modulo(valor, respaldo):
    texto = str(valor or respaldo).strip().lower()
    if not _PATRON_MODULO.match(texto):
        raise PayloadInvalido(
            'El módulo debe tener entre 1 y 50 caracteres: letras, números, guion o guion bajo.'
        )
    return texto


def _float_opcional(valor, maximo):
    if valor is None or valor == '':
        return None
    try:
        numero = float(valor)
    except (TypeError, ValueError) as error:
        raise PayloadInvalido('latencia_ms debe ser un número.') from error
    if not math.isfinite(numero) or numero < 0 or numero > maximo:
        raise PayloadInvalido(
            f'latencia_ms debe estar entre 0 y {int(maximo)}.'
        )
    return numero


def _int_opcional(valor, maximo):
    if valor is None or valor == '':
        return None
    try:
        numero = int(valor)
    except (TypeError, ValueError) as error:
        raise PayloadInvalido('memoria_libre_kb debe ser un entero.') from error
    if numero < 0 or numero > maximo:
        raise PayloadInvalido(
            f'memoria_libre_kb debe estar entre 0 y {maximo}.'
        )
    return numero


def _bool_opcional(valor, respaldo=False):
    if valor is None:
        return respaldo
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, str):
        texto = valor.strip().lower()
        if texto in {'1', 'true', 'si', 'sí', 'yes', 'on'}:
            return True
        if texto in {'0', 'false', 'no', 'off'}:
            return False
    if isinstance(valor, (int, float)) and valor in (0, 1):
        return bool(valor)
    raise PayloadInvalido('anomalia debe ser un booleano.')


def _resumen(valor):
    if valor is None:
        return None
    texto = str(valor).strip()
    return texto[:MAX_RESUMEN] or None


@iot_bp.route('/iot/telemetria', methods=['POST'])
@require_device_api_key
def recibir_telemetria():
    datos = _json_dict()

    registro = TelemetriaECBD(
        id_dispositivo=g.dispositivo.id_dispositivo,
        tipo_evento='telemetria',
        modulo_evaluado=_modulo(
            datos.get('modulo') or datos.get('modulo_evaluado'),
            'general',
        ),
        latencia_ms=_float_opcional(datos.get('latencia_ms'), MAX_LATENCIA_MS),
        memoria_libre_kb=_int_opcional(
            datos.get('memoria_libre_kb'), MAX_MEMORIA_KB
        ),
        anomalia_detectada=_bool_opcional(
            datos.get('anomalia', datos.get('anomalia_detectada')),
            False,
        ),
        payload_crudo=datos,
        resumen_agente=_resumen(
            datos.get('resumen_agente') or datos.get('descripcion')
        ),
    )
    db.session.add(registro)
    db.session.commit()

    return jsonify({'status': 'ok', 'id_registro': registro.id_registro}), 201


@iot_bp.route('/dispositivos/evento', methods=['POST'])
@require_device_api_key
def recibir_evento_dispositivo():
    datos = _json_dict()

    evento = TelemetriaECBD(
        id_dispositivo=g.dispositivo.id_dispositivo,
        tipo_evento='evento_anomalia',
        modulo_evaluado=_modulo(
            datos.get('modulo') or datos.get('modulo_evaluado'),
            'sistema',
        ),
        latencia_ms=_float_opcional(datos.get('latencia_ms'), MAX_LATENCIA_MS),
        memoria_libre_kb=_int_opcional(
            datos.get('memoria_libre_kb'), MAX_MEMORIA_KB
        ),
        anomalia_detectada=True,
        payload_crudo=datos,
        resumen_agente=_resumen(
            datos.get('descripcion')
            or datos.get('resumen_agente')
            or 'Alerta enviada por agente Edge'
        ),
    )
    db.session.add(evento)
    db.session.commit()

    return jsonify({
        'status': 'alerta_registrada',
        'id_registro': evento.id_registro,
    }), 201
