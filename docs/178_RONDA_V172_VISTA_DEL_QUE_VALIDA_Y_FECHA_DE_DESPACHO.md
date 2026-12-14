# Ronda V172 – Vista más simple para quien valida el picking y «despacho» en vez de «desde»

## Observaciones (14-dic-2026)
- «Para la vista de los que validan (Líder Operativo…) mejora la vista, que sea más entendible, no tan complicado; hay
  cosas que no son responsivas y se ve feo.»
- «Donde dice desde debe decir despacho» (Programación de picking).

## Qué se hizo
- `_v157_validacion.html` (por validar): encabezado con la urgencia («Urgente · salió incompleto», «Urgente · la OV no
  sale» o «Se usó otro lote»); resumen en tarjetas (quién marcó listo y cuándo, observación, foto); tabla **«Lo pedido
  frente a lo picado»** por producto (pedido, picado, lote recomendado, lotes picados con su cantidad y estado:
  ✓ Coincide / ⚠ Otro lote / ✗ Faltan N) (`picking_validacion.comparar`); botones grandes **Validar** y **Devolver**
  (y Reprogramar si no se picó nada). Se ve bien en el celular (tabla apilable, acciones una debajo de otra).
- `picking_task.html`: «Cambios de lote» y «Registros» plegados como «Detalle…» y apilables en el celular; la
  asignación se pliega mientras el picking está por validar.
- Detalle de los cambios: «Lote recomendado X → picado Y (N)», sin «:» sobrante.
- Programación de picking y Preparación: «despacho 15/12/2026» (o el rango si las OV del cliente tienen fechas
  distintas) en vez de «desde …».

## Pruebas
- `tests/test_v172.py`; `test_v157` busca el nuevo título.
- Navegador (computadora y Pixel 5).

## Sin migración.
