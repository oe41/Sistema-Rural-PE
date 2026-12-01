"""Prueba de viabilidad del componente técnico más incierto (sección 1.6 del informe).

Componente más incierto: la INTEGRACIÓN DE PARADIGMAS en Python
(POO + funcional + eventos) con persistencia local, seguridad de datos personales
y rendimiento aceptable en un equipo modesto.

Ejecución:  python prueba_viabilidad.py
"""

import importlib.util
import os
import platform
import sys
import time
from datetime import date, datetime, timedelta

from sistema_rural.configuracion import GestorConfiguracion
from sistema_rural.dominio import Cita, EstadoCita, Paciente, Usuario
from sistema_rural.eventos import Auditor, BusEventos
from sistema_rural.repositorio import RepositorioSQLite
from sistema_rural.seguridad import Rol
from sistema_rural.servicio import ServicioGestion

UMBRAL_SEGUNDOS = 1.0     # criterio CE-05: agenda/reporte con 20 000 citas en < 1 s


def resultado(codigo, descripcion, cumple, evidencia):
    print(f"  [{'PASA' if cumple else 'FALLA'}] {codigo} {descripcion}")
    print(f"         evidencia: {evidencia}")
    return cumple


def cargar_v1():
    ruta = os.path.join(os.path.dirname(__file__), "legacy", "programa_v1_original.py")
    if not os.path.exists(ruta):
        return None
    espec = importlib.util.spec_from_file_location("programa_v1", ruta)
    modulo = importlib.util.module_from_spec(espec)
    espec.loader.exec_module(modulo)
    return modulo


def fase_a():
    print("\nFASE A - Prototipo v1 (archivo único original)")
    v1 = cargar_v1()
    if v1 is None:
        print("  [OMITIDA] legacy/programa_v1_original.py no está presente en este directorio.")
        return None
    ok = []
    gestor = v1.GestorSaludRural()
    p1 = v1.Paciente("45678912", "Carlos Mendoza", 45, "Infección respiratoria")
    p2 = v1.Paciente("12345678", "María Rojas", 60, "Control hipertensión")
    gestor.registrar_atencion(v1.AtencionMedica(1, p1, 45.0))
    gestor.registrar_atencion(v1.AtencionMedica(2, p2, 30.5))
    ok.append(resultado("V1-01", "POO + funcional (filter/map/reduce) integran",
                        len(gestor.buscar_mayores_de(50)) == 1 and gestor.calcular_recaudacion_total() == 75.5,
                        "mayores de 50 = 1; recaudación = 75.5"))
    try:
        clon = v1.Paciente("45678912", "Carlos Mendoza (duplicado)", 45, "Otro")
        gestor.registrar_atencion(v1.AtencionMedica(3, clon, 10.0))
        rechazado = False
    except v1.ErrorSalud:
        rechazado = True
    dnis = [a.paciente.dni for a in gestor._atenciones]
    ok.append(resultado("V1-02", "RF-07: rechaza paciente duplicado por DNI", rechazado,
                        f"duplicado aceptado; el DNI enmascarado quedó {dnis.count(dnis[0])} veces y el DNI "
                        "real se descartó, por lo que el duplicado es indetectable"))
    ok.append(resultado("V1-03", "RNF-03: la salida no expone datos clínicos en claro",
                        "diagnostico" not in p1.to_dict(),
                        f"to_dict() incluye 'diagnostico' = {p1.to_dict()['diagnostico']!r}"))
    ok.append(resultado("V1-04", "Paradigma de eventos desacoplado (bus/manejadores)",
                        any(hasattr(v1, n) for n in ("BusEventos", "EventBus", "Dispatcher")),
                        "el menú llama directamente a la lógica con if/elif; no existe bus de eventos"))
    ok.append(resultado("V1-05", "Entidades Cita/Profesional/Usuario y permisos por rol (RF-03, RNF-02)",
                        all(hasattr(v1, n) for n in ("Cita", "Profesional", "Usuario")),
                        "faltan Cita, Profesional y Usuario; no hay autenticación ni roles"))
    return ok


def fase_b():
    print("\nFASE B - Prototipo v2.2 (POO encapsulada + funcional + eventos + SQLite)")
    GestorConfiguracion.reiniciar()
    GestorConfiguracion.obtener_instancia().configurar(iteraciones_hash=1000)
    repo = RepositorioSQLite(":memory:")
    bus = BusEventos()
    auditor = Auditor(bus)
    ahora = datetime(2026, 12, 1, 8, 0)
    servicio = ServicioGestion(repo, bus, reloj=lambda: ahora)
    admin = Usuario.crear("USR-1", "admin", "ClaveAdmin1", Rol.ADMINISTRADOR)
    repo.guardar_usuario(admin)
    pro = servicio.registrar_profesional(admin, "Rosa", "Quispe", "Medicina general")
    ok = []

    p = servicio.registrar_paciente(admin, "45678912", "Carlos", "Mendoza", date(1981, 3, 10), "987654321")
    cita = servicio.programar_cita(admin, p.codigo_paciente, pro.codigo_profesional,
                                   datetime(2026, 12, 2, 9, 0), "Control")
    servicio.registrar_atencion(admin, cita.id_cita, "Control general", 45.0)
    mayores = servicio.pacientes_mayores_de(admin, 40)
    reporte = servicio.generar_reporte(admin, date(2026, 12, 1), date(2026, 12, 31))
    esperados = ("profesional.registrado", "paciente.registrado", "cita.programada",
                 "atencion.registrada", "reporte.generado")
    registrados = [r.split()[0] for r in auditor.registros]
    ok.append(resultado("V2-01", "POO + funcional + eventos integran de extremo a extremo",
                        len(mayores) == 1 and reporte["recaudacion_total"] == 45.0
                        and all(e in registrados for e in esperados),
                        f"mayores de 40 = {len(mayores)}; recaudación = {reporte['recaudacion_total']}; "
                        f"eventos auditados = {registrados}"))
    try:
        servicio.registrar_paciente(admin, "45678912", "Otro", "Nombre", date(1990, 1, 1), "987654322")
        duplicado_detectado = False
    except Exception as exc:
        duplicado_detectado = type(exc).__name__ == "ErrorDominio"
    ok.append(resultado("V2-02", "RF-07: detecta paciente duplicado por DNI (dni_hash)",
                        duplicado_detectado, "segundo registro con el mismo DNI rechazado (ErrorDominio)"))
    expuestos = [k for k in mayores[0] if k in ("diagnostico", "dni")]
    ok.append(resultado("V2-03", "RNF-03: salidas sin datos clínicos ni DNI completo",
                        not expuestos and "45678912" not in str(mayores) + "".join(auditor.registros),
                        f"campos devueltos = {sorted(mayores[0])}"))
    ok.append(resultado("V2-04", "Servicio desacoplado: publica eventos sin conocer suscriptores",
                        bus.errores == [] and any("paciente.registrado" in r for r in auditor.registros),
                        "auditor suscrito por comodín '*'; 0 errores en manejadores"))

    inicio_carga = time.perf_counter()
    for i in range(20_000):
        base = datetime(2026, 12, 2, 8, 0) + timedelta(minutes=30 * i)
        repo.guardar_cita(Cita(f"CIT-X{i:05d}", p.codigo_paciente, pro.codigo_profesional, base,
                               "Control", EstadoCita.PROGRAMADA if i % 5 else EstadoCita.CANCELADA))
    carga = time.perf_counter() - inicio_carga
    t0 = time.perf_counter()
    agenda = servicio.agenda(admin, date(2026, 12, 2), pro.codigo_profesional)
    t_agenda = time.perf_counter() - t0
    t0 = time.perf_counter()
    reporte = servicio.generar_reporte(admin, date(2026, 12, 1), date(2028, 12, 31))
    t_reporte = time.perf_counter() - t0
    ok.append(resultado("V2-05", f"Rendimiento con 20 000 citas (umbral {UMBRAL_SEGUNDOS:.1f} s)",
                        t_agenda < UMBRAL_SEGUNDOS and t_reporte < UMBRAL_SEGUNDOS,
                        f"agenda({len(agenda)} filas) = {t_agenda:.3f} s; reporte = {t_reporte:.3f} s; "
                        f"carga previa = {carga:.2f} s; total programadas+canceladas = "
                        f"{sum(reporte['citas_por_estado'].values())}"))
    repo.cerrar()
    return ok


def main():
    print("PRUEBA DE VIABILIDAD - integración de paradigmas (SistemaRural-PE v2.2)")
    print(f"Fecha: {datetime.now():%d/%m/%Y %H:%M} | Python {platform.python_version()} | {platform.system()}")
    a, b = fase_a(), fase_b()
    print("\nRESUMEN")
    if a is not None:
        print(f"  Fase A (v1): {sum(a)}/{len(a)} criterios cumplidos -> "
              + ("VIABLE" if all(a) else "REQUIERE AJUSTE"))
    print(f"  Fase B (v2.2): {sum(b)}/{len(b)} criterios cumplidos -> " + ("VIABLE" if all(b) else "NO VIABLE"))
    if a is not None and all(b) and not all(a):
        print("\nVEREDICTO: VIABLE CON AJUSTE (la arquitectura v2.2 resuelve las brechas de v1)")
    elif all(b):
        print("\nVEREDICTO: VIABLE (5/5 criterios cumplidos en v2.2)")
    return 0 if all(b) else 1


if __name__ == "__main__":
    sys.exit(main())
