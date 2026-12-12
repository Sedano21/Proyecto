# Ronda V159 – Picking con el celular como RF: EAN de la unidad o del paquete y lote de la lista en vivo

## Pedido (11/12-dic-2026)
- La foto del sticker no lee bien el lote (stickers térmicos, brillo, inclinación).
- Producción usa EAN-13 para unidades y EAN-14 para paquetes; el EAN solo dice el producto, no el lote ni las fechas.
- «Sí, haz la etapa A ya» (escanear el EAN y elegir el lote de la lista en vivo). La etapa B (código con lote dentro del
  sticker) no se hace: cambiaría la etiqueta que llega al cliente y habría que imprimir una por unidad.

## Qué se hizo
- Escaneo (`_v155_escaneo.html`), en este orden:
  1. **Código de barras** (cámara, pistola lectora o escrito): EAN-13 (unidad) o EAN-14 (paquete); también GS1-128 con
     (01).
     - EAN de un producto de la OV → paso 2.
     - EAN de otro producto → aviso grande «Está picando OTRA PRESENTACIÓN» (solo Volver).
     - EAN sin código SAP o no registrado → aviso grande para avisar al encargado.
  2. **¿Qué lote dice el sticker?** Lista en vivo de los lotes del producto en el almacén (FP, FV, ubicación): el
     reservado primero («Este es el que debe picar»), luego los que se pueden usar y los que no (con el motivo). Se toca
     el lote o se escriben sus últimos caracteres (tolera O/0, S/5, B/8, Z/2, I/L/1).
     - El reservado llena el formulario; otro lote abre el aviso con «Volver» / «Cambiar de lote» (V157).
     - EAN-14: se cuenta por paquetes (cantidad = paquetes × unidades por bulto del producto); si no se sabe cuántas
       unidades trae el paquete, se pide la cantidad en unidades.
  3. La foto del sticker queda como ayuda (desplegable), no como forma principal.
- No se mezcla el Excel con el stock: el EAN es dato fijo (tabla GS1 ↔ SAP de Configuración) y los lotes se consultan
  al momento del escaneo (el stock se actualiza con SAP).
- `parte.import_gtins`: si el Excel tiene varias hojas, usa la primera que tenga la columna del EAN (p. ej. «EANS»).
- `alm.picking_find_lot` acepta `ean=` (de qué producto es un EAN).

## Pruebas
- `tests/test_v159.py`: carga de la hoja EANS entre otras; pantalla con EAN y lista de lotes (ubicación, stock,
  unidades por bulto); búsqueda de EAN de otro producto y de EAN no registrado.
- Navegador (Pixel 5): EAN-13 → lista de lotes; «05A» → lote reservado en el formulario; EAN-14; otra presentación;
  código no registrado.

## Sin migración.
