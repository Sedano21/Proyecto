# Ronda V151 – Merma de RAUMAK y Famipack, alertas de merma y registros de Calidad (07-dic-2026)

Observaciones del usuario:

- «Calidad debería poder modificar sus registros de calidad, porque pueden equivocarse.»
- «Sigue apareciendo la merma R1, R2, R3, Famipack y estos no tienen merma; también sigue saliendo como alerta.»
- «Para el caso de merma Cimbria sería bueno que se detalle producto y lote para un mejor seguimiento.»
- «La merma en RAUMAK es netamente por un mal manejo del proceso de fraccionado y el único responsable es el jefe de
  producción y el supervisor de producción. Esta alerta debería llegarle a la Jefatura de Operaciones para que lo revise
  con su personal a cargo. Piensa la lógica de las alertas: hay alertas que no deberían salirle a otras áreas.»
- «He cargado 2 fotos, de las cuales solo 1 se subió, y no puedo agregar más.»

## Qué se hizo

### Líneas sin merma
- El parámetro `lineas_sin_merma` agrega **R3** y **FAMIPACK** (`PARAMS_AGREGAR`, sin quitar R1 y R2).
- `parte.sin_merma` compara el parámetro con el código **y con el nombre** de la línea, porque Famipack se creó desde
  el módulo con su propio código.
- Esas líneas no abren la validación de merma de Calidad. Sus alertas de merma abiertas se cierran solas en la
  revalidación periódica, como en V124.

### Alerta de mal manejo (no va a Calidad)
- Tipo nuevo **MERMA_MAL_MANEJO**, «Merma en una línea que no debe botar merma», de prioridad ALTA.
- Va a la Jefatura de Operaciones y a la Jefatura de Producción. En el catálogo no existe un perfil de Supervisor de
  Producción.
- Se emite cuando un parte de RAUMAK o Famipack igual deja merma: producto con su descripción, lote, OF, % y kg.
  Desde `parte._alert_merma` y desde `production.register_report`.
- Parámetro `merma_tolerancia_lineas_sin_merma_pct` (0 = cualquier merma), como PROPUESTO.

### Validación de merma con producto y lote
La alerta `MERMA_VALIDAR` (p. ej. Cimbria) ahora trae el código y el lote en el título, y la descripción del producto,
el lote y la MP en el detalle.

### Registros de Calidad
- `calidad_v74.puede_corregir`:
  - la Jefatura y la Supervisión (`calidad.editar_registros`) corrigen cualquier registro;
  - **quien lo registró** (con `calidad.registrar`) corrige el suyo.
- Todo queda en el historial de ediciones y en auditoría.
- La corrección permite **agregar fotos o adjuntos** (varios) y **quitar** los marcados.

### Varias fotos a la vez
- En el selector de archivos (`static/v14.js`), un campo que acepta varios archivos ya no se limita a uno por fila: en
  la galería se pueden elegir varios de una vez.
- El campo muestra «N archivos: …» y «+ Añadir otro» sigue sumando filas.
- Antes, al elegir 2 fotos de la galería, se guardaba solo la primera.

## Pruebas

`tests/test_v151.py`:

- R3 y una línea Famipack sin validación de Calidad, con aviso a Operaciones y Producción;
- producto y lote en la validación de Cimbria;
- corrección por el autor, con fotos agregadas y quitadas;
- la pantalla de corrección subiendo 2 fotos.
