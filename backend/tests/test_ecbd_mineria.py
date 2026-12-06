"""Pruebas de la capa KDD: calidad, anomalías, tendencia y evaluación."""

import hashlib
import unittest

from app import create_app
from app.auth.models import Usuario
from app.extensions import db, login_manager
from app.models.iot import DispositivoIoT, TelemetriaECBD
from app.services.agente_service import detectar_intencion
from app.services.ecbd_mineria import (
    analizar_periodo,
    analizar_tendencia,
    calcular_calidad_datos,
    evaluar_detector,
    generar_dataset_sintetico,
)


class TestConfig:
    TESTING = True
    SECRET_KEY = 'ecbd-mineria-tests-only'
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    WTF_CSRF_ENABLED = True
    FIREBASE_KEY_PATH = 'no-test-credentials.json'


class EcbdMineriaTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        login_manager.session_protection = None
        self.client = self.app.test_client()
        with self.app.app_context():
            db.session.add_all([
                Usuario(id=1, nombres='Admin', apellido_paterno='Prueba',
                        email='admin-mineria@example.com', tipo_usuario='admin'),
                Usuario(id=2, nombres='Cliente', apellido_paterno='Prueba',
                        email='cliente-mineria@example.com', tipo_usuario='cliente'),
                DispositivoIoT(
                    id_dispositivo=1, nombre='Sensor de prueba',
                    modelo_hardware='ESP32-S3',
                    api_key_hash=hashlib.sha256(b'key').hexdigest(),
                ),
            ])
            for indice in range(40):
                db.session.add(TelemetriaECBD(
                    id_dispositivo=1,
                    tipo_evento='telemetria',
                    modulo_evaluado='camara',
                    latencia_ms=42.5,
                    memoria_libre_kb=180000,
                    payload_crudo={'ok': True},
                    procesado_etl=True,
                ))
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

    def test_generador_sintetico_tiene_etiquetas(self):
        dataset = generar_dataset_sintetico(n=200, contaminacion=0.08, semilla=7)
        self.assertEqual(len(dataset), 200)
        self.assertTrue(any(item['anomalia_real'] for item in dataset))
        self.assertTrue(any(not item['anomalia_real'] for item in dataset))
        self.assertTrue(all('tipo_anomalia' in item for item in dataset))

    def test_evaluacion_detector_supera_umbral_razonable(self):
        resultado = evaluar_detector(n=300, contaminacion=0.08, semilla=7)
        self.assertGreater(resultado['matriz_confusion']['verdaderos_positivos'], 0)
        self.assertGreaterEqual(resultado['metricas']['f1'], 0.8)
        self.assertGreaterEqual(resultado['metricas']['recall'], 0.8)
        self.assertEqual(
            resultado['matriz_confusion']['verdaderos_positivos']
            + resultado['matriz_confusion']['falsos_negativos'],
            resultado['dataset']['anomalias_reales'],
        )

    def test_calidad_detecta_latencia_constante(self):
        registros = [
            {'modulo': 'camara', 'latencia_ms': 42.5, 'memoria_libre_kb': 180000}
            for _ in range(40)
        ]
        calidad = calcular_calidad_datos(registros)
        self.assertLessEqual(calidad['puntuacion'], 60)
        self.assertEqual(calidad['fiabilidad'], 'baja')
        self.assertEqual(calidad['latencia']['valores_unicos'], 1)
        self.assertIn(
            'latencia_constante',
            {alerta['codigo'] for alerta in calidad['alertas']},
        )

    def test_tendencia_detecta_subida(self):
        puntos = [
            {'fecha': str(indice), 'latencia_promedio_ms': valor, 'registros': 1}
            for indice, valor in enumerate([20, 21, 22, 24, 26, 29, 33])
        ]
        tendencia = analizar_tendencia(puntos)
        self.assertEqual(tendencia['direccion'], 'sube')
        self.assertGreater(tendencia['cambio_pct'], 20)
        self.assertGreater(tendencia['r2'], 0.8)

    def test_analizar_periodo_genera_hallazgos(self):
        with self.app.app_context():
            resultado = analizar_periodo('mes')
        self.assertEqual(resultado['resumen']['total_registros'], 40)
        self.assertEqual(resultado['calidad']['latencia']['valores_unicos'], 1)
        self.assertIn(resultado['resumen']['tendencia'], ('estable', 'insuficiente'))
        self.assertTrue(resultado['insights'])
        self.assertTrue(any(
            insight['titulo'] == 'Latencia sin variación'
            for insight in resultado['insights']
        ))

    def test_endpoints_admin_de_mineria(self):
        self.assertEqual(
            self.client.get('/api/v1/admin/ecbd/hallazgos').status_code, 401
        )
        self.login(2)
        self.assertEqual(
            self.client.get('/api/v1/admin/ecbd/hallazgos').status_code, 403
        )

        self.login(1)
        hallazgos = self.client.get('/api/v1/admin/ecbd/hallazgos?periodo=mes')
        self.assertEqual(hallazgos.status_code, 200)
        self.assertEqual(hallazgos.json['resumen']['total_registros'], 40)
        self.assertIn('insights', hallazgos.json)

        calidad = self.client.get('/api/v1/admin/ecbd/calidad?periodo=mes')
        self.assertEqual(calidad.status_code, 200)
        self.assertEqual(calidad.json['calidad']['puntuacion'], 60)

        evaluacion = self.client.get('/api/v1/admin/ecbd/evaluacion')
        self.assertEqual(evaluacion.status_code, 200)
        self.assertIn('metricas', evaluacion.json['data'])
        self.assertIn('matriz_confusion', evaluacion.json['data'])

    def test_intenciones_de_mineria(self):
        casos = {
            '¿Qué descubriste?': 'hallazgos_ecbd',
            '¿Qué tan confiables son los datos?': 'calidad_datos',
            'Evalúa el detector': 'evaluar_detector',
            'Detecta anomalías': 'detectar_anomalias',
            '¿Qué anomalías hay?': 'anomalias_recientes',
        }
        for mensaje, esperada in casos.items():
            with self.subTest(mensaje=mensaje):
                self.assertEqual(detectar_intencion(mensaje)['intencion'], esperada)


if __name__ == '__main__':
    unittest.main()
