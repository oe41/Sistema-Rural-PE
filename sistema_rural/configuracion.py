"""Patrón Singleton: configuración compartida del prototipo (sección 1.4.3 del informe).

Se limita a parámetros globales (ruta de la base de datos, parámetros de hash).
Los servicios NO son singletons: reciben sus dependencias por constructor para
poder sustituirlas en las pruebas (principio de inversión de dependencias).
Todos los parámetros se exponen mediante propiedades encapsuladas con validación.
"""

import os
import threading

from .errores import ErrorValidacion


class GestorConfiguracion:
    """Mantiene una única instancia de configuración durante la ejecución."""

    _instancia = None
    _cerrojo = threading.Lock()
    _PARAMETROS_PERMITIDOS = frozenset({"ruta_bd", "pimienta_dni", "iteraciones_hash", "edad_maxima"})

    def __init__(self):
        self._ruta_bd = os.environ.get("SISTEMA_RURAL_BD", "datos_rural.db")
        # En producción debe provenir de una variable de entorno o almacén de secretos.
        self._pimienta_dni = os.environ.get("SISTEMA_RURAL_PIMIENTA", "pimienta-solo-para-pruebas")
        self._iteraciones_hash = 120_000
        self._edad_maxima = 120

    @property
    def ruta_bd(self) -> str:
        return self._ruta_bd

    @ruta_bd.setter
    def ruta_bd(self, valor: str) -> None:
        if not isinstance(valor, str) or not valor.strip():
            raise ErrorValidacion("La ruta de base de datos no puede estar vacía.")
        self._ruta_bd = valor.strip()

    @property
    def pimienta_dni(self) -> str:
        return self._pimienta_dni

    @pimienta_dni.setter
    def pimienta_dni(self, valor: str) -> None:
        if not isinstance(valor, str) or len(valor.strip()) < 8:
            raise ErrorValidacion("La pimienta del DNI debe tener al menos 8 caracteres.")
        self._pimienta_dni = valor.strip()

    @property
    def iteraciones_hash(self) -> int:
        return self._iteraciones_hash

    @iteraciones_hash.setter
    def iteraciones_hash(self, valor: int) -> None:
        if not isinstance(valor, int) or isinstance(valor, bool) or valor < 1000:
            raise ErrorValidacion("Las iteraciones de hash deben ser un entero >= 1000.")
        self._iteraciones_hash = valor

    @property
    def edad_maxima(self) -> int:
        return self._edad_maxima

    @edad_maxima.setter
    def edad_maxima(self, valor: int) -> None:
        if not isinstance(valor, int) or isinstance(valor, bool) or not (1 <= valor <= 150):
            raise ErrorValidacion("La edad máxima debe estar entre 1 y 150 años.")
        self._edad_maxima = valor

    @classmethod
    def obtener_instancia(cls) -> "GestorConfiguracion":
        """Devuelve la instancia única (creándola de forma segura entre hilos)."""
        if cls._instancia is None:
            with cls._cerrojo:
                if cls._instancia is None:
                    cls._instancia = cls()
        return cls._instancia

    def configurar(self, **parametros) -> None:
        """Actualiza parámetros existentes mediante setters validados; rechaza desconocidos."""
        for nombre, valor in parametros.items():
            if nombre not in self._PARAMETROS_PERMITIDOS:
                raise AttributeError(f"Parámetro de configuración desconocido: {nombre}")
            setattr(self, nombre, valor)

    @classmethod
    def reiniciar(cls) -> None:
        """Descarta la instancia (uso exclusivo de las pruebas)."""
        with cls._cerrojo:
            cls._instancia = None
