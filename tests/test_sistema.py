"""Pruebas automatizadas de SistemaRural-PE v2.2 (unittest, biblioteca estándar).

Cobertura por ID del plan de pruebas del informe (sección 1.7.2):
PT-01..PT-08 (casos mínimos) y PT-09..PT-26 (casos adicionales de seguridad,
encapsulamiento, validaciones borde, patrones y flujo completo por eventos).
Las 14 pruebas de BaseServicio se ejecutan con DOS repositorios (memoria y SQLite),
sumando 40 ejecuciones totales para demostrar el principio DIP.
"""

import os
import tempfile
import unittest
from datetime import date, datetime

from sistema_rural import funcional
from sistema_rural.configuracion import GestorConfiguracion
from sistema_rural.consola import ConsolaSalud
from sistema_rural.dominio import Cita, EstadoCita, Paciente, Profesional, Usuario
from sistema_rural.errores import (ErrorAutenticacion, ErrorDominio, ErrorPermiso,
                                   ErrorValidacion)
from sistema_rural.eventos import Auditor, BusEventos, Eventos
from sistema_rural.repositorio import RepositorioMemoria, RepositorioSQLite
from sistema_rural.seguridad import Rol, hash_credencial, verificar_credencial
from sistema_rural.servicio import ServicioGestion

AHORA = datetime(2026, 12, 1, 8, 0)
MANANA_9 = datetime(2026, 12, 2, 9, 0)
MANANA_10 = datetime(2026, 12, 2, 10, 0)


class BaseServicio:
    """Fixture común (no es TestCase: la heredan las clases concretas)."""

    def crear_repositorio(self):
        raise NotImplementedError

    def setUp(self):
        GestorConfiguracion.reiniciar()
        GestorConfiguracion.obtener_instancia().configurar(iteraciones_hash=1000)
        self.repo = self.crear_repositorio()
        self.bus = BusEventos()
        self.auditor = Auditor(self.bus)
        self.servicio = ServicioGestion(self.repo, self.bus, reloj=lambda: AHORA)
        self.admin = Usuario.crear("USR-1", "admin", "ClaveAdmin1", Rol.ADMINISTRADOR)
        self.admision = Usuario.crear("USR-2", "admision", "ClaveAdmis1", Rol.ADMISION)
        self.medico = Usuario.crear("USR-3", "medico", "ClaveMedic1", Rol.PROFESIONAL)
        for u in (self.admin, self.admision, self.medico):
            self.repo.guardar_usuario(u)
        self.profesional = self.servicio.registrar_profesional(self.admin, "Rosa", "Quispe", "Medicina general")

    def tearDown(self):
        self.repo.cerrar()

    def paciente(self, dni="45678912", nombres="Carlos", apellidos="Mendoza", nacimiento=date(1981, 3, 10)):
        return self.servicio.registrar_paciente(self.admision, dni, nombres, apellidos, nacimiento, "987654321")

    # ------------------------------------------------------------- PT-01 a PT-03
    def test_pt01_registrar_paciente_valido_asigna_identificador(self):
        p = self.paciente()
        self.assertEqual(p.codigo_paciente, "PAC-0001")
        self.assertEqual(self.servicio.buscar_paciente(self.admision, codigo="PAC-0001")[0]["nombre"], "Carlos Mendoza")

    def test_pt02_registrar_paciente_sin_campo_obligatorio(self):
        with self.assertRaises(ErrorValidacion):
            self.paciente(nombres="  ")
        with self.assertRaises(ErrorValidacion):
            self.paciente(dni="123")
        with self.assertRaises(ErrorValidacion):
            self.paciente(nacimiento=date(2027, 1, 1))
        self.assertEqual(self.repo.listar_pacientes(), [])

    def test_pt03_buscar_paciente_inexistente_devuelve_vacio(self):
        self.assertEqual(self.servicio.buscar_paciente(self.admision, dni="99999999"), [])
        self.assertEqual(self.servicio.buscar_paciente(self.admision, codigo="PAC-9999"), [])

    # ------------------------------------------------------------- PT-04 a PT-05
    def test_pt04_programar_cita_valida_visible_en_agenda(self):
        p = self.paciente()
        c = self.servicio.programar_cita(self.admision, p.codigo_paciente,
                                         self.profesional.codigo_profesional, MANANA_9, "Control")
        agenda = self.servicio.agenda(self.medico, MANANA_9.date())
        self.assertEqual([f["id_cita"] for f in agenda], [c.id_cita])
        self.assertEqual(agenda[0]["hora"], "09:00")

    def test_pt05_programar_cita_en_horario_no_disponible(self):
        p1, p2 = self.paciente(), self.paciente(dni="12345678", nombres="María", apellidos="Rojas")
        pro = self.profesional.codigo_profesional
        self.servicio.programar_cita(self.admision, p1.codigo_paciente, pro, MANANA_9, "Control")
        with self.assertRaises(ErrorDominio) as ctx:
            self.servicio.programar_cita(self.admision, p2.codigo_paciente, pro, MANANA_9, "Control")
        self.assertIn("Horario no disponible", str(ctx.exception))
        with self.assertRaises(ErrorValidacion):
            self.servicio.programar_cita(self.admision, p2.codigo_paciente, pro, datetime(2026, 11, 1, 9, 0), "X")

    # ------------------------------------------------------------- PT-06 a PT-07
    def test_pt06_filtrar_citas_por_fecha_y_estado(self):
        p = self.paciente()
        pro = self.profesional.codigo_profesional
        a = self.servicio.programar_cita(self.admision, p.codigo_paciente, pro, MANANA_9, "Control")
        b = self.servicio.programar_cita(self.admision, p.codigo_paciente, pro, MANANA_10, "Control")
        self.servicio.programar_cita(self.admision, p.codigo_paciente, pro, datetime(2026, 12, 3, 9, 0), "Control")
        self.servicio.cancelar_cita(self.admision, b.id_cita)
        citas = self.repo.listar_citas()
        res = funcional.filtrar_citas(citas, fecha=date(2026, 12, 2), estado=EstadoCita.PROGRAMADA)
        self.assertEqual([c.id_cita for c in res], [a.id_cita])

    def test_pt07_reporte_de_periodo_sin_atenciones(self):
        r = self.servicio.generar_reporte(self.admin, date(2026, 12, 1), date(2026, 12, 31))
        self.assertEqual(r["citas_por_estado"], {"programada": 0, "cancelada": 0, "atendida": 0})
        self.assertEqual((r["total_atenciones"], r["recaudacion_total"]), (0, 0.0))

    # ------------------------------------------------------------------ PT-08
    def test_pt08_operacion_restringida_con_rol_no_autorizado(self):
        with self.assertRaises(ErrorPermiso):
            self.servicio.generar_reporte(self.medico, date(2026, 12, 1), date(2026, 12, 31))
        with self.assertRaises(ErrorPermiso):
            self.servicio.registrar_paciente(self.medico, "45678912", "A", "B", date(1990, 1, 1), "987654321")
        with self.assertRaises(ErrorPermiso):
            self.servicio.agenda(None, date(2026, 12, 2))
        denegados = [r for r in self.auditor.registros if r.startswith(Eventos.ACCESO_DENEGADO)]
        self.assertEqual(len(denegados), 3)
        self.assertTrue(all("45678912" not in r for r in self.auditor.registros))

    # ------------------------------------------------------------- PT-09 a PT-12
    def test_pt09_no_permite_paciente_duplicado_por_dni(self):
        self.paciente()
        with self.assertRaises(ErrorDominio):
            self.paciente(nombres="Otro", apellidos="Nombre")
        self.assertEqual(len(self.repo.listar_pacientes()), 1)

    def test_pt10_dni_enmascarado_y_sin_dni_completo_ley_29733(self):
        p = self.paciente()
        self.assertEqual(p.dni_enmascarado, "***-***-12")
        self.assertNotIn("45678912", repr(vars(p)))
        self.assertNotIn("45678912", str(self.servicio.buscar_paciente(self.admision, dni="45678912")))

    def test_pt11_reduce_recaudacion_total(self):
        p1, p2 = self.paciente(), self.paciente(dni="12345678", nombres="María", apellidos="Rojas")
        pro = self.profesional.codigo_profesional
        c1 = self.servicio.programar_cita(self.admision, p1.codigo_paciente, pro, MANANA_9, "Control")
        c2 = self.servicio.programar_cita(self.admision, p2.codigo_paciente, pro, MANANA_10, "Control")
        self.servicio.registrar_atencion(self.medico, c1.id_cita, "Control general", 45.00)
        self.servicio.registrar_atencion(self.medico, c2.id_cita, "Control", 30.50)
        r = self.servicio.generar_reporte(self.admin, date(2026, 12, 1), date(2026, 12, 31))
        self.assertEqual(r["recaudacion_total"], 75.50)
        self.assertEqual(r["citas_por_estado"]["atendida"], 2)

    def test_pt12_filter_map_pacientes_mayores_de(self):
        self.paciente()
        self.paciente(dni="12345678", nombres="María", apellidos="Rojas", nacimiento=date(1966, 5, 1))
        res = self.servicio.pacientes_mayores_de(self.admision, 50)
        self.assertEqual([f["nombre"] for f in res], ["María Rojas"])
        self.assertNotIn("diagnostico", res[0])
        self.assertEqual(self.servicio.pacientes_mayores_de(self.admision, 120), ())

    # ------------------------------------------------------------- PT-13 a PT-14
    def test_pt13_cancelar_reprogramar_y_estados_invalidos(self):
        p = self.paciente()
        pro = self.profesional.codigo_profesional
        c = self.servicio.programar_cita(self.admision, p.codigo_paciente, pro, MANANA_9, "Control")
        c = self.servicio.reprogramar_cita(self.admision, c.id_cita, MANANA_10)
        self.assertEqual(self.repo.obtener_cita(c.id_cita).fecha_hora, MANANA_10)
        self.servicio.cancelar_cita(self.admision, c.id_cita)
        with self.assertRaises(ErrorDominio):
            self.servicio.cancelar_cita(self.admision, c.id_cita)
        with self.assertRaises(ErrorDominio):
            self.servicio.registrar_atencion(self.medico, c.id_cita, "x", 10)
        with self.assertRaises(ErrorDominio):
            self.servicio.cancelar_cita(self.admision, "CIT-9999")

    def test_pt14_atencion_marca_cita_atendida_y_valida_costo(self):
        p = self.paciente()
        c = self.servicio.programar_cita(self.admision, p.codigo_paciente,
                                         self.profesional.codigo_profesional, MANANA_9, "Control")
        with self.assertRaises(ErrorValidacion):
            self.servicio.registrar_atencion(self.medico, c.id_cita, "x", -5)
        self.assertIs(self.repo.obtener_cita(c.id_cita).estado, EstadoCita.PROGRAMADA)
        self.servicio.registrar_atencion(self.medico, c.id_cita, "Control", 20)
        self.assertIs(self.repo.obtener_cita(c.id_cita).estado, EstadoCita.ATENDIDA)


class PruebasServicioConMemoria(BaseServicio, unittest.TestCase):
    def crear_repositorio(self):
        return RepositorioMemoria()


class PruebasServicioConSQLite(BaseServicio, unittest.TestCase):
    def crear_repositorio(self):
        return RepositorioSQLite(":memory:")


class PruebasFuncionesPuras(unittest.TestCase):
    def test_pt15_funciones_puras_no_mutan_la_entrada(self):
        citas = [Cita("CIT-1", "PAC-1", "PRO-1", MANANA_9, "Control"),
                 Cita("CIT-2", "PAC-2", "PRO-1", MANANA_10, "Control", EstadoCita.CANCELADA)]
        antes = [(c.id_cita, c.estado, c.fecha_hora) for c in citas]
        funcional.filtrar_citas(citas, estado=EstadoCita.CANCELADA)
        funcional.agenda_diaria(citas, MANANA_9.date())
        funcional.contar_por_estado(citas)
        self.assertEqual(antes, [(c.id_cita, c.estado, c.fecha_hora) for c in citas])
        self.assertEqual(funcional.contar_por_estado([]), {"programada": 0, "cancelada": 0, "atendida": 0})
        self.assertEqual(funcional.total_recaudado([]), 0.0)

    def test_pt16_agenda_ordenada_cronologicamente(self):
        citas = [Cita("CIT-2", "PAC-2", "PRO-1", MANANA_10, "B"), Cita("CIT-1", "PAC-1", "PRO-1", MANANA_9, "A")]
        self.assertEqual([f["hora"] for f in funcional.agenda_diaria(citas, MANANA_9.date())], ["09:00", "10:00"])


class PruebasSeguridadYEventos(unittest.TestCase):
    def setUp(self):
        GestorConfiguracion.reiniciar()
        GestorConfiguracion.obtener_instancia().configurar(iteraciones_hash=1000)

    def test_pt17_hash_de_credencial_correcto_e_incorrecto(self):
        almacenado = hash_credencial("MiClaveSegura1")
        self.assertTrue(verificar_credencial("MiClaveSegura1", almacenado))
        self.assertFalse(verificar_credencial("otra", almacenado))
        self.assertNotIn("MiClaveSegura1", almacenado)
        self.assertFalse(verificar_credencial("x", "formato-invalido"))
        with self.assertRaises(ErrorValidacion):
            Usuario.crear("U", "n", "corta", Rol.ADMISION)

    def test_pt18_autenticacion_y_mensaje_generico(self):
        repo = RepositorioMemoria()
        repo.guardar_usuario(Usuario.crear("USR-1", "ana", "ClaveSegura1", Rol.ADMISION))
        servicio = ServicioGestion(repo)
        self.assertEqual(servicio.autenticar("ana", "ClaveSegura1").rol, Rol.ADMISION)
        mensajes = set()
        for usuario, clave in (("ana", "mala"), ("nadie", "ClaveSegura1")):
            with self.assertRaises(ErrorAutenticacion) as ctx:
                servicio.autenticar(usuario, clave)
            mensajes.add(str(ctx.exception))
        self.assertEqual(len(mensajes), 1)

    def test_pt19_bus_aisla_fallos_y_auditor_filtra_datos(self):
        bus = BusEventos()
        auditor = Auditor(bus)
        llamados = []
        bus.suscribir("prueba", lambda e, d: 1 / 0)
        bus.suscribir("prueba", lambda e, d: llamados.append(e))
        bus.publicar("prueba", id_usuario="USR-1", nombres="Carlos", dni="45678912", diagnostico="X")
        self.assertEqual(llamados, ["prueba"])
        self.assertEqual(bus.errores, [("prueba", "ZeroDivisionError")])
        self.assertEqual(list(auditor.registros), ["prueba id_usuario=USR-1"])

    def test_pt20_singleton_unica_instancia(self):
        self.assertIs(GestorConfiguracion.obtener_instancia(), GestorConfiguracion.obtener_instancia())
        with self.assertRaises(AttributeError):
            GestorConfiguracion.obtener_instancia().configurar(inexistente=1)


class PruebasPersistenciaYRespaldo(unittest.TestCase):
    def setUp(self):
        GestorConfiguracion.reiniciar()
        GestorConfiguracion.obtener_instancia().configurar(iteraciones_hash=1000)

    def test_pt21_sqlite_conserva_tipos_y_respaldo_se_restaura(self):
        with tempfile.TemporaryDirectory() as carpeta:
            origen, copia = os.path.join(carpeta, "origen.db"), os.path.join(carpeta, "copia.db")
            repo = RepositorioSQLite(origen)
            servicio = ServicioGestion(repo, reloj=lambda: AHORA)
            admin = Usuario.crear("USR-1", "admin", "ClaveAdmin1", Rol.ADMINISTRADOR)
            repo.guardar_usuario(admin)
            pro = servicio.registrar_profesional(admin, "Rosa", "Quispe", "Medicina")
            pac = servicio.registrar_paciente(admin, "45678912", "Carlos", "Mendoza", date(1981, 3, 10), "987654321")
            cita = servicio.programar_cita(admin, pac.codigo_paciente, pro.codigo_profesional, MANANA_9, "Control")
            repo.respaldar(copia)
            repo.cerrar()
            restaurado = RepositorioSQLite(copia)
            self.assertEqual(restaurado.obtener_cita(cita.id_cita).fecha_hora, MANANA_9)
            self.assertEqual(restaurado.obtener_paciente(pac.codigo_paciente).fecha_nacimiento, date(1981, 3, 10))
            restaurado.cerrar()

    def test_pt22_dni_duplicado_no_se_reemplaza_en_silencio(self):
        repo = RepositorioSQLite(":memory:")
        a = Paciente("PAC-0001", "45678912", "Ana", "Pérez", date(1990, 1, 1), "987654321", hoy=AHORA.date())
        b = Paciente("PAC-0002", "45678912", "Luis", "Soto", date(1991, 1, 1), "987654322", hoy=AHORA.date())
        repo.guardar_paciente(a)
        with self.assertRaises(Exception) as ctx:
            repo.guardar_paciente(b)
        self.assertNotIn("45678912", str(ctx.exception))
        self.assertEqual(repo.obtener_paciente("PAC-0001").nombres, "Ana")


class PruebasConsolaYEncapsulamiento(unittest.TestCase):
    def setUp(self):
        GestorConfiguracion.reiniciar()
        GestorConfiguracion.obtener_instancia().configurar(iteraciones_hash=1000)

    def test_pt23_flujo_completo_por_eventos_de_interfaz(self):
        repo = RepositorioMemoria()
        repo.guardar_usuario(Usuario.crear("USR-1", "admin", "ClaveAdmin1", Rol.ADMINISTRADOR))
        bus = BusEventos()
        auditor = Auditor(bus)
        servicio = ServicioGestion(repo, bus, reloj=lambda: AHORA)
        guion = iter([
            "admin", "ClaveAdmin1",
            "9", "Rosa", "Quispe", "Medicina general",
            "1", "45678912", "Carlos", "Mendoza", "1981-03-10", "987654321",
            "1", "45678912", "Otro", "Nombre", "1990-01-01", "987654322",
            "3", "PAC-0001", "PRO-0001", "2026-12-02 09:00", "Control",
            "5", "2026-12-02", "",
            "x", "0"])
        salida = []
        ConsolaSalud(servicio, bus, entrada=lambda _="": next(guion), salida=salida.append).ejecutar()
        texto = "\n".join(salida)
        self.assertIn("Paciente registrado: PAC-0001 | DNI protegido: ***-***-12", texto)
        self.assertIn("[ERROR] Ya existe un paciente registrado con ese documento.", texto)
        self.assertIn("09:00 | CIT-0001 | PAC-0001 | PRO-0001 | programada | Control", texto)
        self.assertIn("[AVISO] Opción no válida.", texto)
        self.assertNotIn("45678912", texto)
        self.assertTrue(all("45678912" not in r and "Carlos" not in r for r in auditor.registros))
        self.assertEqual(bus.errores, [])

    def test_pt24_encapsulamiento_completo_y_repr_seguro(self):
        p = Paciente("PAC-0001", "45678912", "Carlos", "Mendoza", date(1981, 3, 10), "987654321", hoy=AHORA.date())
        u = Usuario.crear("USR-1", "admin", "ClaveAdmin1", Rol.ADMINISTRADOR)
        c = Cita.programar("CIT-0001", "PAC-0001", "PRO-0001", MANANA_9, "Control")
        # Atributos críticos son solo lectura (sin setter directo)
        with self.assertRaises(AttributeError):
            p.dni_hash = "forzado"
        with self.assertRaises(AttributeError):
            u.hash_credencial = "forzado"
        with self.assertRaises(AttributeError):
            c.estado = EstadoCita.ATENDIDA
        # Setters controlados validan invariantes
        p.contacto = "+51 987-654-321"
        self.assertEqual(p.contacto, "+51987654321")
        with self.assertRaises(ErrorValidacion):
            p.contacto = "abc"
        # __repr__ seguro sin hashes ni DNI
        self.assertNotIn(p.dni_hash, repr(p))
        self.assertNotIn("45678912", repr(p))
        self.assertNotIn(u.hash_credencial, repr(u))

    def test_pt25_validaciones_borde_reporte_y_busqueda(self):
        repo = RepositorioMemoria()
        admin = Usuario.crear("USR-1", "admin", "ClaveAdmin1", Rol.ADMINISTRADOR)
        repo.guardar_usuario(admin)
        servicio = ServicioGestion(repo, reloj=lambda: AHORA)
        with self.assertRaises(ErrorValidacion):
            servicio.generar_reporte(admin, date(2026, 12, 31), date(2026, 12, 1))
        with self.assertRaises(ErrorValidacion):
            servicio.generar_reporte(admin, datetime(2026, 12, 1, 8, 0), date(2026, 12, 31))
        with self.assertRaises(ErrorValidacion):
            servicio.buscar_paciente(admin, dni="45678912", codigo="PAC-0001")

    def test_pt26_reprogramacion_invalida_y_correlativo_protegido(self):
        repo = RepositorioMemoria()
        admin = Usuario.crear("USR-1", "admin", "ClaveAdmin1", Rol.ADMINISTRADOR)
        repo.guardar_usuario(admin)
        bus = BusEventos()
        auditor = Auditor(bus)
        servicio = ServicioGestion(repo, bus, reloj=lambda: AHORA)
        pro = servicio.registrar_profesional(admin, "Rosa", "Quispe", "Medicina general")
        self.assertTrue(any(r.startswith(Eventos.PROFESIONAL_REGISTRADO) for r in auditor.registros))
        p = servicio.registrar_paciente(admin, "45678912", "Carlos", "Mendoza", date(1981, 3, 10), "987654321")
        c1 = servicio.programar_cita(admin, p.codigo_paciente, pro.codigo_profesional, MANANA_9, "Control")
        c2 = servicio.programar_cita(admin, p.codigo_paciente, pro.codigo_profesional, MANANA_10, "Control")
        # Reprogramar sobre horario ocupado falla
        with self.assertRaises(ErrorDominio):
            servicio.reprogramar_cita(admin, c2.id_cita, MANANA_9)
        servicio.cancelar_cita(admin, c1.id_cita)
        # Reprogramar cita cancelada falla
        with self.assertRaises(ErrorDominio):
            servicio.reprogramar_cita(admin, c1.id_cita, datetime(2026, 12, 3, 9, 0))
        # Atender cita cancelada falla SIN consumir ATE-0001
        with self.assertRaises(ErrorDominio):
            servicio.registrar_atencion(admin, c1.id_cita, "No debe consumir", 10.0)
        at = servicio.registrar_atencion(admin, c2.id_cita, "Atención válida", 35.0)
        self.assertEqual(at.id_atencion, "ATE-0001")


if __name__ == "__main__":
    unittest.main(verbosity=2)
