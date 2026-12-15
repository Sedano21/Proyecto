# Rondas V188–V189: reservado = solo lo picado; asignación de auxiliares con botón (15-dic-2026)

## Pedido del usuario

1. **Reservas (V188):** «Nada se reserva hasta que se haga el picking en tiempo real.» En Stock, el lote GR-169 mostraba 181.44 «Reservado» con OV que ni siquiera tenían auxiliar asignado.
2. **Asignación (V189):**
   - En el Consolidado del picking, el Líder Operativo debe tener un botón para asignar automáticamente los pedidos, solo para la fecha de despacho en la que está situado.
   - Quitar las asignaciones que hizo el sistema solo, en los pedidos que no iniciaron picking. Se conservan los iniciados y los que tienen avance.
   - Si falta asignar, el botón «Asignar auxiliares» debe verse en un color que lo indique.

## Qué cambia

### V188: Stock

- `stock.reservado_picado(lot)`: solo lo picado, o lo de OV que terminaron su picking.
- `stock.recomendado_qty(lot)`: el lote solo recomendado al evaluar la OV. No aparta el stock; desde V169, otra OV lo toma si lo pica primero.
- `stock.libre_real(lot)`: lo libre, contando lo recomendado.
- En Stock:
  - En la tabla de lotes, la columna **Reservado** muestra solo lo picado, con «recom. N» en pequeño. **Libre** incluye lo recomendado.
  - En el resumen por artículo, `product_stock_summary` aplica el mismo criterio y agrega la clave `RECOMENDADO`.
- La reserva interna (lote recomendado) sigue igual. Solo cambia lo que se muestra como reservado y libre.

### V189: Asignación de auxiliares

- `picking.preschedule` ya no asigna auxiliar al programar. El aviso dice «Sin auxiliar asignado: asígnelo o use «Asignar automáticamente»». El parámetro `picking_asignacion_automatica` (apagado por defecto) vuelve a la regla anterior.
- **Consolidado del picking:** junto a los filtros aparece la tarjeta con el número de OV sin auxiliar para la fecha filtrada y el botón **«Asignar automáticamente»**. La acción `alm.consolidated_auto_assign` llama a `picking.asignar_automatico`:
  - Recorre cada despacho del cliente de esa fecha (respeta los filtros de cliente, sede, producto y almacén).
  - Sus OV sin asignar van al auxiliar en turno con menos carga ese día. Se usa `asignar_consolidado`, así que queda quién asignó.
  - No toca lo ya asignado.
- El botón «Asignar auxiliares» de cada cliente (consolidado) y «Asignar las N OV» (programación de picking) se ven **en amarillo con «sin asignar»** cuando hay OV sin auxiliar.
- `picking.desasignar_automaticas_una_vez()` se ejecuta **una sola vez** al actualizar el servidor (desde `seed`).
  - Quita la asignación solo de los pickings que cumplen todo esto: estado PROGRAMADO, sin registros, sin nada picado en la OV, y asignados por el sistema (sin `asignado_por`).
  - Conserva los iniciados, los que tienen avance y los que asignó una persona.
  - Cierra la tarea «Picking asignado» de esas personas.
  - Queda en la auditoría (`V189_DESASIGNAR_AUTOMATICAS`) con el detalle de lo quitado.

## Archivos

- `app/services/stock.py`, `app/services/picking.py`, `app/seed.py` y `app/catalogs.py`.
- `app/views/almacen.py`.
- Plantillas: `stock.html`, `v66_consolidado.html` y `picking_schedule.html`.
- `app/static/style.css` (versión 1.6.8).
- `tests/test_v188.py` (1 prueba) y `tests/test_v189.py` (2 pruebas). Por el cambio de regla se actualizaron `test_marcha_blanca::test_picking_solo_personal_en_turno_y_refuerzo` (ahora asigna con el botón) y `test_v07_almacen::test_picking_preprogramado_asignado_y_ejecutado_con_fotos` (queda sin asignar al programar).

Sin migración. La desasignación es un cambio de datos autorizado por el usuario y acotado a los pickings no iniciados que asignó el sistema.
