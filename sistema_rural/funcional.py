"""Paradigma funcional: funciones puras sobre colecciones (sección 1.5.4 del informe).

Reglas del módulo:
  * No modifican las colecciones ni los objetos recibidos.
  * No leen reloj, base de datos ni consola: todo llega por parámetros.
  * Devuelven tuplas o diccionarios nuevos con los campos estrictamente necesarios.
"""

from functools import reduce


# ------------------------------------------------- predicados (orden superior)
def todos(*predicados):
    """Combina predicados: el resultado es True si todos se cumplen."""
    return lambda elemento: all(p(elemento) for p in predicados)


def cita_en_fecha(fecha):
    return lambda cita: cita.fecha_hora.date() == fecha


def cita_con_estado(estado):
    return lambda cita: cita.estado is estado


def cita_de_profesional(codigo_profesional):
    return lambda cita: cita.codigo_profesional == codigo_profesional


# --------------------------------------------------------------------- consultas
def filtrar_citas(citas, fecha=None, estado=None, codigo_profesional=None) -> tuple:
    """filter: citas que cumplen TODOS los criterios indicados (los None se ignoran)."""
    predicados = []
    if fecha is not None:
        predicados.append(cita_en_fecha(fecha))
    if estado is not None:
        predicados.append(cita_con_estado(estado))
    if codigo_profesional is not None:
        predicados.append(cita_de_profesional(codigo_profesional))
    return tuple(filter(todos(*predicados), citas))


def a_fila_agenda(cita) -> dict:
    """map: convierte una cita en una fila de agenda sin datos personales."""
    return {
        "id_cita": cita.id_cita,
        "hora": cita.fecha_hora.strftime("%H:%M"),
        "codigo_paciente": cita.codigo_paciente,
        "codigo_profesional": cita.codigo_profesional,
        "estado": cita.estado.value,
        "motivo": cita.motivo_general,
    }


def agenda_diaria(citas, fecha, codigo_profesional=None) -> tuple:
    """Agenda del día ordenada cronológicamente (filter -> sorted -> map)."""
    del_dia = filtrar_citas(citas, fecha=fecha, codigo_profesional=codigo_profesional)
    ordenadas = sorted(del_dia, key=lambda c: c.fecha_hora)
    return tuple(map(a_fila_agenda, ordenadas))


def en_periodo(elementos, inicio, fin, obtener_fecha) -> tuple:
    """filter: elementos cuya fecha (según `obtener_fecha`) cae en [inicio, fin]."""
    return tuple(filter(lambda e: inicio <= obtener_fecha(e).date() <= fin, elementos))


def contar_por_estado(citas) -> dict:
    """reduce: cuenta citas por estado, incluyendo estados con cero."""
    inicial = {"programada": 0, "cancelada": 0, "atendida": 0}

    def acumular(conteo, cita):
        return {**conteo, cita.estado.value: conteo[cita.estado.value] + 1}

    return reduce(acumular, citas, inicial)


def total_recaudado(atenciones) -> float:
    """reduce: suma de costos; 0.0 si no hay atenciones."""
    return round(reduce(lambda acumulado, a: acumulado + a.costo, atenciones, 0.0), 2)


def pacientes_mayores_de(pacientes, edad_minima: int, hoy) -> tuple:
    """filter + map: pacientes con edad mayor a `edad_minima`, sin datos sensibles."""
    mayores = filter(lambda p: p.edad(hoy) > edad_minima, pacientes)
    return tuple(map(lambda p: {
        "codigo_paciente": p.codigo_paciente,
        "nombre": p.obtener_nombre_completo(),
        "edad": p.edad(hoy),
        "dni_protegido": p.dni_enmascarado,
    }, mayores))
