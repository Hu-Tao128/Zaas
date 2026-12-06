"""API administrativa de IoT/ECBD (`/api/v1/admin`).

Todas las rutas exigen rol admin en el backend y las escrituras requieren el
token CSRF de Flask-WTF. Nunca devuelve ``payload_crudo``.
"""

from __future__ import annotations

import csv
import io

from flask import Blueprint, Response, jsonify, request
from flask_login import current_user
from flask_wtf.csrf import generate_csrf, validate_csrf
from wtforms.validators import ValidationError

from app.services.auditoria_service import listar_auditoria, registrar_auditoria
from app.services.ecbd_analitica import (
    consultar_telemetria,
    listar_anomalias,
    listar_dispositivos,
    obtener_kpis_ecbd,
    obtener_tendencia_latencia,
)
from app.services.ecbd_mineria import (
    analizar_periodo,
    calidad_periodo,
    evaluar_detector,
)
from app.services.ecbd_service import (
    ejecutar_etl_saneamiento,
    exportar_dataset_limpio,
    simular_etl_saneamiento,
)
from app.services.iot_service import (
    cambiar_estado,
    obtener_dispositivo,
    registrar_dispositivo,
    rotar_api_key,
    serializar_dispositivo,
)
from app.services.periodos import resolver_periodo, serializar_periodo

iot_admin_bp = Blueprint('iot_admin', __name__, url_prefix='/api/v1/admin')


def _error(mensaje, status=400, codigo=None):
    cuerpo = {'error': mensaje}
    if codigo:
        cuerpo['codigo'] = codigo
    return jsonify(cuerpo), status


@iot_admin_bp.before_request
def proteger_admin():
    if request.method == 'OPTIONS':
        return None
    if not current_user.is_authenticated:
        return _error('Debes iniciar sesión.', 401, 'no_autenticado')
    if getattr(current_user, 'tipo_usuario', None) != 'admin':
        return _error('Solo un administrador puede acceder a este recurso.', 403, 'sin_permiso')
    if request.method not in ('GET', 'HEAD'):
        try:
            validate_csrf(request.headers.get('X-CSRFToken'))
        except ValidationError:
            return _error('La protección de sesión expiró. Recarga la página.', 400, 'csrf')
    return None


@iot_admin_bp.errorhandler(ValueError)
def error_validacion(error):
    return _error(str(error), 400, 'validacion')


@iot_admin_bp.errorhandler(LookupError)
def error_no_encontrado(error):
    return _error(str(error), 404, 'no_encontrado')


def _periodo_args():
    return resolver_periodo(
        request.args.get('periodo', 'semana'),
        request.args.get('desde'),
        request.args.get('hasta'),
    )


def _modulo_args():
    modulo = (request.args.get('modulo') or '').strip().lower()
    return modulo or None


def _dispositivo_args():
    valor = request.args.get('id_dispositivo')
    if valor in (None, ''):
        return None
    try:
        numero = int(valor)
    except (TypeError, ValueError) as error:
        raise ValueError('El dispositivo debe ser un número entero.') from error
    return numero if numero > 0 else None


def _entero_args(nombre, por_defecto, minimo=1, maximo=5000):
    valor = request.args.get(nombre)
    if valor in (None, ''):
        return por_defecto
    try:
        numero = int(valor)
    except (TypeError, ValueError) as error:
        raise ValueError(f'{nombre} debe ser un número entero.') from error
    return max(minimo, min(numero, maximo))


def _bool_args(nombre, por_defecto=False):
    valor = request.args.get(nombre)
    if valor is None:
        return por_defecto
    return str(valor).strip().lower() in {'1', 'true', 't', 'si', 'sí', 'yes', 'on'}


def _float_args(nombre, por_defecto, minimo=0.0, maximo=10.0):
    valor = request.args.get(nombre)
    if valor in (None, ''):
        return por_defecto
    try:
        numero = float(valor)
    except (TypeError, ValueError) as error:
        raise ValueError(f'{nombre} debe ser un número.') from error
    return max(minimo, min(numero, maximo))


def _json_dict():
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict):
        raise ValueError('Envía un objeto JSON válido.')
    return datos


@iot_admin_bp.get('/sesion')
def sesion():
    return jsonify(
        usuario={
            'id': current_user.id,
            'nombre': current_user.nombres or current_user.email,
            'email': current_user.email,
            'tipo_usuario': current_user.tipo_usuario,
        },
        csrf_token=generate_csrf(),
    )


@iot_admin_bp.get('/ecbd/resumen')
def resumen_ecbd():
    info = _periodo_args()
    modulo = _modulo_args()
    id_dispositivo = _dispositivo_args()
    return jsonify(data={
        'periodo': serializar_periodo(info),
        'kpis': obtener_kpis_ecbd(
            info['clave'], info['desde'], info['hasta'],
            modulo=modulo, id_dispositivo=id_dispositivo,
        ),
        'tendencia': obtener_tendencia_latencia(
            info['clave'], info['desde'], info['hasta'],
            modulo=modulo, id_dispositivo=id_dispositivo,
        ),
        'dispositivos': listar_dispositivos(),
        'anomalias': listar_anomalias(
            info['clave'], info['desde'], info['hasta'],
            modulo=modulo, id_dispositivo=id_dispositivo, limite=5,
        ),
    })


@iot_admin_bp.get('/ecbd/kpis')
def kpis_ecbd():
    info = _periodo_args()
    return jsonify(obtener_kpis_ecbd(
        info['clave'], info['desde'], info['hasta'],
        modulo=_modulo_args(), id_dispositivo=_dispositivo_args(),
    ))


@iot_admin_bp.get('/ecbd/tendencia')
def tendencia_ecbd():
    info = _periodo_args()
    return jsonify(obtener_tendencia_latencia(
        info['clave'], info['desde'], info['hasta'],
        modulo=_modulo_args(), id_dispositivo=_dispositivo_args(),
    ))


@iot_admin_bp.get('/ecbd/anomalias')
def anomalias_ecbd():
    info = _periodo_args()
    return jsonify(listar_anomalias(
        info['clave'], info['desde'], info['hasta'],
        modulo=_modulo_args(), id_dispositivo=_dispositivo_args(),
        limite=_entero_args('limite', 20, 1, 200),
    ))


@iot_admin_bp.get('/ecbd/telemetria')
def telemetria_ecbd():
    info = _periodo_args()
    return jsonify(consultar_telemetria(
        info['clave'], info['desde'], info['hasta'],
        modulo=_modulo_args(), id_dispositivo=_dispositivo_args(),
        solo_anomalias=_bool_args('solo_anomalias'),
        limite=_entero_args('limite', 20, 1, 200),
        offset=_entero_args('offset', 0, 0, 100000),
    ))


@iot_admin_bp.get('/ecbd/calidad')
def calidad_ecbd():
    info = _periodo_args()
    return jsonify(calidad_periodo(
        info['clave'], info['desde'], info['hasta'],
        modulo=_modulo_args(), id_dispositivo=_dispositivo_args(),
    ))


@iot_admin_bp.get('/ecbd/hallazgos')
def hallazgos_ecbd():
    info = _periodo_args()
    return jsonify(analizar_periodo(
        info['clave'], info['desde'], info['hasta'],
        modulo=_modulo_args(), id_dispositivo=_dispositivo_args(),
        umbral=_float_args('umbral', 3.5, 1.0, 10.0),
    ))


@iot_admin_bp.get('/ecbd/evaluacion')
def evaluacion_ecbd():
    resultado = evaluar_detector(
        umbral=_float_args('umbral', 3.5, 1.0, 10.0),
        n=_entero_args('n', 400, 30, 5000),
        contaminacion=_float_args('contaminacion', 0.05, 0.01, 0.4),
        ruido_normal=_float_args('ruido', 0.01, 0.0, 0.2),
        semilla=_entero_args('semilla', 42, 0, 1000000),
    )
    return jsonify(data=resultado)


@iot_admin_bp.get('/ecbd/dataset')
def dataset_ecbd():
    info = _periodo_args()
    limite = _entero_args('limite', 100, 1, 5000)
    filas = exportar_dataset_limpio(
        limite=min(limite + 1, 5000),
        desde=info['desde'],
        hasta=info['hasta'],
        modulo=_modulo_args(),
        id_dispositivo=_dispositivo_args(),
    )
    truncado = len(filas) > limite
    filas = filas[:limite]
    return jsonify(data={
        'periodo': serializar_periodo(info),
        'total': len(filas),
        'registros': filas,
        'truncado': truncado,
    })


_COLUMNAS_CSV = [
    'id_registro', 'id_dispositivo', 'tipo_evento', 'modulo_evaluado',
    'latencia_ms', 'memoria_libre_kb', 'anomalia_detectada', 'resumen_agente',
    'procesado_etl', 'fecha_captura',
]


def _celda_csv(valor):
    texto = '' if valor is None else str(valor)
    if texto.startswith(('=', '+', '-', '@')):
        return "'" + texto
    return texto


@iot_admin_bp.get('/ecbd/dataset.csv')
def dataset_csv():
    info = _periodo_args()
    filas = exportar_dataset_limpio(
        limite=_entero_args('limite', 1000, 1, 5000),
        desde=info['desde'],
        hasta=info['hasta'],
        modulo=_modulo_args(),
        id_dispositivo=_dispositivo_args(),
    )
    salida = io.StringIO()
    escritor = csv.DictWriter(salida, fieldnames=_COLUMNAS_CSV, extrasaction='ignore')
    escritor.writeheader()
    for fila in filas:
        escritor.writerow({columna: _celda_csv(fila.get(columna)) for columna in _COLUMNAS_CSV})
    registrar_auditoria(
        'exportar_dataset_csv',
        parametros={'periodo': info['clave'], 'modulo': _modulo_args(),
                    'id_dispositivo': _dispositivo_args(), 'filas': len(filas)},
    )
    respuesta = Response(salida.getvalue(), mimetype='text/csv; charset=utf-8')
    respuesta.headers['Content-Disposition'] = 'attachment; filename="zaas-ecbd.csv"'
    return respuesta


@iot_admin_bp.post('/ecbd/etl')
def ejecutar_etl():
    datos = _json_dict()
    if datos.get('dry_run') is True:
        resultado = simular_etl_saneamiento()
        return jsonify(data=resultado)
    if datos.get('confirmar') is not True:
        return _error(
            'Confirma la ejecución con {"confirmar": true} o solicita una simulación con {"dry_run": true}.',
            422, 'confirmacion_requerida',
        )
    resultado = ejecutar_etl_saneamiento()
    registrar_auditoria('ejecutar_etl', parametros=resultado)
    return jsonify(data=resultado)


@iot_admin_bp.get('/dispositivos')
def dispositivos():
    return jsonify(listar_dispositivos(
        incluir_inactivos=_bool_args('incluir_inactivos', True)
    ))


@iot_admin_bp.post('/dispositivos')
def crear_dispositivo():
    datos = _json_dict()
    dispositivo, api_key = registrar_dispositivo(
        datos.get('nombre'), datos.get('modelo_hardware', 'ESP32-S3')
    )
    registrar_auditoria(
        'registrar_dispositivo',
        parametros={'id_dispositivo': dispositivo.id_dispositivo,
                    'nombre': dispositivo.nombre,
                    'modelo_hardware': dispositivo.modelo_hardware},
    )
    return jsonify(data={
        'dispositivo': serializar_dispositivo(dispositivo),
        'api_key': api_key,
        'advertencia': 'Guarda la API key ahora; no se volverá a mostrar.',
    }), 201


@iot_admin_bp.get('/dispositivos/<int:id_dispositivo>')
def detalle_dispositivo(id_dispositivo):
    dispositivo = obtener_dispositivo(id_dispositivo)
    if dispositivo is None:
        raise LookupError('El dispositivo no existe.')
    listado = listar_dispositivos()
    resumen = next(
        (item for item in listado['dispositivos']
         if item['id_dispositivo'] == id_dispositivo),
        None,
    )
    return jsonify(data={
        'dispositivo': resumen or serializar_dispositivo(dispositivo),
        'telemetria': consultar_telemetria(
            'mes', id_dispositivo=id_dispositivo, limite=20
        ),
    })


@iot_admin_bp.patch('/dispositivos/<int:id_dispositivo>')
def actualizar_dispositivo(id_dispositivo):
    datos = _json_dict()
    if 'activo' not in datos or not isinstance(datos['activo'], bool):
        raise ValueError('Envia {"activo": true} o {"activo": false}.')
    dispositivo = cambiar_estado(id_dispositivo, datos['activo'])
    if dispositivo is None:
        raise LookupError('El dispositivo no existe.')
    registrar_auditoria(
        'cambiar_estado_dispositivo',
        parametros={'id_dispositivo': id_dispositivo, 'activo': datos['activo']},
    )
    return jsonify(data={'dispositivo': serializar_dispositivo(dispositivo)})


@iot_admin_bp.post('/dispositivos/<int:id_dispositivo>/rotar-clave')
def rotar_clave(id_dispositivo):
    dispositivo, api_key = rotar_api_key(id_dispositivo)
    if dispositivo is None:
        raise LookupError('El dispositivo no existe.')
    registrar_auditoria(
        'rotar_api_key',
        parametros={'id_dispositivo': id_dispositivo},
    )
    return jsonify(data={
        'dispositivo': serializar_dispositivo(dispositivo),
        'api_key': api_key,
        'advertencia': 'La clave anterior dejó de funcionar. Guarda la nueva ahora.',
    })


@iot_admin_bp.get('/auditoria')
def auditoria():
    return jsonify(data=listar_auditoria(_entero_args('limite', 100, 1, 500)))
