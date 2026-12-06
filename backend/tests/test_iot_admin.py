"""Pruebas de la API administrativa de IoT/ECBD."""

import hashlib
import unittest
from datetime import datetime, timedelta

from app import create_app
from app.auth.models import Usuario
from app.extensions import db, login_manager
from app.models.auditoria import AuditoriaAgente
from app.models.iot import DispositivoIoT, TelemetriaECBD


class TestConfig:
    TESTING = True
    SECRET_KEY = 'iot-admin-tests-only'
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    WTF_CSRF_ENABLED = True
    FIREBASE_KEY_PATH = 'no-test-credentials.json'


class IotAdminTest(unittest.TestCase):
    API_KEY = 'api-key-admin-test'

    def setUp(self):
        self.app = create_app(TestConfig)
        login_manager.session_protection = None
        self.client = self.app.test_client()

        with self.app.app_context():
            db.session.add_all([
                Usuario(id=1, nombres='Admin', apellido_paterno='Prueba',
                        email='admin-iot-admin@example.com', tipo_usuario='admin'),
                Usuario(id=2, nombres='Cliente', apellido_paterno='Prueba',
                        email='cliente-iot-admin@example.com', tipo_usuario='cliente'),
                DispositivoIoT(
                    id_dispositivo=1,
                    nombre='Sensor de prueba',
                    modelo_hardware='ESP32-S3',
                    api_key_hash=hashlib.sha256(self.API_KEY.encode()).hexdigest(),
                ),
            ])
            db.session.add_all([
                TelemetriaECBD(
                    id_dispositivo=1, tipo_evento='telemetria',
                    modulo_evaluado='sensor', latencia_ms=10,
                    memoria_libre_kb=100, payload_crudo={'secreto': 'no exponer'},
                    procesado_etl=True,
                ),
                TelemetriaECBD(
                    id_dispositivo=1, tipo_evento='evento_anomalia',
                    modulo_evaluado='sensor', latencia_ms=30,
                    memoria_libre_kb=80, anomalia_detectada=True,
                    payload_crudo={'secreto': 'no exponer'}, procesado_etl=True,
                ),
                TelemetriaECBD(
                    id_dispositivo=1, tipo_evento='telemetria',
                    modulo_evaluado='camara', latencia_ms=20,
                    memoria_libre_kb=60, payload_crudo={'secreto': 'no exponer'},
                    procesado_etl=True,
                ),
            ])
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()

    def login(self, usuario_id=1):
        with self.client.session_transaction() as sesion:
            sesion.clear()
            sesion['_user_id'] = str(usuario_id)
            sesion['_fresh'] = True
        respuesta = self.client.get('/api/v1/admin/sesion')
        return respuesta.json.get('csrf_token') if respuesta.status_code == 200 else None

    def write(self, ruta, data=None, method='POST', csrf=None):
        return self.client.open(
            ruta, method=method, json=data or {},
            headers={'X-CSRFToken': csrf} if csrf else {},
        )

    def test_admin_gate_and_csrf(self):
        self.assertEqual(self.client.get('/api/v1/admin/ecbd/kpis').status_code, 401)
        self.login(2)
        self.assertEqual(self.client.get('/api/v1/admin/ecbd/kpis').status_code, 403)

        csrf = self.login(1)
        self.assertEqual(self.client.get('/api/v1/admin/ecbd/kpis').status_code, 200)
        sin_csrf = self.write('/api/v1/admin/ecbd/etl', {'dry_run': True})
        self.assertEqual(sin_csrf.status_code, 400)
        con_csrf = self.write('/api/v1/admin/ecbd/etl', {'dry_run': True}, csrf=csrf)
        self.assertEqual(con_csrf.status_code, 200)
        self.assertTrue(con_csrf.json['data']['simulacion'])

    def test_kpis_y_tendencia_filtran_por_modulo(self):
        self.login(1)
        kpis = self.client.get(
            '/api/v1/admin/ecbd/kpis?periodo=mes&modulo=sensor'
        ).json
        self.assertEqual(kpis['total_registros'], 2)
        self.assertEqual(kpis['total_anomalias'], 1)
        self.assertEqual(kpis['eventos_por_modulo'], {'sensor': 2})

        tendencia = self.client.get(
            '/api/v1/admin/ecbd/tendencia?periodo=mes&modulo=sensor'
        ).json
        self.assertEqual(tendencia['resumen']['total_registros'], 2)
        self.assertEqual(len(tendencia['puntos']), 30)
        self.assertEqual(sum(p['registros'] for p in tendencia['puntos']), 2)

    def test_dispositivos_estado_y_detalle(self):
        self.login(1)
        dispositivos = self.client.get('/api/v1/admin/dispositivos').json
        self.assertEqual(dispositivos['resumen']['total'], 1)
        self.assertEqual(dispositivos['dispositivos'][0]['total_registros'], 3)

        detalle = self.client.get('/api/v1/admin/dispositivos/1')
        self.assertEqual(detalle.status_code, 200)
        self.assertEqual(len(detalle.json['data']['telemetria']['registros']), 3)
        self.assertNotIn(
            'payload_crudo',
            detalle.json['data']['telemetria']['registros'][0],
        )

    def test_crear_rotar_y_desactivar_dispositivo(self):
        csrf = self.login(1)
        creado = self.write(
            '/api/v1/admin/dispositivos',
            {'nombre': 'ESP-Claw Lab', 'modelo_hardware': 'ESP32-S3'},
            csrf=csrf,
        )
        self.assertEqual(creado.status_code, 201)
        key = creado.json['data']['api_key']
        id_dispositivo = creado.json['data']['dispositivo']['id_dispositivo']

        with self.app.app_context():
            guardado = db.session.get(DispositivoIoT, id_dispositivo)
            self.assertNotEqual(guardado.api_key_hash, key)
            self.assertEqual(
                guardado.api_key_hash,
                hashlib.sha256(key.encode()).hexdigest(),
            )

        ingesta = self.client.post(
            '/api/v1/iot/telemetria',
            json={'modulo': 'sensor', 'latencia_ms': 5},
            headers={'X-Device-API-Key': key},
        )
        self.assertEqual(ingesta.status_code, 201)

        rotado = self.write(
            f'/api/v1/admin/dispositivos/{id_dispositivo}/rotar-clave',
            csrf=csrf,
        )
        self.assertEqual(rotado.status_code, 200)
        nueva_key = rotado.json['data']['api_key']
        self.assertNotEqual(key, nueva_key)

        vieja = self.client.post(
            '/api/v1/iot/telemetria',
            json={'modulo': 'sensor'},
            headers={'X-Device-API-Key': key},
        )
        self.assertEqual(vieja.status_code, 403)
        nueva = self.client.post(
            '/api/v1/iot/telemetria',
            json={'modulo': 'sensor'},
            headers={'X-Device-API-Key': nueva_key},
        )
        self.assertEqual(nueva.status_code, 201)

        desactivado = self.write(
            f'/api/v1/admin/dispositivos/{id_dispositivo}',
            {'activo': False}, method='PATCH', csrf=csrf,
        )
        self.assertEqual(desactivado.status_code, 200)
        bloqueada = self.client.post(
            '/api/v1/iot/telemetria',
            json={'modulo': 'sensor'},
            headers={'X-Device-API-Key': nueva_key},
        )
        self.assertEqual(bloqueada.status_code, 403)

        with self.app.app_context():
            acciones = db.session.scalars(
                db.select(AuditoriaAgente.accion).order_by(AuditoriaAgente.id)
            ).all()
            self.assertIn('registrar_dispositivo', acciones)
            self.assertIn('rotar_api_key', acciones)
            self.assertIn('cambiar_estado_dispositivo', acciones)

    def test_dataset_y_csv_no_exponen_payload_crudo(self):
        self.login(1)
        dataset = self.client.get('/api/v1/admin/ecbd/dataset?periodo=mes&limite=10').json
        self.assertEqual(dataset['data']['total'], 3)
        self.assertNotIn('payload_crudo', dataset['data']['registros'][0])

        csv = self.client.get('/api/v1/admin/ecbd/dataset.csv?periodo=mes&limite=10')
        self.assertEqual(csv.status_code, 200)
        self.assertIn('text/csv', csv.content_type)
        self.assertNotIn('payload_crudo', csv.get_data(as_text=True))

    def test_etl_requiere_confirmacion_y_audita(self):
        with self.app.app_context():
            db.session.add(TelemetriaECBD(
                id_dispositivo=1, tipo_evento='telemetria',
                modulo_evaluado='nuevo', latencia_ms=None,
                memoria_libre_kb=10, payload_crudo={'ok': True},
            ))
            db.session.commit()

        csrf = self.login(1)

        sin_confirmar = self.write('/api/v1/admin/ecbd/etl', {}, csrf=csrf)
        self.assertEqual(sin_confirmar.status_code, 422)
        with self.app.app_context():
            self.assertEqual(
                db.session.scalar(
                    db.select(db.func.count(TelemetriaECBD.id_registro)).where(
                        TelemetriaECBD.procesado_etl.is_(False)
                    )
                ),
                1,
            )

        simulado = self.write('/api/v1/admin/ecbd/etl', {'dry_run': True}, csrf=csrf)
        self.assertEqual(simulado.json['data']['total_procesados'], 1)

        confirmado = self.write('/api/v1/admin/ecbd/etl', {'confirmar': True}, csrf=csrf)
        self.assertEqual(confirmado.status_code, 200)
        self.assertEqual(confirmado.json['data']['total_procesados'], 1)

        with self.app.app_context():
            auditoria = db.session.scalars(
                db.select(AuditoriaAgente).where(
                    AuditoriaAgente.accion == 'ejecutar_etl'
                )
            ).all()
            self.assertEqual(len(auditoria), 1)

    def test_anomalias_y_telemetria_sanitizadas(self):
        self.login(1)
        anomalias = self.client.get(
            '/api/v1/admin/ecbd/anomalias?periodo=mes&limite=10'
        ).json
        self.assertEqual(anomalias['total'], 1)
        self.assertNotIn('payload_crudo', anomalias['anomalias'][0])

        telemetria = self.client.get(
            '/api/v1/admin/ecbd/telemetria?periodo=mes&limite=2'
        ).json
        self.assertEqual(telemetria['total'], 3)
        self.assertEqual(len(telemetria['registros']), 2)
        self.assertNotIn('payload_crudo', telemetria['registros'][0])


if __name__ == '__main__':
    unittest.main()
