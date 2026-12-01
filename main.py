"""Punto de entrada de SistemaRural-PE (versión 2.2).

Uso:
    python main.py              # base de datos local (datos_rural.db)
    python main.py --memoria    # base de datos volátil (demostración)
    python main.py --pruebas    # ejecuta la batería de pruebas automatizadas
"""

import argparse
import logging
import sys
import unittest

from sistema_rural.configuracion import GestorConfiguracion
from sistema_rural.consola import ConsolaSalud
from sistema_rural.dominio import Usuario
from sistema_rural.eventos import Auditor, BusEventos
from sistema_rural.repositorio import RepositorioMemoria, RepositorioSQLite
from sistema_rural.seguridad import Rol
from sistema_rural.servicio import ServicioGestion

# Credenciales DEMO con datos ficticios (RD-03). Cámbielas antes de cualquier piloto.
USUARIOS_DEMO = (
    ("USR-0001", "admin", "Admin2026!", Rol.ADMINISTRADOR),
    ("USR-0002", "admision", "Admision2026!", Rol.ADMISION),
    ("USR-0003", "doctora", "Doctora2026!", Rol.PROFESIONAL),
)


def sembrar_usuarios_demo(repositorio) -> None:
    if repositorio.contar_usuarios() == 0:
        for id_usuario, nombre, clave, rol in USUARIOS_DEMO:
            repositorio.guardar_usuario(Usuario.crear(id_usuario, nombre, clave, rol))


def ejecutar_pruebas() -> int:
    suite = unittest.defaultTestLoader.discover("tests")
    return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="SistemaRural-PE (UAIN1288P)")
    parser.add_argument("--memoria", action="store_true", help="usar base de datos volátil")
    parser.add_argument("--pruebas", action="store_true", help="ejecutar pruebas automatizadas")
    args = parser.parse_args(argv)
    if args.pruebas:
        return ejecutar_pruebas()

    logging.basicConfig(filename="auditoria.log", level=logging.INFO,
                        format="%(asctime)s %(message)s", encoding="utf-8")
    repositorio = (RepositorioMemoria() if args.memoria
                   else RepositorioSQLite(GestorConfiguracion.obtener_instancia().ruta_bd))
    sembrar_usuarios_demo(repositorio)
    bus = BusEventos()
    Auditor(bus)
    ConsolaSalud(ServicioGestion(repositorio, bus), bus).ejecutar()
    repositorio.cerrar()
    return 0


if __name__ == "__main__":
    sys.exit(main())
