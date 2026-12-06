"""API del agente conversacional de Zaas (`/api/agente`).

Usa la sesión de Flask-Login creada por `/auth/firebase-login` y exige el token
CSRF en las escrituras. El motor de respuestas vive en
``app.services.agente_service`` y reutiliza la capa analítica del ECBD.
"""

import time
import uuid

from flask import Blueprint, jsonify, request, session
from flask_login import current_user
from flask_wtf.csrf import generate_csrf, validate_csrf
from wtforms.validators import ValidationError

from app.services.agente_service import construir_respuesta_etl, responder
from app.services.auditoria_service import registrar_auditoria
from app.services.ecbd_service import ejecutar_etl_saneamiento

agente_api = Blueprint('agente_api', __name__, url_prefix='/api/agente')

MAX_MENSAJE = 500
CONFIRMACION_TTL = 120
_CLAVE_CONFIRMACION = 'agente_confirmacion_etl'


def _no_autenticado():
    return jsonify({'error': 'Debes iniciar sesión para hablar con el agente.'}), 401


@agente_api.before_request
def proteger_api():
    if request.method == 'OPTIONS':
        return None
    if not current_user.is_authenticated:
        return _no_autenticado()
    if current_user.tipo_usuario != 'admin':
        return jsonify({'error': 'Solo un administrador puede utilizar el agente.'}), 403
    if request.method not in ('GET', 'HEAD'):
        try:
            validate_csrf(request.headers.get('X-CSRFToken'))
        except ValidationError:
            return jsonify({
                'error': 'La protección de sesión expiró. Recarga la página.',
            }), 400
    return None


@agente_api.get('/sesion')
def sesion():
    return jsonify(
        usuario={
            'nombre': (current_user.nombres or current_user.email),
            'tipo_usuario': current_user.tipo_usuario,
        },
        csrf_token=generate_csrf(),
    )


@agente_api.post('/chat')
def chat():
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict):
        return jsonify({'error': 'Envía un mensaje válido.'}), 400

    mensaje = (datos.get('mensaje') or '').strip()
    if not mensaje:
        return jsonify({'error': 'El mensaje no puede estar vacío.'}), 400
    if len(mensaje) > MAX_MENSAJE:
        return jsonify({
            'error': f'El mensaje es demasiado largo (máximo {MAX_MENSAJE} caracteres).',
        }), 400

    resultado = responder(mensaje, es_admin=current_user.tipo_usuario == 'admin')

    if resultado.get('accion') == 'etl_confirmacion':
        nonce = uuid.uuid4().hex
        session[_CLAVE_CONFIRMACION] = {
            'id': nonce,
            'expira': time.time() + CONFIRMACION_TTL,
            'usuario': current_user.id,
        }
        resultado['datos']['confirmacion']['id'] = nonce
        resultado['datos']['confirmacion']['expira_en'] = CONFIRMACION_TTL

    registrar_auditoria(
        'agente_chat',
        parametros={'mensaje': mensaje, 'accion': resultado.get('accion')},
    )
    return jsonify(resultado), 200


@agente_api.post('/confirmar')
def confirmar_etl():
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict):
        return jsonify({'error': 'Envía una confirmación válida.'}), 400

    nonce = str(datos.get('id') or '').strip()
    pendiente = session.get(_CLAVE_CONFIRMACION)
    if not nonce or not isinstance(pendiente, dict):
        return jsonify({'error': 'No hay una acción pendiente de confirmar.'}), 409

    if pendiente.get('usuario') != current_user.id:
        return jsonify({'error': 'La confirmación no pertenece a esta sesión.'}), 403
    if pendiente.get('id') != nonce:
        return jsonify({'error': 'La confirmación no es válida.'}), 400
    if time.time() > float(pendiente.get('expira', 0)):
        session.pop(_CLAVE_CONFIRMACION, None)
        return jsonify({'error': 'La confirmación expiró. Vuelve a solicitarla.'}), 410

    session.pop(_CLAVE_CONFIRMACION, None)
    resultado_etl = ejecutar_etl_saneamiento()
    registrar_auditoria('ejecutar_etl', parametros=resultado_etl)
    return jsonify(construir_respuesta_etl(resultado_etl)), 200
