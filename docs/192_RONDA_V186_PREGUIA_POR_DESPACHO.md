# Ronda V186: una pre-guía por cliente, fecha de despacho y almacén (15-dic-2026)

## Pedido del usuario

En «Pre-guías», la Asistente de Distribución veía una pre-guía por cada OV. Debe ser **una sola pre-guía, y una sola guía en SAP, que junte todas las OV del cliente de esa fecha**.

Si el cliente tiene OV en 1560 y en 1524 el mismo día, son dos guías, una por cada punto de partida. En 1524 solo sale GR y MP.

## Qué cambia

- `guides.grupos_pendientes()` agrupa las pre-guías por validar por **cliente + fecha de despacho + almacén**. El almacén se toma del picking de la OV. Cada grupo incluye sus OV y las OV del mismo despacho que **aún están en picking**.
- En «Pre-guías» hay una tarjeta por despacho, con la tabla de todas sus OV (OV, producto, pedido, preparado, lote, FP y FV), las diferencias de cada OV y el aviso de lotes por liquidar (V177).
- Un solo formulario por tarjeta: **«Validar la guía del despacho»** u «Observar», con la misma fecha de guía y la misma observación para todas las OV.
- `guides.validate_group` valida todo el despacho de una vez. Si una OV falla (por ejemplo, porque espera la liquidación de un lote del sticker), no se valida ninguna. Si todavía hay OV del despacho en picking, solo se valida sin ellas indicando el motivo en la observación.
- El detalle de cada OV («Revisar y aprobar», el lápiz de lo emitido) sigue igual.
- El envío a SAP sigue saliendo por OV, como hasta ahora. La entrega única en SAP que junte las OV se hará con el borrador de la guía (próxima ronda), cuando se automatice el registro en SAP.

## Archivos

- `app/services/guides.py` y `app/views/distribucion_v12.py`.
- `app/templates/preguias.html`.
- `tests/test_v186.py`: 2 pruebas.

Sin migración.
