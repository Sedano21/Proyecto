# Ronda V221: rastreo de navieras por BL (17-dic-2026)

## Pedido del usuario

> Se maneja aproximadamente entre 5 y 6 líneas navieras (MSC, Hapag-Lloyd, ONE, ZIM, Evergreen, CMA CGM). Busca las APIs
> de cada una que sean gratuitas y úsalas para estar atentos a la fecha aproximada, porque cambian de fecha y ni
> enterados, y luego eso se vuelve roleo. Que se actualice automáticamente sin errores y que Operaciones esté enterado.

Respuestas del usuario:
- Son **clientes directos** de las navieras (tienen cuenta).
- Se registra en los portales la **Coordinadora de Importación**.
- Se rastrea por **BL**.
- La alerta va a **Gerencias, Jefatura de Operaciones, Jefatura de Logística, Coordinación de Logística y Supervisión de Almacén 1524 y 1560**.
- La frecuencia, la que se recomiende: **cada 12 horas** (dos veces al día). Las navieras actualizan la ETA a lo más una o dos veces por día, y así se gastan pocas consultas.

## Qué cambia

- **Migración 0091** (solo agrega columnas): `import_followups.naviera`, `bl_numero`, `nave` y `rastreo`.
- **Pantalla «Rastreo de navieras»** (Gestión → Importaciones, `/gestion/importaciones/rastreo`).
  - Cada importación en tránsito muestra naviera, **BL**, nave, **ETA original frente a la actual**, días de diferencia, semáforo, última consulta, error si lo hubo e historial de cambios.
  - La Coordinación de Importación registra la **naviera y el BL**.
  - Si la naviera no tiene API, registra la **ETA a mano**, con las mismas alertas.
  - Botón **«Consultar ahora»**.
- **Conector único DCSA Track & Trace** (`services/navieras.py`), el estándar que publican MSC, Hapag-Lloyd, CMA CGM y ZIM.
  - Consulta los eventos del BL.
  - La **ETA** es la llegada al último puerto: real si ya llegó, si no la estimada o la planificada.
  - La **nave** es la del zarpe en el puerto de carga.
  - Cada naviera necesita solo:
    - la **URL de su API** (parámetro `navieras_api`), que se obtiene al registrarse en su portal;
    - su **clave**, en la variable de entorno del servidor `NAVIERA_<CÓDIGO>_HEADERS` (JSON con las cabeceras que pide su portal). Nunca va en el código ni en la base.
  - Códigos: MSC, HLAG, ONE, ZIM, EGLV y CMA.
- **Actualización automática** (paso `navieras` del programador). Cada BL en tránsito se consulta cada `navieras_horas_consulta` horas (12). Una naviera caída no detiene a las demás: el error queda en la fila.
- **Alertas** a Gerencia General y de Operaciones, Jefatura de Operaciones, Jefatura de Logística, Coordinación de Logística, Supervisión de Almacén e Importación:
  - **IMPORT_ETA_CAMBIADA**: la naviera movió la ETA (prioridad alta si se atrasa). La llegada de la importación se actualiza y queda en su historial de status.
  - **IMPORT_ROLEO**: cambió la nave del BL (posible roleo), prioridad alta.
  - **IMPORT_NAVIERA_SIN_DATO** (a Importación y Coordinación de Logística): más de `navieras_dias_sin_dato` días (3) sin ETA.

## Qué falta para que se actualice solo (no es código)

1. La Coordinadora de Importación se registra en el portal de APIs de cada naviera y pide el acceso de rastreo (DCSA Track & Trace):
   - Hapag-Lloyd, CMA CGM y ZIM: autoregistro en su portal;
   - MSC: formulario de integración directa y acuerdo de datos;
   - ONE y Evergreen: por su ejecutivo de cuenta.
2. Sistemas pone la URL que entregue cada naviera en Configuración (`navieras_api`) y su clave en el servidor (`NAVIERA_<CÓDIGO>_HEADERS`).
   - El servidor debe poder salir a esas direcciones.
   - Estos cambios de configuración del servidor los autoriza el usuario.
3. Mientras tanto, la ETA se registra a mano y las alertas funcionan igual.

## Archivos

- `migrations/versions/0091_v221.py` y `app/models.py`.
- `app/services/navieras.py` (nuevo) y `app/services/scheduler.py`.
- `app/views/gestion_v24.py`.
- Plantillas `v221_rastreo.html` (nueva) y `base.html`.
- `app/catalogs.py`: alertas y parámetros.
- `tests/test_v221.py`: 4 pruebas.
- Handoff 00, 01 y 03: cabeza de migraciones 0091.

## V222: buscador en «Preparación (picking)»

> En el apartado de Picking poner buscador (cliente y número de OV).

- La pantalla **«Preparación por prioridad y corte»** (`/ov/preparacion`) tiene un buscador **«Buscar cliente u OV»** que filtra por:
  - nombre o RUC del cliente;
  - número de OV, del módulo o de SAP.
- Con el filtro, los clientes encontrados se abren solos.
- «Quitar filtro» vuelve a la lista completa.
- Si nada coincide, lo dice.
- Archivos: `app/views/comercial.py` (`preparation`), `app/templates/prep_list.html` y `tests/test_v222.py`.

## V223: el plan semanal en PDF se lee y se carga

> Ese es el plan semanal (el PDF del Jefe de Producción; no tienen el Excel).

**Antes (V216):** el PDF solo se guardaba como respaldo, porque al leer su texto plano las cifras de los días y de las líneas salían mezcladas.

**Ahora** (`services/plan_pdf.py`, con la librería `pdfplumber`) se lee el texto **con su posición** y se reconstruye la hoja:
- **Columnas:** cada día (LUNES 14/12 … DOMINGO) con su PROYECTADO y, cuando lo hay, el EJECUTADO.
- **Bandas por línea:** cada línea termina en su fila «Cuota …». Esas filas son totales y no se cargan.

| Fila del PDF | Línea del módulo |
|---|---|
| Cuota Truer | TRUER |
| Cuota IQ+ | CIMBRIA |
| Cuota Raumak's | R1 (Raumak 1 y 2) |
| Cuota Raumak | R3 |
| Cuota Famipack | FAMIPACK |
| Cuota total 500G y 5KG | ENV_MANUAL |
| Cuota 500G (procesamiento manual) | SEL_MANUAL |

- **Cada celda** «PRODUCTO cantidad KG/UND [ejecutado]» se vuelve una fila como las de la hoja PROGRAMACION:
  - los productos se escriben como en el maestro (« X 50KG» → « * 50KG»);
  - cuando el PDF pega el producto al número del día anterior («4,493.00UNDFRIJOL…»), el producto se asigna al día siguiente;
  - lo ejecutado queda en la observación.
- **La carga es la misma del Excel** (`plan_semanal.importar`):
  - las filas cuyo producto coincide con el maestro entran al plan diario, en kg o en unidades;
  - las demás se guardan marcadas en «Plan semanal»;
  - al volver a subir el plan se reemplaza el de esas fechas.
- **El PDF también queda como respaldo de la semana.**
- **Si el PDF no es la hoja semanal** (o es una foto escaneada), queda solo como respaldo y se pide el Excel.
- **Comprobado con el PDF del 14 al 19/12:**
  - 87 filas;
  - las sumas por día de Raumak 1 y 2 coinciden con su fila de cuota (7 000 und proyectadas y 11 375 ejecutadas el lunes; 14 000 el martes).
- **Archivos:**
  - `app/services/plan_pdf.py` (nuevo), `app/services/plan_semanal.py` y `app/views/produccion.py`;
  - `requirements.txt` (`pdfplumber`, se instala con la actualización del servidor);
  - `tests/test_v223.py` (PDF ficticio con el mismo formato).

## V224: «Avance del picking por cliente» plegable y solo del mes

> Así se ve, debes arreglarlo: ese apartado de avance del picking por cliente debería poder achicarse porque a veces trae mucha información, y lo de otros meses no debería aparecer, solo del mes.

- El cuadro de Programación de picking **se pliega y se despliega** tocando su título. El título dice cuántos despachos hay y cuántos atrasados.
- **Solo muestra los despachos de hoy, mañana y los días siguientes** (V225: «que salga solo las fechas de despacho donde estamos situados, de hoy y mañana y próximas fechas»). Ya no salen fechas pasadas, como los atrasados de septiembre.
- En el celular ya **no se apila** cada despacho en una tarjeta larga: es una tabla compacta, una fila por despacho, que se desliza de lado.
- `tests/test_v203.py` se actualizó a la regla nueva: el despacho de ayer ya no sale en el cuadro.
- Archivos: `app/views/almacen.py` (`_tablero_picking`), `app/templates/picking_schedule.html`, `app/templates/base.html`, `app/static/style.css` (versión 1.8.2) y `tests/test_v224.py`.
