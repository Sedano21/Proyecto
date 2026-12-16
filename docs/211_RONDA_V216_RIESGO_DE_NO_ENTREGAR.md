# Ronda V216: riesgo de no entregar, límite de picking por peso y plan en PDF o imagen (16-dic-2026)

## Pedido del usuario

> Acá debe permitir también subir en PDF o imagen. Además, te adjunto cómo lo planifica el actual jefe de producción,
> también para que lo planifiques, pero también hazme el cruce con el picking, y ver qué tenemos en riesgo de no
> entregar, qué fechas y qué no está en programación.

Definiciones del usuario:
- **A tiempo:** está programado lo que falta de lo picado (picado parcial o total, diferenciado) y termina a más tardar el día de despacho.
- **En riesgo:** está programado, pero termina después del día de despacho.
- **No programado:** todo lo que no está en la programación.
- **Límite del picking:** 3 días hábiles antes del despacho para pedidos de más de 3 t; 2 días para los menores.

## Qué cambia

### Riesgo de no entregar (`services/riesgo_entrega.py`, menú Producción y botón en Planeamiento y en Pendiente por producto)

- **Por cada línea de OV abierta:**
  - pendiente (pedido − despachado);
  - **picado total, parcial o sin picar**;
  - lo que falta picar.
- **Lo que falta picar se cubre en orden de fecha de despacho** (la OV que despacha antes, primero):
  1. con el **stock libre** del producto;
  2. con la **programación de producción** desde hoy, por fecha. El plan semanal termina el sábado y el mensual el último día del mes. De lo de hoy se descuenta lo ya liquidado hoy, que ya está en el stock.
  3. Lo que no alcanza queda **no programado**.
- **Estados:** No programado · En riesgo · A tiempo · Cubierto con stock libre · Picado total.
  - Se muestra el **límite de picking** de cada OV. ⏰ marca cuando la producción termina después de ese límite.
- **Cuadros por estado** (OV, líneas y kg), **tabla por fecha de despacho** (kg no programados y en riesgo), filtros (despacho hasta, producto, cliente, estado) y Excel.

### Límite de picking por peso (`picking._fecha_programada`, `limite_picking`, `dias_picking`)

- El picking se programa **3 días hábiles antes del despacho** si el pedido pesa más de 3 t (kg pendientes). Si no, **2 días hábiles** antes.
  - El sábado cuenta como día hábil; el domingo, los feriados y los días no laborables del almacén no.
  - Nunca antes de hoy.
- Parámetros nuevos: `picking_umbral_kg` (3000), `picking_dias_habiles_mayor` (3) y `picking_dias_habiles_menor` (2).
- **Reemplaza** el «1 día antes» (`dias_picking_antes_despacho`) y el «los del lunes se pican el sábado» de V207: ahora un pedido chico del lunes se pica el viernes, y uno de más de 3 t, el jueves.
  - `tests/test_v207.py` se actualizó a esta regla del usuario.
- Las tareas ya creadas no se mueven. Se puede seguir adelantando el picking como siempre.

### Plan en PDF o imagen (`services/plan_respaldo.py`)

- «Actualizar con Excel, PDF o imagen» en Planeamiento.
  - El **PDF o la foto** se guardan como **respaldo de la semana**, visibles en la sección «Planes subidos en PDF o imagen».
  - Las **cantidades** se siguen cargando con el **Excel**.
- **Por qué no se leen las cantidades:** el PDF del Jefe de Producción es una impresión del Excel. Al leerlo, las cifras de los días y de las líneas salen mezcladas y no se puede saber de qué día o línea es cada una. Una imagen requeriría un lector de texto (OCR) en el servidor.
- El usuario indicó que puede enviar el plan en Excel.

## V217: planificación automática (`services/plan_auto.py`, Producción → «Planificación automática»)

**Qué propone** (respuestas del usuario: capacidad = la «cuota» de su hoja; selección manual según el histórico de cada producto; línea según los partes anteriores):

- Planifica lo **no programado** del cruce con el picking, por producto y fecha límite de picking de las OV.
- Planifica también la **MP que falta** para esos PT/MQ (lista de materiales y stock libre). Su fecha límite es un día hábil antes del primer día en que se envasa el PT.
- **Primero lo que despacha antes**, en la línea del producto: donde más se produjo en sus partes del último año.
  - R2 se planifica junto con R1 (Raumak 1 y 2).
  - El envasado manual se separa en 500 G y 5 KG.
  - Sin histórico queda **«sin línea»** para que la asigne el Jefe.
- **Capacidad por día:**

| Línea | Capacidad por día |
|---|---|
| Truer | 24 000 kg |
| IQ+ | 28 000 kg |
| Raumak 1 y 2 | 46 080 und |
| Raumak 3 | 5 760 und |
| Famipack | 19 200 und |
| Manual 500 G | 1 440 und |
| Manual 5 kg | 2 400 und |
| Selección manual | kg/día promedio del histórico del producto (si no hay, 2 400 kg) |

  - El sábado es media jornada; el domingo, los feriados y los días no laborables de Producción, 0.
  - Se descuenta lo ya programado en esa línea y día.
  - Se ajusta con el parámetro `plan_auto_capacidades`.
- **Pantalla:**
  - **grilla línea × día** como la hoja del Jefe, con % de ocupación (rojo si pasa del 100 %);
  - detalle con OV y clientes, días asignados y estado: a tiempo / después del límite de picking / termina después del despacho / sin línea / sin capacidad.
- **«Pasar lo marcado al plan»** lo hacen el Jefe o el Asistente de Producción.
  - Crea filas del plan diario con origen SISTEMA, editables en Planeamiento.
  - Con eso el cruce ya las cuenta como programadas.

## Archivos

- `app/services/riesgo_entrega.py`, `app/services/plan_respaldo.py` y `app/services/plan_auto.py` (nuevos) y `app/services/picking.py`.
- `app/views/produccion.py`.
- Plantillas `v216_riesgo.html` y `v217_plan_auto.html` (nuevas), `prod_plan.html`, `v197_pendiente_producto.html` y `base.html`.
- `app/catalogs.py`: parámetros nuevos.
- `tests/test_v216.py`, `tests/test_v217.py` y `tests/test_v207.py` (actualizado).
- `app/static/style.css` (versión 1.8.0).

Sin migración.
