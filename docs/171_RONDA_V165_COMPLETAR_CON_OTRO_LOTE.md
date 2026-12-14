# Ronda V165 – Completar un producto con otro lote del mismo producto

## Pedido (14-dic-2026)
«Ten cuidado: si los auxiliares han hecho algún cambio o agregado información de sus picking, no lo elimines. Para un
producto el flujo perfecto es que sea con un solo lote, pero al momento pueden terminar de completarlo con cualquier
otro lote, siempre que sea del mismo producto.»

## Qué se hizo
- No se borra nada de lo ya registrado: sin migración ni cambios de datos; el escaneo solo junta sus propias lecturas;
  al completar con otro lote, lo ya picado del lote reservado se conserva y solo lo que falta pasa al otro lote.
- Motivo nuevo de cambio de lote: **«Se acabó el lote reservado: se completa con otro lote del mismo producto»**
  (`LOTE_AGOTADO`; la reserva de lo que falta pasa al otro lote y el resto del lote original queda como estaba).
- Pantalla conjunta, pestaña MANUAL: en cada fila pendiente, **«Completar con otro lote»** (lote del mismo producto,
  cantidad, motivo y observación); vuelve a la misma pantalla. En el ESCANEADO, el aviso del lote distinto lo explica.
- Como cualquier cambio de lote, lo revisa el Líder Operativo en la validación final (V157).
- Solo se ofrecen lotes que se pueden usar (verificados, con saldo libre y que cumplen las condiciones del cliente).

## Pruebas
- `tests/test_v165.py`.

## Sin migración.
