"""Capa de dominio (POO): entidades y reglas esenciales con encapsulamiento completo.

Todas las entidades protegen su estado interno mediante atributos privados/protegidos
y propiedades (@property / setters validados). Las invariantes se verifican tanto en la
construcción como en cada mutación controlada. Ninguna entidad conserva el DNI completo
del paciente (Ley N.° 29733).
"""

import re
from abc import ABC, abstractmethod
from datetime import date, datetime
from enum import Enum

from .configuracion import GestorConfiguracion
from .errores import ErrorDominio, ErrorValidacion
from .seguridad import (Rol, enmascarar_dni, hash_credencial, hash_dni,
                        rol_tiene_permiso, verificar_credencial)

_PATRON_CONTACTO = re.compile(r"^\+?\d{6,15}$")


class EstadoCita(Enum):
    PROGRAMADA = "programada"
    CANCELADA = "cancelada"
    ATENDIDA = "atendida"


# ------------------------------------------------------------------ validadores
def validar_texto(valor, campo: str, maximo: int = 80) -> str:
    """Obliga a que el campo sea un texto no vacío y de longitud razonable."""
    if not isinstance(valor, str) or not valor.strip():
        raise ErrorValidacion(f"El campo '{campo}' es obligatorio.")
    valor = valor.strip()
    if len(valor) > maximo:
        raise ErrorValidacion(f"El campo '{campo}' no puede superar {maximo} caracteres.")
    return valor


def validar_dni(dni) -> str:
    dni = str(dni).strip() if dni is not None else ""
    if len(dni) != 8 or not dni.isdigit():
        raise ErrorValidacion("El DNI debe contener exactamente 8 dígitos numéricos.")
    return dni


def validar_fecha_hora(valor, campo: str = "fecha_hora") -> datetime:
    if not isinstance(valor, datetime):
        raise ErrorValidacion(f"El campo '{campo}' debe ser una fecha y hora válidas.")
    return valor


# --------------------------------------------------------------------- personas
class Persona(ABC):
    """Clase abstracta con los datos comunes de las personas del sistema."""

    def __init__(self, nombres: str, apellidos: str):
        self._nombres = validar_texto(nombres, "nombres")
        self._apellidos = validar_texto(apellidos, "apellidos")

    @property
    def nombres(self) -> str:
        return self._nombres

    @nombres.setter
    def nombres(self, valor: str) -> None:
        self._nombres = validar_texto(valor, "nombres")

    @property
    def apellidos(self) -> str:
        return self._apellidos

    @apellidos.setter
    def apellidos(self, valor: str) -> None:
        self._apellidos = validar_texto(valor, "apellidos")

    def obtener_nombre_completo(self) -> str:
        return f"{self._nombres} {self._apellidos}"

    @property
    @abstractmethod
    def identificador(self) -> str:
        """Código interno único de la persona."""


class Paciente(Persona):
    """Información administrativa mínima del paciente (sin datos clínicos)."""

    def __init__(self, codigo_paciente: str, dni, nombres: str, apellidos: str,
                 fecha_nacimiento: date, contacto: str, hoy: date = None):
        super().__init__(nombres, apellidos)
        dni = validar_dni(dni)
        self.__codigo_paciente = validar_texto(codigo_paciente, "codigo_paciente", 20)
        self.__dni_hash = hash_dni(dni)
        self.__dni_enmascarado = enmascarar_dni(dni)   # el DNI completo no se conserva
        self.__fecha_nacimiento = self._validar_nacimiento(fecha_nacimiento, hoy or date.today())
        self.__contacto = self._validar_contacto(contacto)

    @classmethod
    def reconstruir(cls, codigo_paciente, dni_hash, dni_enmascarado, nombres,
                    apellidos, fecha_nacimiento, contacto) -> "Paciente":
        """Rehidrata un paciente desde la persistencia (el DNI original ya no existe)."""
        p = cls.__new__(cls)
        p._nombres = validar_texto(nombres, "nombres")
        p._apellidos = validar_texto(apellidos, "apellidos")
        p.__codigo_paciente = validar_texto(codigo_paciente, "codigo_paciente", 20)
        p.__dni_hash = dni_hash
        p.__dni_enmascarado = dni_enmascarado
        p.__fecha_nacimiento = fecha_nacimiento
        p.__contacto = cls._validar_contacto(contacto)
        return p

    @staticmethod
    def _validar_nacimiento(fecha, hoy: date) -> date:
        if not isinstance(fecha, date) or isinstance(fecha, datetime):
            raise ErrorValidacion("La fecha de nacimiento debe ser una fecha válida.")
        limite = GestorConfiguracion.obtener_instancia().edad_maxima
        if fecha > hoy:
            raise ErrorValidacion("La fecha de nacimiento no puede ser futura.")
        if hoy.year - fecha.year > limite:
            raise ErrorValidacion(f"La edad no puede superar {limite} años.")
        return fecha

    @staticmethod
    def _validar_contacto(contacto) -> str:
        limpio = re.sub(r"[\s-]", "", contacto) if isinstance(contacto, str) else ""
        if not _PATRON_CONTACTO.match(limpio):
            raise ErrorValidacion("El contacto debe ser un teléfono de 6 a 15 dígitos.")
        return limpio

    @property
    def codigo_paciente(self) -> str:
        return self.__codigo_paciente

    @property
    def dni_hash(self) -> str:
        return self.__dni_hash

    @property
    def dni_enmascarado(self) -> str:
        return self.__dni_enmascarado

    @property
    def fecha_nacimiento(self) -> date:
        return self.__fecha_nacimiento

    @property
    def contacto(self) -> str:
        return self.__contacto

    @contacto.setter
    def contacto(self, valor: str) -> None:
        self.__contacto = self._validar_contacto(valor)

    @property
    def identificador(self) -> str:
        return self.__codigo_paciente

    def edad(self, hoy: date) -> int:
        antes_cumple = (hoy.month, hoy.day) < (self.__fecha_nacimiento.month, self.__fecha_nacimiento.day)
        return hoy.year - self.__fecha_nacimiento.year - int(antes_cumple)

    def actualizar_contacto(self, contacto: str) -> None:
        self.contacto = contacto

    def __repr__(self) -> str:
        return f"Paciente(codigo={self.__codigo_paciente!r}, dni={self.__dni_enmascarado!r})"


class Profesional(Persona):
    """Personal de salud que brinda la atención."""

    def __init__(self, codigo_profesional: str, nombres: str, apellidos: str, especialidad: str):
        super().__init__(nombres, apellidos)
        self.__codigo_profesional = validar_texto(codigo_profesional, "codigo_profesional", 20)
        self.__especialidad = validar_texto(especialidad, "especialidad")

    @property
    def codigo_profesional(self) -> str:
        return self.__codigo_profesional

    @property
    def especialidad(self) -> str:
        return self.__especialidad

    @especialidad.setter
    def especialidad(self, valor: str) -> None:
        self.__especialidad = validar_texto(valor, "especialidad")

    @property
    def identificador(self) -> str:
        return self.__codigo_profesional

    def __repr__(self) -> str:
        return f"Profesional(codigo={self.__codigo_profesional!r}, especialidad={self.__especialidad!r})"


# ------------------------------------------------------------------ citas/atención
class Cita:
    """Reserva de atención con máquina de estados: programada -> cancelada | atendida."""

    def __init__(self, id_cita: str, codigo_paciente: str, codigo_profesional: str,
                 fecha_hora: datetime, motivo_general: str,
                 estado: EstadoCita = EstadoCita.PROGRAMADA):
        if not isinstance(estado, EstadoCita):
            raise ErrorValidacion("El estado de la cita debe pertenecer a EstadoCita.")
        self.__id_cita = validar_texto(id_cita, "id_cita", 20)
        self.__codigo_paciente = validar_texto(codigo_paciente, "codigo_paciente", 20)
        self.__codigo_profesional = validar_texto(codigo_profesional, "codigo_profesional", 20)
        self.__fecha_hora = validar_fecha_hora(fecha_hora)
        self.__motivo_general = validar_texto(motivo_general, "motivo_general", 100)
        self.__estado = estado

    @classmethod
    def programar(cls, id_cita, codigo_paciente, codigo_profesional, fecha_hora, motivo_general) -> "Cita":
        """Factory Method que garantiza la creación de una cita en estado PROGRAMADA."""
        return cls(id_cita, codigo_paciente, codigo_profesional, fecha_hora, motivo_general)

    @property
    def id_cita(self) -> str:
        return self.__id_cita

    @property
    def codigo_paciente(self) -> str:
        return self.__codigo_paciente

    @property
    def codigo_profesional(self) -> str:
        return self.__codigo_profesional

    @property
    def fecha_hora(self) -> datetime:
        return self.__fecha_hora

    @property
    def motivo_general(self) -> str:
        return self.__motivo_general

    @property
    def estado(self) -> EstadoCita:
        return self.__estado

    def _exigir_programada(self, accion: str) -> None:
        if self.__estado is not EstadoCita.PROGRAMADA:
            raise ErrorDominio(f"Solo se puede {accion} una cita programada.")

    def cancelar(self) -> None:
        self._exigir_programada("cancelar")
        self.__estado = EstadoCita.CANCELADA

    def reprogramar(self, nueva_fecha_hora: datetime) -> None:
        self._exigir_programada("reprogramar")
        self.__fecha_hora = validar_fecha_hora(nueva_fecha_hora, "nueva_fecha_hora")

    def marcar_atendida(self) -> None:
        self._exigir_programada("atender")
        self.__estado = EstadoCita.ATENDIDA

    def __repr__(self) -> str:
        return f"Cita(id={self.__id_cita!r}, estado={self.__estado.value!r})"


class Atencion:
    """Registro mínimo de una atención: sin diagnósticos ni datos clínicos detallados."""

    def __init__(self, id_atencion: str, codigo_paciente: str, codigo_profesional: str,
                 fecha: datetime, observacion_resumida: str, costo: float, id_cita: str = None):
        self.__id_atencion = validar_texto(id_atencion, "id_atencion", 20)
        self.__codigo_paciente = validar_texto(codigo_paciente, "codigo_paciente", 20)
        self.__codigo_profesional = validar_texto(codigo_profesional, "codigo_profesional", 20)
        self.__fecha = validar_fecha_hora(fecha, "fecha")
        self.__id_cita = id_cita
        observacion = observacion_resumida.strip() if isinstance(observacion_resumida, str) else ""
        if len(observacion) > 200:
            raise ErrorValidacion("La observación resumida no puede superar 200 caracteres.")
        self.__observacion_resumida = observacion
        try:
            costo_val = round(float(costo), 2)
        except (TypeError, ValueError):
            raise ErrorValidacion("El costo debe ser un número.") from None
        if costo_val < 0:
            raise ErrorValidacion("El costo no puede ser negativo.")
        self.__costo = costo_val

    @property
    def id_atencion(self) -> str:
        return self.__id_atencion

    @property
    def codigo_paciente(self) -> str:
        return self.__codigo_paciente

    @property
    def codigo_profesional(self) -> str:
        return self.__codigo_profesional

    @property
    def fecha(self) -> datetime:
        return self.__fecha

    @property
    def id_cita(self):
        return self.__id_cita

    @property
    def observacion_resumida(self) -> str:
        return self.__observacion_resumida

    @property
    def costo(self) -> float:
        return self.__costo

    def __repr__(self) -> str:
        return f"Atencion(id={self.__id_atencion!r}, costo={self.__costo:.2f})"


# ---------------------------------------------------------------------- usuarios
class Usuario:
    """Identidad y autorización. Solo se guarda el hash de la credencial."""

    def __init__(self, id_usuario: str, nombre_usuario: str, hash_cred: str, rol: Rol):
        if not isinstance(rol, Rol):
            raise ErrorValidacion("El rol del usuario debe pertenecer a Rol.")
        self.__id_usuario = validar_texto(id_usuario, "id_usuario", 20)
        self.__nombre_usuario = validar_texto(nombre_usuario, "nombre_usuario", 40)
        self.__hash_credencial = validar_texto(hash_cred, "hash_credencial", 256)
        self.__rol = rol

    @classmethod
    def crear(cls, id_usuario: str, nombre_usuario: str, clave: str, rol: Rol) -> "Usuario":
        """Factory Method que valida la robustez de la clave y la almacena con PBKDF2."""
        if not isinstance(clave, str) or len(clave) < 8:
            raise ErrorValidacion("La clave debe tener al menos 8 caracteres.")
        return cls(id_usuario, nombre_usuario, hash_credencial(clave), rol)

    @property
    def id_usuario(self) -> str:
        return self.__id_usuario

    @property
    def nombre_usuario(self) -> str:
        return self.__nombre_usuario

    @property
    def hash_credencial(self) -> str:
        return self.__hash_credencial

    @property
    def rol(self) -> Rol:
        return self.__rol

    def autenticar(self, clave: str) -> bool:
        return verificar_credencial(clave, self.__hash_credencial)

    def tiene_permiso(self, permiso: str) -> bool:
        return rol_tiene_permiso(self.__rol, permiso)

    def __repr__(self) -> str:
        return f"Usuario(id={self.__id_usuario!r}, rol={self.__rol.value!r})"
