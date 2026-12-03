# Ronda V113 (03-dic-2026): velocidad de la máquina en el parte, RAUMAK 1 y 2, liquidación en SAP y carga de la programación por perfil

Respuestas del usuario a las consultas de V104 y una observación sobre la carga de la programación. Solo datos ficticios
en pruebas (`tests/test_v113.py`; actualizada `tests/test_ronda_23oct.py`). Parte de `5f896cd`; el punto de
recuperación local es la etiqueta `recuperacion/antes-v113`.

## 1. OEE de 146,6 % (opción C)
Respuesta: «que al momento que ingrese la nueva parte le pida ingresar o que le aparezca el campo para ingresar la
velocidad de la máquina, porque varía».

- **Nuevo parte:**
  - **Campo:** «Velocidad de la máquina» (und/min en envasado, kg/h en selección).
  - **Valor que se propone:** la velocidad configurada para esa máquina o línea y presentación (parámetro
    `velocidad_nominal`), y Producción la cambia si hoy es otra.
  - **Cuándo es obligatoria:** si no hay una configurada.
- **Al iniciar un parte programado:** el diálogo «Iniciar» también tiene el campo.
- **Al finalizar:** se puede corregir si cambió durante el proceso.
- **OEE:** el parte guarda su velocidad (columna nueva `production_reports.velocidad_maquina`, migración **0082**) y el
  OEE la usa en lugar de la nominal. Por eso el Rendimiento ya no sale por encima del 100 % cuando la máquina va más
  rápido que la velocidad configurada.
- **Parámetro nuevo:** `parte_pide_velocidad` (Sí).
- **Partes ya guardados:** no se recalculan; no se pidió.

## 2. Línea «RAUMAK 1 y 2»
Respuesta: «no bota merma, solo deja remanente; que permita seleccionar para ambas, pero al momento del registro por
separado».

- **Nuevo parte:** la opción **«RAUMAK 1 y 2 (se registra un parte por cada línea)»**.
  - Se registran (o se programan) **dos partes**, uno para R1 y otro para R2, con los mismos datos del producto, OF y
    turno.
  - La MP que ingresa y la velocidad son de cada máquina: los campos «R2» aparecen al elegir la opción.
  - Cada parte se finaliza por separado.
- **Sin merma:** R1 y R2 (parámetro nuevo `lineas_sin_merma`) no botan merma, solo dejan remanente.
  - Su parte no abre la validación de merma de Calidad ni la alerta de merma fuera de parámetro.
  - La alerta de destino pide definir solo el remanente.

## 3. Lo liquidado en SAP ya no se pide liquidar
Respuesta: «cuando Producción liquida en SAP se debería ver reflejado en el sistema; no le debería pedir liquidar…
elimina las alertas que ya se cumplieron».

- **Antes:** al finalizar, el parte quedaba «PENDIENTE: liquidación de la OF en SAP» hasta que alguien lo cambiara a
  mano.
- **Ahora:** cuando llega la liquidación de esa OF y producto (traída de SAP o registrada en el módulo), el parte pasa
  solo a **LIQUIDADO** («Liquidado en SAP (OF …, lote …)»).
- **Cuándo se revisa:**
  - al registrar cada liquidación;
  - además, cada minuto en las verificaciones (paso «alertas_resueltas»), para las que ya estaban.
- **Alertas de solicitudes ya cumplidas:** se cierran solas las de una solicitud de producción ya liquidada (solicitud
  enviada, requerimiento de Almacén, pre-solicitud por reposición, riesgo de plazo, receta observada).

## 4. Carga de la programación por perfil
Observación: «desde Sistemas se carga sin problemas, pero no desde Coordinador de Distribución, Asistente de Distribución
ni Jefe de Operaciones».

- **Reproducido con el archivo del usuario** (copiado fuera del repositorio, no se sube): con el código actual, el
  Coordinador y el Asistente cargan sus 5 rutas sin errores. Sus errores eran los de «OV ya está en otra ruta activa»,
  porque la carga anterior estaba confirmada; eso lo corrigió V112.
- **El Jefe de Operaciones no podía subirla:** no tiene el permiso de programar rutas.
- **Ahora:** suben la programación quienes programan rutas y quienes las editan con el lápiz (`distribucion.ruta_editar`:
  Coordinador y Asistente de Distribución y Jefe de Operaciones). El botón aparece en Programación y rutas.

**Dónde:**
- `models.ProductionReport.velocidad_maquina`, `migrations/versions/0082_v113.py`;
- `services/parte.py` (`start`, `finish`, `velocity`, `nominal_velocity`, `start_combinada`, `sin_merma`,
  `_alert_merma`);
- `services/production.py` (`marcar_partes_liquidados`);
- `services/alertas_vigencia.py`;
- `services/rutas_excel.puede`, `rutas_manual.create_manual`;
- vistas `produccion_mb2.part_new` y la de finalizar, `distribucion.routes_excel`;
- plantillas `prod_reports.html`, `part_detail.html`, `routes.html`;
- catálogo, bloque V113.

## Base de datos
- Migración **0082**: columna opcional `production_reports.velocidad_maquina`. Es aditiva: no cambia ni borra datos.
- Catálogo: parámetros `parte_pide_velocidad` y `lineas_sin_merma`.

## Pruebas
- `tests/test_v113.py`: 4 pruebas.
  - La velocidad de la máquina se pide, se propone y la usa el OEE.
  - RAUMAK 1 y 2 registra un parte por línea, sin merma.
  - Lo liquidado en SAP cierra el parte pendiente.
  - Sube la programación cada perfil después de una carga confirmada de Sistemas.
- `tests/test_ronda_23oct.py`: la línea TRUER sin velocidad configurada ahora indica la velocidad.
- Script del formulario del parte verificado (sintaxis).
- Pruebas relacionadas (52 archivos de producción, partes, liquidaciones, programación y alertas, más migraciones y
  configuración): 545 aprobadas.
- Suite completa: **981 passed, 1 skipped** (16 min; línea base 977 + 4 nuevas, sin regresiones).
