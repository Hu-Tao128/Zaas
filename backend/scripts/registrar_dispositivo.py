#!/usr/bin/env python3
import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app
from app.services.iot_service import registrar_dispositivo


def main():
    parser = argparse.ArgumentParser(
        description='Registra un dispositivo IoT y genera su API Key.',
    )
    parser.add_argument('--nombre', default='Dispositivo de prueba')
    parser.add_argument('--modelo', default='ESP32-S3')
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        try:
            dispositivo, api_key = registrar_dispositivo(args.nombre, args.modelo)
        except ValueError as error:
            raise SystemExit(f'Error: {error}')

        print('Dispositivo registrado correctamente.')
        print(f'ID dispositivo: {dispositivo.id_dispositivo}')
        print(f'API Key (guárdala, no se volverá a mostrar): {api_key}')


if __name__ == '__main__':
    main()
