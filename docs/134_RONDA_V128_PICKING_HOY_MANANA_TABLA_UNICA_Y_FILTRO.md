# Ronda V128: picking de hoy → mañana → día anterior, una sola tabla por cliente y filtro de fecha de despacho

**Fecha:** 04-dic-2026 · **Migración:** ninguna · **Catálogo:** bloque V128 (`picking_arrastre_dias` 3 → 1)

## Programación de picking
- **Orden.** Con la fecha de hoy se ve primero **Hoy**, luego **Mañana** (el siguiente día hábil de Almacén) y al final **Pendiente del día anterior**. Esta última sección muestra lo que quedó sin picar, por defecto del día hábil anterior (parámetro `picking_arrastre_dias`, ahora 1). Lo más antiguo sin picar sigue aparte y plegado.
- **«Nada pendiente por preparar en estas OV».** Aparecía cuando el picking seguía sin terminar, pero sus OV ya no tenían nada por despachar porque SAP ya las despachó. Esos picking ya no se muestran. Un picking terminado sí se muestra, con el cliente en verde («Picado»).
- **Una sola tabla por cliente y fecha** (y almacén):
  - arriba, las OV con su estado, personal, fecha de picking, almacén, líneas y los botones de ver y asignar;
  - abajo, en la misma tabla, «Productos a preparar», sumados, con cuánto de cada OV.
  - Reemplaza las dos zonas anteriores: el listado consolidado y «Ver las OV por separado».

## Preparación por prioridad y corte
La misma tabla única: arriba las OV (urgencia, cobertura, kg, avance y estado) y abajo los productos sumados con cuánto de cada OV.

## Consolidado del picking
Un solo filtro, **Fecha de despacho**, que por defecto es hoy. Reemplaza «Desde / Hasta». El PDF y el Excel indican la fecha de despacho.

## Informes de recepción (Calidad)
El campo Producto ofrece la lista de productos (código · descripción) al escribir.

## Archivos
`app/views/almacen.py` (`_con_pendiente`, `_habil_atras`), `app/templates/picking_schedule.html`, `app/templates/_v128_tabla.html`,
`app/templates/prep_list.html`, `app/templates/v66_consolidado.html`, `app/templates/v74_informes_recepcion.html`,
`app/views/calidad.py`, `app/catalogs.py`, `app/static/style.css` (`v=1.4.3`), `tests/test_v128.py` (y `tests/test_v124.py`
ajustado al nuevo diseño).
