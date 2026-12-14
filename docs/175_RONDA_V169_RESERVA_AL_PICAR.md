# Ronda V169 – La reserva se confirma al picar (lote recomendado)

## Pedido (14-dic-2026)
«Que se reserve al final de picar… a los auxiliares de almacén solo les va a salir lote recomendado (el más antiguo)…
puede elegir el lote que tiene, pero le saldría pintado el lote recomendado; una OV puede tener varios lotes de un solo
producto.» 2b: el líder revisa si se usó otro lote; 2c: sí se puede tomar un lote recomendado a otra OV; los ya
reservados a otras OV y los que no cumplen las condiciones del cliente, no.

## Qué se hizo
- La reserva que el sistema hace al evaluar la OV queda como **recomendación** para el picking (★ Lote recomendado).
- `picking.tomar_lote`: al escanear un lote válido del mismo producto que no es el recomendado (o cuando lo
  recomendado no alcanza), la OV toma de ese lote lo que necesita: baja lo recomendado aún no picado de sus otros
  lotes y, si el lote está recomendado a otras OV, se lo quita y a esas OV se les recalcula otro lote
  (`evaluate_order`). Una OV puede quedar con varios lotes del mismo producto.
- No se toma lo **ya reservado**: lo ya picado por otra OV o lo de una OV que terminó su picking
  (`picking._blanda`, `picking.tomable`). Tampoco lotes no verificados ni que no cumplen las condiciones del cliente.
- Escaneo: el otro lote se usa directo (sin formulario); queda como cambio de lote y lo revisa el Líder Operativo en la
  validación final.
- El picking por tarea ya no se bloquea por cobertura incompleta (`orders.puede_picar`; sí por precio retenido o
  validación de Almacén pendiente). La meta del picking es lo pedido (`picking_validacion._objetivo`, `avance`); con
  despacho parcial aprobado, lo reservado.
- Lo ya picado no se borra.

## Pruebas
- `tests/test_v169.py`; `test_v157` y `test_v163` ajustados a la nueva regla.

## Sin migración.
