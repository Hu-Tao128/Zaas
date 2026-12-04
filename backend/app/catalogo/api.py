"""API JSON del catálogo, consumida por el frontend React.

Reutiliza la misma lógica (y las mismas operaciones atómicas) que las vistas HTML de
routes.py: cierre de ofertas, cerrojo de postulaciones, aceptar/rechazar. Todo cuelga de
/api/catalogo y usa la sesión de Flask-Login que crea /auth/firebase-login.

Convenciones de respuesta:
  éxito  -> {"ok": true,  "mensaje": "...", ...datos}
  error  -> {"ok": false, "mensaje": "...", "errores": {"campo": "mensaje"}}
Las mutaciones exigen el token CSRF en la cabecera X-CSRFToken (se obtiene en GET /csrf).
"""
from datetime import datetime
from functools import wraps

import logging
import os

from flask import Blueprint, jsonify, request
from flask_login import current_user
from flask_wtf.csrf import generate_csrf
from sqlalchemy import or_, update
from werkzeug.datastructures import MultiDict

import cloudinary
import cloudinary.uploader

from app.catalogo.forms import ProyectoForm, OfertaForm, PostulacionForm, DemoForm
from app.catalogo.models import (
    Proyecto, OfertaTrabajo, Postulacion, Categoria, Tecnologia,
    CategoriaProyecto, ProyectoImagen,
)
from app.auth.models import Usuario, Perfil
from app.auth.perfil_utils import sincronizar_habilidades, sincronizar_tecnologias
from app.comunicacion.services import ErrorComunicacion, registrar_solicitud_demo
from app.contratos.models import Contrato
from app.catalogo.routes import (
    _aceptar_postulacion, _rechazar_postulacion, _cargar_opciones, _cerrar_oferta_atomico,
    _enviar_postulacion, _hay_aceptada, _motivo_oferta_no_abierta, _postulacion_de,
    _sincronizar_relaciones,
)
from app.extensions import db

catalogo_api_bp = Blueprint('catalogo_api', __name__, url_prefix='/api/catalogo')

POR_PAGINA = 12
MAX_IMAGENES = 8
PREFIJO_CARPETA = 'zaas/proyectos/'
log = logging.getLogger(__name__)

# ---------------------------------------------------------------- utilidades

def _ok(mensaje=None, status=200, **datos):
    return jsonify({'ok': True, 'mensaje': mensaje, **datos}), status


def _error(mensaje, status=400, errores=None):
    return jsonify({'ok': False, 'mensaje': mensaje, 'errores': errores or {}}), status


def _requiere(*roles):
    """Exige sesión iniciada y, si se indican, que el rol sea uno de ellos (JSON, no redirect)."""
    def decorador(vista):
        @wraps(vista)
        def envoltura(*args, **kwargs):
            if not current_user.is_authenticated:
                return _error('Debes iniciar sesión.', 401)
            if roles and current_user.tipo_usuario not in roles:
                return _error('No tienes permiso para realizar esta acción.', 403)
            return vista(*args, **kwargs)
        return envoltura
    return decorador


def _iso(valor, utc=False):
    if not valor:
        return None
    texto = valor.isoformat()
    return texto + 'Z' if utc else texto


def _datos_json():
    datos = request.get_json(silent=True)
    return datos if isinstance(datos, dict) else {}


def _formdata(datos, *, bools=(), listas=()):
    """Convierte el JSON del cliente en el MultiDict de strings que esperan los campos WTForms."""
    md = MultiDict()
    for clave, valor in datos.items():
        if clave in listas:
            for item in valor or []:
                md.add(clave, str(item))
        elif clave in bools:
            if valor:
                md.add(clave, 'y')
        elif valor is not None:
            md.add(clave, str(valor))
    return md


def _errores_form(form):
    return {campo: msgs[0] for campo, msgs in form.errors.items() if msgs}


def _form_invalido(form):
    return _error('Revisa los campos del formulario.', 422, _errores_form(form))


def _pagina(paginacion, serializar):
    return {
        'items': [serializar(x) for x in paginacion.items],
        'page': paginacion.page,
        'pages': max(paginacion.pages, 1),
        'total': paginacion.total,
    }


# ------------------------------------------------------------- serializadores

def _usuario_publico(u):
    return {'id': u.id, 'nombres': u.nombres, 'apellido_paterno': u.apellido_paterno}


def _usuario_propio(u):
    return {
        **_usuario_publico(u),
        'email': getattr(u, 'email', None) or getattr(u, 'correo', None),
        'tipo_usuario': u.tipo_usuario,
    }


def _proyecto(p):
    return {
        'id': p.id,
        'id_usuario': p.id_usuario,
        'titulo': p.titulo,
        'descripcion': p.descripcion,
        'precio': p.precio,
        'precio_negociable': bool(p.precio_negociable),
        'demo_habilitada': bool(p.demo_habilitada),
        'fecha_publicacion': _iso(p.fecha_publicacion, utc=True),
        'estado': p.estado,
        'autor': _usuario_publico(p.autor),
        'categorias': [{'id': c.categoria.id, 'nombre': c.categoria.nombre} for c in p.categorias],
        'tecnologias': [{'id': t.tecnologia.id, 'nombre': t.tecnologia.nombre} for t in p.tecnologias],
        'imagenes': [_imagen(i) for i in p.imagenes],
        'portada': next((i.url for i in p.imagenes if i.es_portada), None),
    }

def _imagen(i):
    return {'id': i.id, 'url': i.url, 'orden': i.orden, 'es_portada': bool(i.es_portada)}

def _oferta(o):
    return {
        'id': o.id,
        'id_cliente': o.id_cliente,
        'titulo': o.titulo,
        'descripcion_requerimientos': o.descripcion_requerimientos,
        'presupuesto': o.presupuesto,
        'estado': o.estado,
        'fecha_publicacion': _iso(o.fecha_publicacion, utc=True),
        'fecha_entrega': _iso(o.fecha_entrega),
        'cliente': _usuario_publico(o.cliente),
        'num_postulaciones': len(o.postulaciones),
    }


def _postulacion(p):
    return {
        'id': p.id,
        'id_desarrollador': p.id_desarrollador,
        'id_oferta': p.id_oferta,
        'detalles': p.detalles,
        'costo_propuesto': p.costo_propuesto,
        'costo_negociable': bool(p.costo_negociable),
        'estado': p.estado,
        'fecha_hora': _iso(p.fecha_hora, utc=True),
        'desarrollador': _usuario_publico(p.desarrollador),
        'oferta': {
            'id': p.oferta.id,
            'titulo': p.oferta.titulo,
            'estado': p.oferta.estado,
            'id_cliente': p.oferta.id_cliente,
        },
    }


# ------------------------------------------------------------ sesión y opciones

@catalogo_api_bp.get('/csrf')
def csrf():
    return jsonify({'csrf_token': generate_csrf()})


@catalogo_api_bp.get('/me')
@_requiere()
def me():
    return jsonify({'usuario': _usuario_propio(current_user)})


@catalogo_api_bp.get('/opciones')
def opciones():
    categorias = db.session.execute(db.select(Categoria).order_by(Categoria.nombre)).scalars().all()
    tecnologias = db.session.execute(db.select(Tecnologia).order_by(Tecnologia.nombre)).scalars().all()
    return jsonify({
        'categorias': [{'id': c.id, 'nombre': c.nombre} for c in categorias],
        'tecnologias': [{'id': t.id, 'nombre': t.nombre} for t in tecnologias],
    })


# ------------------------------------------------------------------- proyectos

@catalogo_api_bp.get('/proyectos')
def listar_proyectos():
    page = request.args.get('page', 1, type=int)
    q = request.args.get('q', '', type=str).strip()
    categoria = request.args.get('categoria', type=int)

    query = db.select(Proyecto).filter_by(estado='activo').order_by(Proyecto.fecha_publicacion.desc())
    if q:
        query = query.filter(Proyecto.titulo.ilike(f'%{q}%'))
    if categoria:
        query = query.filter(Proyecto.categorias.any(CategoriaProyecto.id_categoria == categoria))
    return jsonify(_pagina(db.paginate(query, page=page, per_page=POR_PAGINA, error_out=False), _proyecto))


@catalogo_api_bp.get('/proyectos/<int:id>')
def detalle_proyecto(id):
    proyecto = db.session.get(Proyecto, id)
    if not proyecto:
        return _error('Proyecto no encontrado.', 404)
    es_dueno = current_user.is_authenticated and current_user.id == proyecto.id_usuario

    contrato_activo = None
    if current_user.is_authenticated and current_user.tipo_usuario == 'cliente':
        contrato = db.session.execute(
            db.select(Contrato).filter(
                Contrato.id_cliente == current_user.id,
                Contrato.id_producto == proyecto.id,
                Contrato.estado != 'cancelado',
            ).order_by(Contrato.fecha_creacion.desc())
        ).scalars().first()
        if contrato is not None:
            contrato_activo = {
                'id': contrato.id,
                'estado': contrato.estado_visible,
            }

    return jsonify({
        'proyecto': _proyecto(proyecto),
        'es_dueno': es_dueno,
        'contrato_activo': contrato_activo,
    })


@catalogo_api_bp.get('/mis-productos')
@_requiere('desarrollador')
def mis_productos():
    proyectos = db.session.execute(
        db.select(Proyecto).filter_by(id_usuario=current_user.id).order_by(Proyecto.fecha_publicacion.desc())
    ).scalars().all()
    return jsonify({'items': [_proyecto(p) for p in proyectos]})


def _guardar_proyecto(proyecto=None):
    """Valida el JSON y crea (proyecto=None) o actualiza un proyecto. Devuelve (proyecto, respuesta_error)."""
    form = ProyectoForm(
        formdata=_formdata(
            _datos_json(),
            bools=('demo_habilitada', 'precio_negociable'),
            listas=('categorias_ids', 'tecnologias_ids'),
        ),
        meta={'csrf': False},
    )
    _cargar_opciones(form)
    if not form.validate():
        return None, _form_invalido(form)
    if proyecto is None:
        proyecto = Proyecto(id_usuario=current_user.id, estado='activo')
        db.session.add(proyecto)
    proyecto.titulo = form.titulo.data.strip()
    proyecto.descripcion = form.descripcion.data.strip()
    proyecto.precio = form.precio.data
    proyecto.precio_negociable = form.precio_negociable.data
    proyecto.demo_habilitada = form.demo_habilitada.data
    _sincronizar_relaciones(proyecto, form.categorias_ids.data, form.tecnologias_ids.data)
    db.session.commit()
    return proyecto, None


@catalogo_api_bp.post('/proyectos')
@_requiere('desarrollador')
def crear_proyecto():
    proyecto, error = _guardar_proyecto()
    if error:
        return error
    return _ok('Proyecto publicado.', 201, proyecto=_proyecto(proyecto))


@catalogo_api_bp.put('/proyectos/<int:id>')
@_requiere('desarrollador')
def editar_proyecto(id):
    proyecto = db.session.get(Proyecto, id)
    if not proyecto:
        return _error('Proyecto no encontrado.', 404)
    if proyecto.id_usuario != current_user.id:
        return _error('No tienes permiso para editar este proyecto.', 403)
    proyecto, error = _guardar_proyecto(proyecto)
    if error:
        return error
    return _ok('Proyecto actualizado.', proyecto=_proyecto(proyecto))


@catalogo_api_bp.post('/proyectos/<int:id>/cerrar')
@_requiere('desarrollador')
def cerrar_proyecto(id):
    proyecto = db.session.get(Proyecto, id)
    if not proyecto:
        return _error('Proyecto no encontrado.', 404)
    if proyecto.id_usuario != current_user.id:
        return _error('No tienes permiso para cerrar este proyecto.', 403)
    if proyecto.estado == 'cerrado':
        return _error('El proyecto ya estaba cerrado.', 409)
    proyecto.estado = 'cerrado'
    db.session.commit()
    return _ok('Proyecto cerrado. Ya no aparece en el catálogo público.', proyecto=_proyecto(proyecto))

# --------------------------------------------------------- galería (Cloudinary)

def _proyecto_propio(id):
    """Devuelve (proyecto, None) o (None, respuesta_error) si no existe o no es del usuario."""
    proyecto = db.session.get(Proyecto, id)
    if not proyecto:
        return None, _error('Proyecto no encontrado.', 404)
    if proyecto.id_usuario != current_user.id:
        return None, _error('No tienes permiso para modificar este proyecto.', 403)
    return proyecto, None


def _configurar_cloudinary():
    cloudinary.config(
        cloud_name=os.environ.get('CLOUDINARY_CLOUD_NAME'),
        api_key=os.environ.get('CLOUDINARY_API_KEY'),
        api_secret=os.environ.get('CLOUDINARY_API_SECRET'),
        secure=True,
    )


@catalogo_api_bp.post('/proyectos/<int:id>/imagenes')
@_requiere('desarrollador')
def agregar_imagenes(id):
    """Registra imágenes ya subidas a Cloudinary: {"imagenes": [{"url": "...", "public_id": "..."}]}."""
    proyecto, error = _proyecto_propio(id)
    if error:
        return error
    nuevas = _datos_json().get('imagenes')
    if not isinstance(nuevas, list) or not nuevas:
        return _error('No se recibieron imágenes.', 422)
    if len(proyecto.imagenes) + len(nuevas) > MAX_IMAGENES:
        return _error(f'Un proyecto admite máximo {MAX_IMAGENES} imágenes.', 422)

    prefijo_url = f"https://res.cloudinary.com/{os.environ.get('CLOUDINARY_CLOUD_NAME', '')}/"
    orden = max((i.orden for i in proyecto.imagenes), default=-1) + 1
    hay_portada = any(i.es_portada for i in proyecto.imagenes)

    for item in nuevas:
            url = str(item.get('url', '')) if isinstance(item, dict) else ''
            public_id = str(item.get('public_id', '')) if isinstance(item, dict) else ''
            if not os.environ.get('CLOUDINARY_CLOUD_NAME'):
                db.session.rollback()
                return _error('Falta CLOUDINARY_CLOUD_NAME en el backend.', 500)
            if not url.startswith(prefijo_url) or len(url) > 500:
                db.session.rollback()
                return _error('La URL de la imagen no es válida.', 422)
            if not public_id or public_id not in url or len(public_id) > 200:
                db.session.rollback()
                return _error('El identificador de la imagen no es válido.', 422)
            db.session.add(ProyectoImagen(
                proyecto=proyecto, url=url, public_id=public_id,
                orden=orden, es_portada=not hay_portada,
            ))
            hay_portada = True
            orden += 1

    db.session.commit()
    return _ok('Imágenes agregadas.', 201, proyecto=_proyecto(proyecto))


@catalogo_api_bp.delete('/proyectos/<int:id>/imagenes/<int:id_imagen>')
@_requiere('desarrollador')
def eliminar_imagen(id, id_imagen):
    proyecto, error = _proyecto_propio(id)
    if error:
        return error
    imagen = db.session.get(ProyectoImagen, id_imagen)
    if not imagen or imagen.id_proyecto != proyecto.id:
        return _error('Imagen no encontrada.', 404)

    public_id, era_portada = imagen.public_id, imagen.es_portada
    db.session.delete(imagen)
    db.session.flush()
    if era_portada:
        restantes = db.session.execute(
            db.select(ProyectoImagen).filter_by(id_proyecto=proyecto.id).order_by(ProyectoImagen.orden)
        ).scalars().first()
        if restantes:
            restantes.es_portada = True
    db.session.commit()

    # Se borra de Cloudinary después de confirmar en la BD; si falla no se rompe la petición.
    try:
        _configurar_cloudinary()
        cloudinary.uploader.destroy(public_id)
    except Exception:
        log.exception('No se pudo borrar %s de Cloudinary', public_id)

    db.session.expire_all()
    return _ok('Imagen eliminada.', proyecto=_proyecto(db.session.get(Proyecto, id)))


@catalogo_api_bp.put('/proyectos/<int:id>/imagenes/<int:id_imagen>/portada')
@_requiere('desarrollador')
def marcar_portada(id, id_imagen):
    proyecto, error = _proyecto_propio(id)
    if error:
        return error
    elegida = db.session.get(ProyectoImagen, id_imagen)
    if not elegida or elegida.id_proyecto != proyecto.id:
        return _error('Imagen no encontrada.', 404)
    for imagen in proyecto.imagenes:
        imagen.es_portada = imagen.id == elegida.id
    db.session.commit()
    return _ok('Portada actualizada.', proyecto=_proyecto(proyecto))

@catalogo_api_bp.post('/proyectos/<int:id>/demo')
@_requiere()
def solicitar_demo(id):
    proyecto = db.session.get(Proyecto, id)
    if not proyecto:
        return _error('Proyecto no encontrado.', 404)
    form = DemoForm(formdata=_formdata(_datos_json()), meta={'csrf': False})
    if not form.validate():
        return _form_invalido(form)
    try:
        registrar_solicitud_demo(proyecto, current_user, form.nombre_contacto.data, form.correo_contacto.data)
    except ErrorComunicacion as error:
        db.session.rollback()
        return _error(str(error), error.status)
    db.session.commit()
    return _ok('Solicitud enviada al desarrollador.', 201)


# ---------------------------------------------------------------------- ofertas

@catalogo_api_bp.get('/ofertas')
def listar_ofertas():
    page = request.args.get('page', 1, type=int)
    q = request.args.get('q', '', type=str).strip()
    query = db.select(OfertaTrabajo).filter_by(estado='abierto').order_by(OfertaTrabajo.fecha_publicacion.desc())
    if q:
        patron = f'%{q}%'
        query = query.filter(or_(
            OfertaTrabajo.titulo.ilike(patron),
            OfertaTrabajo.descripcion_requerimientos.ilike(patron),
        ))
    return jsonify(_pagina(db.paginate(query, page=page, per_page=POR_PAGINA, error_out=False), _oferta))


@catalogo_api_bp.get('/ofertas/<int:id>')
def detalle_oferta(id):
    oferta = db.session.get(OfertaTrabajo, id)
    if not oferta:
        return _error('Oferta no encontrada.', 404)
    es_dueno = current_user.is_authenticated and current_user.id == oferta.id_cliente
    mi_postulacion = None
    if current_user.is_authenticated and current_user.tipo_usuario == 'desarrollador':
        existente = _postulacion_de(current_user.id, id)
        if existente:
            mi_postulacion = {'id': existente.id, 'estado': existente.estado}
    datos = {'oferta': _oferta(oferta), 'es_dueno': es_dueno, 'mi_postulacion': mi_postulacion}
    if es_dueno:
        recibidas = sorted(oferta.postulaciones, key=lambda p: p.fecha_hora or datetime.min, reverse=True)
        datos['postulaciones'] = [_postulacion(p) for p in recibidas]
    return jsonify(datos)


@catalogo_api_bp.get('/mis-ofertas')
@_requiere('cliente')
def mis_ofertas():
    ofertas = db.session.execute(
        db.select(OfertaTrabajo).filter_by(id_cliente=current_user.id)
        .order_by(OfertaTrabajo.fecha_publicacion.desc())
    ).scalars().all()
    return jsonify({'items': [_oferta(o) for o in ofertas]})


@catalogo_api_bp.post('/ofertas')
@_requiere('cliente')
def crear_oferta():
    form = OfertaForm(formdata=_formdata(_datos_json()), meta={'csrf': False})
    if not form.validate():
        return _form_invalido(form)
    oferta = OfertaTrabajo(
        id_cliente=current_user.id,
        titulo=form.titulo.data.strip(),
        descripcion_requerimientos=form.descripcion.data.strip(),
        presupuesto=form.presupuesto.data,
        fecha_entrega=form.fecha_entrega.data,
        estado='abierto',
    )
    db.session.add(oferta)
    db.session.commit()
    return _ok('Oferta publicada.', 201, oferta=_oferta(oferta))


def _motivo_oferta_no_editable(estado):
    if estado == 'en_progreso':
        return 'No se puede editar: la solicitud está en progreso porque ya tiene una propuesta aceptada.'
    if estado == 'cerrado':
        return 'No se puede editar una solicitud cerrada.'
    return 'La solicitud no se puede editar en su estado actual.'


@catalogo_api_bp.put('/ofertas/<int:id>')
@_requiere('cliente')
def editar_oferta(id):
    """Edita una solicitud propia. Solo mientras esté abierta: el UPDATE es condicional
    (estado='abierto'), igual que el cierre y la aceptación, para que una edición no se
    cuele justo después de que otra petición acepte una propuesta."""
    oferta = db.session.get(OfertaTrabajo, id)
    if not oferta:
        return _error('Oferta no encontrada.', 404)
    if oferta.id_cliente != current_user.id:
        return _error('No tienes permiso para editar esta oferta.', 403)
    if oferta.estado != 'abierto':
        return _error(_motivo_oferta_no_editable(oferta.estado), 409)
    form = OfertaForm(formdata=_formdata(_datos_json()), meta={'csrf': False})
    if not form.validate():
        return _form_invalido(form)
    try:
        resultado = db.session.execute(
            update(OfertaTrabajo)
            .where(
                OfertaTrabajo.id == id,
                OfertaTrabajo.id_cliente == current_user.id,
                OfertaTrabajo.estado == 'abierto',
            )
            .values(
                titulo=form.titulo.data.strip(),
                descripcion_requerimientos=form.descripcion.data.strip(),
                presupuesto=form.presupuesto.data,
                fecha_entrega=form.fecha_entrega.data,
            )
            .execution_options(synchronize_session=False)
        )
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    db.session.expire_all()
    actual = db.session.get(OfertaTrabajo, id)
    if resultado.rowcount != 1:
        return _error(_motivo_oferta_no_editable(actual.estado), 409)
    return _ok('Oferta actualizada.', oferta=_oferta(actual))


@catalogo_api_bp.post('/ofertas/<int:id>/cerrar')
@_requiere('cliente')
def cerrar_oferta(id):
    oferta = db.session.get(OfertaTrabajo, id)
    if not oferta:
        return _error('Oferta no encontrada.', 404)
    if oferta.id_cliente != current_user.id:
        return _error('No tienes permiso para cerrar esta oferta.', 403)
    ok, _nivel, mensaje = _cerrar_oferta_atomico(id, current_user.id)
    if not ok:
        return _error(mensaje, 409)
    return _ok(mensaje, oferta=_oferta(db.session.get(OfertaTrabajo, id)))


# ---------------------------------------------------------------- postulaciones

@catalogo_api_bp.post('/ofertas/<int:id>/postular')
@_requiere('desarrollador')
def postular(id):
    oferta = db.session.get(OfertaTrabajo, id)
    if not oferta:
        return _error('Oferta no encontrada.', 404)
    existente = _postulacion_de(current_user.id, id)
    if existente:
        return _error('Ya te postulaste a esta oferta.', 409, {'id_postulacion': existente.id})
    if oferta.estado != 'abierto' or _hay_aceptada(id):
        return _error(_motivo_oferta_no_abierta(oferta.estado if oferta.estado != 'abierto' else 'en_progreso'), 409)
    form = PostulacionForm(
        formdata=_formdata(_datos_json(), bools=('costo_negociable',)),
        meta={'csrf': False},
    )
    if not form.validate():
        return _form_invalido(form)
    ok, _nivel, mensaje, _destino = _enviar_postulacion(
        current_user.id, id, form.detalles.data.strip(),
        form.costo_propuesto.data, form.costo_negociable.data,
    )
    if not ok:
        return _error(mensaje, 409)
    return _ok(mensaje, 201, postulacion=_postulacion(_postulacion_de(current_user.id, id)))


@catalogo_api_bp.get('/mis-postulaciones')
@_requiere('desarrollador')
def mis_postulaciones():
    postulaciones = db.session.execute(
        db.select(Postulacion).filter_by(id_desarrollador=current_user.id)
        .order_by(Postulacion.fecha_hora.desc())
    ).scalars().all()
    return jsonify({'items': [_postulacion(p) for p in postulaciones]})


@catalogo_api_bp.get('/postulaciones/<int:id>')
@_requiere()
def detalle_postulacion(id):
    postulacion = db.session.get(Postulacion, id)
    if not postulacion:
        return _error('Postulación no encontrada.', 404)
    es_cliente = postulacion.oferta.id_cliente == current_user.id
    if not es_cliente and postulacion.id_desarrollador != current_user.id:
        return _error('No tienes permiso para ver esta postulación.', 403)
    return jsonify({'postulacion': _postulacion(postulacion), 'es_cliente': es_cliente})


def _resolver(id, nuevo_estado):
    postulacion = db.session.get(Postulacion, id)
    if not postulacion:
        return _error('Postulación no encontrada.', 404)
    oferta = postulacion.oferta
    if oferta.id_cliente != current_user.id:
        return _error('No tienes permiso para gestionar esta postulación.', 403)
    if postulacion.estado != 'pendiente':
        return _error('Esta postulación ya fue resuelta y no puede cambiarse.', 409)
    id_oferta, id_cliente = oferta.id, current_user.id
    if nuevo_estado == 'aceptada':
        ok, mensaje = _aceptar_postulacion(id, id_oferta, id_cliente)
    else:
        ok, mensaje = _rechazar_postulacion(id)
    if not ok:
        return _error(mensaje, 409)
    db.session.expire_all()
    return _ok(mensaje, postulacion=_postulacion(db.session.get(Postulacion, id)))


@catalogo_api_bp.post('/postulaciones/<int:id>/aceptar')
@_requiere('cliente')
def aceptar_postulacion(id):
    return _resolver(id, 'aceptada')


@catalogo_api_bp.post('/postulaciones/<int:id>/rechazar')
@_requiere('cliente')
def rechazar_postulacion(id):
    return _resolver(id, 'rechazada')


# ---------------------------------------------------------------------- perfiles

def _serializar_perfil(u, perfil=None):
    if perfil is None:
        perfil = u.perfil

    # Calificaciones recibidas
    calificaciones = u.calificaciones_recibidas or []
    total_calificaciones = len(calificaciones)
    promedio_calificacion = (
        round(sum(c.puntaje for c in calificaciones) / total_calificaciones, 1)
        if total_calificaciones > 0 else None
    )

    # Contratos completados y en curso
    if u.tipo_usuario == 'desarrollador':
        contratos_rel = u.contratos_como_desarrollador or []
    else:
        contratos_rel = u.contratos_como_cliente or []
    contratos_completados = sum(1 for c in contratos_rel if c.estado in ('entregado', 'finalizado'))

    # Proyectos para desarrollador
    proyectos = [_proyecto(p) for p in (u.proyectos or []) if p.estado == 'activo']

    # Ofertas para cliente
    ofertas = [_oferta(o) for o in (u.ofertas or []) if o.estado in ('abierto', 'en_progreso', 'cerrado')]

    return {
        'usuario': {
            'id': u.id,
            'nombres': u.nombres,
            'apellido_paterno': u.apellido_paterno,
            'apellido_materno': u.apellido_materno or '',
            'email': getattr(u, 'email', None),
            'tipo_usuario': u.tipo_usuario,
            'fecha_registro': _iso(u.fecha_registro, utc=True),
        },
        'perfil': {
            'id': perfil.id if perfil else None,
            'descripcion': (perfil.descripcion or '') if perfil else '',
            'empresa': (perfil.empresa or '') if perfil else '',
            'enlaces': (perfil.enlaces or '') if perfil else '',
            'habilidades': [
                {'id': item.habilidad.id, 'nombre': item.habilidad.nombre}
                for item in (perfil.habilidades if perfil else [])
                if item.habilidad
            ],
            'tecnologias': [
                {'id': item.tecnologia.id, 'nombre': item.tecnologia.nombre}
                for item in (perfil.tecnologias if perfil else [])
                if item.tecnologia
            ],
        },
        'estadisticas': {
            'total_proyectos': len(proyectos),
            'total_ofertas': len(ofertas),
            'contratos_completados': contratos_completados,
            'total_contratos': len(contratos_rel),
            'promedio_calificacion': promedio_calificacion,
            'total_calificaciones': total_calificaciones,
        },
        'proyectos': proyectos,
        'ofertas': ofertas,
        'calificaciones': [
            {
                'id': c.id,
                'puntaje': c.puntaje,
                'comentarios': c.comentarios,
                'fecha_hora': _iso(c.fecha_hora, utc=True),
                'evaluador': _usuario_publico(c.evaluador) if c.evaluador else None,
            }
            for c in calificaciones
        ],
        'contratos': [
            {
                'id': c.id,
                'costo_acordado': c.costo_acordado,
                'estado': c.estado,
                'fecha_creacion': _iso(c.fecha_creacion, utc=True),
                'titulo': c.producto.titulo if c.producto else (c.encargo.titulo if c.encargo else f'Contrato #{c.id}'),
            }
            for c in contratos_rel
        ],
    }


@catalogo_api_bp.get('/perfil')
@_requiere()
def mi_perfil():
    """Devuelve el perfil completo del usuario autenticado."""
    data = _serializar_perfil(current_user)
    data['es_propio'] = True
    return jsonify(data)


@catalogo_api_bp.get('/perfil/<int:id>')
def obtener_perfil(id):
    """Devuelve el perfil público de cualquier usuario."""
    usuario = db.session.get(Usuario, id)
    if not usuario:
        return _error('Usuario no encontrado.', 404)
    es_propio = current_user.is_authenticated and current_user.id == usuario.id
    data = _serializar_perfil(usuario)
    data['es_propio'] = es_propio
    return jsonify(data)


@catalogo_api_bp.put('/perfil')
@_requiere()
def actualizar_perfil():
    """Actualiza datos personales y de perfil del usuario actual."""
    datos = _datos_json()
    errores = {}

    nombres = str(datos.get('nombres', '')).strip()
    apellido_paterno = str(datos.get('apellido_paterno', '')).strip()
    apellido_materno = str(datos.get('apellido_materno', '')).strip()
    empresa = str(datos.get('empresa', '')).strip()
    descripcion = str(datos.get('descripcion', '')).strip()
    enlaces = str(datos.get('enlaces', '')).strip()
    # El MR normaliza habilidades y tecnologías en tablas intermedias.
    # Se aceptan listas de strings/objetos o texto separado por comas.
    habilidades = datos.get('habilidades', [])
    tecnologias = datos.get('tecnologias', datos.get('stack_tecnologico', []))

    if not nombres:
        errores['nombres'] = 'El nombre es obligatorio.'
    elif len(nombres) > 100:
        errores['nombres'] = 'El nombre no puede superar 100 caracteres.'

    if not apellido_paterno:
        errores['apellido_paterno'] = 'El apellido paterno es obligatorio.'
    elif len(apellido_paterno) > 100:
        errores['apellido_paterno'] = 'El apellido paterno no puede superar 100 caracteres.'

    if len(apellido_materno) > 100:
        errores['apellido_materno'] = 'El apellido materno no puede superar 100 caracteres.'

    if len(empresa) > 150:
        errores['empresa'] = 'El nombre de empresa no puede superar 150 caracteres.'

    if errores:
        return _error('Revisa los campos del formulario.', 422, errores)

    # Actualizar Usuario
    current_user.nombres = nombres
    current_user.apellido_paterno = apellido_paterno
    current_user.apellido_materno = apellido_materno

    # Actualizar Perfil
    perfil = current_user.perfil
    if not perfil:
        perfil = Perfil(id_usuario=current_user.id)
        db.session.add(perfil)

    perfil.empresa = empresa
    perfil.descripcion = descripcion
    perfil.enlaces = enlaces
    sincronizar_habilidades(perfil, habilidades)
    sincronizar_tecnologias(perfil, tecnologias)

    db.session.commit()

    resultado = _serializar_perfil(current_user, perfil)
    resultado['es_propio'] = True
    return _ok('Perfil actualizado exitosamente.', perfil_data=resultado)
