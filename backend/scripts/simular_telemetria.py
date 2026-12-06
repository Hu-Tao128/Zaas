#!/usr/bin/env python3
"""Genera telemetría realista y etiquetada para demostrar el ECBD.

Uso:
    python scripts/simular_telemetria.py --registros 400 --dias 7
    python scripts/simular_telemetria.py --dispositivo-id 1 --contaminacion 0.08

Los registros se marcan con ``payload_crudo.origen = "simular_telemetria"``
para que se puedan identificar. No borra datos existentes.
"""

import argparse
import hashlib
import secrets
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app
from app.extensions import db
from app.models.iot import DispositivoIoT, TelemetriaECBD
from app.services.ecbd_mineria import generar_dataset_sintetico


def _dispositivo(app, id_dispositivo):
    if id_dispositivo:
        dispositivo = db.session.get(DispositivoIoT, id_dispositivo)
        if dispositivo is None:
            raise SystemExit(f'No existe el dispositivo {id_dispositivo}.')
        return dispositivo
    dispositivo = db.session.scalar(
        db.select(DispositivoIoT)
        .where(DispositivoIoT.activo.is_(True))
        .order_by(DispositivoIoT.id_dispositivo)
    )
    if dispositivo is not None:
        return dispositivo

    # Sin dispositivos: crear uno de simulación. La API key se descarta.
    dispositivo = DispositivoIoT(
        nombre='Simulador ECBD',
        modelo_hardware='Simulador',
        api_key_hash=hashlib.sha256(secrets.token_urlsafe(32).encode()).hexdigest(),
        activo=True,
    )
    db.session.add(dispositivo)
    db.session.flush()
    return dispositivo


def main():
    parser = argparse.ArgumentParser(
        description='Inserta telemetría sintética etiquetada para el ECBD.',
    )
    parser.add_argument('--dispositivo-id', type=int, default=None)
    parser.add_argument('--modulo', default=None,
                        help='Forzar un módulo; por defecto se alternan varios.')
    parser.add_argument('--registros', type=int, default=400)
    parser.add_argument('--dias', type=int, default=7)
    parser.add_argument('--contaminacion', type=float, default=0.05)
    parser.add_argument('--semilla', type=int, default=42)
    parser.add_argument('--pendiente-etl', action='store_true',
                        help='Dejar los registros sin procesar por el ETL.')
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        dispositivo = _dispositivo(app, args.dispositivo_id)
        dataset = generar_dataset_sintetico(
            n=args.registros,
            contaminacion=args.contaminacion,
            semilla=args.semilla,
        )
        ahora = datetime.now(timezone.utc).replace(tzinfo=None)
        inicio = ahora - timedelta(days=max(1, args.dias))
        total = len(dataset)
        registros = []
        anomalias = 0
        for indice, fila in enumerate(dataset):
            # Distribuir en el periodo solicitado, en orden cronológico.
            fecha = inicio + (ahora - inicio) * (indice / max(1, total - 1))
            es_anomalia = bool(fila.get('anomalia_real'))
            if es_anomalia:
                anomalias += 1
            registros.append(TelemetriaECBD(
                id_dispositivo=dispositivo.id_dispositivo,
                tipo_evento='evento_anomalia' if es_anomalia else 'telemetria',
                modulo_evaluado=(args.modulo or fila['modulo']).strip().lower(),
                latencia_ms=fila['latencia_ms'],
                memoria_libre_kb=fila['memoria_libre_kb'],
                anomalia_detectada=es_anomalia,
                payload_crudo={
                    'origen': 'simular_telemetria',
                    'tipo_anomalia': fila.get('tipo_anomalia'),
                },
                resumen_agente=(
                    'Anomalía simulada para evaluación'
                    if es_anomalia else 'Telemetría simulada'
                ),
                procesado_etl=not args.pendiente_etl,
                fecha_captura=fecha,
            ))
        db.session.add_all(registros)
        db.session.commit()

        print('Telemetría simulada insertada.')
        print(f'Dispositivo: #{dispositivo.id_dispositivo} {dispositivo.nombre}')
        print(f'Registros: {total} · anomalías etiquetadas: {anomalias}')
        print(f'Periodo: {inicio.isoformat()} a {ahora.isoformat()} UTC')
        print('Marca: payload_crudo.origen = simular_telemetria')


if __name__ == '__main__':
    main()
