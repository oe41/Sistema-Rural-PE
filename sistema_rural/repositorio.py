"""Patrón Repository: abstrae la persistencia (sección 1.4.3 del informe).

* RepositorioSalud ...... contrato (clase abstracta) del que dependen los servicios.
* RepositorioMemoria .... implementación en diccionarios (pruebas rápidas).
* RepositorioSQLite ..... implementación con sqlite3 (biblioteca estándar):
                          consultas parametrizadas, transacciones y respaldo.
"""

import secrets
import sqlite3
from abc import ABC, abstractmethod
from datetime import date, datetime

from .dominio import Atencion, Cita, EstadoCita, Paciente, Profesional, Usuario
from .errores import ErrorPersistencia
from .seguridad import Rol


class RepositorioSalud(ABC):
    """Contrato de persistencia. Los servicios solo conocen esta abstracción (DIP)."""

    @abstractmethod
    def siguiente_codigo(self, prefijo: str) -> str: ...
    @abstractmethod
    def guardar_paciente(self, paciente: Paciente) -> None: ...
    @abstractmethod
    def obtener_paciente(self, codigo: str): ...
    @abstractmethod
    def buscar_paciente_por_dni_hash(self, dni_hash: str): ...
    @abstractmethod
    def listar_pacientes(self) -> list: ...
    @abstractmethod
    def guardar_profesional(self, profesional: Profesional) -> None: ...
    @abstractmethod
    def obtener_profesional(self, codigo: str): ...
    @abstractmethod
    def listar_profesionales(self) -> list: ...
    @abstractmethod
    def guardar_cita(self, cita: Cita) -> None: ...
    @abstractmethod
    def obtener_cita(self, id_cita: str): ...
    @abstractmethod
    def listar_citas(self) -> list: ...
    @abstractmethod
    def hay_cita_activa(self, codigo_profesional: str, codigo_paciente: str,
                        fecha_hora: datetime, excluir_id: str = None) -> str: ...
    @abstractmethod
    def guardar_atencion(self, atencion: Atencion) -> None: ...
    @abstractmethod
    def listar_atenciones(self) -> list: ...
    @abstractmethod
    def guardar_usuario(self, usuario: Usuario) -> None: ...
    @abstractmethod
    def obtener_usuario(self, nombre_usuario: str): ...
    @abstractmethod
    def contar_usuarios(self) -> int: ...

    def cerrar(self) -> None:
        """Libera recursos (opcional)."""


class RepositorioMemoria(RepositorioSalud):
    """Persistencia volátil: ideal para pruebas unitarias y demostraciones."""

    def __init__(self):
        self._contadores = {}
        self._pacientes, self._profesionales = {}, {}
        self._citas, self._atenciones, self._usuarios = {}, {}, {}

    def siguiente_codigo(self, prefijo):
        self._contadores[prefijo] = self._contadores.get(prefijo, 0) + 1
        return f"{prefijo}-{self._contadores[prefijo]:04d}"

    def guardar_paciente(self, paciente):
        self._pacientes[paciente.codigo_paciente] = paciente

    def obtener_paciente(self, codigo):
        return self._pacientes.get(codigo)

    def buscar_paciente_por_dni_hash(self, dni_hash):
        return next((p for p in self._pacientes.values() if p.dni_hash == dni_hash), None)

    def listar_pacientes(self):
        return list(self._pacientes.values())

    def guardar_profesional(self, profesional):
        self._profesionales[profesional.codigo_profesional] = profesional

    def obtener_profesional(self, codigo):
        return self._profesionales.get(codigo)

    def listar_profesionales(self):
        return list(self._profesionales.values())

    def guardar_cita(self, cita):
        self._citas[cita.id_cita] = cita

    def obtener_cita(self, id_cita):
        return self._citas.get(id_cita)

    def listar_citas(self):
        return list(self._citas.values())

    def hay_cita_activa(self, codigo_profesional, codigo_paciente, fecha_hora, excluir_id=None):
        for c in self._citas.values():
            if (c.estado is EstadoCita.PROGRAMADA and c.fecha_hora == fecha_hora
                    and c.id_cita != excluir_id
                    and (c.codigo_profesional == codigo_profesional or c.codigo_paciente == codigo_paciente)):
                return c.id_cita
        return None

    def guardar_atencion(self, atencion):
        self._atenciones[atencion.id_atencion] = atencion

    def listar_atenciones(self):
        return list(self._atenciones.values())

    def guardar_usuario(self, usuario):
        self._usuarios[usuario.nombre_usuario] = usuario

    def obtener_usuario(self, nombre_usuario):
        return self._usuarios.get(nombre_usuario)

    def contar_usuarios(self):
        return len(self._usuarios)


_ESQUEMA = """
CREATE TABLE IF NOT EXISTS contadores(prefijo TEXT PRIMARY KEY, valor INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS pacientes(
    codigo TEXT PRIMARY KEY, dni_hash TEXT UNIQUE NOT NULL, dni_enmascarado TEXT NOT NULL,
    nombres TEXT NOT NULL, apellidos TEXT NOT NULL, fecha_nacimiento TEXT NOT NULL,
    contacto TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS profesionales(
    codigo TEXT PRIMARY KEY, nombres TEXT NOT NULL, apellidos TEXT NOT NULL,
    especialidad TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS citas(
    id_cita TEXT PRIMARY KEY, codigo_paciente TEXT NOT NULL, codigo_profesional TEXT NOT NULL,
    fecha_hora TEXT NOT NULL, estado TEXT NOT NULL, motivo TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_citas_prof_fecha ON citas(codigo_profesional, fecha_hora);
CREATE INDEX IF NOT EXISTS idx_citas_pac_fecha ON citas(codigo_paciente, fecha_hora);
CREATE TABLE IF NOT EXISTS atenciones(
    id_atencion TEXT PRIMARY KEY, id_cita TEXT, codigo_paciente TEXT NOT NULL,
    codigo_profesional TEXT NOT NULL, fecha TEXT NOT NULL, observacion TEXT NOT NULL,
    costo REAL NOT NULL);
CREATE TABLE IF NOT EXISTS usuarios(
    id_usuario TEXT PRIMARY KEY, nombre_usuario TEXT UNIQUE NOT NULL,
    hash_credencial TEXT NOT NULL, rol TEXT NOT NULL);
"""


class RepositorioSQLite(RepositorioSalud):
    """Persistencia local en SQLite. Todas las consultas son parametrizadas."""

    def __init__(self, ruta: str = ":memory:"):
        try:
            self._conn = sqlite3.connect(ruta)
            self._conn.executescript(_ESQUEMA)
        except sqlite3.Error as exc:
            raise self._error(exc) from None

    @staticmethod
    def _error(exc: Exception) -> ErrorPersistencia:
        """Mensaje genérico con identificador técnico; sin SQL ni datos personales."""
        return ErrorPersistencia(
            f"No se pudo completar la operación de datos (código {secrets.token_hex(3)}). "
            f"Informe este código al administrador. [{type(exc).__name__}]")

    def _escribir(self, sql: str, parametros: tuple) -> None:
        try:
            with self._conn:                       # transacción: commit o rollback
                self._conn.execute(sql, parametros)
        except sqlite3.Error as exc:
            raise self._error(exc) from None

    def _leer(self, sql: str, parametros: tuple = ()) -> list:
        try:
            return self._conn.execute(sql, parametros).fetchall()
        except sqlite3.Error as exc:
            raise self._error(exc) from None

    def siguiente_codigo(self, prefijo):
        try:
            with self._conn:
                self._conn.execute(
                    "INSERT INTO contadores(prefijo, valor) VALUES(?, 1) "
                    "ON CONFLICT(prefijo) DO UPDATE SET valor = valor + 1", (prefijo,))
                valor = self._conn.execute(
                    "SELECT valor FROM contadores WHERE prefijo = ?", (prefijo,)).fetchone()[0]
        except sqlite3.Error as exc:
            raise self._error(exc) from None
        return f"{prefijo}-{valor:04d}"

    # --- pacientes
    def guardar_paciente(self, p):
        self._escribir(
            "INSERT INTO pacientes VALUES(?,?,?,?,?,?,?) ON CONFLICT(codigo) DO UPDATE SET "
            "dni_hash=excluded.dni_hash, dni_enmascarado=excluded.dni_enmascarado, "
            "nombres=excluded.nombres, apellidos=excluded.apellidos, "
            "fecha_nacimiento=excluded.fecha_nacimiento, contacto=excluded.contacto",
            (p.codigo_paciente, p.dni_hash, p.dni_enmascarado, p.nombres,
             p.apellidos, p.fecha_nacimiento.isoformat(), p.contacto))

    @staticmethod
    def _a_paciente(f):
        return Paciente.reconstruir(f[0], f[1], f[2], f[3], f[4], date.fromisoformat(f[5]), f[6])

    def obtener_paciente(self, codigo):
        filas = self._leer("SELECT * FROM pacientes WHERE codigo = ?", (codigo,))
        return self._a_paciente(filas[0]) if filas else None

    def buscar_paciente_por_dni_hash(self, dni_hash):
        filas = self._leer("SELECT * FROM pacientes WHERE dni_hash = ?", (dni_hash,))
        return self._a_paciente(filas[0]) if filas else None

    def listar_pacientes(self):
        return [self._a_paciente(f) for f in self._leer("SELECT * FROM pacientes ORDER BY codigo")]

    # --- profesionales
    def guardar_profesional(self, pr):
        self._escribir("INSERT OR REPLACE INTO profesionales VALUES(?,?,?,?)",
                       (pr.codigo_profesional, pr.nombres, pr.apellidos, pr.especialidad))

    def obtener_profesional(self, codigo):
        filas = self._leer("SELECT * FROM profesionales WHERE codigo = ?", (codigo,))
        return Profesional(*filas[0]) if filas else None

    def listar_profesionales(self):
        return [Profesional(*f) for f in self._leer("SELECT * FROM profesionales ORDER BY codigo")]

    # --- citas
    def guardar_cita(self, c):
        self._escribir("INSERT OR REPLACE INTO citas VALUES(?,?,?,?,?,?)",
                       (c.id_cita, c.codigo_paciente, c.codigo_profesional,
                        c.fecha_hora.isoformat(), c.estado.value, c.motivo_general))

    @staticmethod
    def _a_cita(f):
        return Cita(f[0], f[1], f[2], datetime.fromisoformat(f[3]), f[5], EstadoCita(f[4]))

    def obtener_cita(self, id_cita):
        filas = self._leer("SELECT * FROM citas WHERE id_cita = ?", (id_cita,))
        return self._a_cita(filas[0]) if filas else None

    def listar_citas(self):
        return [self._a_cita(f) for f in self._leer("SELECT * FROM citas ORDER BY fecha_hora")]

    def hay_cita_activa(self, codigo_profesional, codigo_paciente, fecha_hora, excluir_id=None):
        filas = self._leer(
            "SELECT id_cita FROM citas WHERE estado = 'programada' AND fecha_hora = ? "
            "AND (codigo_profesional = ? OR codigo_paciente = ?) AND id_cita != ? LIMIT 1",
            (fecha_hora.isoformat(), codigo_profesional, codigo_paciente, excluir_id or ""))
        return filas[0][0] if filas else None

    # --- atenciones
    def guardar_atencion(self, a):
        self._escribir("INSERT OR REPLACE INTO atenciones VALUES(?,?,?,?,?,?,?)",
                       (a.id_atencion, a.id_cita, a.codigo_paciente, a.codigo_profesional,
                        a.fecha.isoformat(), a.observacion_resumida, a.costo))

    def listar_atenciones(self):
        return [Atencion(f[0], f[2], f[3], datetime.fromisoformat(f[4]), f[5], f[6], f[1])
                for f in self._leer("SELECT * FROM atenciones ORDER BY fecha")]

    # --- usuarios
    def guardar_usuario(self, u):
        self._escribir(
            "INSERT INTO usuarios VALUES(?,?,?,?) ON CONFLICT(id_usuario) DO UPDATE SET "
            "nombre_usuario=excluded.nombre_usuario, hash_credencial=excluded.hash_credencial, "
            "rol=excluded.rol",
            (u.id_usuario, u.nombre_usuario, u.hash_credencial, u.rol.value))

    def obtener_usuario(self, nombre_usuario):
        filas = self._leer("SELECT * FROM usuarios WHERE nombre_usuario = ?", (nombre_usuario,))
        return Usuario(filas[0][0], filas[0][1], filas[0][2], Rol(filas[0][3])) if filas else None

    def contar_usuarios(self):
        return self._leer("SELECT COUNT(*) FROM usuarios")[0][0]

    # --- continuidad (RNF-06)
    def respaldar(self, ruta_destino: str) -> None:
        """Copia consistente de toda la base de datos en `ruta_destino`."""
        try:
            destino = sqlite3.connect(ruta_destino)
            try:
                with destino:
                    self._conn.backup(destino)
            finally:
                destino.close()
        except sqlite3.Error as exc:
            raise self._error(exc) from None

    def cerrar(self):
        self._conn.close()
