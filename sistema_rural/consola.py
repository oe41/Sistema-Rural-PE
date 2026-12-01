"""Interfaz de consola orientada a eventos (sección 1.5.2 del informe).

Cada opción del menú publica un evento "ui.*" en el BusEventos y un manejador
pequeño lo atiende. Una interfaz gráfica (p. ej. Tkinter) solo tendría que publicar
los mismos eventos: el servicio y el dominio no cambian.
Los manejadores no contienen reglas de negocio: leen datos, llaman al servicio y
muestran resultados o mensajes de error amigables (sin trazas ni datos sensibles).
"""

import logging
import secrets
from datetime import date, datetime

from .errores import ErrorAutenticacion, ErrorSalud, ErrorValidacion
from .eventos import BusEventos

logger = logging.getLogger("sistema_rural.consola")

FORMATO_FECHA = "%Y-%m-%d"
FORMATO_FECHA_HORA = "%Y-%m-%d %H:%M"

OPCIONES = {
    "1": ("ui.registrar_paciente", "Registrar paciente"),
    "2": ("ui.buscar_paciente", "Buscar paciente (DNI o código)"),
    "3": ("ui.programar_cita", "Programar cita"),
    "4": ("ui.cancelar_cita", "Cancelar cita"),
    "5": ("ui.ver_agenda", "Ver agenda de un día"),
    "6": ("ui.registrar_atencion", "Registrar atención de una cita"),
    "7": ("ui.generar_reporte", "Reporte agregado por periodo (reduce)"),
    "8": ("ui.pacientes_mayores", "Pacientes mayores de una edad (filter/map)"),
    "9": ("ui.registrar_profesional", "Registrar profesional (administrador)"),
    "0": ("ui.salir", "Salir"),
}


def _leer_fecha(texto: str) -> date:
    try:
        return datetime.strptime(texto.strip(), FORMATO_FECHA).date()
    except ValueError:
        raise ErrorValidacion("Fecha inválida. Use el formato AAAA-MM-DD.") from None


def _leer_fecha_hora(texto: str) -> datetime:
    try:
        return datetime.strptime(texto.strip(), FORMATO_FECHA_HORA)
    except ValueError:
        raise ErrorValidacion("Fecha y hora inválidas. Use AAAA-MM-DD HH:MM.") from None


class ConsolaSalud:
    def __init__(self, servicio, bus: BusEventos = None, entrada=input, salida=print):
        self._servicio = servicio
        self._bus = bus if bus is not None else servicio.bus
        self._entrada, self._salida = entrada, salida
        self._usuario = None
        self._activo = True
        manejadores = {
            "ui.registrar_paciente": self._registrar_paciente,
            "ui.buscar_paciente": self._buscar_paciente,
            "ui.programar_cita": self._programar_cita,
            "ui.cancelar_cita": self._cancelar_cita,
            "ui.ver_agenda": self._ver_agenda,
            "ui.registrar_atencion": self._registrar_atencion,
            "ui.generar_reporte": self._generar_reporte,
            "ui.pacientes_mayores": self._pacientes_mayores,
            "ui.registrar_profesional": self._registrar_profesional,
            "ui.salir": self._salir,
        }
        for evento, accion in manejadores.items():
            self._bus.suscribir(evento, self._protegido(accion))

    @property
    def usuario(self):
        return self._usuario

    # -- envoltorio común: traduce excepciones a mensajes seguros
    def _protegido(self, accion):
        def manejador(evento, datos):
            try:
                accion()
            except ErrorSalud as exc:
                self._salida(f"[ERROR] {exc}")
            except ValueError:
                self._salida("[ERROR] Ingrese valores numéricos válidos.")
            except Exception as exc:
                incidente = secrets.token_hex(3)
                logger.error("error_inesperado incidente=%s tipo=%s", incidente, type(exc).__name__)
                self._salida(f"[ERROR] Error interno (incidente {incidente}). Contacte al administrador.")
        return manejador

    def _pedir(self, etiqueta: str) -> str:
        return self._entrada(f"{etiqueta}: ").strip()

    # -- manejadores de eventos de interfaz
    def _registrar_paciente(self):
        p = self._servicio.registrar_paciente(
            self._usuario, self._pedir("DNI (8 dígitos)"), self._pedir("Nombres"),
            self._pedir("Apellidos"), _leer_fecha(self._pedir("Fecha de nacimiento (AAAA-MM-DD)")),
            self._pedir("Teléfono de contacto"))
        self._salida(f"[ÉXITO] Paciente registrado: {p.codigo_paciente} | DNI protegido: {p.dni_enmascarado}")

    def _buscar_paciente(self):
        clave = self._pedir("DNI (8 dígitos) o código (PAC-0001)")
        if clave.isdigit():
            resultados = self._servicio.buscar_paciente(self._usuario, dni=clave)
        else:
            resultados = self._servicio.buscar_paciente(self._usuario, codigo=clave)
        if not resultados:
            self._salida("No se encontraron registros que cumplan la condición.")
        for r in resultados:
            self._salida(f"• {r['codigo_paciente']} | {r['nombre']} | {r['edad']} años | DNI {r['dni_protegido']}")

    def _programar_cita(self):
        c = self._servicio.programar_cita(
            self._usuario, self._pedir("Código de paciente"), self._pedir("Código de profesional"),
            _leer_fecha_hora(self._pedir("Fecha y hora (AAAA-MM-DD HH:MM)")), self._pedir("Motivo general"))
        self._salida(f"[ÉXITO] Cita programada: {c.id_cita} el {c.fecha_hora:%Y-%m-%d %H:%M}")

    def _cancelar_cita(self):
        c = self._servicio.cancelar_cita(self._usuario, self._pedir("Código de cita (CIT-0001)"))
        self._salida(f"[ÉXITO] Cita {c.id_cita} cancelada.")

    def _ver_agenda(self):
        fecha = _leer_fecha(self._pedir("Fecha (AAAA-MM-DD)"))
        profesional = self._pedir("Código de profesional (Enter = todos)") or None
        filas = self._servicio.agenda(self._usuario, fecha, profesional)
        self._salida(f"--- AGENDA {fecha:%Y-%m-%d} ---")
        if not filas:
            self._salida("Sin citas para los criterios indicados.")
        for f in filas:
            self._salida(f"{f['hora']} | {f['id_cita']} | {f['codigo_paciente']} | "
                         f"{f['codigo_profesional']} | {f['estado']} | {f['motivo']}")

    def _registrar_atencion(self):
        a = self._servicio.registrar_atencion(
            self._usuario, self._pedir("Código de cita"),
            self._pedir("Observación resumida (sin datos sensibles)"),
            float(self._pedir("Costo de la atención (S/)")))
        self._salida(f"[ÉXITO] Atención {a.id_atencion} registrada. Costo: S/ {a.costo:.2f}")

    def _generar_reporte(self):
        r = self._servicio.generar_reporte(
            self._usuario, _leer_fecha(self._pedir("Inicio (AAAA-MM-DD)")),
            _leer_fecha(self._pedir("Fin (AAAA-MM-DD)")))
        self._salida(f"--- REPORTE {r['inicio']} a {r['fin']} ---")
        for estado, total in r["citas_por_estado"].items():
            self._salida(f"Citas {estado}: {total}")
        self._salida(f"Atenciones: {r['total_atenciones']} | Recaudación: S/ {r['recaudacion_total']:.2f}")

    def _pacientes_mayores(self):
        edad = int(self._pedir("Edad mínima"))
        filas = self._servicio.pacientes_mayores_de(self._usuario, edad)
        self._salida(f"--- PACIENTES MAYORES DE {edad} AÑOS ---")
        if not filas:
            self._salida("No se encontraron registros que cumplan la condición.")
        for f in filas:
            self._salida(f"• {f['nombre']} | {f['edad']} años | DNI {f['dni_protegido']}")

    def _registrar_profesional(self):
        p = self._servicio.registrar_profesional(
            self._usuario, self._pedir("Nombres"), self._pedir("Apellidos"), self._pedir("Especialidad"))
        self._salida(f"[ÉXITO] Profesional registrado: {p.codigo_profesional}")

    def _salir(self):
        self._activo = False
        self._salida("Saliendo del sistema.")

    # -- ciclo principal
    def _iniciar_sesion(self, intentos: int = 3) -> bool:
        for _ in range(intentos):
            try:
                self._usuario = self._servicio.autenticar(self._pedir("Usuario"), self._entrada("Clave: "))
                self._salida(f"Sesión iniciada. Rol: {self._usuario.rol.value}")
                return True
            except ErrorAutenticacion as exc:
                self._salida(f"[ERROR] {exc}")
        self._salida("Demasiados intentos fallidos.")
        return False

    def ejecutar(self) -> None:
        self._salida("=" * 52)
        self._salida(" SISTEMA DE GESTIÓN DE SALUD RURAL - SistemaRural-PE")
        self._salida("=" * 52)
        try:
            if not self._iniciar_sesion():
                return
            while self._activo:
                self._salida("\n--- MENÚ DE OPERACIONES ---")
                for clave, (_, texto) in OPCIONES.items():
                    self._salida(f"{clave}. {texto}")
                opcion = self._pedir("Seleccione una opción")
                if opcion in OPCIONES:
                    self._bus.publicar(OPCIONES[opcion][0])
                else:
                    self._salida("[AVISO] Opción no válida.")
        except (EOFError, KeyboardInterrupt):
            self._salida("\nSesión finalizada.")
