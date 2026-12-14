# Ronda V171 – Aviso al que valida, OV cerrada al marcar listo, stock y lotes picados en el escaneo

## Observaciones (14-dic-2026)
- «Solo se reserva cuando el auxiliar le da en término de picking… y se puede actualizar si el líder manda a cambiar.»
- «No salió alerta al Líder Operativo de que terminaron de pickar.»
- Lista de lotes: «a un costado debe salir la cantidad que hay».
- Debajo de la barra deben salir los lotes que se están picando; al completar no debe salir «usar otro lote».
- Al marcar listo (con la foto de la ubicación) se cierra la OV para el auxiliar hasta que quien valida la devuelva;
  urgente si terminó incompleto; si solo cambió de lote, normal.

## Qué se hizo
- Aviso `PICKING_POR_VALIDAR`: **urgente** (prioridad alta, «URGENTE: picking incompleto…») si salió incompleto o la
  OV no sale; **normal** (prioridad media) si solo se usó otro lote. Le llega también a quien asignó el picking y a los
  roles que validan, ahora también Asistente de Almacén y Coordinador de Logística (`ALERTAS_ROLES_CAMBIO`; permiso
  `picking.validar_final` al Coordinador de Logística). Un aviso por cada vez que se marca listo; se cierran al validar,
  devolver o reprogramar.
- Los cambios del mismo lote se muestran juntos (p. ej. «→ picado 794002MV (5)» en vez de 1 + 4).
- Pantalla conjunta: al marcar listo, la OV queda cerrada para el auxiliar («Picking enviado para validar»); el escaneo
  no suma en OV por validar. Si la devuelven, se vuelve a abrir.
- Escaneo: el stock de cada lote al costado; debajo de la barra, «Lotes picados» con su cantidad; al completar el
  producto sale «✓ Completo» (sin «usar otro lote»).
- La reserva: lo recomendado no amarra el lote (cualquier lote válido se puede picar y a otra OV se le recalcula); lo
  que queda reservado es lo picado; al marcar listo y validar se confirma y, si el líder devuelve, se actualiza.

## Pruebas
- `tests/test_v171.py`.

## Sin migración.
