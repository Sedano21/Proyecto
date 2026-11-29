# Ronda V81 (29-nov-2026): importaciones, precios de mercado, conteo físico y ubicaciones

Fuente: el mensaje del usuario del 29-nov y dos Excel adjuntos, usados solo para conocer el formato. No se guardaron en el
repositorio.
- «CONTROL DE IMPORTACIONES 18.11»
- «VARIACIÓN PRECIOS SEMANALES»

Las pruebas usan solo datos ficticios.

## 1. Control de costos de importación
**Abastecimiento → «Control de costos de importación».** Lo registran el **Asistente** y el **Coordinador de
Importaciones** (permiso nuevo `importaciones.costos`). Quien tiene «ver importaciones» lo consulta.

Cada fila del Excel es un registro.

Datos que se registran:
- **Fechas:** cotización, cierre de contrato y registro en SAP.
- **Artículo:** SKU, elegido escribiendo; la descripción, el tipo, la familia y la subfamilia salen del maestro de
  artículos y se pueden corregir.
- **Proveedor y estado:** Cotización → Contrato cerrado → Ingresado en SAP.
- **Montos:** cantidad, costo por TM, TC y % de gastos.

Se calcula igual que en el Excel:
- **TOTAL** = cantidad × costo (TM)
- **COSTO $ FT (KG)** = costo (TM) / 1000
- **COSTO $ PUESTO EN PLANTA (KG)** = FT × (1 + % de gastos). El formato usa 6 % (parámetro «importaciones_gastos_pct»);
  cada registro puede tener su propio %.
- **COSTO S/ PUESTO EN PLANTA (KG)** = puesto en planta × TC

Reglas:
- Para «Contrato cerrado» se exige la fecha de cierre, y para «Ingresado en SAP», la fecha de registro.
- Las fechas deben seguir ese orden.
- Cada cambio queda en el historial del registro (quién, cuándo, qué campo, antes → después) y en la auditoría.

En la pantalla:
- **Contadores por estado**, con el monto total.
- **Filtros:** texto, estado, familia y proveedor.
- **Exportar a Excel** con las mismas columnas del formato.
- **Cargar el Excel actual** para pasar lo que ya se tiene. Las filas con error, por ejemplo un SKU que no está en el
  maestro, se informan y no se cargan.

## 2. Precios de mercado de compras nacionales
**Abastecimiento → «Precios de mercado (visitas)».** Lo registra el **Coordinador de Compras** (permiso nuevo
`compras.precios_mercado`). Quien tiene «ver compras» lo consulta.

- **Registrar visita:** fecha (no futura), lugar o mercado y, con el botón «+», una fila por artículo (GR o MP) con su
  precio por kg, el proveedor y una nota. Puede haber **varias visitas por semana**.
- **Reporte «Precios de mercado (S/ por kg)»:** igual que la hoja «CN| PRECIOS MERCADO». Tiene una fila por artículo y una
  columna por semana («L dd.mm», el lunes), agrupadas por mes.
  - Si la semana tiene varias visitas, se muestra el **promedio**. Esto es configurable: parámetro
    «precio_mercado_semana», PROMEDIO o ÚLTIMO, propuesto.
  - Se colorea si sube o baja frente a la semana anterior. Al pasar el cursor se ve el detalle de cada visita.
- **Reporte «Compras nacionales registradas»:** igual que la hoja «CN| REG SAP». Muestra cantidad (QTY) y costo (COST)
  por mes y semana del mes:
  - SEM 01: días 1–7
  - SEM 02: días 8–14
  - SEM 03: días 15–21
  - SEM 04: días 22 al fin de mes

  Sale de las compras del módulo con orden de compra y precio. El costo es el promedio ponderado.
- **Exportar a Excel** con las dos hojas del formato.

## 3. Conteo físico más didáctico y ajuste de inventario
El botón ahora dice «Nuevo conteo o ajuste» y abre un asistente de 3 pasos:
1. **Almacén**, con una observación opcional.
2. **¿Qué va a hacer?**, en tarjetas grandes:
   - **Contar productos que elijo:** se escribe el código o el nombre y se van agregando PT, MP, GR o MQ, con filtros por
     tipo. Los elegidos quedan como fichas que se pueden quitar. Si un producto elegido no tiene stock en el almacén,
     igual se cuenta para registrar lo hallado.
   - **Contar por tipo:** todos los lotes de PT, MP, GR o MQ del almacén.
   - **Todo el almacén.**
   - **Ir agregando mientras cuento:** se abre vacío, como antes.
   - **Repetir un conteo anterior.**
   - **Ajuste de inventario:** se elige el producto escribiendo y luego el lote. Se ven sus cantidades en el sistema y
     sus ubicaciones, o se escribe el «lote hallado». Se registra la cantidad física real, el motivo (con sugerencias) y
     un comentario.
3. **Detalle** de lo elegido.

**Trazabilidad del ajuste:** el ajuste no cambia el stock de inmediato. Se registra como un conteo de tipo AJUSTE y queda
**por validar por el Jefe de Logística**, como cualquier conteo. Queda guardado:
- el dato del sistema antes y lo físico;
- el faltante o sobrante;
- el motivo;
- quién lo registró y quién lo validó;
- su registro en la auditoría.

Al validarse, se aplica igual que un conteo: cantidad verificada, liberación de reservas y alerta de diferencias. En la
lista de conteos se distingue «Ajuste», con su motivo.

## 4. Ubicaciones del lote y picking
- **Pueden registrar ubicaciones:** todo Almacén (Coordinación 1524/1560 y MP, Supervisor, Líder, Auxiliar, Asistente,
  Montacarguista), **Jefatura y Coordinación de Logística** y **Jefatura de Operaciones**. Se agregó el permiso a
  Coordinación de Almacén 1524/1560 y MP, y a Jefatura de Operaciones.
- **En Stock y reservas:** cada lote muestra sus ubicaciones como fichas («RACK A.5 · 50», «RACK B.3 · 20»). El botón
  «Ubicaciones» abre un diálogo:
  - una fila por lugar, con ubicación y cantidad, y el botón «+ Agregar ubicación», sin límite;
  - el total ubicado frente al lote, con aviso de cuánto falta ubicar o si se pasa;
  - cada cambio queda en el historial del lote (de → a, quién, cuándo).
- **En el picking:**
  - la tarea muestra bajo cada lote «📍 RACK A.5: 50 · RACK B.3: 20», o «sin ubicación registrada»;
  - el cuadro de «Cambiar lote» muestra las ubicaciones de cada alternativa;
  - la vista por cliente y el formato impreso tienen la columna **UBICACIÓN**.
- **Condiciones del cliente (sin cambios, verificado):** no se puede reservar, cambiar ni agregar en el picking un lote
  que no cumpla con el cliente:
  - regla de Calidad «solo para» o «bloqueado para»;
  - vida útil mínima;
  - vencimiento;
  - estado;
  - verificación.

  El sistema muestra el motivo («Se puede usar: No …»).

## Base de datos
- Migración `0064`:
  - `physical_counts.tipo` y `motivo`;
  - tablas `import_cost_controls`, `market_visits` y `market_visit_items`.

## Por decidir
| Punto | Situación |
|---|---|
| Unidad de «CANTIDAD (TM)» | En el Excel algunos valores parecen kilos (p. ej. 260 820) y el total se calcula como cantidad × costo por TM. El módulo replica el cálculo del Excel; Importaciones debe confirmar si la cantidad se registra en TM o en kg para corregir el total. |
| Precio de la semana con varias visitas | Promedio, propuesto. Se cambia a «último» en el parámetro «precio_mercado_semana». |
| Compras «registradas en SAP» | Hoy salen de las compras del módulo con OC y precio. Si se quiere leer de las entradas de mercancía de SAP, se conecta en la integración. |
| Semana del mes | SEM 04 incluye del día 22 al fin de mes, como las 4 columnas del formato. |

## Pruebas
`tests/test_v81.py`: 11 pruebas (suite completa: 844 aprobadas), sobre:
- el cálculo como el Excel, las validaciones y el historial;
- la carga y exportación del Excel de importaciones;
- las visitas, el reporte semanal con promedio y la variación;
- las compras por semana y el Excel de dos hojas;
- el conteo por productos elegidos (incluso sin stock) y por tipo;
- el ajuste por validar y trazable, y el lote hallado;
- las ubicaciones varias y sus permisos;
- el picking con ubicaciones y el bloqueo por cliente;
- las pantallas.
