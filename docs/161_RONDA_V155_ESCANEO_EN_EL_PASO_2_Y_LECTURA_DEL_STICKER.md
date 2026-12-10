# Ronda V155 – Escaneo dentro del paso 2 y lectura del sticker (LOTE, FP, FV)

## Pedido
- El escaneo debe leer del sticker de la unidad el **LOTE**, la **FP** y la **FV**, sin depender de una API externa, y funcionar ya.
- ESCANEADO / MANUAL deben estar **dentro del paso 2** («Seguimiento de control de despacho de producto terminado»), no en otra pestaña.

## Qué se hizo
- `picking_task.html`: se quitó el selector superior; el paso 2 (`#formato`) tiene dos pestañas: **ESCANEADO** (incluye `_v155_escaneo.html`) y **MANUAL (datos de SAP)** (el formulario de siempre). El botón «Picking con escaneo» abre `?modo=escaneo#formato`.
- `_v155_escaneo.html` (nuevo, extraído de `v86_picking_escaneo.html`, que ahora lo incluye): botón «Leer LOTE, FP y FV del sticker» (cámara o galería).
  - La lectura se hace **en el propio celular** con tesseract.js 5.1.1 empaquetado en `app/static/ocr/` (licencia Apache-2.0, ver archivos LICENSE). No se envía la foto a ningún servicio ni se necesita clave.
  - Se preprocesa la imagen (gris y contraste), se busca `LOTE …`, `FP …`, `FV …` (dd-mm-aa o dd/mm/aaaa).
  - El lote leído se compara con los lotes de la OV (tolerando confusiones O/0, S/5, B/8, Z/2, I/L/1):
    - ✓ reservado para esta OV → llena línea, lote, cantidad pendiente, FP y FV en el formulario;
    - ⚠ válido pero no reservado (cambio de lote);
    - ✗ no se puede usar, con el motivo (p. ej. pendiente de revisión de Calidad, sin saldo libre);
    - avisa si la FP/FV del sticker no coincide con la del sistema.
- `views/almacen._datos_escaneo(t)`: arma por línea `lotes_info {lote: {fp, fv, estado, motivo}}` (FP = `fecha_fab`, FV = `fecha_venc`); lo usan `picking_scan` y `picking_task`.
- `style.css` v1.5.8: estilos de las pestañas.

## Pruebas
- `tests/test_v155.py`: pestañas dentro del paso 2, un solo selector, `lotes_info` con FP/FV/estado.
- `tests/test_v116.py`: se actualizó la aserción del mensaje «no está configurada en el servidor» (regla cambiada: ya no depende de la API).
- Prueba en navegador (Pixel 5) con un sticker de demostración: leyó LOTE, FP y FV y llenó el formulario.

## Sin migración.
