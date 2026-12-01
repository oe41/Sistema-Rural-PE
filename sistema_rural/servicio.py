"""Capa de aplicación: casos de uso (sección 1.5.2 del informe).

ServicioGestion coordina dominio, repositorio, programación funcional y eventos.
Cada operación recibe el `actor` (Usuario autenticado) y verifica su permiso (RNF-02).
No contiene código de interfaz: la consola o una GUI solo la invocan (RD-01).
"""

from datetime import date, datetime

from . import funcional
from .dominio import (Atencion, Cita, EstadoCita, Paciente, Profesional,
                      validar_dni, validar_fecha_hora)
from .errores import ErrorAutenticacion, ErrorDominio, ErrorPermiso, ErrorValidacion
from .eventos import BusEventos, Eventos
from .repositorio import RepositorioSalud
from .seguridad import hash_dni


def _es_fecha_pura(valor) -> bool:
    return isinstance(valor, date) and not isinstance(valor, datetime)


class ServicioGestion:
    def __init__(self, repositorio: RepositorioSalud, bus: BusEventos = None, reloj=datetime.now):
        self._repo = repositorio
        self._bus = bus if bus is not None else BusEventos()
        self._reloj = reloj          # inyectable: las pruebas usan un reloj fijo

    @property
    def bus(self) -> BusEventos:
        return self._bus

    # ---------------------------------------------------------------- seguridad
    def autenticar(self, nombre_usuario: str, clave: str):
        usuario = self._repo.obtener_usuario(nombre_usuario) if nombre_usuario else None
        if usuario is None or not usuario.autenticar(clave or ""):
            self._bus.publicar(Eventos.AUTENTICACION_FALLIDA, resultado="rechazada")
            raise ErrorAutenticacion("Usuario o clave incorrectos.")
        self._bus.publicar(Eventos.AUTENTICACION_OK, id_usuario=usuario.id_usuario,
                           rol=usuario.rol.value)
        return usuario

    def _exigir(self, actor, permiso: str) -> None:
        if actor is None or not actor.tiene_permiso(permiso):
            self._bus.publicar(Eventos.ACCESO_DENEGADO, permiso=permiso,
                               id_usuario=getattr(actor, "id_usuario", "anonimo"))
            raise ErrorPermiso("No tiene permiso para realizar esta operación.")

    # ---------------------------------------------------------------- pacientes
    def registrar_paciente(self, actor, dni, nombres, apellidos, fecha_nacimiento, contacto) -> Paciente:
        self._exigir(actor, "registrar_paciente")
        if self._repo.buscar_paciente_por_dni_hash(hash_dni(validar_dni(dni))) is not None:
            raise ErrorDominio("Ya existe un paciente registrado con ese documento.")
        # Validamos antes de consumir un correlativo
        borrador = Paciente("PAC-TMP", dni, nombres, apellidos, fecha_nacimiento, contacto,
                            hoy=self._reloj().date())
        paciente = Paciente(self._repo.siguiente_codigo("PAC"), dni, borrador.nombres,
                            borrador.apellidos, borrador.fecha_nacimiento, borrador.contacto,
                            hoy=self._reloj().date())
        self._repo.guardar_paciente(paciente)
        self._bus.publicar(Eventos.PACIENTE_REGISTRADO, codigo_paciente=paciente.codigo_paciente,
                           id_usuario=actor.id_usuario)
        return paciente

    def buscar_paciente(self, actor, dni: str = None, codigo: str = None) -> list:
        """Devuelve una lista (vacía si no hay coincidencias) de datos mínimos del paciente."""
        self._exigir(actor, "buscar_paciente")
        if (dni is None and codigo is None) or (dni is not None and codigo is not None):
            raise ErrorValidacion("Indique exactamente un criterio de búsqueda: DNI o código.")
        encontrado = (self._repo.buscar_paciente_por_dni_hash(hash_dni(validar_dni(dni)))
                      if dni is not None else self._repo.obtener_paciente(codigo))
        if encontrado is None:
            return []
        hoy = self._reloj().date()
        return [{"codigo_paciente": encontrado.codigo_paciente,
                 "nombre": encontrado.obtener_nombre_completo(),
                 "edad": encontrado.edad(hoy), "dni_protegido": encontrado.dni_enmascarado}]

    def pacientes_mayores_de(self, actor, edad_minima: int) -> tuple:
        """Paradigma funcional (filter + map) sobre la colección de pacientes."""
        self._exigir(actor, "buscar_paciente")
        if not isinstance(edad_minima, int) or isinstance(edad_minima, bool) or edad_minima < 0:
            raise ErrorValidacion("La edad mínima debe ser un entero mayor o igual a 0.")
        return funcional.pacientes_mayores_de(self._repo.listar_pacientes(), edad_minima,
                                              self._reloj().date())

    def registrar_profesional(self, actor, nombres, apellidos, especialidad) -> Profesional:
        self._exigir(actor, "gestionar_profesionales")
        borrador = Profesional("PRO-TMP", nombres, apellidos, especialidad)
        profesional = Profesional(self._repo.siguiente_codigo("PRO"),
                                  borrador.nombres, borrador.apellidos, borrador.especialidad)
        self._repo.guardar_profesional(profesional)
        self._bus.publicar(Eventos.PROFESIONAL_REGISTRADO,
                           codigo_profesional=profesional.codigo_profesional,
                           id_usuario=actor.id_usuario)
        return profesional

    # -------------------------------------------------------------------- citas
    def _validar_agendable(self, codigo_paciente, codigo_profesional, fecha_hora, excluir_id=None):
        validar_fecha_hora(fecha_hora)
        if fecha_hora <= self._reloj():
            raise ErrorValidacion("La cita debe programarse en una fecha y hora futuras.")
        if self._repo.obtener_paciente(codigo_paciente) is None:
            raise ErrorDominio("El paciente indicado no existe.")
        if self._repo.obtener_profesional(codigo_profesional) is None:
            raise ErrorDominio("El profesional indicado no existe.")
        if self._repo.hay_cita_activa(codigo_profesional, codigo_paciente, fecha_hora, excluir_id):
            raise ErrorDominio("Horario no disponible: ya existe una cita en esa fecha y hora.")

    def programar_cita(self, actor, codigo_paciente, codigo_profesional, fecha_hora, motivo) -> Cita:
        self._exigir(actor, "gestionar_cita")
        self._validar_agendable(codigo_paciente, codigo_profesional, fecha_hora)
        Cita.programar("CIT-TMP", codigo_paciente, codigo_profesional, fecha_hora, motivo)
        cita = Cita.programar(self._repo.siguiente_codigo("CIT"), codigo_paciente,
                              codigo_profesional, fecha_hora, motivo)
        self._repo.guardar_cita(cita)
        self._bus.publicar(Eventos.CITA_PROGRAMADA, id_cita=cita.id_cita,
                           codigo_paciente=codigo_paciente, id_usuario=actor.id_usuario)
        return cita

    def _cita_existente(self, id_cita: str) -> Cita:
        cita = self._repo.obtener_cita(id_cita)
        if cita is None:
            raise ErrorDominio("La cita indicada no existe.")
        return cita

    def cancelar_cita(self, actor, id_cita: str) -> Cita:
        self._exigir(actor, "gestionar_cita")
        cita = self._cita_existente(id_cita)
        cita.cancelar()
        self._repo.guardar_cita(cita)
        self._bus.publicar(Eventos.CITA_CANCELADA, id_cita=id_cita, id_usuario=actor.id_usuario)
        return cita

    def reprogramar_cita(self, actor, id_cita: str, nueva_fecha_hora: datetime) -> Cita:
        self._exigir(actor, "gestionar_cita")
        cita = self._cita_existente(id_cita)
        if cita.estado is not EstadoCita.PROGRAMADA:
            raise ErrorDominio("Solo se puede reprogramar una cita programada.")
        self._validar_agendable(cita.codigo_paciente, cita.codigo_profesional,
                                nueva_fecha_hora, excluir_id=id_cita)
        cita.reprogramar(nueva_fecha_hora)
        self._repo.guardar_cita(cita)
        self._bus.publicar(Eventos.CITA_REPROGRAMADA, id_cita=id_cita, id_usuario=actor.id_usuario)
        return cita

    def agenda(self, actor, fecha: date, codigo_profesional: str = None) -> tuple:
        self._exigir(actor, "ver_agenda")
        if not _es_fecha_pura(fecha):
            raise ErrorValidacion("La fecha de la agenda no es válida.")
        return funcional.agenda_diaria(self._repo.listar_citas(), fecha, codigo_profesional)

    # ---------------------------------------------------------------- atenciones
    def registrar_atencion(self, actor, id_cita: str, observacion: str, costo) -> Atencion:
        self._exigir(actor, "registrar_atencion")
        cita = self._cita_existente(id_cita)
        if cita.estado is not EstadoCita.PROGRAMADA:
            raise ErrorDominio("Solo se puede atender una cita programada.")
        # Validamos observación y costo antes de consumir el correlativo ATE
        Atencion("ATE-TMP", cita.codigo_paciente, cita.codigo_profesional,
                 self._reloj(), observacion, costo, id_cita)
        atencion = Atencion(self._repo.siguiente_codigo("ATE"), cita.codigo_paciente,
                            cita.codigo_profesional, self._reloj(), observacion, costo, id_cita)
        cita.marcar_atendida()
        self._repo.guardar_atencion(atencion)
        self._repo.guardar_cita(cita)
        self._bus.publicar(Eventos.ATENCION_REGISTRADA, id_atencion=atencion.id_atencion,
                           id_cita=id_cita, id_usuario=actor.id_usuario)
        return atencion

    # ------------------------------------------------------------------ reportes
    def generar_reporte(self, actor, inicio: date, fin: date) -> dict:
        """Reporte agregado del periodo [inicio, fin]; no incluye datos personales."""
        self._exigir(actor, "generar_reporte")
        if not _es_fecha_pura(inicio) or not _es_fecha_pura(fin) or inicio > fin:
            raise ErrorValidacion("El periodo del reporte no es válido (fechas date con inicio <= fin).")
        citas = funcional.en_periodo(self._repo.listar_citas(), inicio, fin, lambda c: c.fecha_hora)
        atenciones = funcional.en_periodo(self._repo.listar_atenciones(), inicio, fin, lambda a: a.fecha)
        reporte = {"inicio": inicio.isoformat(), "fin": fin.isoformat(),
                   "citas_por_estado": funcional.contar_por_estado(citas),
                   "total_atenciones": len(atenciones),
                   "recaudacion_total": funcional.total_recaudado(atenciones)}
        self._bus.publicar(Eventos.REPORTE_GENERADO, id_usuario=actor.id_usuario, resultado="ok")
        return reporte
