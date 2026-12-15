# Ronda V180: picking conjunto por OV y hora de Perú en la versión (15-dic-2026)

## Pedido del usuario

1. En el pie de página, la hora del último cambio («Versión 1.0.0-mb · b589c32 15/12 16:14») no estaba en hora de Perú.
2. En el picking conjunto, al tocar una OV de «OV incluidas», la lista de abajo debe mostrar solo la cantidad de esa OV. Primero se ve el resumen del total y, al entrar a una OV, se pica por OV como antes.

## Qué cambia

- **Hora del cambio:** `app._git_version` toma la fecha del commit como marca de tiempo y la muestra en hora de Lima (UTC-5; Perú no cambia de hora). Antes usaba la zona horaria del equipo donde se hizo el commit, que era UTC.
- **Picking conjunto por OV** (`alm.picking_customer?ov=<tarea>`):
  - «OV incluidas» tiene el chip **Total** (todas las OV) y un chip por OV. El chip elegido queda resaltado.
  - Con una OV elegida, todo el paso 2 es solo de esa OV: «Lo picado con el escaneo» (pedido y picado de esa OV), la lista MANUAL, «Completar con otro lote» y «Anotar el lote del sticker».
  - Lo que se escanea o registra va solo a esa OV. Un aviso indica «Viendo y picando solo la OV …» con un enlace para volver al total.
  - En el **Total**, todo funciona como antes: lo picado se reparte entre las OV en orden y se ve cuánto se picó de cada una (V178).
  - «Iniciar», «Asignar» y «Todo listo» siguen siendo para todas las OV del picking.
  - Antes, el chip abría la pantalla suelta de la OV, que al auxiliar lo devolvía al picking conjunto.

## Archivos

- `app/__init__.py`.
- `app/views/almacen.py` (`picking_customer` y `picking_customer_scan`).
- `app/templates/picking_cliente.html` y `app/static/style.css` (versión 1.6.7).
- `tests/test_v180.py`: 3 pruebas.

Sin migración.
