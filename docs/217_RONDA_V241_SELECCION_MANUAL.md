# Ronda V241 (18-dic-2026): rol y parte de Selección Manual

Pedido: «crea un rol asistente de producción – selección manual… solo lo básico, stock y reservas, lotes y variantes,
producto fumigado almacenado, rotación y stock de seguridad, movimientos punto a punto… solo registrar línea de selección
manual. Revisa solo la hoja SEL. MANUAL… registrar similar pero entendible como un niño de primaria… hay campos
automáticos».

## Rol `ASIST_PROD_SEL_MANUAL` (Asistente de Producción – Selección Manual)
- Permisos: `dashboard.ver`, `alertas.ver`, `stock.ver` (Stock y reservas, Lotes y variantes, Rotación y stock de
  seguridad, Producto fumigado almacenado), `movimiento.solicitar` (Movimientos punto a punto) y el nuevo
  `produccion.sel_manual`. No ve el resto de Producción (planeamiento, liquidaciones, otras líneas).
- Su línea es solo `SEL_MANUAL` (`parte.lines_for`). El Jefe y los Asistentes de Producción también tienen el permiso.
- Usuario de demostración: `asist.selmanual`. En producción, el usuario real lo crea Sistemas con este rol.

## Hoja «SEL. MANUAL» → pantalla `/produccion/seleccion-manual` (`prod.sel_manual`)
Cada selección de la hoja es un bloque de 9 filas: arriba el lote y abajo una fila por selectora (y ZARANDA / EXTERNO).

| Hoja | Pantalla | Quién |
|---|---|---|
| FECHA, TURNO | Fecha, Turno (Turno 1, Turno 2, Feriado o domingo) | la encargada |
| MES | «Mes: diciembre» | automático |
| DESCRIPCION / CODIGO MP / CODIGO GR-MP | Grano (código MP o GR de la lista; el nombre sale solo) | la encargada |
| CALIDAD | Superior / Extra | la encargada |
| LOTE | Lote (lista de lotes con stock del grano, o escribir) | la encargada |
| PESO KG | Kg de cada saco (botones 40 y 50) | la encargada |
| SELECCION, HORA INICIO, HORA FINAL, REFRIGERIO | Nombre (lista de la **asistencia de Producción**: solo quienes tienen línea, sublínea o puesto «selección» / «selección manual»; primero las que vinieron ese día y sin las que faltaron; más ZARANDA y EXTERNO), Entró, Salió, Refrigerio | la encargada |
| # 1 … # 7 | Sacos llenos (en la hoja solo se usa # 1) | la encargada |
| SALDO - KG, TOTAL DESMEDRO (por fila) | Kg sueltos, Desmedro (kg) | la encargada |
| T. HORAS X COLA., TOTAL HORAS | Horas (por fila) y Horas trabajadas | automático |
| TOTAL DE SACOS | Sacos llenos | automático |
| TOTAL MP - KG = sacos × peso + saldo − desmedro | Kg seleccionados (MP) | automático |
| TOTAL DESMEDRO, TOTAL | Kg de desmedro, Total (MP + desmedro) | automático |
| % REND. GLOBAL, % DESM | % rendimiento, % desmedro | automático |
| RATIO = TOTAL MP / TOTAL HORAS | Kg por hora | automático |
| CLIENTE, OBSERVACION | Cliente, Observación | la encargada |
| OF | no está en su pantalla | la pone el asistente que liquida |
| ESTADO | «Aún se está seleccionando» (EN PROCESO) o «Ya terminó la selección» (PENDIENTE de liquidar) | la encargada; la liquidación (LIQUIDADO) la hace otro asistente de Producción: ella no liquida |

- Se guarda como parte de producción de la línea `SEL_MANUAL` (`ProductionReport`: `mp_kg` = kg seleccionados,
  `peso_entrada_kg` = total, `desmedro_kg`, `sacos`, `peso_saco_kg`, `saldo_mp_kg`, `colaboradores` con horas y kg por
  persona; la calidad va en `indicadores`). Lo ven el Jefe y los Asistentes de Producción en Partes y en productividad.
- Se puede volver a abrir para completar (p. ej. la hora de salida) mientras no esté liquidado o anulado. Si falta un
  dato, el mensaje dice qué falta y lo escrito se queda.
- En el celular cada selectora es una tarjeta (sin deslizar la tabla).
- Servicio: `app/services/sel_manual.py`. Prueba: `tests/test_v241.py`.

### Ajuste (18-dic-2026, tarde)
- Las casillas usan los mismos nombres de la hoja: FECHA, MES, TURNO, DESCRIPCIÓN, CÓDIGO GR / MP, CALIDAD, LOTE, PESO KG,
  SELECCIÓN, HORA INICIO, HORA FINAL, REFRIGERIO, # 1, SALDO - KG, TOTAL DESMEDRO, T. HORAS X COLA., TOTAL HORAS,
  TOTAL DE SACOS, TOTAL MP - KG, TOTAL, % REND. GLOBAL, % DESM y RATIO, cada automática con su fórmula escrita debajo.
- Las horas usan el reloj normal del celular o la computadora (sin el selector grande de flechas que se veía mal).

## V242 (18-dic-2026): hora de subida o registro en la lista de OV
Pedido: «para las OV debe salir a qué hora lo están subiendo o registrando… sale la fecha de subida pero no la hora».
En «Órdenes de venta» y en «Estado de las OV», debajo de la fecha de emisión sale «subida dd/mm hh:mm» (OV que llegó de
SAP: hora en que el módulo la recibió) o «registrada dd/mm hh:mm» (OV registrada en el módulo), en hora de Perú
(`SalesOrder.creado_ts`). La hora exacta en que Comercial la creó en SAP (campo DocTime) no se lee aún: cambiar la
lectura de SAP requiere autorización. Prueba: `tests/test_v242.py`.

## V243 (18-dic-2026): hora en que Comercial creó la OV en SAP
Autorizado por el usuario («Leer hora de SAP»). La lectura de OV abiertas de SAP pide también `DocTime`; la OV guarda
`sap_creado_ts` (fecha de emisión + esa hora; migración `0093`, aditiva) y la lista, el estado y el detalle de la OV
muestran «creada en SAP dd/mm hh:mm» además de «subida dd/mm hh:mm». Si SAP no aceptara el campo, la carga sigue como
antes (sin la hora) y queda un aviso en el registro. Las OV ya cargadas toman la hora en la próxima sincronización.
Prueba: `tests/test_v242.py`.

## V248 (18-dic-2026): cliente en la recepción de contenedores
Pedido: «en recepción de contenedores debe poder colocarse de manera escrita o de la data del SAP el cliente o añadir un
cliente si no se encuentra».
- Nuevo campo **Cliente** en el informe (`container_reports.cliente`, migración `0094`, aditiva): lista con los clientes
  del módulo (traídos de SAP; se busca por nombre o RUC) y los añadidos desde este informe; también se puede escribir.
- Si el cliente no está, aparece «No está en la lista: añadirlo para los próximos informes»: queda en el parámetro
  `contenedores_clientes` (no se crea un cliente comercial: ese tiene RUC, ubigeo y código correlativo de SAP y lo crea
  Comercial).
- Se ve en la lista de informes («Cliente / proveedor»), se busca y va en la última columna del Excel de la lista. En el
  formato CP-LOG-001 (Excel del informe) va en la fila 14, debajo de «Datos del producto» (fila libre: no mueve lo demás).
- Prueba: `tests/test_v248.py`.

## V251 (18-dic-2026): el Jefe y el Asistente de Producción lo ven, lo descargan en Excel y reciben alerta
Pedido: «lo que registra la asistente de selección manual, ¿dónde lo ve el Jefe de Producción y el Asistente de
Producción? Debe dejarlo descargar en Excel; cuando llene la información debe ser notificado con alerta a ellos».
- Lo ven en **Producción → Selección manual** (la misma pantalla; abajo «Selecciones registradas» con filtro Desde /
  Hasta) y también en **Partes de producción** (línea SEL_MANUAL).
- **Descargar Excel** (la encargada, el Jefe y el Asistente): como la hoja «SEL. MANUAL», un bloque por selección (datos
  del lote y totales en su primera fila) y una fila por selectora, con las mismas columnas (`sel_manual.excel`).
- **Alertas** al Jefe y al Asistente de Producción: «Selección manual registrada» (informativa) al registrarla y
  «Selección manual terminada: liquidar» cuando la encargada marca que terminó.
- Prueba: `tests/test_v251.py`.

## V254 (19-dic-2026): parte de producción: horas y lote al editar; hora de fin al finalizar
Pedido: «cuando se edita se debe poder colocar hora de inicio y hora fin; al dar finalizar, si finaliza ahora o modifica
la hora fin; y debe poder cambiarse el lote».
- **Editar el parte** (antes «Editar fecha y cantidad»): además de fecha y kg de MP, **hora de inicio**, **hora de fin**
  (solo si ya terminó) y **lote** (MP; y PT en envasado). Con resultados se recalculan rendimiento, desmedro, horas y
  OEE. Si la hora de fin es menor que la de inicio, terminó al día siguiente. Queda en la auditoría con el antes y después
  (`parte.edit_program`, `_editar_horas`).
- **Finalizar**: «¿A qué hora terminó?» → «Termina ahora» (por defecto) o «Terminó a otra hora» (no futura ni antes del
  inicio), para cuando se registra después de terminar.
- Prueba: `tests/test_v254.py`.

## V255 (19-dic-2026): la lista de colaboradores de Producción con líneas de nombre largo
Fallo reportado: «No se pudo guardar: la base de datos rechazó un dato (value too long for type character varying(20))»
al subir la lista de colaboradores. La columna LINEA traía textos de hasta 28 caracteres («SELECCIÓN AUTOMATICA TRUER»).
- `workers.linea` y `attendance.linea` pasan de 20 a 60 caracteres (migración `0095`, solo amplía; probada con
  `alembic upgrade head`).
- La lista de selectoras de la selección manual ya no toma a las de selección automática (Truer, Cimbria, IQ+).
- Prueba: `tests/test_v255.py`.

## V256 (19-dic-2026): pestañas del Excel en el Monitoreo; OF de SAP en el parte; alerta si pasa un día sin OF
Pedido: «en el monitoreo en tiempo real quieren que figuren las pestañas que encuentras en el Excel e ir viendo en una
tabla el listado general… en los partes, cuando se cierran, añadir número de orden de fabricación; eso lo buscas en SAP
para ver los datos, porque ya está liquidado cuando tenga número de OF… revisa las pestañas, columnas en cada pestaña y
llegue alerta si pasa un día y no registran orden de fabricación».
- **Monitoreo en tiempo real**: pestañas **General, ENV. MANUAL, ENVASADO R1 R2 R3, IQ+CIMB, TRUER, CANARIO SUMAQ y SEL.
  MANUAL** (las hojas de línea del Excel CONTROL DE PRODUCCIÓN), con el número de partes de cada una, filtro Desde/Hasta
  (por defecto los últimos 7 días) y una tabla con las columnas de esa hoja que tiene el parte (los «# 1 … # 20» van
  sumados en sacos o unidades). Tocar una fila abre el parte (`monitor_pestanas.py`). CANARIO SUMAQ: partes de envasado
  de productos SUMAQ. Las demás hojas del Excel (REQ, asistencia, OV, stock, etc.) no son de línea y no se incluyen.
- **OF del parte** (`parte_of.py`): al finalizar (campo opcional) o después («Registrar la OF», con «Buscar en SAP» para
  ver sus datos antes). Se busca en las liquidaciones traídas de SAP y, si no está, en SAP (solo lectura,
  ProductionOrders). Con la OF el parte queda **LIQUIDADO** y guarda los datos de SAP (producto, cantidades, estado,
  lotes); avisa si la OF es de otro producto o ya está en otro parte.
- **Alerta «Parte sin OF»** al Jefe y a los Asistentes de Producción si pasan `parte_of_horas_alerta` (24) horas desde
  que terminó el parte sin OF (revisión periódica); se cierra sola al registrar la OF.
- Prueba: `tests/test_v256.py`.

## V257 (19-dic-2026): eliminar un registro de Calidad con aprobación del Jefe de Calidad
Pedido: «en calidad, que el supervisor de calidad pueda eliminar registrando un motivo y le llegue la solicitud al jefe
de calidad; con su aprobación se elimina el registro».
- En el registro (p. ej. «Registro de control de fumigación de grano», REG-BPM-CAL-005 → «abrir el registro»): «Eliminar
  este registro». La **Supervisión de Calidad** escribe el motivo y envía la solicitud (permiso
  `calidad.eliminar_solicitar`); llega la alerta **«Aprobar eliminación»** a la **Jefatura de Calidad**
  (`calidad.eliminar_aprobar`), que aprueba (se elimina) o rechaza con comentario. La Jefatura también puede eliminar
  directamente con su motivo.
- Antes de eliminar, el registro completo queda copiado en la auditoría `CALIDAD_REGISTRO_ELIMINADO` (se puede
  recuperar). Lo que el registro ya cambió (p. ej. el estado del lote fumigado) no se revierte solo.
- Servicio `calidad_eliminar.py`. Prueba: `tests/test_v257.py`.

## V259 (19-dic-2026): asistencia con gráficos por área, evolución por colaborador y sugerencias de eficiencia
Pedido: «ver el gráfico del personal en asistencia en cada área… cómo fluctúa la asistencia, tardanzas y demás de cada
colaborador, y sugerencias de eficiencia: si en manual Teresa es más rápida seleccionando X producto, que ella lo haga,
y buscar especialización».
- Nueva pantalla **«Asistencia: gráficos y sugerencias»** (`/produccion/asistencia/analisis`, menú y botón en
  Asistencia), con filtro de área (las que ve el usuario), día y período (por defecto el mes):
  - **Control diario**: barras de asistencia, tardanza, falta, vacaciones, descanso médico y sin marcar.
  - **% de asistencia por día** (asistencia + tardanza sobre lo registrado), con el detalle al pasar el mouse y en tabla.
  - **Por colaborador**: % de asistencia, días de cada estado y la marca de cada día (A, T, F, V, DM).
  - **Sugerencias**: especialización (quién rinde más kg/h en cada producto en los partes con kg y horas por persona,
    p. ej. selección manual, frente al promedio del producto) y asistencia (3+ tardanzas, 2+ faltas, día de la semana
    con más faltas). Detalle de productividad por producto y persona.
- Servicio `asistencia_analisis.py` (solo lectura). Prueba: `tests/test_v259.py`.

### V260 (19-dic-2026): sin la pestaña CANARIO SUMAQ
A pedido del usuario se quitó la pestaña CANARIO SUMAQ (esos partes de envasado salen en ENVASADO R1 R2 R3). Cada
pestaña se arma con lo registrado en el módulo y se actualiza sola cada minuto (prueba en `tests/test_v256.py`).

## V261 (19-dic-2026): en el registro de fumigación se elige al final Conforme o No conforme
Pedido: «acá en Calidad debe salir al final para que seleccione, conforme o no conforme» (registro de control de
fumigación de grano, REG-BPM-CAL-005). Cambia la regla de V115 («en fumigación debe ser automático, no seleccionar»):
- Al final del formulario, antes de «Guardar registro»: **Resultado** → Conforme / No conforme (obligatorio en la
  pantalla). La evaluación automática queda guardada como referencia. Con «No conforme» se avisa a Calidad como siempre.
- Los registros que el módulo crea solo (p. ej. fumigación histórica) siguen con la evaluación automática.
- `tests/test_v115.py` se actualizó (regla cambiada por el usuario).

### V262 (19-dic-2026): la Supervisión de Calidad elimina sin pedir autorización
Pedido: «elimina la solicitud de autorización del Jefe de Calidad; que lo pueda hacer o autorizar el Supervisor de
Calidad registrando siempre un motivo». La Supervisión de Calidad recibe `calidad.eliminar_aprobar`: elimina el registro
directamente con su motivo (obligatorio), igual que la Jefatura, y puede autorizar una solicitud que haya quedado
pendiente. El registro completo sigue quedando copiado en el historial. `tests/test_v257.py` se actualizó (regla
cambiada por el usuario).

## V263 · Movimientos punto a punto: filtro por etapa, tabla, productividad e incidencias

Pedido: «agrega para poder filtrar Atendido, en proceso y culminado, y también para visualizar resumen en tabla, y ver
luego la productividad de cada persona y registro de incidencias».

- **Etapas** (`app/services/movimientos_resumen.py`, `etapa(m)`): *Sin atender* (nadie asignado), *Atendido* (ya tiene a
  quien lo hará, aún no empieza), *En proceso* (empezó con la foto del origen), *Culminado* (terminó con la foto del
  destino) y *Anulado*. Botones de filtro con su cantidad; cada tarjeta muestra su etapa.
- **Vistas**: Tarjetas (como antes) · Resumen en tabla · Productividad por persona · Incidencias. Las tres últimas usan un
  período Desde/Hasta (por defecto los últimos 7 días, según la fecha de solicitud).
- **Productividad**: por persona asignada o del equipo: culminados, minutos totales y promedio por movimiento (foto
  origen → foto destino), kg movidos, en proceso, asignados sin empezar e incidencias. Un movimiento entre varios cuenta
  para cada uno.
- **Incidencias**: en cada movimiento (no anulado), «Registrar incidencia»: tipo (parámetro
  `movimiento_incidencia_tipos`), qué pasó y foto opcional. Queda en el historial del movimiento (sin migración), avisa
  con la alerta `MOVIMIENTO_INCIDENCIA` a Coordinación de Almacén y montacarguistas y a quien solicitó.
- Pruebas: `tests/test_v263.py`.

## V265 · Partes: ¿ya se liquidó en SAP? y a qué hora, frente a cuando terminó el proceso

Pedido: «aquí (partes "Pendiente de: liquidación de la OF en SAP") se debe validar si se liquidó en SAP y traer la hora
en que se liquidó, en comparación al proceso cuando acabó».

- `app/services/parte_liq_sap.py` (solo LECTURA en SAP): busca los recibos de producción (InventoryGenEntries con línea
  BaseType 202) desde el día del parte, del mismo producto y con el lote del parte (lote PT o lote), o de su OF. Toma
  la fecha y hora del recibo (DocDate + DocTime; si el Service Layer no da DocTime, solo la fecha) y la OF
  (ProductionOrders → DocumentNumber).
- Si lo encuentra: guarda `indicadores["liq_sap"]` (OF, entrada, hora, minutos desde el fin del proceso) y, si el parte
  estaba PENDIENTE, lo pasa a LIQUIDADO con esa OF (como V256) y cierra la alerta «sin OF». Los partes liquidados con OF
  puesta a mano también traen su hora.
- Tarjetas de Partes, Monitoreo y detalle: «✅ Liquidado en SAP el 19/12 a las 16:40 · OF … · Terminó el proceso 14:35 ·
  se liquidó 2 h 5 min después de terminar», o «⏳ Aún no aparece liquidado en SAP · terminó hace …».
- Se revisa solo cada `parte_liq_sap_minutos` (30) para los partes de los últimos `parte_liq_sap_dias` (15), y con los
  botones «Ver en SAP si ya se liquidaron» (lista) y «Ver en SAP si ya se liquidó (y a qué hora)» (detalle).
- Pruebas: `tests/test_v265.py` (SAP simulado; se comprueba que solo se lee).

## V266 · Informe de estibas: «Productos varios»

Pedido: «en la casilla de producto o servicio debe salir la opción "Productos varios" y solo agregar la cantidad»; luego:
«no debió ser un botón, debió ser una opción del select». En la lista que se abre al tocar «2. Producto o servicio», la
primera opción es **PRODUCTOS VARIOS** (atributo `data-sug-extra` en `v130.js`, que antepone opciones fijas a los
productos); se elige y solo se pone la cantidad (el peso por presentación es opcional). El informe se puede editar
siempre (lista → número o lápiz). Prueba: `tests/test_v266.py`.

## V267 · Páginas lentas (Sistemas)

Pedido: «ver por qué tanto se demoran las pantallas de carga». Cada página que pasa de `pagina_lenta_seg` (1,5 s) queda
en `instance/paginas_lentas.jsonl` con pantalla, usuario, segundos y número de consultas a la base; «Sistemas → Páginas
lentas» (`/sistemas/paginas-lentas`) las resume por pantalla. La cabecera Server-Timing trae también las consultas.
Además, el filtro de alertas del personal de 1524 (V264) lee los tipos de producto de todas las OV con alerta en una
sola consulta por página (antes, una por OV y producto). Prueba: `tests/test_v267.py`.

## V268 · «Mi ruta» del chofer, fácil de entender

Pedido: «que la vista de los choferes sea más fácil de comprender y didáctica, como para niños de primaria o inicial».
Sin cambiar la lógica de la ruta:
- El chofer (rol CONDUCTOR) entra directo a «Mi ruta» al abrir el sistema (si «inicio_por_rol» no le fija otra cosa).
- Pasos con dibujos grandes: 📦 Cargar · 🚚 Salir · 🤝 Entregar · 🏁 Terminar (los que faltan, en gris).
- Cartel amarillo **«👉 Ahora te toca»** con una frase sencilla y el botón que debe tocar: revisar la carga (cuántas
  guías van), prepararse para salir, el cliente que sigue (nombre, dirección, cita, qué tocar y «⬇ Ir a este cliente»)
  o «🏁 ¡Muy bien! Terminaste la ruta». En la práctica cambia con los pasos simulados.
- En la lista de clientes: etiqueta **👉 AHORA** en el que toca y **✅ LISTO** en los atendidos.
- Prueba: `tests/test_v268.py`.

## V271 · Alertas: lista simple

Pedido: «la vista de las alertas no lo hagas tan complicado; todo como si lo fuera a entender un niño». La lista pasa de
una tabla de 7 columnas a **tarjetas**: color y dibujo de urgencia (🔴 urgente · 🟠 normal · 🔵 puede esperar), el título,
«👉 Tienes que hacer algo» o «ℹ️ Solo para que sepas», quién la tiene y una línea con fecha, área y estado. Los filtros
quedan guardados en «🔎 Buscar o filtrar» (se abren solos si hay un filtro puesto). Prueba: `tests/test_v271.py`;
`tests/test_v85.py` se ajustó por V268 (el chofer entra directo a «Mi ruta»).

## V274 · Control diario de asistencia: a tiempo + tardanza en una sola barra

Pedido: «en asistencia, en la misma barra, los que llegaron a tiempo y de otro color los de tardanza; la suma de ambos
debe salir en asistencia porque los tenemos en planta». En «Análisis de asistencia» el Control diario muestra arriba
«20 de 24 están en planta (18 a tiempo y 2 con tardanza)» y una barra **Asistencia** apilada (verde: a tiempo; amarillo:
tardanza) con el total encima. Separadas, las ausencias: faltas en rojo, vacaciones y descanso médico en azul, sin marcar
en gris, con su leyenda. V275: se quitó «Sin marcar» (confundía). Prueba: `tests/test_v259.py::test_v274_…`.

## V277 · RAUMAK 1 y 2: un parte por máquina o uno solo

Pedido: «cuando selecciona R1 y R2, se debe poder seleccionar si elaboran un solo parte por ambos o partes distintos».
Decisión del usuario: el parte único queda en una línea propia «RAUMAK 1 y 2». Al elegir «RAUMAK 1 y 2» en el nuevo parte
sale «¿cómo registran?»: **Un parte por cada máquina** (como antes, V113: dos partes R1 y R2) o **Un solo parte para las
dos** (código de línea `R1+R2`, tipo ENVASADO, la MP que ingresa es el total de las dos y la velocidad para el OEE es la
suma de las dos máquinas; sin merma como R1 y R2). Lo ve quien ve R1 y R2 (lista, monitoreo, OEE).
`tests/test_v277.py`; `tests/test_v103.py` y `tests/test_ronda_23oct.py` actualizados (la lista de líneas visibles ahora
incluye R1+R2).

## V278 · Guías con detalle: todas las guías

Pedido: «en guías deberíamos poder visualizar todas las guías, así no estén relacionadas con una OV: también las
internas o de cualquier denominación». Antes solo salían las guías SUNAT cargadas y las pre-guías de las OV. Ahora
también las que solo están en SAP: **entregas** (SapMovement GUIA) y **traslados entre almacenes con guía** (nuevo:
`sap_v31.rows_traslados` lee StockTransfers con folio, solo lectura, al «Actualizar con SAP»; la primera vez trae todo el
período), sin repetir las que ya salen. Los traslados no cuentan como venta en el stock sin rotación ni como consumo en
costos. Prueba: `tests/test_v278.py`.

## V281 · Ver y descargar en PDF la guía de traslado desde «Guías con detalle»

Pedido: «ya me sale la guía (T003-836), pero no puedo hacer clic y visualizar el PDF de la guía desde el módulo; la idea
es poder visualizar y descargar desde el módulo». El número de cada guía de SAP (entrega o traslado) ahora abre la vista
de la guía (`com.sap_guide`, que acepta también traslados: `ov_sap.guia_sap(…, tipo="TRASLADO")` lee
StockTransfers en solo lectura, con lotes y «Traslado origen → destino») con **Imprimir** y **PDF**. Se corrigió el
botón PDF, que perdía el número de la guía al abrirse desde «Guías con detalle». Es la representación del módulo con
los datos de SAP; el comprobante electrónico SUNAT se imprime desde SAP o el OSE. Prueba: `tests/test_v278.py`.

## V282 · La guía de SAP, tal cual, desde el módulo

Pedido: «al generarse el PDF o imprimir debe quedar tal cual lo hace SAP; no indicar que entre a SAP; todo debe
visualizarse e imprimirse desde el módulo» (adjuntaron el PDF de SAP de la guía T003-836: mismo modelo que la guía de
venta; la de traslado se distingue por la serie T003).
- **PDF original de SAP**: si la guía tiene el PDF adjunto en SAP (`AttachmentEntry` → `Attachments2`), se ve dentro
  del módulo, se abre en otra pestaña y se descarga (`/ov/guia-sap/<docentry>/pdf-sap`, `ov_sap.pdf_de_sap`,
  `ServiceLayer.descargar`; solo lectura). Es el mismo archivo de SAP, con su QR y código de validación.
- **Si SAP no tiene el PDF adjunto**: la guía se arma con el formato impreso de la empresa (`_guia.html`, el mismo de
  la pre-guía, ahora como el de SAP: recuadro azul, N° de orden de compra, ubigeo de partida y llegada, modalidad,
  motivo y peso total en una fila, código de validación si SAP lo tiene en sus campos), llenado con los datos de SAP
  (`guia_formato.armar`: destinatario y RUC, partida y llegada de los campos de la guía o del almacén, lotes con FP y
  FV, transportista, placa y licencia). Se imprime o guarda en PDF con «Imprimir / guardar PDF». Se quitó el texto que
  mandaba a imprimir desde SAP.
- No se pudo comprobar aquí si la base de SAP guarda el PDF como adjunto de la guía: si no lo guarda, se usa el formato
  del módulo (sin el QR, que lo genera SAP/OSE).
Pruebas: `tests/test_v278.py`.

## V283 · Todas las guías abren la guía de SAP

«Así para todas las guías, ¿correcto?»: en «Guías con detalle», además de las entregas y traslados de SAP, las guías
SUNAT cargadas al módulo que están en SAP y las pre-guías ya enviadas a SAP abren la guía de SAP (con su PDF adjunto
de SAP o el formato igual al de SAP). Las que no están en SAP siguen llevando a la lista de guías SUNAT o a la OV.
Prueba: `tests/test_v278.py`.

## V285 · El choque al guardar se reintenta solo

Reporte: «sale el fallo (StaleDataError: UPDATE on stock_lots expected 1 row; 0 matched) y al volver a enviarlo se
guarda normal». Pasa cuando dos personas, o la actualización con SAP, cambian el mismo lote al mismo tiempo: la base
rechaza todo (nada se guarda) y al reenviar ya lee el lote actualizado. `common._con_reintento` (usado por `act`)
reintenta solo, hasta 3 veces, ante StaleDataError o un bloqueo de la base, antes de mostrar el fallo. Prueba:
`tests/test_v285.py`.

## V286 · Checklist vehicular: daños con foto o en el dibujo (o las dos)

Pedido: «que sea opcional marcar dónde son los daños; una de dos: que tomen foto a los daños o que marquen en los
dibujos, cualquiera, o si quieren los dos». En el checklist de salida y retorno se agregó «📷 Fotos de los daños»
(`VehicleChecklist.fotos["danos"]`, cuentan como observación y se ven en el checklist registrado). En los dos checklists
(ruta y diario) el paso dice, simple: «🚗 ¿El vehículo tiene algún daño? Muéstralo como prefieras: tómale una foto,
márcalo en el dibujo, o las dos. Si no tiene daños, sigue de largo». Todo opcional. Prueba: `tests/test_v286.py`.

## V287 · Pantallas más rápidas: el número de alertas y el aviso de nuevas

Con la captura de «Sistemas → Páginas lentas» de producción (7 días): `alertas/estado.json` (la consulta automática de
cada pestaña para el aviso de nuevas alertas) 2049 veces, 6,3 s en promedio, hasta 76 s; y casi todas las pantallas
lentas con ~6.600 consultas, lo que cuesta recalcular el número rojo de alertas. Las alertas cambian a cada rato
(sincronización con SAP), así que la huella casi nunca se repetía y todo se recalculaba en cada página.
- El número rojo y el aviso de nuevas se reusan por usuario hasta `alerta_estado_cache_seg` (30 s) aunque haya cambios;
  tras una acción de la misma persona (atender, cerrar, asignar) se recalculan al instante (`alerts.olvidar_usuario`
  desde `act`). En las pruebas no se reusa.
- El aviso de nuevas pregunta «¿la puede accionar?» solo en las alertas dirigidas al usuario y lee las alertas de los
  últimos 200 movimientos en una sola consulta (antes una por movimiento).
- El registro de páginas lentas guarda también **qué tabla se consulta más** (columna «Tabla más consultada»), para
  atacar la siguiente.
Prueba: `tests/test_v287.py`.

## V289 · «Armar programación» en el Cuadro de despacho

Pedido: «en el cuadro de despacho, al coordinador y asistente de distribución (y coordinador de operaciones) debe
salirles un botón "Armar programación", como un Excel: lo arma, le da guardar, se guarda y carga lo que va armando; lo
puede editar las veces que quiera; asigna lo mismo que en su Excel y lo puede descargar en Excel; jalable o arrastrable,
bonito, con el mismo formato de su Excel; sencillo como para un niño de primaria».
- Botón «🧩 Armar programación» en el Cuadro de despacho (quien tiene `distribucion.programar` o
  `distribucion.ruta_editar`: Coordinación y Asistencia de Distribución, Jefatura de Operaciones…).
- Pantalla `/operacion/despacho/armar` (`v22.build_schedule`, `services/programacion_armada.py`): pasos 1-2-3-4,
  botones grandes; la hoja con los colores de su Excel (día y fecha, vehículo con 🚚 Placa, 👤 Chofer, 🧑‍🤝‍🧑 Auxiliar(es),
  kg cargados frente a la capacidad, en rojo si se pasa) y sus clientes (cliente, peso, dirección, N° viaje con el
  punto automático «1ER VIAJE - 2DO PTO»). Las filas se **arrastran** entre vehículos (o «Mover a…» en el celular).
  Abajo «📦 Clientes por programar» (las OV de la fecha que aún no están en un vehículo) y «➕ Agregar cliente sin OV».
- «💾 Guardar» (historial `PROGRAMACION_ARMADA` por fecha, sin cambiar la base; se abre siempre la última y avisa si
  hay cambios sin guardar), «⬇ Descargar Excel» con su mismo formato (PLACA combinada · OV · CLIENTE · PESO · DIRECCIÓN ·
  N° VIAJE · CHÓFER · AUXILIAR(ES)) y «✅ Crear las rutas»: ese Excel pasa por la revisión de «Programación en Excel»
  (mismas reglas; se revisa y luego se aplica).
- `rutas_excel.leer_empresa` ahora también lee el formato con columnas CHÓFER y AUXILIAR(ES) (además de PERSONAL), así
  que también pueden subir directamente ese Excel.
Prueba: `tests/test_v289.py`.

## V290 · Armar programación: panel al costado, check list, traslados y OV fuera de fecha

- **Panel al costado** «📦 Clientes y OV para el dd/mm»: por defecto la fecha es el **siguiente día hábil**
  (`siguiente_habil("Distribución")`), como se programa con un día de adelanto. Se arrastran al vehículo.
- **Check list**: ☑ en cada OV, «Marcar todas» y «Pasar las marcadas a [vehículo] ➡ Pasar» (muestra cuántas y los kg).
- **Traslados**: los traslados abiertos (`rutas_manual.open_transfers`) aparecen como «🔁 Traslado origen → destino»
  con su peso; el Excel lleva la columna **TRASLADO** y el importador (`rutas_excel`) la lee (también «N° TRASLADO»,
  «CHÓFER», «AUXILIAR(ES)») y pone el traslado en la ruta.
- **OV fuera de fecha**: «🔎 Buscar OV o cliente» (GET `?buscar=`, `programacion_armada.buscar`) encuentra cualquier OV
  abierta programable de cualquier fecha por número, N° SAP o cliente (sin tildes), y «➕ Agregar» la pasa al panel.
  El importador acepta una OV cuya fecha de despacho es otra, con el aviso «su fecha de despacho era el …».
- Rapidez: la pantalla con 60 OV abiertas carga en 0,05 s (42 consultas); el buscador, 0,01 s (15 consultas).
- Pruebas: `tests/test_v289.py` (4).

## V292 · Armar programación: arreglo de «Agregar vehículo», vehículos y choferes registrados, menos emojis

- Pedido: «no tantos emojis, en agregar no sale nada, los vehículos ya se tienen registrados en el módulo y choferes
  también, y lo primero que tienen que salir es los clientes con OV para despacho con esa fecha (se programa un día antes)».
- **Falla corregida:** en V290 la barra («Agregar vehículo», «Guardar») quedó fuera del contenedor que escuchaba los clics
  y no hacían nada. Ahora todo está dentro de `[data-armar]`.
- **Agregar vehículo** abre «Elige el vehículo» con los vehículos registrados (placa, descripción, capacidad y chofer
  habitual). Al elegir uno se pone su **chofer habitual**. En la tarjeta, Placa y Chofer son listas desplegables de lo
  registrado (`programacion_armada.catalogos`: chofer habitual y disponible).
- **Orden de la lista:** primero las OV con despacho ese día (ordenadas por cliente), luego las atrasadas (etiqueta
  «Atrasada dd/mm») y al final los traslados, que se muestran igual que las OV.
- El botón del Cuadro de despacho abre la programación del **siguiente día hábil**, salvo que se esté viendo un día
  futuro.
- Se quitaron casi todos los emojis de la pantalla.
- Pruebas: `tests/test_v289.py` (5).

## V294 · Armar programación: una sola hoja como su Excel

- Pedido (con dibujo): «algo más entendible»: una hoja con columnas PLACA | CLIENTE | PESO | DIRECCIÓN | N° VIAJE |
  CHOFER | AUXILIAR, cada vehículo como un bloque de filas, y al costado «CLIENTES» con casillas por OV.
- La hoja es una sola tabla (`.v294-hoja`): fila del día, encabezados y un bloque por vehículo. La placa (con kg/capacidad
  y «Quitar vehículo»), el chofer y los auxiliares van una sola vez por vehículo, a la izquierda y a la derecha. Cada OV es
  una fila (cliente y N° de OV, peso, dirección editable, N° de viaje y punto). ✕ la devuelve a la lista.
- Lista del costado «CLIENTES»: cada cliente una vez, con sus OV debajo, cada una con casilla. La casilla del cliente marca
  todas sus OV. Se arrastra una OV o el cliente entero (todas sus OV) al vehículo, o se marcan y se pasan con «Pasar».
- Probado en el navegador: marcar el cliente y pasar, arrastrar el cliente entero, mover una fila de un vehículo a otro;
  sin errores. Pruebas: `tests/test_v289.py` (título «CLIENTES» actualizado).

## V295 · Vista previa de la guía para SAP (sin enviarla)

- Pedido: «me puedes generar una vista como si estuviera generando una guía desde el módulo para el SAP, para poder
  revisarlo sin necesidad de mandarlo a SAP porque puedo hacerlo mal».
- En la pre-guía: botón **«Ver cómo quedaría en SAP»** → `/distribucion/preguia/<oid>/vista-sap`
  (`dist.preguia_sap_preview`, mismos permisos que la pre-guía).
- Muestra:
  1. si SAP la aceptaría o qué la haría rechazar (OV no está en SAP, cliente sin código SAP, sin cantidades, sin fecha,
     lote por liquidar / traslado pendiente, muestra, serie 001 sin correlativo, suma de lotes distinta, más de lo que
     queda en la OV) y avisos (sin lote, transporte sin placa/conductor, escritura en SAP desactivada);
  2. los datos que irían a SAP en palabras simples y los productos con sus lotes;
  3. la guía como se imprimiría, marcada «VISTA PREVIA · NO ENVIADA A SAP», con botón para imprimir o guardar en PDF;
  4. el envío técnico (JSON) para Sistemas.
- **No escribe nada en SAP.** Usa lo mismo que el envío real: `sap_sl.delivery_body` (separado de `push_delivery`) y
  `guia_datos.propuesta`. Con «Leer de SAP los campos de la localización» lee (solo lectura) los campos que se agregarían.
- Servicio `app/services/guia_vista_previa.py`. Pruebas: `tests/test_v295.py` (comprueba que no se llama a SAP).

## V296 · Páginas lentas: «¿Desde dónde?» y Guías con detalle más rápida

- Captura de producción (7 días): `main.alerts_status` 2730 veces, 4,9 s promedio (máx. 69 s), hasta 6943 consultas
  (stock_lots×2348, repack_requests×2200, products×527); el inicio, picking y alertas con el mismo patrón;
  `v22.guides_detail` hasta 10 470 consultas (products×10 392).
- **Guías con detalle:** la descripción del producto de cada fila de SAP se consultaba en la base fila por fila
  (`setdefault(code, _desc(code))` evalúa `_desc` siempre). Ahora todas en una consulta, y la pantalla calcula el detalle
  una sola vez (antes dos: una para las filas y otra para la lista de estados; `guias_v86.filtrar`).
- **Estado de alertas:** no se reproduce aquí: con 831 alertas abiertas de todos los tipos y entidades, y con todos los
  perfiles, hace 16–37 consultas. La captura de 7 días puede incluir registros de antes de V272/V287. Para encontrar la
  causa sin adivinar, el registro de páginas lentas ahora anota, para las tablas más consultadas, **desde qué líneas del
  código** se repiten (muestra de la pila al llegar a 30 consultas de la misma tabla). En «Páginas lentas» se ve en
  «¿Desde dónde?».
- Pruebas: `tests/test_v296.py`.

## V297 · Armar programación: por qué un vehículo sale «no disponible» y columna DIRECCIÓN en pantallas angostas

- Pregunta: «¿por qué sale la CBB no disponible?». Un vehículo sale «no disponible» si en **Distribución → Flota** tiene
  «Disponible: No» (lo marcó alguien o se cargó sin capacidad) o si tiene una **avería grave sin cerrar** (al reportarla
  se saca de servicio). Ahora «Elige el vehículo» dice el motivo (`programacion_armada._motivo_no_disponible`).
- En pantallas angostas la columna DIRECCIÓN quedaba sin espacio y desaparecía: la hoja tiene ancho mínimo y se desliza
  de lado.
- Pruebas: `tests/test_v289.py::test_v297_motivo_de_vehiculo_no_disponible`.

## V299 · Armar programación: vehículos fijos, EXTERNO y RECOJO EN PLANTA

- Pedido: «también debemos poder jalar externo y recojo en planta, pero que sea fijo, en vez de estar agregando uno por
  uno; asimismo falta dirección; en nombre de ECOFER también falta si es externo».
- La hoja ya trae, fijos y en orden, **todos los vehículos disponibles** registrados en Flota (marca y placa, como en su
  Excel), luego **EXTERNO** y **RECOJO EN PLANTA**. Lo guardado se pone en su bloque. «+ Otro vehículo» agrega uno no
  disponible si hace falta. Solo se guardan los bloques con clientes.
- **EXTERNO:** casilla «Empresa (ej. ECOFER)», placa opcional y chofer escrito a mano. En el Excel sale «EXTERNO -
  ECOFER» (el importador lo reconoce como transporte externo: placa y chofer se regularizan después).
- **RECOJO EN PLANTA:** las OV con modalidad RECOJO de esa fecha (o atrasadas) entran solas a este bloque. Sale en el Excel
  descargado, pero **no** en el que crea las rutas (`excel(..., para_rutas=True)`): el cliente recoge.
- **DIRECCIÓN:** todas las columnas tienen ancho fijo (DIRECCIÓN 230 px) y la hoja se desliza de lado en pantallas
  angostas.
- Pruebas: `tests/test_v289.py::test_v299_externo_y_recojo_en_planta`.

## V300 · Armar programación: varios auxiliares por vehículo

- Pedido: «en auxiliares también puede haber más de 1 auxiliar».
- En cada vehículo los auxiliares se eligen uno por uno de la lista de auxiliares de despacho («+ Agregar auxiliar»), u
  «Otro (escribir)…». Se ven como etiquetas con ✕ para quitarlos. La lista avisa «(ya en otro vehículo)».
- Se guardan separados por coma, como ya lo leía el importador de rutas. Pruebas: `tests/test_v289.py::test_v300_varios_auxiliares`.

## V301 · Armar programación: fecha de despacho, ojito, dirección editable y buscador con guiadas

- Pedido: «en dirección debe poder editarlo; las OV que traen al costado ¿son las que se despachan el día del
  calendario?; también esas OV deben salir con su fecha de despacho, y un ojito para que se despliegue un pop-up y revise
  si no está seguro; en el buscador igual debe poder seleccionar de otras fechas (atrasadas o adelantadas); también
  debe poder seleccionar las que han sido guiadas».
- La lista del costado trae las OV con despacho el día elegido y las **atrasadas** (antes y sin despachar), marcadas.
  Cada OV muestra «Desp. dd/mm» (en rojo si está atrasada) y «Guiada» si ya tiene guía. En la hoja también.
- **Ojito:** en la lista, en la hoja y en el buscador. Abre una ventana con cliente, RUC, fecha de despacho, estado
  (guiada y su guía), dirección, modalidad, OC, peso y productos (cantidad, kg, despachado), y un enlace a la OV completa.
  GET `?ov_info=` (`programacion_armada.info_ov`).
- **Buscador:** OV de cualquier fecha (atrasadas o adelantadas) y también las **guiadas** de los últimos 60 días
  (`programacion_armada.buscar`). Muestra la fecha de despacho y si está guiada o es recojo.
- **Dirección:** casilla con borde, editable en cada fila.
- Pruebas: `tests/test_v289.py::test_v301_buscador_con_guiadas_y_ojito`.

## V302 · Pre-guías: filtro por fecha de despacho y registro del picking

- Pedido: «en las pre-guías debe salir un calendario arriba para filtrar por fecha de despacho; de igual modo debe estar
  registrado los pedidos pickados y validados por el líder operativo o asistente de almacén».
- Arriba: «Fecha de despacho» (calendario) y botones Hoy / Mañana / Todas (`?despacho=`). Filtra las pre-guías por validar
  y las guías validadas de esa fecha.
- En cada despacho, «Picking:» por OV: quién picó (los que registraron, o los asignados), cuándo terminó y **quién validó**
  el picking con fecha y hora (en verde), o «Por validar» / «Devuelto para corregir» (en rojo).
  `guides.registro_picking(o)`.
- Pruebas: `tests/test_v302.py`.

## V303 · Facturación y notas de crédito: no se suma el documento de cancelación de SAP

- Reporte: «en SAP sale así y en nuestro módulo es diferente porque no estás agarrando bien la facturación y notas de
  crédito» (status al 22/12 10:00: facturación al 21/12 S/ 3,572,146.89; NC −S/ 372,788.02; total S/ 3,199,358.87).
- La fórmula del módulo es la misma (facturas − NC, con IGV, DocTotal en soles). Causa encontrada: al **anular** una
  factura o NC, SAP marca la original (Cancelled = tYES) y crea un **documento de cancelación** del mismo tipo
  (CancelStatus = csCancellation, Cancelled = tNO). El módulo descartaba la original pero **sumaba el de cancelación**
  como una factura (o NC) más.
- Ahora se lee también CancelStatus y se descartan ambos (`facturacion_sap.anulado`). Si la versión de SAP no tuviera ese
  campo, se lee como antes. La próxima sincronización (mes en curso y anterior) borra los ya guardados.
- Además: el inicio cuenta hasta HOY (incluye lo facturado el 22/12 en la mañana); el reporte de Comercial es al 21/12.
- Pruebas: `tests/test_v303.py`.

## V304 · Cómo va la empresa: facturación y NC como el reporte de Comercial (sin IGV y al día anterior)

- Comparación con el status de Comercial al 22/12 10:00 (captura del módulo):
  - NC: Comercial S/ 372,788.02 = módulo **sin IGV** S/ 372,788 (con IGV S/ 402,878).
  - Facturación: Comercial S/ 3,572,146.89 ≈ módulo sin IGV S/ 3,577,402 (con IGV S/ 3,752,992); la diferencia
    (≈ S/ 5,255) es lo facturado el 22/12 en la mañana.
  - Total: Comercial S/ 3,199,358.87 ≈ módulo sin IGV S/ 3,204,614 (con IGV S/ 3,350,114).
  - Conclusión: los datos sí estaban; el módulo mostraba CON IGV y HASTA HOY, y Comercial reporta SIN IGV y AL DÍA
    ANTERIOR.
- Las tarjetas ahora son «Facturación al dd/mm (SAP, sin IGV)» y «Notas de crédito al dd/mm (SAP, sin IGV)», al día
  anterior (el 1.° del mes, hasta hoy), con dos decimales. La frase trae el valor con IGV y lo facturado hoy aparte. La
  variación contra el mes anterior es al mismo corte y sin IGV.
- Pruebas actualizadas (el usuario cambió la regla): `tests/test_v52.py`, `tests/test_v55.py`.
- Pendiente de definir con el usuario: pedidos atrasados de diciembre, pendientes del 22 al 26/12, perdido, fill rate y
  OTIF (el módulo usa otras bases; ver la respuesta del 22/12).

## V305 · Programación en Excel: la fecha del archivo manda

- Reporte: «¿por qué es desigual la carga de unidades con las rutas de despacho? Debe ser igual» (con el cuadro de
  despacho del 22/12).
- Causa: la programación del MARTES 22/12 se subió el 21/12 en Distribución → Programación en Excel, que usaba por
  defecto la fecha de HOY: las rutas (p. ej. #323 de la AWT-415) se crearon para el 21/12. Carga de unidades (de ayer a
  mañana) la mostraba; el Cuadro de despacho del 22/12 no, y en su lugar salían las propuestas automáticas (#299, #304).
- Ahora: la fecha que trae el Excel en sus primeras filas (p. ej. «22/12/2026») manda, con un aviso
  (`rutas_excel.fecha_del_archivo`). La pantalla abre por defecto en el siguiente día hábil.
- Lo ya creado con la fecha equivocada no se toca solo (son datos reales): se vuelve a subir el Excel (queda para el
  22/12) y se anulan las rutas del 21/12.
- Además, en ese Excel el chofer «ERNIQUE» y el auxiliar «TERRY» no coinciden con nadie registrado: la ruta queda sin
  chofer ni auxiliar (aviso en la revisión).
- Pruebas: `tests/test_v305.py`.

## V306 · Programación: chofer escrito (externo) y apodos del personal

- Respuesta del usuario: «el chofer Enrique es externo creo porque uno se accidentó; Terry sí está pero está con otro
  apodo».
- **Chofer externo u ocasional:** en «Armar programación», la lista de choferes tiene «Otro (escribir)…». Si va a manejar
  seguido, conviene registrarlo en Distribución → Flota → Conductores con «Externo: Sí» (así la ruta queda con su chofer).
- **Apodos:** parámetro `apodos_personal` (Configuración, grupo Distribución) `{"APODO": "Nombre registrado"}`. Al subir
  el Excel, el apodo se reconoce como esa persona (`rutas_excel._buscar`), y en las listas de chofer y auxiliares sale
  «Nombre («APODO»)».
- Pruebas: `tests/test_v305.py::test_v306_apodo_y_chofer_escrito`.

## V307 · Indicadores comerciales como los calcula Comercial (Mayoristas y Demás canales)

- Fórmulas del usuario (22-dic-2026):
  - **Atrasado:** OV abiertas con despacho ya pasado (en el periodo): solo lo que falta entregar (hay parciales).
  - **Pendiente:** OV abiertas con despacho de hoy al fin del periodo: lo que falta entregar.
  - **Perdido:** lo cerrado y no entregado: de las OV cerradas (o líneas cerradas), solo los ítems no entregados.
  - **Fill rate:** de las OV subidas (emitidas) en el periodo, cuántas se entregaron completas (aunque sea en varias
    fechas).
  - **OTIF:** de las OV con despacho en el periodo (ya vencidas al corte: ayer), cuántas salieron completas y a tiempo
    (lo guiado hasta su fecha de despacho cubre todo lo pedido).
  - Dos indicadores: **Mayoristas** (GR y MP) y **Demás canales** (MQ y PT), más el total; detalle por canal, cliente y
    ejecutivo (clic) y las OV de cada uno.
- Pantalla `/gestion/indicadores-comerciales` (`v24.commercial_indicators`, menú «Indicadores comerciales»), con
  desde/hasta. Montos sin IGV (valor de la línea de la OV de SAP). Una OV con productos de los dos grupos cuenta en cada
  grupo con sus productos y una sola vez en el total.
- Servicio `app/services/indicadores_comerciales.py`. Pruebas: `tests/test_v307.py`.

## V310 · Facturas de la OV: también las relacionadas por la guía o la OC

- Reporte: «hay facturas que no se están jalando o no aparecen; busca en SAP su relación, tal vez solo lo relacionan a
  la OC o la guía» (OV con guía T001-36432 y «Facturas: —»).
- Causa: la pantalla de despachos de SAP (OV frente a sus guías) solo mostraba las facturas cargadas en Finanzas y unidas
  a mano a una OV del módulo. No usaba las facturas que el módulo ya lee de SAP (`SapBilling`), que traen su relación:
  con la OV (líneas copiadas de la OV), con la guía (copiadas de la entrega: lo más común) y con la OC (NumAtCard).
- Ahora (`facturacion_sap.facturas_de_ov`, índice una vez por petición) la factura sale si está relacionada por la OV, por
  cualquiera de sus guías (DocEntry de la entrega) o por la OC del mismo cliente.
- Pruebas: `tests/test_v310.py`.

## V311 · Páginas lentas (captura del 22/12): Despachos de SAP y lo retenido por lote

- `alm.sap_dispatch_check` (Despachos de SAP): hasta 96 s y 35 401 consultas (notas de crédito y OV del módulo, una
  consulta por OV). Ahora en bloque (`despachos_sap.conciliar_historial`): con 300 OV, 30 consultas y 0,07 s.
- Lo retenido de cada lote (reempaques y desembalajes en curso, `stock.held_qty`) se consultaba lote por lote
  (repack_requests ×2215 en varias pantallas). Al ver una página (GET) se lee todo una sola vez
  (`stock._retenidos_vista`).
- El patrón stock_lots ×≈2365 / products ×≈525 en el estado de alertas, inicio, movimientos y picking no se reproduce
  aquí: falta abrir «¿Desde dónde?» en Páginas lentas para ver la línea exacta.
- Pruebas: 282 de stock, reempaque, desembalaje y picking; 47 de despachos de SAP.

## V314 · Cómo va la empresa: al día, sin IGV, Mayoristas/Demás canales y tarjetas limpias

- Pedido (con captura): «debe estar actualizado, ya han facturado más cosas; saca todo del SAP; el OTIF no coincide y no
  está lo que pedí diferenciar (mayorista y otros canales); OV por despachar en diciembre 6 MM, ¿seguro? tengo un número
  menor; ¿cuánto ya hemos despachado?; ¿por qué tanta diferencia entre lo despachado y lo facturado?; no se ve estético,
  quita las letras de abajo, al ingresar al indicador debe ver todo».
- Facturación y NC: cifra HASTA AHORA (lo último leído de SAP), sin IGV; el corte al día anterior (reporte de Comercial)
  y lo de hoy quedan en el detalle.
- OV con despacho en el mes: sin IGV, separando ya despachado, por despachar (OV abiertas) y perdido (cerradas sin
  entregar). Antes lo cerrado sin entregar se sumaba como «por despachar» y el valor era con IGV.
- «Por despachar en el mes» y «OTIF del mes» con las fórmulas de Comercial (V307), separados en Mayoristas y Demás canales
  (con fill rate), y enlace a Indicadores comerciales.
- «Despachado en el mes (guías SAP, sin IGV)» con lo **aún sin facturar** (guías sin factura por la guía ni por su OV):
  explica la diferencia entre despachado y facturado.
- Tarjetas: solo título, número y una línea corta; el texto completo, al pasar el mouse, y todo en «Ver detalle».
- Pruebas actualizadas (el usuario cambió la regla): test_v52, test_v55, test_v58, test_v69.

## V320 · Indicadores comerciales: atrasados solo del periodo (los anteriores aparte) y lo despachado sin facturar

- Pregunta: «¿estás considerando pedidos atrasados de otros meses o solo diciembre? Debes separar; si vemos diciembre,
  los indicadores solo de eso. Si mis despachos son mayores que mis facturas, necesito visualizar lo que falta».
- Los atrasados del indicador son solo de OV con despacho en el periodo (ya lo eran). Ahora se ve aparte «Atrasados de
  meses anteriores (no se suman)». «Pedidos atrasados», «Pendientes» y «Perdido» son enlaces: muestran la lista de esas OV
  (`?tipo=`), para compararla con la de Comercial.
- Nueva lista «Despachado aún sin facturar» (`/gestion/despachado-sin-facturar`, `facturacion_sap.sin_facturar`): cada
  guía del mes sin factura (ni por la guía ni por su OV) con fecha, cliente, OV y valor sin y con IGV. La tarjeta
  «Despachado en el mes» abre esta lista.
- Pruebas: `tests/test_v307.py::test_v320_atrasados_anteriores_aparte_y_sin_facturar`.

## V321 · Indicadores comerciales: canal y ejecutivo bien identificados y gráficos

- «Le doy clic a por canal y no se muestra (todo «sin canal»); debería verse en gráficos y al final la lista».
- El canal y el ejecutivo se buscan con el nombre del cliente normalizado (sin puntos, tildes ni espacios: «S.A.C.» =
  «SAC»). Canal: el de precios; si no, sus canales comerciales; si no, su grupo de SAP. Si el cliente no está en el
  maestro, «(cliente no está en el maestro)».
- Gráficos de barras: por despachar y perdido (atrasado / pendiente / perdido) por Mayoristas y Demás; OTIF y fill rate;
  y los 12 mayores por canal, cliente o ejecutivo (clic → sus OV). La lista queda al final.
- Pruebas: `tests/test_v307.py::test_v321_canal_con_nombre_distinto_en_sap`.

## V322 · Conciliación despacho vs facturación (sin incongruencias)

- Reporte: «bajo OV con despacho en diciembre pones despachado 2.7 MM y en despachado en diciembre 4 MM; si solo falta
  facturar 170 mil, ¿por qué la diferencia entre facturado y despachado es casi un millón? Revísame cuidadosamente».
- Son bases distintas: «OV con despacho en diciembre → ya salió» es lo entregado de las OV con FECHA DE DESPACHO en
  diciembre; «Guías de diciembre» es TODO lo que salió en el mes (también OV atrasadas de noviembre, adelantadas y sin OV).
  Las tarjetas lo dicen así ahora.
- «Sin facturar» estaba subestimado: se daba por facturada una guía si su OV tenía CUALQUIER factura. Ahora una guía está
  facturada solo si una factura la referencia (o si salió de una factura de reserva).
- Nueva conciliación (`facturacion_sap.conciliacion`, en «Despachado vs facturado»): guías del periodo por OV (del periodo,
  de otros meses, sin OV) y por factura (facturadas en el periodo, antes, solo por la OV, sin factura); facturas del
  periodo por su guía (del periodo, de meses anteriores, sin guía) y − NC = neta. Todo sin IGV.
- Pruebas: `tests/test_v307.py::test_v322_conciliacion_despacho_vs_facturacion`, `tests/test_v58.py`.

## V323 · Despachado = solo guías de OV

- «Las guías no son todas, recuerda solo las que están relacionadas con OV»: la tarjeta «Despachado en el mes (guías de
  OV)», la conciliación y «sin factura» cuentan solo las guías con OV; las guías sin OV (internas, traslados) se muestran
  aparte como «no cuentan».
- Pruebas: `tests/test_v58.py` (actualizada: la guía sin OV ya no suma).

## V324 · Producción del mes = liquidado en SAP

- Pregunta: «¿producción del mes es lo que han liquidado en SAP?». No lo era: sumaba los kg que entraron a línea según los
  partes del módulo. Ahora la tarjeta «Producción liquidada en SAP (mes)» suma las liquidaciones de SAP (entradas de
  producto de las órdenes de fabricación, `SapMovement` PRODUCCION) en kg; los partes del módulo quedan como referencia.
- Pruebas: `tests/test_v307.py::test_v324_produccion_liquidada_en_sap`.

## V325 · Demanda proyectada: avance, sobre y debajo de la demanda

- Pedido: «aquí debo poder ver cuánto de la demanda se avanza, qué está sobre o debajo de la demanda».
- En «Ejecución del periodo» (Demanda proyectada) se agrega «Avance contra la demanda proyectada»: por Mayoristas y Demás
  canales, barras de proyectado, pedido (OV, %) y despachado (%), y «sobre/debajo de la demanda» (pedido − proyectado); con
  las listas de productos debajo y sobre la demanda. Si no hay proyección cargada para el mes, lo dice y enlaza a
  «Proyección de demanda».
- `demanda_v23.cumplimiento`: `pedido_kg`, `sobre_kg` por producto y `por_grupo`. Pruebas: `tests/test_v307.py::test_v325_avance_contra_la_demanda`.

## V326 · Indicadores comerciales: canal desde la orden de SAP; por despachar y perdido separados

- Pedido: «por despachar y perdido deben ir separados»; «no figura nada cuando colocas por canal, y esa información la
  tienes en cada orden del SAP, ahí se coloca canal».
- Gráficos separados: «Por despachar» (atrasado + pendiente) y «Perdido: cerrado sin entregar».
- Canal de cada OV leído de SAP (solo lectura): parámetro `sap_campo_canal_ov` (vacío = se detecta en una muestra de
  órdenes un campo cuyo nombre contenga «CANAL», de preferencia U_…); `rows_ordenes` lo lee y lo guarda en
  `sap_canal_ov` {OV: canal}; la primera vez `rellenar_canales` lee solo número y canal de todas las OV del periodo.
- Orden para el canal: el de la OV en SAP → canal de precios del cliente → sus canales → su grupo → canales de su
  ejecutivo. Aviso con cuántos clientes quedan sin canal y qué campo de SAP se usa.
- Pruebas: `tests/test_v307.py::test_v326_*`.

## V327 · Guías anuladas y documentos de cancelación fuera; OV del mes vs sus guías

- Reporte: «por despachar 3.5 MM + despachado 4 MM = 7 MM, pero OV con despacho en diciembre dice 6 MM».
- Las bases: OV del mes = ya salió (según la OV) + por despachar (cuadra: 2.73 + 3.58 = 6.31). Las guías del mes son otra
  base (también OV de otros meses), pero sus guías de OV del mes deberían parecerse a «ya salió».
- Error encontrado: al anular una guía, SAP crea un DOCUMENTO DE CANCELACIÓN (CancelStatus csCancellation, Cancelled
  tNO) que se sumaba como otra guía; y una guía anulada después de leída quedaba guardada. Ahora `rows_guias` descarta
  los de cancelación y cada lectura pide a SAP solo los números de guías anuladas y de cancelación y las quita
  (`guias_anuladas`, `quitar_guias`; solo lectura en SAP).
- Conciliación, sección 3: OV con despacho en el periodo, «ya salió» vs todas sus guías, y las OV donde no cuadra.
- Pruebas: `tests/test_v307.py::test_v327_*`; `tests/test_v31.py` actualizada (la consulta de anuladas es completa a
  propósito).

## V328 · Órdenes de venta: consolidado por fecha y SKU

- Pedido: «cuando se busca, se debería poder ver consolidado, ejemplo 30.12 ver qué SKU y cada SKU con qué orden, pero
  ver completo, no estar abriendo orden por orden».
- En la lista de OV, botón «Ver consolidado (SKU por fecha)»: con lo buscado (y almacén, estado, fechas), sin
  anuladas, agrupa por fecha comprometida; por cada SKU el total, los kg y las OV que lo piden con su cantidad (clic →
  la OV).
- Pruebas: `tests/test_v307.py::test_v328_ov_consolidado_por_fecha_y_sku`.

## V357 · Liquidación automática en SAP desde el parte (según el video de la asistente)

- Pedido con video del procedimiento: «con las partes que se registren de producción, al terminar, debería poder generar
  las liquidaciones… hazlo según el video». Autorizado: «te autorizo que en SAP se haga la liquidación». Decisiones del
  usuario: cantidad TEÓRICA de la lista de materiales; lotes: el que vence primero o el que decida la asistente;
  almacén, recurso y proceso «según el video».
- `app/services/liquidacion_sap.py`: `armar` (solo lectura) lee la lista de materiales (ProductTrees), multiplica por las
  unidades del parte, redondea empaques por unidad hacia arriba, mano de obra = horas del parte, almacén de la lista o el
  que tiene stock, lote MP del parte y FEFO para otros artículos con lote, campos de la orden (turno, operarios, horas,
  recurso, proceso por la línea/tipo/máquina). `crear`: ProductionOrders (POST) → liberar (PATCH) → InventoryGenExits
  basada en la orden con lotes y tipo de operación 10 → InventoryGenEntries con lote PT y vencimiento, tipo 19 → cerrar.
  Guarda cada paso en el parte (reintento sin duplicar) y deja el parte LIQUIDADO con su OF. Parámetro
  `liquidacion_sap_automatica` + escritura en SAP habilitada.
- Pantalla «Liquidación en SAP · parte #N» (botón «Liquidar en SAP» en el parte terminado): vista previa editable
  (almacén, lote, campos de la orden) y «Crear la liquidación en SAP».
- Pre-guía con «lote por liquidar»: el aviso dice desde qué parte liquidarlo.
- Pruebas: `tests/test_v357.py` (SAP simulado).

## V358 · Órdenes de venta: consolidado automático al buscar

- «Que se muestre el consolidado si son OV para la misma fecha, para mejor experiencia»: en la lista de OV, al buscar, las
  fechas comprometidas con 2 o más OV salen consolidadas (SKU, total y de qué OV) arriba de la lista, desplegadas.
- Prueba: `tests/test_v307.py::test_v358_consolidado_automatico_al_buscar`.

## V359 · Partes: rendimiento u OEE mayores que 100 % (datos mal escritos)

- «¿Por qué sale 104 %, 339 %, 1797 %?»: rendimiento = producido ÷ MP que entró; OEE = producido ÷ lo que la máquina
  puede hacer a su velocidad. Más de 100 % es imposible: granel/unidades/peso de entrada mal escritos o velocidad de la
  máquina en otra unidad (und/min frente a kg/h).
- `parte.datos_imposibles`: al finalizar el parte no se guarda con rendimiento u OEE > 100 % + margen
  (`parte_tolerancia_rendimiento_pct` 2, `parte_bloquear_imposibles`) y dice qué revisar; las tarjetas de partes ya
  guardados muestran «⚠ Dato imposible»; el tablero OEE no los promedia.
- Pruebas: `tests/test_v359.py`.

## V360 · Al finalizar el parte se abre la liquidación para validar

- «Al finalizar la línea en proceso debe salir la liquidación con todos los campos que se van a enviar a SAP para que el
  que está con ese rol valide; no enviar al final»: tras «Finalizar y revisar la liquidación» se abre la vista previa de
  V357 (orden, componentes, lotes, campos, emisión y recibo). Nada se envía a SAP hasta tocar «Crear la liquidación en
  SAP». Si al finalizar se escribió la OF, se queda en el parte.
- Prueba: `tests/test_v357.py::test_v360_al_finalizar_se_abre_la_liquidacion`.

## V361 · Envasado: lote PT, vencimiento, lote MP y turno obligatorios al finalizar

- «Sí, obligatorios»: `parte.finish` (envasado) no cierra sin lote PT, vencimiento del PT, lote MP y turno; se completan
  en el mismo formulario de finalizar (ya rellenado). Parámetro `parte_envasado_datos_liquidacion`. Cuatro pruebas
  antiguas que finalizan partes sin esos datos apagan este parámetro (su objetivo es otro).

## V362 · Liquidación: corregir en la pantalla lo que se va a enviar

- «Debe traerme la info que se va a enviar, validar si hay algo mal, cambiar y subir la modificación»: en la pantalla de
  liquidación se editan las unidades, el lote PT, su vencimiento, el lote MP y la cantidad de cada componente
  (además de almacén, lote y datos de la orden). «Recalcular» muestra cómo queda; al crear en SAP lo corregido del parte
  queda guardado en el parte (auditoría PARTE_CORREGIDO_EN_LIQUIDACION).
- Pruebas: `tests/test_v357.py::test_v361_*`, `::test_v362_*`.

## V369 · Stock: filtro por marca

- «Colocar un filtro por marca: MERKAT, VALLE NORTE, CAMPERO, DON CHEF…» (Almacén → Stock, junto al Grupo): lista con las
  marcas que tienen stock (del grupo elegido). La marca es la del producto o, si está vacía, la de su descripción tras el
  último « - » (como los logos del picking, `logos_marca.marca_de`). Se combina con búsqueda, almacén, estado, grupo y orden.
- Prueba: `tests/test_v191_192.py::test_v369_*`.

## V370 · Marca: solo MQ, PT, GR y MP; sin tamaños; sin buscador

- «Para MQ, PT, GR, MP nomás; hay varias que no son marcas»: la lista de marcas solo con esos grupos; se quita el tamaño
  del final («7 SEMILLAS 180 G NUEVA» → «7 SEMILLAS») y no se listan tamaños o presentaciones («400 G», «1 KG»,
  «12 UNIDADES X 180 G», «(MATERIAL PEAD)…», «3\" ESPESOR»). `almacen._marca_limpia`.
- «Quítale ese buscador de al costado del filtro de marcas»: `data-sin-buscar`.
- Prueba: `tests/test_v191_192.py::test_v370_*`.

## V379 · Fill rate solo con las OV que debían salir; indicadores más ordenados

- «El fill rate es por el periodo actual: cuenta solo las que debieron salir»: ahora la base son las OV con despacho en
  el periodo hasta el corte (ayer), igual que el OTIF; antes eran las OV subidas en el periodo (incluía las que aún no
  tocaba despachar y bajaba el %). Prueba actualizada por cambio de regla: `test_v307::test_formulas_de_comercial`
  (2 de 4 = 50 %).
- OTIF sin cambios (ya era solo lo que debía salir, con líneas cerradas).
- Estética: el aviso «clientes sin canal» va plegado; «(sin canal)», «(sin ejecutivo)», etc. van al final del gráfico.

## V380 · OV con guía parcial: «entregado» viejo (guiado 2.8 vs 3.9 MM)

- «Abajo me colocas guiado 3 MM y arriba 4.5; los números no tienen sentido entre sí»: arriba 4.5 MM = guías del
  periodo de OV de diciembre (3.92) + de OV de otros meses (0.59): cuadra. Abajo «ya salió según las OV» (2.79) salía
  del «entregado» guardado de cada OV, que estaba VIEJO: al hacer una guía PARCIAL SAP no siempre cambia la fecha de
  actualización de la OV y la lectura incremental no la releía (mismo problema que V201 con las cerradas). Eso inflaba
  «por despachar» y «atrasado» y bajaba el fill rate.
- Corrección: en cada lectura incremental se releen completas las OV de las guías nuevas (solo lectura de SAP).
  `HISTORIAL_VERSION` 6: la próxima «Actualizar con SAP» relee todo el historial una vez (corrige lo ya guardado).
- Prueba: `tests/test_v201.py::test_v380_*`.

## V381 · Lo cerrado sin entregar ya no cuenta como despachado

- «OV con despacho 6 MM, pero despachado + por despachar no suma; de los 6 MM dices que salieron 5 MM»: al CERRAR una OV
  o una línea en SAP sin entregarla completa, su pendiente queda en 0 y el módulo tomaba pedido − pendiente = todo como
  entregado (por eso «ya salió» 5.07 MM > guías 3.92 MM, y el «perdido» siempre en S/ 0). Ahora, en las líneas
  cerradas, lo entregado es lo que dicen sus guías (`sap_v31.entregado_cerradas`, en cada lectura). El recuadro dice
  «ya salió · falta · cerrado sin entregar» (las tres suman el total).
- Prueba actualizada por la regla: `test_v201::test_orden_cerrada_en_sap_se_cierra_en_el_modulo` (cerrada con 5 de 8 →
  PARCIAL). Nueva: `test_v201::test_v381_*`.

## V384 · OV: el consolidado por fecha, a la vista junto a la lista

- «Se sigue sin agrupar: para saber qué despachar al cliente el 30/12 debo abrir OV por OV»: el consolidado de V358 salía
  arriba de todo (encima del buscador) y en la página 2 no se veía. Ahora, encima de la tabla, una barra con las fechas
  de despacho (fecha · n OV) que lleva a su consolidado, y en cada OV «ver consolidado del día».
- Prueba: `tests/test_v307.py::test_v384_*`.

## V385 · Turnos rotativos: no repetir turno al pasar de 2026 a 2027

- Encontrado al correr las pruebas (la de turnos rotativos fallaba hoy 28-dic): la rotación (p. ej. día una semana, noche
  la otra) usaba el número de semana del año; 2026 tiene 53 semanas y la 53 y la 1 de 2027 son impares: tocaba el mismo
  turno dos semanas seguidas. `shifts.semana_rotacion`: semanas contadas de corrido; en 2026 da lo mismo que antes (nada
  de lo asignado cambia) y sigue 54, 55… en 2027.
- Prueba: `tests/test_marcha_blanca.py::test_v385_*` (y vuelve a pasar `test_turnos_rotativos_y_nocturno`).

## V386 · Parte de envasado: datos de liquidación opcionales y una sola vez; la liquidación pide lo que falta

- «Que no sea obligatorio por ahora; si faltan datos para la liquidación, antes de enviar que salgan los campos que
  faltan»: `parte_envasado_datos_liquidacion` pasa a False (PARAMS_CAMBIO). En «Finalizar parte» los campos Lote PT,
  Vencimiento, Lote MP y Turno salen UNA vez (antes, por error de V361, se repetían debajo de cada defecto) y opcionales.
- La revisión de la liquidación (misma pantalla V357/V362, sin duplicar) lista lo que falta: lote PT y vencimiento
  (bloquean), turno (si SAP tiene el campo) y lote MP (aviso: se usa el que vence primero); marca esos campos en rojo.
- Se quita `tests/test_tmp_perf.py`: script temporal de medición subido por error en V335 (fallaba en otro contenedor).
- Prueba ajustada por la regla: `test_v357::test_v361_*` (prueba la obligatoriedad con el parámetro encendido). Nueva:
  `test_v357::test_v386_*`.

## V389 · OV: cuándo se subió cada OV en el consolidado y reporte de OV nuevas

- «Cuando buscamos por fecha, ¿podríamos ver una nota con la fecha en que fueron subidas? Hoy añadieron una OV para
  despacho mañana de Newrest: importante tenerlo mapeado y hasta un reporte»: en el consolidado por fecha cada OV dice
  «subida dd/mm hh:mm» (🆕 si fue hoy). El reporte que ya existía de cambios de SAP en las OV (V205, sin duplicar) suma
  la sección «OV nuevas» (subida, despacho, anticipación; de última hora = mismo día o al siguiente), con enlace desde la
  lista de OV (filtrado por lo buscado).
- Prueba: `tests/test_v307.py::test_v389_*`.

## V390 · «Cómo va la empresa» y el detalle con las mismas cifras

- «No coinciden los datos; la facturación y las NC sí están bien en los indicadores generales, pero en el detallado y
  otros indicadores salen otros números»: revisión cifra por cifra entre «Cómo va la empresa», «Despachado vs
  facturado», «OV del mes» e «Indicadores comerciales».
  - Facturación neta (3.95 MM = facturas 4.33 MM − NC 0.39 MM), despachado (4.72 MM = 4.13 de OV del mes + 0.59 de otros
    meses), sin factura (30 mil) y OTIF: ya coincidían.
  - «Venta del mes vs la meta» (4.40 MM) era la suma de las OV ingresadas en el módulo, no la facturación de SAP: ahora
    es la facturación neta de SAP (y el avance de la meta se calcula con esa misma cifra).
  - «OV con despacho en el mes» y su detalle contaban las órdenes de SERVICIO (no se despachan) y los indicadores
    comerciales no: ya no las cuentan, así «por despachar», «ya salió» y «cerrado sin entregar» son iguales en todas.

## V393 · Liquidación en SAP: almacén de cada componente como en SAP y todos los campos del panel de la orden

- «En la receta, lo que se necesita se puede cambiar el almacén de donde viene» (capturas de «Artículo por almacén»): el
  almacén de cada componente se elige de una lista con disponible, en stock y comprometido por almacén
  (`liquidacion_sap._almacenes`); lo elegido manda (sin aviso de «no tiene stock»).
- «No debes crear otras opciones, guíate de las opciones que hay»: el módulo ya usaba las listas de SAP; ahora muestra
  TODOS los campos del panel «General» de la orden (también motivo de desmontaje, desmedro pre-limpia, desmedro
  selector, resumen de calidad), con sus valores de SAP como «1 - TURNO 01», menos los «NO USAR»; un valor que no está en
  la lista de SAP no se acepta. Las casillas vacías no se envían.
- Pruebas: `tests/test_v357.py::test_v393_*`.

## V394 · «Revisar y liquidar en SAP» en cada parte de la lista

- «¿En qué parte se valida para generar la liquidación? En la misma vista de partes de producción debe estar en cada parte
  registrada»: la revisión estaba en el detalle del parte (y al finalizar). Ahora cada tarjeta de la lista de partes
  tiene «Revisar y liquidar en SAP» (proceso terminado y aún no liquidado ni cerrado en SAP). Un solo macro
  `boton_liquidar` en `_v265_liq.html` para la lista y el detalle (misma regla; el detalle decía «Liquidar en SAP»).
- Prueba ajustada por el texto: `test_v357::test_pantallas`. Nueva: `test_v357::test_v394_*`.

## V395 · Partes de unos minutos: sin OEE ni velocidad absurdos, con aviso

- «OEE 3708,8 %, 525,7 %; 45 433 kg/h, 20 750 kg/h: ¿está bien?»: esos partes duraron 1–3 minutos entre iniciar y
  finalizar (registrados después, de una vez). En V359 se había dejado de revisar el OEE de partes de menos de 5 minutos y
  el número absurdo seguía a la vista sin aviso (error de V359, corregido).
- Ahora, con menos de `parte_duracion_minima_min` (10) minutos: no se calculan OEE, velocidad ni kg/h (no entran en
  promedios) y la tarjeta y el detalle avisan «El parte duró solo X min: corrija la hora de inicio y de fin reales». El
  aviso no impide finalizar. En partes ya guardados con esos números, la lista y el detalle tampoco los muestran.
- Prueba: `tests/test_v359.py::test_v395_*`.

## V396 · Liquidación: lo registrado en el parte viene solo (recurso, proceso, registrado por)

- «Lo que se registró en la nueva parte de producción, al liquidar debe traerlo, para no escribir lo mismo; la idea es
  automatizar»: ya venían del parte las unidades, lote PT y vencimiento, lote MP, turno, operarios y horas. Faltaba:
  - recurso y proceso: se buscaban en las listas de SAP con «R1»; ahora con el nombre completo de la línea
    («RAUMAK 1 (envasado automático R1)», «SEL. MANUAL (selección manual)»…) → RAUMAK 1 · ENVASADO AUTOMATICO, sin
    escribirlo (`liquidacion_sap._texto_linea`; R1+R2 → RAUMAK 1 Y 2);
  - «Registrado por»: quien registró el parte (si está en la lista de SAP; si no, quien liquida).
- Prueba: `tests/test_v357.py::test_v396_*`.

## V397 · Liquidación: quien liquida pone las horas reales del parte

- «El envasado de la R3 empezó a las 7:30, recién subieron la data a las 10:15 y lo cerraron a los 3 min; el módulo
  corre al 35 %, lo usan a destiempo: debe poder dejarle a liquidación subir la info»: en «Datos del parte» de la
  revisión de la liquidación, «Hora real de inicio» y «Hora real de fin» (y las «Horas para SAP» que resultan). Las horas
  de la orden y la mano de obra salen de esas horas menos el refrigerio (`liquidacion_sap._horas_reales`). Al enviar, se
  guardan en el parte con `parte._editar_horas` (la misma función del lápiz, sin duplicar), se recalcula el OEE y queda
  en la auditoría. Si el parte duró unos minutos, la pantalla lo avisa.
- Prueba: `tests/test_v357.py::test_v397_*`.

## V398 · Calidad registra sus controles aunque el parte ya esté cerrado

- «La observación es de Calidad: el asistente de calidad no pudo registrar su información porque el parte lo subieron
  fuera de hora y lo cerraron rápido; debe poder registrar a pesar de que esté cerrado»: los «Controles de Calidad en el
  proceso» se aceptaban solo con el parte en curso. Ahora también con el parte cerrado (no anulado), con la «Hora del
  control» real (obligatoria si está cerrado); quedan marcados «registrado después del cierre» con la hora en que se
  escribió. La ficha de granos ya se podía llenar cerrada.
- Prueba: `tests/test_v74.py::test_v398_*`.

## V399 · Guía: la pre-guía también lee de SAP los números de la guía interna; transporte público sin datos de nuestros choferes

- «¿Por qué no pudo traer de SAP lo que sigue?»: solo la vista «cómo quedaría en SAP» consultaba SAP; la pre-guía no (y
  decía «No se pudo leer de SAP»). `guia_datos.sugerencias_interna` (una sola función para las dos pantallas; guarda la
  lectura 60 s para no esperar a SAP cada vez, y se olvida al crear una guía); si SAP no responde, dice por qué.
- «Con transporte público no hay necesidad de poner la info de los choferes de transporte privado (son nuestros); esos
  campos deben estar limpios»: placa, marca, conductor y licencia solo con transporte privado: con público se muestran
  ocultos y vacíos, se guardan vacíos y no se envían a SAP. Placa/conductor/transportista y su script estaban copiados
  en las dos pantallas: ahora `_guia_transporte.html`.
- Pruebas: `tests/test_v219.py::test_v399_*`.

## V400 · Programación de partes sin fechas pasadas

- «Lo que ya pasó de la fecha no debe estar» (parte programado del 30/01/2026): la sección «Programación» de Partes de
  producción muestra solo lo programado de hoy en adelante (lo vencido no se borra).
- Prueba: `tests/test_v359.py::test_v400_*`.
- Prueba ajustada por la regla (placa solo con transporte privado): `test_v307::test_v338_respaldo_sin_userfieldsmd`.

## V401 · Supervisión y Jefatura de Calidad eliminan registros desde la ficha del parte, con motivo

- «Que supervisor de calidad y jefe de calidad puedan eliminar registros registrando el motivo» (ficha de control de
  granos del parte): ya existía la eliminación con motivo (V257/V262, `calidad_eliminar`, copia completa en la
  auditoría), pero solo desde el detalle del registro. Ahora cada fila de la ficha tiene «Eliminar» (motivo obligatorio;
  vuelve a la ficha) y los «Controles de Calidad en el proceso» también («Eliminar control»,
  `calidad_v74.eliminar_control`, auditoría `CALIDAD_CONTROL_ELIMINADO`). Mismo permiso `calidad.eliminar_aprobar`
  (Supervisión y Jefatura de Calidad).
- Prueba: `tests/test_v74.py::test_v401_*`.
- V402: en la ficha de granos el «Eliminar» de cada fila va en la primera columna (debajo de la hora): en la última no se veía sin mover la tabla.

## V416 · Desempeño por persona: Calidad se mide por sus actividades

- «Piero es Calidad: debe medirse su desempeño en base a sus actividades, no a las de almacén como el picking»
  (confirmado: registros por formato, controles de proceso, liberaciones y tareas): en las filas de Calidad, en lugar de
  las columnas de picking y movimientos, salen los registros de calidad por formato (QualityRecord), los controles de
  proceso en los partes (auditoría CALIDAD_CONTROL_PROCESO) y los lotes liberados (LOTE_ESTADO a Disponible); las
  tareas y ausencias siguen igual. Almacén sin cambios. Prueba: `tests/test_v27.py::test_v416_*`.

## Revisión del código del día (V407–V416)

- Corregido en V411: para no restar dos veces lo guiado en SAP se miraba «despachado» de la línea, pero el despacho del
  módulo también lo suma antes de que la guía esté en SAP (podía dar stock libre de más). Ahora solo cuenta si SAP ya
  tiene una guía de esa OV (`lote_por_liquidar._guia_en_sap`) o la guía del módulo ya tiene número de SAP.
- Revisor de páginas: 876 aperturas (4 perfiles), 0 errores, ninguna > 1 s (máx. 0,48 s).

## V417 · Desempeño por persona: Comercial por OV registradas y facturadas

- «Para Comercial mide las OV registradas y facturadas»: en las filas de Comercial salen las OV emitidas en el periodo
  (sin anuladas ni canceladas) de las que la persona es vendedor responsable (el de SAP; si la OV no tiene vendedor,
  quien la registró) y cuántas ya tienen factura (una guía de SAP de la OV con factura), con su porcentaje.
- Prueba: `tests/test_v27.py::test_v417_*`.

## V418 · Lista de partes: el lápiz de un parte ya iniciado edita las horas REALES

- «El jefe de producción también puede cambiar, no coincide, ¿qué pasó allí?»: en «Partes registrados» el lápiz abría
  «Editar programación» (inicio y fin PREVISTOS, o los que quedaron de otro parte): al guardar podía poner la hora
  prevista como inicio real. Ahora abre «Editar el parte» con la hora real de inicio y de fin (fin solo si ya terminó).
  «Editar programación» queda solo para los partes programados (aún no iniciados). Mismo servicio (`parte.edit_program`).

## V419 · Finalizar parte: también la hora de inicio

- «Acá se debe añadir hora de inicio, porque puede que haya iniciado en un horario distinto al que se inició el parte»:
  la ventana «Finalizar parte» trae «¿A qué hora empezó?» con la hora registrada; si se cambia, se corrige con la misma
  regla que «Editar» (`parte._editar_horas`: no futura; si la fin queda antes, se rechaza) y queda en auditoría
  (PARTE_HORA_INICIO_CORREGIDA). Rendimiento, horas y OEE se calculan con esa hora.
- Prueba: `tests/test_v254.py::test_v419_*`.

## V420 · Desempeño por persona agrupado por área, con encabezados propios

- «Clasifícalo por área para que los encabezados sean personalizados por las actividades principales de cada área»: una
  tabla por área. Almacén: OV preparadas, clientes, unidades, kg, picking a tiempo, movimientos, min. por mov., tareas;
  Calidad: registros de calidad, por formato (uno por línea, con su nombre: p. ej. «Control de higiene de personal» en
  vez de HIGIENE_PERSONAL), controles de proceso, lotes liberados, tareas; Comercial: OV registradas, facturadas,
  % facturado, tareas; otras áreas: OV preparadas, movimientos, tareas. Todas con ausencias.

## Tiempos de carga (29-dic)

- «Fíjate que no se demore mucho la carga de pantallas»: prueba con 400 000 registros de auditoría (como en producción
  con meses de uso). La pantalla de Calidad tardaba 1,1 s: «cuántas veces se fumigó cada lote» leía toda la auditoría de
  cambios de estado. Ahora filtra en la base solo los pasos a fumigación y lee 2 columnas (0,08 s). Desempeño por
  persona: la auditoría se lee con 3 columnas (0,35 s → 0,14 s en pantalla).
- Revisor de páginas con esos datos: 1533 aperturas (7 perfiles), 0 errores, ninguna > 1 s (máx. 0,56 s).

## V422 · Consolidado de OV con lo picado, % de cumplimiento y lo en producción

- «Acá también debería poder visualizar lo que ya se ha picado para ver porcentaje de cumplimiento» y «si algo está en
  producción, para que Comercial se pueda adelantar»: en el consolidado por fecha de la lista de OV (vista consolidado
  y el que sale al buscar), cada SKU muestra lo picado (misma regla del picking: lo mayor entre lo picado y lo ya guiado,
  `picking_cliente.pendiente_linea`), su % de cumplimiento y lo programado o corriendo en Producción para ese producto;
  la fecha muestra los kg picados y su %. Lo en producción sale de `pendiente_producto.en_produccion` (extraído de
  «Pendiente por producto», sin duplicar el cálculo). El bloque del consolidado, que estaba copiado dos veces en
  `ov_list.html`, quedó en una sola macro.
- Prueba: `tests/test_v27.py::test_v422_*`.

## V425 · Revisión completa del código (30-dic)

Pedido: «revisa todo el código, que no haya problemas o errores, que funcione todo; revisa bien porque tú lo hiciste».
Revisión estática (pyflakes), revisión independiente del código cambiado desde el 28-dic, pruebas por área, revisor de
pantallas con 10 perfiles y prueba completa. Corregido:

1. **Picking avanzado (V404):** el botón «Confirmar» fallaba (faltaba importar `save_upload`). Prueba nueva del POST
   con foto (`tests/test_v196.py::test_v404_confirmar_desde_la_pantalla_con_foto`).
2. **Programación de picking a fin de mes:** un despacho del mes siguiente cuyo picking toca dentro del periodo (p. ej.
   despacho 2-ene, picking 31-dic por el feriado) no salía en el cuadro (`almacen._tablero_picking`). Era la causa de las
   6 pruebas que fallaban en estas fechas (v128, v236, v245 ×2, v253, v280).
3. **Lotes por liquidar (V411):** el lote anotado podía quedar con cantidad negativa (ahora mínimo 0); y lo despachado
   de una OV con varias guías contaba como «ya en SAP» con que hubiera una sola guía: ahora solo hasta lo que suman sus
   guías de SAP en esa línea (`lote_por_liquidar._guiado_en_sap`).
4. **Pre-guía con productos sin lote (V409):** en la 2.ª guía de una OV (salida por partes) podía volver a poner un lote
   que ya salió en la guía anterior; ahora se descuenta lo ya guiado.
5. **Verificación de campos en SAP (V414):** la comparación daba por iguales «1» y «10», vacío y «0», o textos cortados;
   ahora compara fechas y números como corresponde (`sap_sl._igual`).
6. **Hora de inicio al finalizar (V419):** en turno de noche podía mover el inicio un día; ahora toma el día del inicio
   registrado.
7. **Pre-guías:** la unión de lotes y el completado de lotes al abrir la pantalla solo los dispara quien modifica guías
   (no quien solo mira), la unión como máximo cada 2 minutos; el botón «Validar» se bloquea con el mismo aviso que se
   muestra; al enviar, la «siguiente OV» salta las que aún no se pueden enviar; con fecha elegida, las guías validadas
   incluyen también las de esa fecha de guía.
8. **Velocidad:** «Objetivos de venta» calculaba 9 veces las ventas del mes (1,8 s → 0,18 s, `margin._base_rows` una vez
   por pantalla). «Compras nacionales» solo es lenta en la base de pruebas (bloqueo de SQLite al registrar el código del
   reporte), no en PostgreSQL.
9. `empresa_v24`: variable que tapaba la función `nivel` renombrada.
10. Prueba `test_v408_*` ajustada: reinicia el contador de «como máximo cada 2 minutos» antes de abrir Pre-guías (si otra
    prueba la abrió justo antes, la unión no corría).

Prueba completa: 1534 pasadas y 1 falla (la de este punto 10, corregida y verificada en la misma secuencia).

## V426 · Liquidación en SAP: el lote PT y el vencimiento escritos ya no se pierden

- «Ya había puesto el lote de PT y la fecha y le vuelve a pedir lo mismo»: «Datos del parte» era un formulario aparte
  (GET) y solo se guardaba en el parte al crear la liquidación; si había otro error (p. ej. EN-097 sin stock suficiente)
  el botón «Crear» quedaba desactivado y lo escrito se perdía al volver a entrar. Ahora «Recalcular con estos cambios»
  guarda en el parte lo escrito (lote PT, vencimiento, lote MP, unidades y horas) y vuelve a la vista previa con ello;
  y si «Crear» falla por otro motivo, lo escrito igual queda guardado y la pantalla conserva lo elegido.
- Prueba: `tests/test_v357.py::test_v426_*`.

## V427 · Segunda revisión (V424–V426)

Revisión independiente de lo cambiado en V424, V425 y V426. Corregido:

1. **Urgente (subido aparte, e751434):** `guides.completar_con_registros` pisaba su parámetro `ya` y fallaba al armar
   una pre-guía con un lote que cubría solo parte de lo preparado (error de V425).
2. **Lotes por liquidar:** lo despachado que aún no está en SAP se calcula en proporción por OV y producto (lo consumido
   menos lo que suman sus guías de SAP), en vez de todo o nada (`lote_por_liquidar._pendiente_sap_de`).
3. **Liquidación:** «Recalcular» y «Crear» ya no guardan datos en un parte sin terminar o ya liquidado; el error se
   muestra una sola vez y lo que no se guardó no se muestra como si estuviera; un error inesperado no cae la pantalla.
4. **Hora de inicio al finalizar:** si la hora corregida queda en el futuro y es hasta 12 h antes del inicio registrado,
   se toma del día anterior (turno de noche); si no, se rechaza.
5. **Velocidad de Objetivos de venta:** el cálculo guardado dentro de la pantalla solo al mostrar (GET).
6. **Revisión de campos en SAP:** códigos como «0001» y «1» cuentan como distintos.
- Pruebas nuevas en test_v177, test_v254 y test_v357. Prueba completa: 1539 pasadas, 0 fallas.

## V428 · «Mis tareas» del Inicio: solo las del día actual

- «Mis tareas debe ser solo las del día de hoy / del día actual»: en el Inicio la tarjeta pasa a «Mis tareas de hoy» y
  muestra solo las tareas creadas hoy; las de días anteriores aún abiertas siguen en «Alertas y tareas», con un enlace
  que dice cuántas son. Prueba: `tests/test_v27.py::test_v428_*`.
