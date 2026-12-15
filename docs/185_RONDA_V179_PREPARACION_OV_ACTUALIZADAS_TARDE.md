# Ronda V179: «Preparación (picking)» con las OV que suben o se actualizan tarde (15-dic-2026)

## Pedido del usuario

Las pantallas no mostraban las mismas OV de PUERTO MADERO:

- «Preparación (picking)» mostraba una sola OV del despacho del 16/12.
- La programación y el picking conjunto ya tenían 8 OV.

El usuario explicó que a veces las OV se suben o se actualizan tarde. Por eso las pantallas deben ir mostrando las OV que se están picando o que se van a picar.

## Causa

La lista «Preparación (picking)» usaba la cola de preparación de siempre, que solo incluye las OV con cobertura completa o con despacho parcial aprobado.

Las OV que llegaron tarde y quedaron sin reserva completa ya tenían su picking programado. Desde V169 se pica lo que hay. Aun así, no salían en esa lista.

## Qué cambia

- `orders.preparation_queue(con_picking=True)` incluye también las OV con picking programado que se pueden picar (`puede_picar`: no detenidas por precio ni por la validación de Almacén), aunque su cobertura esté incompleta.
  - La usa la pantalla «Preparación (picking)».
  - La cola de siempre, `preparation_queue()`, no cambia. Es la que muestra «OV listas sin picking programado».
- El avance de esa lista es lo picado frente a lo pedido (`picking_validacion.avance`), como en el picking conjunto. Antes era frente a lo reservado.
- Con V178, las OV nuevas del mismo despacho se suman solas al picking conjunto ya iniciado, y la programación muestra el despacho completo.

## Archivos

- `app/services/orders.py` y `app/views/comercial.py`.
- `tests/test_v179.py`: 2 pruebas.

Sin migración.
