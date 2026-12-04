# Ronda V124: picking (ventana de asignación, consolidado por cliente, sin arrastrar lo antiguo), lotes de Calidad y RAUMAK sin merma

**Fecha:** 04-dic-2026 · **Migración:** ninguna · **Catálogo:** bloque V124 (`picking_arrastre_dias`)

## Almacén: Programación de picking
- **Asignar en una ventana.** «Asignar las N OV» abre una ventana emergente con el cliente, la fecha, el almacén y las OV. Ahí se marcan una o varias personas y se guarda. Antes el panel se desplegaba dentro de la tarjeta del cliente.
- **Listado consolidado por cliente.** En cada cliente y fecha (por almacén) se muestra el listado del «Consolidado del picking»: un renglón por producto con la suma de sus OV, la UM, los kg, **cuánto de cada OV** y el almacén de la reserva. Las tarjetas de cada OV (estado, detalle y personal) quedan plegadas en «Ver las N OV por separado».
- **Fecha.** Con la fecha de hoy también salen las OV sin picar de días anteriores, pero solo de los últimos días: el parámetro `picking_arrastre_dias` vale 3 por defecto y se cuenta por la fecha de despacho.
  - Lo más antiguo sin picar (p. ej. despachos del 25/11) ya no se mezcla con lo de hoy.
  - Queda en una sección aparte y plegada, «Sin picar de hace más de 3 día(s)», para revisarlo: reprogramar o cerrar.

## Almacén: Preparación por prioridad y corte
Dentro de cada cliente y fecha de despacho se muestra el mismo listado consolidado, sobre la tabla de las OV con su cobertura y su avance.

## Almacén: Consolidado del picking
La columna OV muestra **la cantidad de cada OV** cuando un producto viene de varias. El PDF y el Excel lo indican igual: «OV (cantidad)».

## Calidad: Lotes pendientes de revisión / liberación
Solo se muestran los lotes **observados**, **en fumigación** y los **ya fumigados que esperan la liberación** de Calidad. Ya no salen los lotes que entran de la carga SAP como «pendiente de revisión», como las etiquetas adhesivas o las láminas.

## Producción: RAUMAK 1 y 2 sin merma
Desde V113 el parte nuevo no alertaba merma en R1 y R2, pero todavía quedaban tres fuentes:
- el registro de parte anterior;
- la validación de merma de Calidad;
- las alertas abiertas desde antes.

Ahora, para las líneas del parámetro `lineas_sin_merma`:
- no se abre la validación de merma;
- la validación pendiente no se lista;
- las alertas de merma abiertas («fuera de parámetro» y «por validar») se cierran solas, con el motivo «no bota merma, solo remanente»;
- la tarjeta de Calidad dice «sin merma (solo remanente de MP)».

## Archivos
`app/views/almacen.py`, `app/templates/picking_schedule.html`, `app/templates/_v124_consolidado.html`, `app/templates/prep_list.html`,
`app/views/comercial.py`, `app/services/almacen_v66.py`, `app/templates/v66_consolidado.html`, `app/views/calidad.py`,
`app/templates/cal_home.html`, `app/services/alertas_vigencia.py`, `app/services/production.py`, `app/services/quality_v13.py`,
`app/views/calidad_v13.py`, `app/services/parte.py`, `app/catalogs.py`, `app/static/style.css` (`v=1.4.1`), `tests/test_v124.py`.
