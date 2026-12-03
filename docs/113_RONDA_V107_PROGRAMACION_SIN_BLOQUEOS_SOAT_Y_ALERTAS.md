# Ronda V107 (03-dic-2026): programación en Excel sin bloqueos, SOAT que no bloquea y alertas resueltas fuera del panel

Observaciones de la marcha blanca del 03-dic-2026. Solo datos ficticios en pruebas (`tests/test_v107.py`). Parte de
`123d49d`; el punto de recuperación local es la etiqueta `recuperacion/antes-v107`.

## 1. Programación en Excel (formato plantilla del módulo)
Observación: «figura que la placa no está registrada cuando sí lo está; se repiten OV porque son varios productos de la
misma OV; lo que indica como MUCHAS regístralo sin OV y luego se registra la OV, pero no bloquees la programación».

| Antes | Ahora |
|---|---|
| La placa escrita con la marca («MITSUBISHI AWT 415») no coincidía con la de Flota («AWT-415»): «placa no registrada». | Se busca la placa dentro del texto (sin guiones ni espacios); si hay una sola unidad que coincide, se usa. |
| La misma OV en varias filas era error («dos veces»). | Las filas de una OV en la misma ruta forman una sola parada. Solo es error la misma OV en **dos rutas** distintas. |
| Una OV que no está en el módulo («MUCHAS», un número aún no registrado) era error y bloqueaba la ruta. | La fila va como **entrega sin OV** («OV n · cliente», con su peso), con un aviso; la OV se registra después. |
| Chofer no registrado: error. | Aviso; la ruta se carga sin chofer y se completa después. |
| Encabezados «Cliente (referencia)», «Peso kg (referencia)», «Distrito (referencia)» no se leían. | Se leen (alias). |

**Dónde:** `services/rutas_excel.py` (`_ALIAS`, `leer`, `_agrupar`, `_vehiculo_de`, `aplicar`).

## 2. SOAT: no bloquea, pero se pide registrarlo
Observación: «lo del SOAT no lo bloquees porque todos están al día, pero sí pide registrar la información».
- El parámetro `exigir_soat_vigente` pasa a **No** (bloque V107 de `PARAMS_CAMBIO`: `app.cli init` lo cambia en el
  servidor solo si sigue con el valor anterior, Sí).
- Con el parámetro en No, al asignar una unidad sin SOAT vigente (ruta manual, Excel, propuesta automática) se asigna
  igual y se emite la alerta **«Registre el SOAT de la unidad …»** a Distribución; la revisión del Excel muestra el aviso.
- Al registrar el SOAT vigente en Flota, esa alerta (y la de bloqueo, si existía) **se cierra sola** (`close_by_system`).
- Con el parámetro en Sí, el bloqueo sigue como antes.
- **No cambia** el candado de salida del vehículo (consultado en V105).

**Dónde:** `services/fleet.py` (`check_soat`, `add_document`), `catalogs.py` (bloque V107).

## 3. Alertas atendidas y resueltas fuera del panel
Regla general del usuario: «las alertas que ya han sido atendidas y resueltas deben eliminarse del panel de alertas y
actualizar su estado».
- **Alertas y tareas** muestra por defecto solo las **abiertas** (pendientes, en ejecución, con incidencia). Antes se
  veían también las cerradas de los últimos 30 días.
- Las cerradas (completadas, desaprobadas, reconocidas) **no se borran**: siguen en la base de datos para la
  trazabilidad y se consultan con la casilla **«Ver historial»** o filtrando por su estado.
- El estado se actualiza al resolverse: por la acción del usuario (completar, reconocer, desaprobar) o por el sistema
  cuando la condición desaparece (`close_by_system`, ahora también para el SOAT).

**Dónde:** `views/__init__.py` (`main.alerts`), `templates/alerts.html`.

## Base de datos
Sin migración. Cambio de un parámetro por catálogo (bloque V107).

## Pruebas
- `tests/test_v107.py`: 3 pruebas (placa con marca + OV repetida + «MUCHAS» y OV no registrada; SOAT no bloquea, pide
  registrar y la alerta se cierra al registrarlo; panel solo con abiertas e historial).
- Actualizadas por la nueva regla: `test_v80.py::test_errores_por_fila_y_entre_rutas` (OV no registrada ya no es error)
  y `test_ronda_ux_24oct.py::test_soat_vigente_para_asignar` (el bloqueo se prueba con el parámetro en Sí).
- Pruebas relacionadas (28 archivos de alertas, SOAT y programación, más migraciones y configuración): 285 aprobadas.
- Suite completa: **953 passed, 1 skipped** (15 min; línea base 950 + 3 nuevas, sin regresiones).

## Decisiones tomadas (a confirmar con el usuario)
- «Eliminarse del panel» se implementó como **ocultar** del panel por defecto, no como borrar registros (borrar datos
  requiere autorización y quitaría la trazabilidad).
- Resolver una **incidencia** devuelve la alerta a pendiente/en ejecución (la tarea original sigue por hacer); no la
  cierra.
