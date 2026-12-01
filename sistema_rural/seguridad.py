"""Seguridad y protección de datos personales (Ley N.° 29733).

* Credenciales: PBKDF2-HMAC-SHA256 con sal aleatoria (biblioteca estándar).
* DNI: se guarda solo un hash con pimienta (para detectar duplicados y buscar)
  y una versión enmascarada (para mostrar). El DNI completo no se conserva.
* Permisos: matriz rol -> permisos (RNF-02).
"""

import hashlib
import hmac
import secrets
from enum import Enum

from .configuracion import GestorConfiguracion


class Rol(Enum):
    ADMINISTRADOR = "administrador"
    ADMISION = "admision"
    PROFESIONAL = "profesional"


PERMISOS_POR_ROL = {
    Rol.ADMINISTRADOR: frozenset({
        "registrar_paciente", "buscar_paciente", "gestionar_cita", "ver_agenda",
        "registrar_atencion", "generar_reporte", "gestionar_profesionales",
    }),
    Rol.ADMISION: frozenset({
        "registrar_paciente", "buscar_paciente", "gestionar_cita", "ver_agenda",
    }),
    Rol.PROFESIONAL: frozenset({
        "buscar_paciente", "ver_agenda", "registrar_atencion",
    }),
}


def rol_tiene_permiso(rol: Rol, permiso: str) -> bool:
    return permiso in PERMISOS_POR_ROL.get(rol, frozenset())


# ---------------------------------------------------------------- credenciales
def hash_credencial(clave: str, sal: bytes = None, iteraciones: int = None) -> str:
    """Devuelve 'pbkdf2_sha256$iteraciones$sal$hash' (todo en hexadecimal)."""
    sal = sal if sal is not None else secrets.token_bytes(16)
    iteraciones = iteraciones or GestorConfiguracion.obtener_instancia().iteraciones_hash
    derivado = hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"), sal, iteraciones)
    return f"pbkdf2_sha256${iteraciones}${sal.hex()}${derivado.hex()}"


def verificar_credencial(clave: str, almacenado: str) -> bool:
    """Compara en tiempo constante la clave ingresada con el hash almacenado."""
    try:
        algoritmo, iteraciones, sal_hex, hash_hex = almacenado.split("$")
        if algoritmo != "pbkdf2_sha256":
            return False
        esperado = hash_credencial(clave, bytes.fromhex(sal_hex), int(iteraciones))
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(esperado, almacenado)


# ------------------------------------------------------------------------- DNI
def hash_dni(dni: str) -> str:
    """HMAC-SHA256 del DNI con pimienta de configuración (seudonimización)."""
    pimienta = GestorConfiguracion.obtener_instancia().pimienta_dni.encode("utf-8")
    return hmac.new(pimienta, dni.encode("utf-8"), hashlib.sha256).hexdigest()


def enmascarar_dni(dni: str) -> str:
    """Muestra solo los dos últimos dígitos: '45678912' -> '***-***-12'."""
    return f"***-***-{dni[-2:]}"
