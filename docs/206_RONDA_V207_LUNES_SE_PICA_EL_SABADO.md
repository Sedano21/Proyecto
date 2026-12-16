# Ronda V207: los despachos del lunes se pican el sábado (16-dic-2026)

## Pedido del usuario

> Los despachos para el lunes deben picarse el sábado.

## Causa

La fecha de picking se calcula como la fecha de despacho menos `dias_picking_antes_despacho` (1 día). Para un despacho del lunes daba **domingo**. Solo se corregía si ese día estaba registrado como «día no laborable» del almacén, y entonces se pasaba al día **siguiente**, que era el mismo lunes del despacho.

## Qué cambia (`picking._fecha_programada`)

- Si el día de picking calculado no se labora, el picking pasa al **día hábil anterior**: el sábado (media jornada), sin ir nunca antes de hoy.
  - No se labora un domingo, un feriado que no se trabaja (calendario y `dias_operacion`) o un día no laborable registrado del almacén.
- Si ya no queda un día hábil entre hoy y ese día (por ejemplo, hoy es domingo), se usa el siguiente día hábil, como antes.
- Esta fecha la usan:
  - la preprogramación de picking y la programación automática de pendientes;
  - la asignación consolidada y la automática;
  - el cambio de fecha de despacho que llega desde SAP (V202).

Las tareas ya creadas no se modifican.

**Adelantar sigue igual** (pedido del usuario: «pueden adelantar picking con normalidad de cualquier otra fecha de despacho»). El Líder Operativo puede traer a hoy, o a otra fecha que no sea pasada, el picking de cualquier fecha de despacho con «Adelantar» (V115). Esta ronda solo cambia la fecha propuesta por defecto.

## Archivos

- `app/services/picking.py`.
- `tests/test_v207.py`: 2 pruebas.

Sin migración.
