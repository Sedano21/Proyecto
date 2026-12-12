# Ronda V163 – Escaneo del picking como en el supermercado

## Pedido (12-dic-2026)
- Después de elegir el lote correcto (o de cambiarlo), el lote no debe poder editarse y la cantidad debe ser
  automática.
- Cada escaneo suma, como en el supermercado: la unidad (EAN-13) suma 1 y el paquete (EAN-14) suma sus unidades; se
  puede mezclar (1 paquete de 4 + 1 unidad). Al llegar a lo pedido se habilita el paso 3.
- Si sale menos o una OV no sale, el auxiliar lo reporta con el motivo y el Líder Operativo valida (acepta y se genera
  la pre-guía, o lo devuelve para picar lo que falta) – V157/V162.

## Qué se hizo
- `picking.escaneo_sumar` / `escaneo_quitar` y la ruta `alm.picking_scan_add` (POST `/almacen/picking/<id>/escaneo`):
  cada escaneo se guarda al momento en un solo registro por tarea, línea y lote; no se pasa de lo reservado del lote
  («abra el paquete y escanee las unidades» si el paquete trae más de lo que falta); «Quitar el último escaneo».
- `etiquetas_rf.unidades_por_codigo`: EAN-13 suma 1; EAN-14 suma las unidades del paquete (tabla GS1 «Contenido» en
  UNIDADES, o las unidades por bulto del producto); si el producto SAP ya es el paquete («PAQUETE 4 UNID») suma 1; si no
  se sabe, aviso grande y no suma.
- Pantalla (`_v155_escaneo.html`): el lote se confirma una vez por producto (🔒, «usar otro lote» si cambia de
  ubicación); el formulario con lote y cantidad editables ya no se usa en el escaneo; panel «Lo picado con el escaneo»
  (picado de pedido con barra); al completar, aviso «¡Completo!» y lleva al paso 3. La cámara queda encendida entre
  lecturas (no cuenta dos veces el mismo código en 1,5 s).
- En el picking por tarea la OV pasa a «Preparada» (pre-guía) al marcar listo si coincide, o cuando el líder valida;
  ya no al llegar al 100 % (`register_picking(auto_preparar=False)` desde `picking.record`). El flujo de Preparación sin
  tarea no cambia.

## Pruebas
- `tests/test_v163.py`. Navegador (Pixel 5): EAN-13 → lote → +1; otro escaneo +1 sin volver a pedir el lote; EAN-14
  +12; quitar −12; el formulario editable no aparece.

## Sin migración.
