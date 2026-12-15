# Ronda V175 – Pre-guías con FP y FV

## Observación (14-dic-2026)
«Aquí (Pre-guías) al asistente le debe salir también las FV y FP.»

## Qué se hizo
- `preguias.html`: una fila por lote con su cantidad, **F. producción** y **F. vencimiento** (las que se guardaron en
  la pre-guía al terminar el picking); la tabla se apila en el celular. La pantalla «Revisar y aprobar» ya las mostraba.

## Pruebas
- `tests/test_v175.py`.

## Sin migración.
