# Ronda V187: picking parcial: el faltante sigue en la misma OV (15-dic-2026)

## Pedido del usuario

- Distribución puede hacer la guía antes, por ejemplo con 3/4 de lo picado. Lo último que falta se vuelve a picar si el Líder Operativo lo autoriza, y Distribución hace una guía aparte de ese faltante.
- El faltante **sigue en la misma OV**: no se crea otra OV.
- La fecha para volver a picar la elige quien valida, si hay tiempo antes de la fecha comprometida de despacho, y es editable.
- La pre-guía no se genera antes de terminar el picking.

## Qué hace

- **Validación final de un picking incompleto:** quien valida elige qué pasa con lo que falta.
  - **Faltante en la misma OV** (opción por defecto): con una fecha desde hoy hasta la fecha de despacho.
    - Lo no picado deja de estar reservado y la tarea queda lista.
    - La OV pasa a «Preparada» con la pre-guía de lo picado. Las diferencias dicen «el faltante se vuelve a picar el …: guía aparte».
    - Se crea **otra tarea de picking de la misma OV** para esa fecha, con el mismo personal (les llega la tarea). Lleva el lote recomendado para lo que falta (FEFO, solo saldo libre de lotes que el cliente acepta).
    - Queda registrada la decisión `PICKING_FALTANTE`.
  - **Saldo en otra OV:** el despacho parcial de siempre, con OV de saldo. Es para cuando no alcanza el tiempo antes del despacho.
- **El faltante se pica como cualquier picking:** en la pantalla conjunta, por escaneo, en MANUAL, con otro lote o anotando el lote del sticker. La OV en estado «Preparada» se puede seguir picando mientras tenga el faltante abierto (`orders.puede_picar`). En el picking conjunto se usa la tarea más reciente de cada OV, y lo ya picado de la primera tarea cuenta como hecho, así que no se vuelve a pedir.
- **Guía aparte:** al validar el faltante, `guides.generate` arma una pre-guía **solo con lo que faltaba**. Pedido y preparado son lo de esta entrega y los lotes no repiten lo ya guiado. La guía anterior queda en `preguia.anteriores` y la pre-guía lleva su número de entrega (`n`). Distribución la valida aparte, también dentro de la pre-guía por despacho de V186. Si la primera pre-guía aún no estaba validada, se rehace una sola con todo.
- **Si la OV sale sin el faltante picado:** al confirmar la salida de la ruta, lo que falta pasa a OV de saldo, igual que en el despacho parcial. La tarea del faltante se cierra como «reprogramado» y la ruta muestra la advertencia.

## Archivos

- `app/services/picking_validacion.py`: `validar(..., faltante, fecha_faltante)`, `_crear_faltante`, `_recomendar_faltante` y `es_faltante`.
- `app/services/guides.py`: `generate` con las guías anteriores.
- `app/services/orders.py`: `puede_picar`.
- `app/services/picking_cliente.py`: `tareas` y `consolidado`.
- `app/views/almacen.py`.
- `app/services/distribution.py`: `_faltante_sin_picar`.
- `app/templates/_v157_validacion.html`.
- `tests/test_v187.py`: 4 pruebas.

Sin migración.
