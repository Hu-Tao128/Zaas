from datetime import datetime
from app.extensions import db
from app.types import UTCDateTime


class Proyecto(db.Model):
    """Un proyecto/producto publicado por un desarrollador."""
    __tablename__ = 'proyecto'
    __table_args__ = (
        db.CheckConstraint("estado IN ('activo', 'cerrado')", name='ck_proyecto_estado'),
        db.CheckConstraint('precio >= 0', name='ck_proyecto_precio'),
    )

    id = db.Column(db.Integer, primary_key=True)
    id_usuario = db.Column(db.Integer, db.ForeignKey('usuario.id'), nullable=False)
    titulo = db.Column(db.String(200), nullable=False)
    descripcion = db.Column(db.Text)
    precio = db.Column(db.Float, nullable=False)
    precio_negociable = db.Column(db.Boolean, nullable=False, default=False)
    demo_habilitada = db.Column(db.Boolean, default=False)
    fecha_publicacion = db.Column(UTCDateTime(), default=datetime.utcnow)
    estado = db.Column(db.String(20), default='activo')  # activo, cerrado

    # Relaciones
    categorias = db.relationship('CategoriaProyecto', back_populates='proyecto', cascade='all, delete-orphan')
    tecnologias = db.relationship('TecnologiaProyecto', back_populates='proyecto', cascade='all, delete-orphan')
    solicitudes_demo = db.relationship('SolicitudDemo', back_populates='producto', cascade='all, delete-orphan')
    contratos = db.relationship('Contrato', back_populates='producto')
    imagenes = db.relationship(
        'ProyectoImagen', back_populates='proyecto',
        cascade='all, delete-orphan', order_by='ProyectoImagen.orden',
    )

    autor = db.relationship('Usuario', back_populates='proyectos')

    def __repr__(self):
        return f'<Proyecto {self.titulo}>'


class Categoria(db.Model):
    __tablename__ = 'categoria'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), unique=True, nullable=False)


class CategoriaProyecto(db.Model):
    """Tabla intermedia proyecto <-> categoría."""
    __tablename__ = 'categoria_proyecto'
    __table_args__ = (
        db.UniqueConstraint(
            'id_proyecto', 'id_categoria', name='uq_categoria_proyecto'
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    id_proyecto = db.Column(db.Integer, db.ForeignKey('proyecto.id'), nullable=False)
    id_categoria = db.Column(db.Integer, db.ForeignKey('categoria.id'), nullable=False)

    proyecto = db.relationship('Proyecto', back_populates='categorias')
    categoria = db.relationship('Categoria')


class Tecnologia(db.Model):
    __tablename__ = 'tecnologia'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(100), unique=True, nullable=False)


class TecnologiaProyecto(db.Model):
    """Tabla intermedia proyecto <-> tecnología."""
    __tablename__ = 'tecnologia_proyecto'
    __table_args__ = (
        db.UniqueConstraint(
            'id_proyecto', 'id_tecnologia', name='uq_tecnologia_proyecto'
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    id_proyecto = db.Column(db.Integer, db.ForeignKey('proyecto.id'), nullable=False)
    id_tecnologia = db.Column(db.Integer, db.ForeignKey('tecnologia.id'), nullable=False)

    proyecto = db.relationship('Proyecto', back_populates='tecnologias')
    tecnologia = db.relationship('Tecnologia')


class OfertaTrabajo(db.Model):
    """Un encargo/solicitud de desarrollo publicado por un cliente."""
    __tablename__ = 'oferta_trabajo'
    __table_args__ = (
        db.CheckConstraint(
            "estado IN ('abierto', 'en_progreso', 'cerrado')",
            name='ck_oferta_trabajo_estado',
        ),
        db.CheckConstraint(
            'presupuesto IS NULL OR presupuesto >= 0',
            name='ck_oferta_trabajo_presupuesto',
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    id_cliente = db.Column(db.Integer, db.ForeignKey('usuario.id'), nullable=False)
    titulo = db.Column(db.String(200), nullable=False)
    descripcion_requerimientos = db.Column(db.Text)
    presupuesto = db.Column(db.Float)
    estado = db.Column(db.String(20), default='abierto')  # abierto, en_progreso, cerrado
    fecha_publicacion = db.Column(UTCDateTime(), default=datetime.utcnow)
    fecha_entrega = db.Column(UTCDateTime())

    cliente = db.relationship('Usuario', back_populates='ofertas')
    postulaciones = db.relationship('Postulacion', back_populates='oferta', cascade='all, delete-orphan')
    contratos = db.relationship('Contrato', back_populates='encargo')

    def __repr__(self):
        return f'<OfertaTrabajo {self.titulo}>'


class Postulacion(db.Model):
    """Una postulación de un desarrollador a una oferta de trabajo."""
    __tablename__ = 'postulacion'
    __table_args__ = (
        db.UniqueConstraint(
            'id_oferta', 'id_desarrollador', name='uq_postulacion_oferta_dev'
        ),
        db.CheckConstraint(
            "estado IN ('pendiente', 'aceptada', 'rechazada')",
            name='ck_postulacion_estado',
        ),
        db.CheckConstraint(
            'costo_propuesto IS NULL OR costo_propuesto >= 0',
            name='ck_postulacion_costo',
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    id_desarrollador = db.Column(db.Integer, db.ForeignKey('usuario.id'), nullable=False)
    id_oferta = db.Column(db.Integer, db.ForeignKey('oferta_trabajo.id'), nullable=False)
    detalles = db.Column(db.Text)
    costo_propuesto = db.Column(db.Float)
    costo_negociable = db.Column(db.Boolean, nullable=False, default=False)
    estado = db.Column(db.String(20), default='pendiente')  # pendiente, aceptada, rechazada
    fecha_hora = db.Column(UTCDateTime(), default=datetime.utcnow)

    desarrollador = db.relationship('Usuario', backref='postulaciones')
    oferta = db.relationship('OfertaTrabajo', back_populates='postulaciones')

    def __repr__(self):
        return f'<Postulacion Dev{self.id_desarrollador} -> Oferta{self.id_oferta}>'


class SolicitudDemo(db.Model):
    __tablename__ = 'solicitud_demo'

    id = db.Column(db.Integer, primary_key=True)
    id_producto = db.Column(db.Integer, db.ForeignKey('proyecto.id'), nullable=False)
    id_cliente = db.Column(db.Integer, db.ForeignKey('usuario.id'))
    nombre_contacto = db.Column(db.String(150))
    correo_contacto = db.Column(db.String(150))
    fecha_solicitud = db.Column(UTCDateTime(), default=datetime.utcnow)

    producto = db.relationship('Proyecto', back_populates='solicitudes_demo')
    cliente = db.relationship('Usuario', backref='solicitudes_demo')

    def __repr__(self):
        return f'<SolicitudDemo Producto{self.id_producto}>'

class ProyectoImagen(db.Model):
    """Imagen de la galería de un proyecto."""
    __tablename__ = 'proyecto_imagen'

    id = db.Column(db.Integer, primary_key=True)
    id_proyecto = db.Column(
        db.Integer,
        db.ForeignKey('proyecto.id', ondelete='CASCADE'),
        nullable=False,
        index=True,
    )
    url = db.Column(db.String(500), nullable=False)
    public_id = db.Column(db.String(200), nullable=False)
    orden = db.Column(db.Integer, nullable=False, default=0)
    es_portada = db.Column(db.Boolean, nullable=False, default=False)
    fecha_subida = db.Column(UTCDateTime(), default=datetime.utcnow)

    proyecto = db.relationship('Proyecto', back_populates='imagenes')
