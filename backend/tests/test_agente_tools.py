"""Pruebas de las herramientas ampliadas del agente ECBD."""

import hashlib
import unittest

from app import create_app
from app.auth.models import Usuario
from app.extensions import db, login_manager
from app.models.iot import DispositivoIoT, TelemetriaECBD


class TestConfig:
    TESTING = True
    SECRET_KEY = 'agente-tools-tests-only'
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    WTF_CSRF_ENABLED = True
    FIREBASE_KEY_PATH = 'no-test-credentials.json'


class AgenteToolsTest(unittest.TestCase):
    API_KEY = 'api-key-agente-test'

    def setUp(self):
        self.app = create_app(TestConfig)
        login_manager.session_protection = None
        self.client = self.app.test_client()

        with self.app.app_context():
            db.session.add_all([
                Usuario(id=1, nombres='Admin', apellido_paterno='Prueba',
                        email='admin-agente@example.com', tipo_usuario='admin'),
                Usuario(id=2, nombres='Cliente', apellido_paterno='Prueba',
                        email='cliente-agente@example.com', tipo_usuario='cliente'),
                DispositivoIoT(
                    id_dispositivo=1, nombre='Sensor de prueba',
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
                    modulo_evaluado='camara', latencia_ms=30,
                    memoria_libre_kb=80, anomalia_detectada=True,
                    payload_crudo={'secreto': 'no exponer'}, procesado_etl=True,
                ),
            ])
            db.session.commit()

        self.csrf = None

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()

    def login(self, usuario_id=1, admin_api=True):
        with self.client.session_transaction() as sesion:
            sesion.clear()
            sesion['_user_id'] = str(usuario_id)
            sesion['_fresh'] = True
        ruta = '/api/agente/sesion' if admin_api else '/api/v1/admin/sesion'
        respuesta = self.client.get(ruta)
        self.csrf = respuesta.json.get('csrf_token') if respuesta.status_code == 200 else None
        return self.csrf

    def chat(self, mensaje, csrf=None):
        return self.client.post(
            '/api/agente/chat',
            json={'mensaje': mensaje},
            headers={'X-CSRFToken': csrf or self.csrf},
        )

    def test_solo_admin_puede_usar_el_agente(self):
        self.assertEqual(self.chat('hola').status_code, 401)
        self.login(2)
        self.assertEqual(self.chat('hola').status_code, 403)

    def test_intenciones_de_consulta(self):
        self.login(1)
        casos = {
            '¿Cuál es el estado del ECBD?': 'kpis_ecbd',
            'Muéstrame la tendencia de latencia de los últimos 7 días': 'tendencia_latencia',
            '¿Qué anomalías hay esta semana?': 'anomalias_recientes',
            '¿Qué dispositivos están sin ping?': 'estado_dispositivos',
            'Compara la plataforma con el mes pasado': 'comparar_periodos',
            'Explícame la latencia promedio': 'explicar_metrica',
            '¿Cómo va la plataforma?': 'resumen_plataforma',
            'Dame los últimos registros de telemetría': 'consultar_telemetria',
            'Genera un dataset de 10 registros': 'dataset',
            '¿Qué descubriste?': 'hallazgos_ecbd',
            '¿Qué tan confiables son los datos?': 'calidad_datos',
            'Evalúa el detector': 'evaluar_detector',
            '¿Cuál es la salud financiera del marketplace?': 'metricas_marketplace',
            '¿Cuánto hay retenido en Escrow?': 'metricas_marketplace',
            '¿Qué contratos están en riesgo?': 'riesgo_contratos',
            'Genera un dataset de contratos en riesgo': 'dataset_negocio',
            'Exporta un CSV de demanda de tecnologías': 'dataset_negocio',
        }
        for mensaje, accion in casos.items():
            with self.subTest(mensaje=mensaje):
                respuesta = self.chat(mensaje)
                self.assertEqual(respuesta.status_code, 200)
                self.assertEqual(respuesta.json['accion'], accion)

    def test_kpis_filtran_por_modulo(self):
        self.login(1)
        respuesta = self.chat('Estado del ECBD del módulo sensor')
        self.assertEqual(respuesta.json['accion'], 'kpis_ecbd')
        self.assertEqual(respuesta.json['datos']['total_registros'], 1)
        self.assertEqual(respuesta.json['datos']['eventos_por_modulo'], {'sensor': 1})

    def test_dataset_no_incluye_payload_crudo(self):
        self.login(1)
        respuesta = self.chat('Genera un dataset de 10 registros')
        self.assertEqual(respuesta.json['accion'], 'dataset')
        for fila in respuesta.json['datos']['muestra']:
            self.assertNotIn('payload_crudo', fila)

    def test_etl_pide_confirmacion_y_audita(self):
        with self.app.app_context():
            db.session.add(TelemetriaECBD(
                id_dispositivo=1, tipo_evento='telemetria',
                modulo_evaluado='nuevo', latencia_ms=None,
                memoria_libre_kb=10, payload_crudo={'ok': True},
            ))
            db.session.commit()

        self.login(1)
        primero = self.chat('Ejecuta el ETL')
        self.assertEqual(primero.status_code, 200)
        self.assertEqual(primero.json['accion'], 'etl_confirmacion')
        nonce = primero.json['datos']['confirmacion']['id']
        self.assertTrue(nonce)

        sin_csrf = self.client.post('/api/agente/confirmar', json={'id': nonce})
        self.assertEqual(sin_csrf.status_code, 400)

        confirmado = self.client.post(
            '/api/agente/confirmar',
            json={'id': nonce},
            headers={'X-CSRFToken': self.csrf},
        )
        self.assertEqual(confirmado.status_code, 200)
        self.assertEqual(confirmado.json['accion'], 'etl')
        self.assertEqual(confirmado.json['datos']['total_procesados'], 1)

        repetido = self.client.post(
            '/api/agente/confirmar',
            json={'id': nonce},
            headers={'X-CSRFToken': self.csrf},
        )
        self.assertEqual(repetido.status_code, 409)

    def test_metrica_desconocida_responde_ayuda(self):
        self.login(1)
        respuesta = self.chat('Explícame la métrica inexistente_xyz')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json['accion'], 'explicar_metrica')
        self.assertIsNone(respuesta.json['datos'])


if __name__ == '__main__':
    unittest.main()
