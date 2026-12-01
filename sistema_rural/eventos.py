"""Paradigma orientado a eventos: bus de publicación/suscripción (Observer) y auditoría.

La interfaz (consola hoy, Tkinter mañana) y la auditoría se suscriben a eventos;
los servicios publican sin conocer a sus suscriptores (bajo acoplamiento, RD-01).
"""

import logging
from collections import defaultdict, deque

registro = logging.getLogger("sistema_rural.auditoria")


class Eventos:
    """Nombres de eventos de dominio y de seguridad."""
    PACIENTE_REGISTRADO = "paciente.registrado"
    PROFESIONAL_REGISTRADO = "profesional.registrado"
    CITA_PROGRAMADA = "cita.programada"
    CITA_CANCELADA = "cita.cancelada"
    CITA_REPROGRAMADA = "cita.reprogramada"
    ATENCION_REGISTRADA = "atencion.registrada"
    REPORTE_GENERADO = "reporte.generado"
    AUTENTICACION_OK = "seguridad.autenticacion_ok"
    AUTENTICACION_FALLIDA = "seguridad.autenticacion_fallida"
    ACCESO_DENEGADO = "seguridad.acceso_denegado"


class BusEventos:
    """Despacha eventos a manejadores con firma manejador(evento, datos)."""

    COMODIN = "*"

    def __init__(self):
        self._manejadores = defaultdict(list)
        self._errores = []          # (evento, tipo de excepción); nunca datos del evento

    @property
    def errores(self) -> list:
        return list(self._errores)

    def suscribir(self, evento: str, manejador) -> None:
        self._manejadores[evento].append(manejador)

    def cancelar_suscripcion(self, evento: str, manejador) -> None:
        if manejador in self._manejadores[evento]:
            self._manejadores[evento].remove(manejador)

    def publicar(self, evento: str, **datos) -> int:
        """Ejecuta los manejadores; un manejador que falla no interrumpe a los demás."""
        ejecutados = 0
        for manejador in list(self._manejadores[evento]) + list(self._manejadores[self.COMODIN]):
            try:
                manejador(evento, datos)
                ejecutados += 1
            except Exception as exc:   # aislamiento deliberado entre suscriptores
                self._errores.append((evento, type(exc).__name__))
        return ejecutados


class Auditor:
    """Registra eventos conservando únicamente campos de una lista blanca (RNF-03)."""

    CAMPOS_PERMITIDOS = frozenset({
        "id_usuario", "rol", "permiso", "codigo_paciente", "codigo_profesional",
        "id_cita", "id_atencion", "resultado",
    })

    def __init__(self, bus: BusEventos, capacidad: int = 1000):
        self._registros = deque(maxlen=capacidad)
        bus.suscribir(BusEventos.COMODIN, self._al_evento)

    @property
    def registros(self) -> tuple:
        return tuple(self._registros)

    def _al_evento(self, evento: str, datos: dict) -> None:
        seguros = {k: v for k, v in sorted(datos.items()) if k in self.CAMPOS_PERMITIDOS}
        linea = evento + "".join(f" {k}={v}" for k, v in seguros.items())
        self._registros.append(linea)
        registro.info(linea)
