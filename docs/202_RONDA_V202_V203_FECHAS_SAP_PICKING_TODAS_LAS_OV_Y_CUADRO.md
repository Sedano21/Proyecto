# Rondas V202–V203: fecha de despacho desde SAP, picking de todas las OV del despacho, asignar por OV y cuadro de avance (16-dic-2026)

## Pedido del usuario

1. «Hay OV a las que Comercial cambió la fecha de despacho en SAP y no se refleja en el módulo.» Además, para MAYORSA el 18/12, la lista de OV y el consolidado muestran 7 OV, pero la programación de picking solo 4. «Debes validar que todo se esté actualizando según el SAP.»
2. En «Asignar», cuando son varias OV, el líder o el asistente deben poder asignar qué auxiliar pica qué OV.
3. Una mejor vista de la programación: un cuadro con el avance y quiénes están asignados, ordenado por atrasados, hoy, mañana, etc. Cada fila abre el detalle, y se puede filtrar por cliente.
4. Seguía sin poder editarse lo picado: la captura era de la versión 95701a7, de antes de V199.

## Causas

- **Fechas:** la carga de OV de SAP está en el modo `conciliacion_ov_modo = ALERTAR`, definido en la marcha blanca. La diferencia de fecha se registraba en Conciliación, pero no se aplicaba a la OV.
- **OV que faltan en la programación:** el picking solo se programaba para las OV con cobertura completa. Las OV 1637396, 1637397 y 1637399 tenían cobertura incompleta. Desde V169 se pica lo que hay, sin exigir cobertura.

## Qué cambia

### V202

- **Fecha de despacho desde SAP** (`ov_sap.fechas_sap` y `ov_sap._fecha_desde_sap`, dentro de `ov_sap.sincronizar`, que corre tras cada lectura de SAP por API):
  - Si la orden sigue abierta en SAP y su fecha de entrega (DocDueDate) es otra, la OV toma la fecha de SAP.
  - Su picking **no iniciado** pasa a la nueva fecha. La pre-guía sin validar también cambia de fecha.
  - Se avisa a Almacén y Distribución (`OV_FECHA_CAMBIADA_SAP`, informativa) y queda en la auditoría.
  - Lo ya iniciado no se mueve.
- **Picking de todas las OV del despacho:**
  - `picking.preschedule` programa también las OV con cobertura incompleta (`orders.puede_picar`). Sin nada reservado, usa el almacén principal del producto.
  - `picking.programar_pendientes` programa las OV que se pueden picar y aún no tienen picking, hasta `picking_programar_dias` (7) días. Corre tras cada lectura de SAP y como paso del programador (`picking_pendiente`).
- **Asignar por OV:** en «Asignar» de la programación y del consolidado, con varias OV, hay casillas de **qué OV pica esta(s) persona(s)**. Se asigna un grupo de OV a un auxiliar y luego el resto a otro.

### V203

- **Cuadro «Avance del picking por cliente»**, arriba de la programación de picking (`_tablero_picking`):
  - Una fila por despacho del cliente (cliente, fecha de despacho y almacén), con OV, **avance %**, **asignados**, «N sin asignar» y estado (por picar, en proceso, por validar, picado).
  - Orden: **atrasados** (despacho vencido y sin picar), **hoy**, **mañana** y los días siguientes.
  - Un **clic en la fila** abre el detalle (el picking conjunto del cliente).
  - Respeta el filtro «Cliente» de arriba.

### Pendiente de decidir con el usuario

Las **cantidades y productos** que cambian en SAP siguen en modo ALERTAR: se registran en Conciliación y no se aplican solos. Hay que confirmar si también deben aplicarse automáticamente (modo APLICAR).

## Archivos

- Servicios: `app/services/ov_sap.py`, `app/services/picking.py`, `app/services/stock.py`, `app/services/sap_v31.py` y `app/services/scheduler.py`.
- `app/views/almacen.py` y `app/catalogs.py`.
- Plantillas: `picking_schedule.html` y `v66_consolidado.html`.
- `app/static/style.css` (versión 1.7.4).
- Pruebas: `tests/test_v202.py` (3) y `tests/test_v203.py` (1). `test_web::test_flujo_web_ov_y_detalles` se actualizó: la OV con cobertura incompleta ahora tiene picking y su pantalla de preparación lleva al picking.

Sin migración.
