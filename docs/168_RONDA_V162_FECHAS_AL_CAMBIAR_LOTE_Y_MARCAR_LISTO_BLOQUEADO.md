# Ronda V162 – Fechas al cambiar de lote y «Marcar listo» bloqueado mientras falte picar

## Observaciones (12-dic-2026)
- «No está jalando la F. producción y FV automáticamente» (Cambiar lote).
- «No debe dejar, debe estar bloqueado el terminar/trasladar al despacho, porque también debes saber cómo colocar allí
  que puede que salga menos productos de la OV o que una OV no salga por completo.»

## Qué se hizo
- **Fechas al cambiar de lote** (`picking_task.html`): el script buscaba «el primer elemento con data-fp» y encontraba
  una opción de la lista de lotes en vez de la casilla; además le cambiaba el valor a esa opción (el formulario podía
  enviar un lote vacío o equivocado). Ahora busca la casilla (`input[data-fp]`, `input[data-fv]`).
- **«Marcar listo» bloqueado** mientras falte picar (por OV y en el consolidado por cliente). Para seguir, el auxiliar
  declara lo que falta, con el motivo obligatorio:
  - con algo picado: **«Sale con menos productos de lo pedido»** (foto obligatoria);
  - sin nada picado: **«La OV no sale»** (sin foto).
  - En el consolidado, cada OV se declara sola según lo picado.
  - Va al Líder Operativo («Por validar», V157): valida con saldo reprogramado, devuelve o reprograma la OV.
- `picking_validacion.marcar_listo(..., declarado)`; `pk.finish(..., declarado)`; `pc.finalizar(..., falta)`.

## Pruebas
- `tests/test_v162.py`; `tests/test_v157.py` actualizado (ahora el faltante se declara: regla pedida por el usuario).
- Navegador (Pixel 5): al elegir el lote se completan FP y FV y se envía el lote elegido; paso 3 bloqueado.

## Sin migración.
