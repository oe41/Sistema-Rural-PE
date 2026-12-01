"""Jerarquía de excepciones del sistema.

Los mensajes de estas excepciones se muestran al usuario, por lo que NUNCA
deben incluir datos personales, consultas SQL ni credenciales (RNF-03).
"""


class ErrorSalud(Exception):
    """Excepción base del sistema (heredada de la versión 1 del prototipo)."""


class ErrorValidacion(ErrorSalud):
    """Dato de entrada ausente, con formato inválido o fuera de rango."""


class ErrorDominio(ErrorSalud):
    """Regla de negocio incumplida: duplicados, conflicto de horario, estado inválido."""


class ErrorPermiso(ErrorSalud):
    """El usuario autenticado no tiene permiso para la operación (RNF-02)."""


class ErrorAutenticacion(ErrorSalud):
    """Credenciales incorrectas. El mensaje no indica cuál dato falló."""


class ErrorPersistencia(ErrorSalud):
    """Fallo al guardar o recuperar datos. Solo expone un identificador técnico."""
