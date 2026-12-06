"""Pruebas de la analítica de negocio del ECBD (OLTP del marketplace)."""

import csv
import io
import unittest
from datetime import datetime, timedelta

from app import create_app
from app.auth.models import Usuario
from app.catalogo.models import (
    Categoria,
    CategoriaProyecto,
    OfertaTrabajo,
    Postulacion,
    Proyecto,
    SolicitudDemo,
    Tecnologia,
    TecnologiaProyecto,
)
from app.comunicacion.models import Calificacion, Incidencia
from app.contratos.models import Contrato, Entregable
from app.extensions import db
from app.pagos.models import Disputa, Liberacion, Pago
from app.services.ecbd_negocio import (
    detectar_riesgo_contratos,
    exportar_dataset_negocio,
    obtener_metricas_marketplace,
)


class TestConfig:
    TESTING = True
    SECRET_KEY = 'ecbd-negocio-tests-only'
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    WTF_CSRF_ENABLED = False
    FIREBASE_KEY_PATH = 'no-test-credentials.json'


class EcbdNegocioTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.ctx = self.app.app_context()
        self.ctx.push()
        self._sembrar_datos()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.engine.dispose()
        self.ctx.pop()

    def _sembrar_datos(self):
        ahora = datetime.utcnow()
        self.cliente = Usuario(
            nombres='Cliente', apellido_paterno='Negocio',
            email='cliente-negocio@example.com', tipo_usuario='cliente',
        )
        self.dev = Usuario(
            nombres='Dev', apellido_paterno='Negocio',
            email='dev-negocio@example.com', tipo_usuario='desarrollador',
        )
        self.admin = Usuario(
            nombres='Admin', apellido_paterno='Negocio',
            email='admin-negocio@example.com', tipo_usuario='admin',
        )
        db.session.add_all([self.cliente, self.dev, self.admin])
        db.session.flush()

        self.tecnologia_python = Tecnologia(nombre='Python')
        self.tecnologia_react = Tecnologia(nombre='React')
        self.tecnologia_postgres = Tecnologia(nombre='PostgreSQL')
        self.categoria_web = Categoria(nombre='Web')
        self.categoria_datos = Categoria(nombre='Datos')
        db.session.add_all([
            self.tecnologia_python, self.tecnologia_react,
            self.tecnologia_postgres, self.categoria_web,
            self.categoria_datos,
        ])
        db.session.flush()

        self.proyecto = Proyecto(
            id_usuario=self.dev.id, titulo='API de datos',
            descripcion='API analítica', precio=5000,
            demo_habilitada=True,
        )
        db.session.add(self.proyecto)
        db.session.flush()
        db.session.add_all([
            TecnologiaProyecto(
                id_proyecto=self.proyecto.id,
                id_tecnologia=self.tecnologia_python.id,
            ),
            TecnologiaProyecto(
                id_proyecto=self.proyecto.id,
                id_tecnologia=self.tecnologia_react.id,
            ),
            CategoriaProyecto(
                id_proyecto=self.proyecto.id,
                id_categoria=self.categoria_web.id,
            ),
            CategoriaProyecto(
                id_proyecto=self.proyecto.id,
                id_categoria=self.categoria_datos.id,
            ),
        ])

        oferta_1 = OfertaTrabajo(
            id_cliente=self.cliente.id,
            titulo='Desarrollo React y Python',
            descripcion_requerimientos='Frontend React con API Python',
            presupuesto=1000,
        )
        oferta_2 = OfertaTrabajo(
            id_cliente=self.cliente.id, titulo='API Python',
            descripcion_requerimientos='Servicio con Python',
            presupuesto=2000,
        )
        oferta_3 = OfertaTrabajo(
            id_cliente=self.cliente.id, titulo='Mantenimiento PostgreSQL',
            descripcion_requerimientos='Base de datos PostgreSQL',
            presupuesto=3000,
        )
        db.session.add_all([oferta_1, oferta_2, oferta_3])
        db.session.flush()
        db.session.add_all([
            Postulacion(
                id_desarrollador=self.dev.id, id_oferta=oferta_1.id,
                costo_propuesto=900,
            ),
            Postulacion(
                id_desarrollador=self.dev.id, id_oferta=oferta_2.id,
                costo_propuesto=1800,
            ),
            Postulacion(
                id_desarrollador=self.dev.id, id_oferta=oferta_3.id,
                costo_propuesto=2500,
            ),
        ])

        self.contrato_activo = Contrato(
            id_cliente=self.cliente.id, id_desarrollador=self.dev.id,
            id_producto=self.proyecto.id, costo_acordado=1000,
            estado='en_progreso', fecha_creacion=ahora - timedelta(days=10),
        )
        self.contrato_finalizado = Contrato(
            id_cliente=self.cliente.id, id_desarrollador=self.dev.id,
            id_producto=self.proyecto.id, costo_acordado=2000,
            estado='finalizado', fecha_creacion=ahora - timedelta(days=20),
        )
        self.contrato_cancelado = Contrato(
            id_cliente=self.cliente.id, id_desarrollador=self.dev.id,
            id_producto=self.proyecto.id, costo_acordado=500,
            estado='cancelado', fecha_creacion=ahora - timedelta(days=15),
        )
        db.session.add_all([
            self.contrato_activo, self.contrato_finalizado,
            self.contrato_cancelado,
        ])
        db.session.flush()

        entregable_pendiente = Entregable(
            id_contrato=self.contrato_activo.id, titulo='Avance 1',
            estado='pendiente', fecha_subida=ahora - timedelta(days=10),
        )
        entregable_aprobado = Entregable(
            id_contrato=self.contrato_finalizado.id, titulo='Entrega final',
            estado='aprobado', fecha_subida=ahora - timedelta(days=18),
            fecha_revision=ahora - timedelta(days=17),
        )
        db.session.add_all([entregable_pendiente, entregable_aprobado])

        pago_retenido = Pago(
            id_contrato=self.contrato_activo.id, monto=1000,
            estado_escrow='retenido',
        )
        pago_liberado = Pago(
            id_contrato=self.contrato_finalizado.id, monto=2000,
            estado_escrow='liberado',
        )
        pago_reembolsado = Pago(
            id_contrato=self.contrato_cancelado.id, monto=500,
            estado_escrow='reembolsado',
        )
        db.session.add_all([pago_retenido, pago_liberado, pago_reembolsado])
        db.session.flush()
        db.session.add_all([
            Liberacion(
                id_pago=pago_retenido.id, id_usuario=self.dev.id,
                monto_liberado=400,
            ),
            Liberacion(
                id_pago=pago_liberado.id, id_usuario=self.dev.id,
                monto_liberado=2000,
            ),
        ])

        db.session.add_all([
            Disputa(
                id_contrato=self.contrato_activo.id,
                id_reportante=self.cliente.id, tipo='pago',
                descripcion='Retraso en la entrega', estado='abierta',
                fecha_hora_publicacion=ahora - timedelta(days=1),
            ),
            Disputa(
                id_contrato=self.contrato_finalizado.id,
                id_reportante=self.cliente.id, tipo='entregable',
                descripcion='Revisión de alcance', estado='resuelta',
                fecha_hora_publicacion=ahora - timedelta(days=6),
                fecha_hora_resolucion=ahora - timedelta(days=6) + timedelta(hours=4),
            ),
            Incidencia(
                id_usuario=self.cliente.id, id_contrato=self.contrato_activo.id,
                tipo='entrega', estado='abierta',
                fecha_hora=ahora - timedelta(days=2),
            ),
            Incidencia(
                id_usuario=self.cliente.id, id_contrato=self.contrato_finalizado.id,
                tipo='pago', estado='resuelta',
                fecha_hora=ahora - timedelta(days=5),
                fecha_resolucion=ahora - timedelta(days=5) + timedelta(hours=2),
            ),
            Calificacion(
                id_contrato=self.contrato_finalizado.id,
                id_evaluador=self.cliente.id, id_evaluado=self.dev.id,
                puntaje=5,
            ),
            SolicitudDemo(
                id_producto=self.proyecto.id, id_cliente=self.cliente.id,
                nombre_contacto='Contacto', correo_contacto='demo@example.com',
            ),
        ])
        db.session.commit()

    def test_metricas_marketplace_cruzan_escrow_contratos_y_disputas(self):
        datos = obtener_metricas_marketplace()

        self.assertEqual(datos['contratos']['total'], 3)
        self.assertEqual(datos['contratos']['activos'], 1)
        self.assertEqual(datos['contratos']['finalizados'], 1)
        self.assertEqual(datos['contratos']['cancelados'], 1)
        self.assertEqual(datos['contratos']['tasa_finalizacion_pct'], 50.0)

        self.assertEqual(datos['escrow']['monto_retenido_bruto'], 1000.0)
        self.assertEqual(datos['escrow']['monto_retenido_actual'], 600.0)
        self.assertEqual(datos['escrow']['monto_liberado_total'], 2400.0)
        self.assertEqual(datos['escrow']['monto_reembolsado_total'], 500.0)

        self.assertEqual(datos['disputas']['total'], 2)
        self.assertEqual(datos['disputas']['abiertas'], 1)
        self.assertEqual(datos['disputas']['tasa_conflictividad_pct'], 33.33)
        self.assertEqual(
            datos['disputas']['tiempo_promedio_resolucion_horas'], 4.0
        )
        self.assertEqual(datos['incidencias']['abiertas'], 1)
        self.assertEqual(
            datos['incidencias']['tiempo_promedio_resolucion_horas'], 2.0
        )

        top = datos['demanda_tecnologias']['top_5']
        self.assertEqual(top[0]['tecnologia'], 'Python')
        self.assertEqual(top[0]['ofertas'], 2)
        self.assertEqual(top[0]['postulaciones'], 2)
        self.assertEqual(top[0]['presupuesto_promedio'], 1500.0)
        self.assertEqual(
            datos['demanda_tecnologias']['presupuesto_promedio_oferta'], 2000.0
        )

    def test_detectar_riesgo_contratos_usa_entregable_sin_revision(self):
        datos = detectar_riesgo_contratos(dias_umbral=5)

        self.assertEqual(datos['resumen']['activos_analizados'], 1)
        self.assertEqual(datos['resumen']['en_riesgo'], 1)
        self.assertEqual(datos['resumen']['alto'], 1)
        alerta = datos['contratos'][0]
        self.assertEqual(alerta['id_contrato'], self.contrato_activo.id)
        self.assertEqual(alerta['entregables_pendientes'], 1)
        self.assertIn('sin revisión', alerta['motivos'][0])

    def test_dataset_contratos_cruza_entregas_y_calificaciones(self):
        filas = exportar_dataset_negocio(
            tipo='contratos_riesgo', limite=10, formato='json',
        )

        self.assertEqual(len(filas), 3)
        activo = next(
            fila for fila in filas if fila['id_contrato'] == self.contrato_activo.id
        )
        self.assertTrue(activo['en_riesgo'])
        self.assertEqual(activo['nivel_riesgo'], 'alto')
        self.assertEqual(activo['numero_incidencias'], 1)
        self.assertEqual(activo['numero_disputas'], 1)
        self.assertEqual(activo['entregables_pendientes'], 1)

        finalizado = next(
            fila for fila in filas
            if fila['id_contrato'] == self.contrato_finalizado.id
        )
        self.assertFalse(finalizado['en_riesgo'])
        self.assertEqual(finalizado['calificacion_final'], 5.0)
        self.assertEqual(finalizado['entregables_aprobados'], 1)

    def test_dataset_demanda_tecnologias_exporta_categoria_stack_y_demos(self):
        filas = exportar_dataset_negocio(
            tipo='demanda_tecnologias', limite=10, formato='json',
        )

        self.assertEqual(len(filas), 1)
        fila = filas[0]
        self.assertEqual(fila['id_proyecto'], self.proyecto.id)
        self.assertEqual(fila['categoria'], 'Datos, Web')
        self.assertEqual(fila['stack'], 'Python, React')
        self.assertEqual(fila['precio'], 5000.0)
        self.assertEqual(fila['solicitudes_demo'], 1)
        self.assertEqual(fila['contratos_generados'], 3)

    def test_exportacion_csv_es_limpia_y_escapada(self):
        contenido = exportar_dataset_negocio(
            tipo='contratos', limite=10, formato='csv',
        )

        self.assertTrue(contenido.startswith('id_contrato,estado,'))
        filas = list(csv.DictReader(io.StringIO(contenido)))
        self.assertEqual(len(filas), 3)
        self.assertEqual(
            filas[0]['id_contrato'], str(self.contrato_activo.id)
        )


if __name__ == '__main__':
    unittest.main()
