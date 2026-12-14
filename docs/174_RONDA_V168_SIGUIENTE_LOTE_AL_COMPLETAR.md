# Ronda V168 – Al completar un lote, el escaneo pasa al siguiente lote del producto

## Observación (14-dic-2026)
«Sale que ya no hay más que picar, pero puedes ver que falta completar» (PT-064: 1 de 2; el lote 202554TC ya estaba
completo y la otra unidad estaba reservada en otro lote).

## Qué se hizo
- `_v155_escaneo.html`: si el lote confirmado ya está completo pero al producto le falta, ya no sale «No se sumó»: se
  libera el lote confirmado y se abre la lista de lotes para elegir el siguiente (lo leído se suma al elegirlo).
- En la lista de lotes, el reservado con pendiente sale primero («✓ Este es el que debe picar (faltan N)»); el ya
  completo, abajo («✓ Ya completo»).
- No cambia nada de lo registrado.

## Sin migración.
