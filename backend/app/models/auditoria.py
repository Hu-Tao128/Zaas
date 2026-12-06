"""Auditoría de acciones administrativas y del agente ECBD."""

from datetime import datetime, timezone

from app.extensions import db
from app.types import UTCDateTime


class AuditoriaAgente(db.Model):
    __tablename__ = 'auditoria_agente'

    id = db.Column(db.Integer, primary_key=True)
    id_usuario = db.Column(
        db.Integer,
        db.ForeignKey('usuario.id'),
        nullable=False,
        index=True,
    )
    accion = db.Column(db.String(60), nullable=False, index=True)
    parametros = db.Column(db.JSON, nullable=False, default=dict)
    resultado = db.Column(db.String(20), nullable=False, default='ok')
    detalle = db.Column(db.Text)
    ip = db.Column(db.String(45))
    user_agent = db.Column(db.String(255))
    fecha = db.Column(
        UTCDateTime(),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )

    def __repr__(self):
        return f'<AuditoriaAgente {self.accion} {self.resultado}>'
