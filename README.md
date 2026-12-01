|SistemaRural-PE
Sistema multiparadigma para la gestión de pacientes, citas, atenciones y reportes de un
establecimiento de salud rural (caso: Centro de Salud Rural "Santa Rosa", Chugur, Cajamarca).
Curso Lenguajes de Programación (UAIN1288P) – Universidad Privada del Norte (UPN).

Requisitos:
- Python 3.10 o superior (probado en 3.10 y 3.12). Sin dependencias externas (solo biblioteca estándar).
  
Ejecución:
python main.py              # usa la base local datos_rural.db
python main.py --memoria    # base volátil (demostración)
python main.py --pruebas    # ejecuta las 40 pruebas automatizadas
python prueba_viabilidad.py # prueba de viabilidad de la integración de paradigmas

Usuarios DEMO (ficticios; cambiarlos antes de cualquier piloto):
Usuario	Clave	Rol
admin	Admin2026!	administrador
admision	Admision2026!	admisión
doctora	Doctora2026!	profesional

Estructura:
main.py                     punto de entrada
prueba_viabilidad.py        evidencia de la sección 1.6 del informe
sistema_rural/
  errores.py                jerarquía de excepciones (sin datos sensibles en los mensajes)
  configuracion.py          Singleton: GestorConfiguracion (encapsulado con propiedades)
  seguridad.py              hash PBKDF2-HMAC-SHA256, HMAC-SHA256/máscara de DNI, roles y permisos
  dominio.py                POO con encapsulamiento completo: Persona, Paciente, Profesional, Cita, Atencion, Usuario
  funcional.py              filter / map / reduce y funciones puras de orden superior
  eventos.py                Observer/Pub-Sub: BusEventos y Auditor con lista blanca de campos
  repositorio.py            Repository: RepositorioSalud, RepositorioMemoria, RepositorioSQLite
  servicio.py               ServicioGestion: casos de uso con control de permisos y eventos
  consola.py                interfaz de consola orientada a eventos (ui.*)
tests/test_sistema.py       40 pruebas (PT-01 a PT-26; servicio probado con 2 repositorios)
docs_uml/                   diagramas UML v2.2 (fig1_uml_dominio.png y fig2_uml_arquitectura.png)

Paradigmas y Patrones:
- POO + Encapsulamiento completo: atributos protegidos/privados (_ / __), @property y setters validados, herencia (Persona), polimorfismo y principios SOLID (SRP, OCP, DIP).
- Funcional: agenda, filtros combinados, conteo por estado y recaudación con filter, map, reduce y funciones puras de orden superior (todos).
- Eventos (Observer / Pub-Sub): la consola y el auditor se suscriben al BusEventos; ServicioGestion publica eventos de dominio y seguridad sin conocer suscriptores.
- Patrones de diseño: Singleton (GestorConfiguracion), Repository (RepositorioSalud), Observer/Pub-Sub (BusEventos) y Factory Method (Cita.programar, Usuario.crear, Paciente.reconstruir).
