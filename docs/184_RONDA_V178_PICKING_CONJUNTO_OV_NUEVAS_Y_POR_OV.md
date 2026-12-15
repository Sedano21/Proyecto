# Ronda V178: picking conjunto: OV que llegan después y lo picado por OV (15-dic-2026)

## Pedido del usuario

Hay dos pantallas que no coincidían:

- En la programación («Hoy»), el auxiliar veía el cliente CINCO MILLAS con 2 OV y sus productos.
- En el picking conjunto del mismo despacho ya había 4 OV. Las 2 nuevas quedaban en «programado», con 0 %. Actualizar la página no lo corregía.

Además, el usuario pidió que la lógica se quede como estaba: picar por OV desde «OV incluidas», con la pantalla del total. Solo había que mostrar, en pequeño, debajo de «Lotes picados», cuánto se picó de cada OV.

## Causas

1. Cuando el picking conjunto ya estaba iniciado, el paso «1. Iniciar con foto» ya no aparecía. Por eso las OV que llegaban después del mismo despacho quedaban en PROGRAMADO: no se podían picar ni escanear en esa pantalla.
2. La programación agrupa por la fecha de picking de cada OV, y al auxiliar le muestra solo lo que tiene asignado. Las OV del mismo despacho con otra fecha de picking, o asignadas a otra persona, no salían en la tarjeta del cliente.

## Qué cambia

- `picking_cliente.unir_nuevas(user, ts)` suma esas OV al picking que ya está en proceso. Lo hace al abrir el picking conjunto o al escanear, solo si el usuario es del picking o lo asigna.
  - Usa la misma foto de inicio y el mismo personal.
  - Queda en auditoría como `PICKING_UNIDO_AL_INICIADO`.
  - Avisa a Calidad si un lote reservado está bloqueado, igual que al iniciar.
  - No incluye las OV que esperan la validación de Almacén (pedido grande de última hora).
- `_despacho_completo` (programación): cada despacho (cliente, fecha comprometida y almacén) se muestra con todas sus OV pendientes, en la primera sección donde aparece (hoy, mañana o día anterior). Así coinciden «Un solo picking de las N OV» y «Productos a preparar» con el picking conjunto.
- Escaneo conjunto: debajo de «Lotes picados» se ve, en pequeño, «OV … : n · OV … : m» cuando el producto está en más de una OV. Se actualiza con cada escaneo (`estado_escaneo` devuelve `por_ov`).
- No cambia nada más de la lógica del picking.

## Archivos

- `app/services/picking_cliente.py`: `unir_nuevas` y `por_ov` en `estado_escaneo`.
- `app/views/almacen.py`: `picking_customer`, `picking_customer_scan`, `_datos_escaneo_cliente` y `_despacho_completo` en `picking_schedule`.
- `app/templates/_v155_escaneo.html` y `app/static/style.css` (versión 1.6.6).
- `tests/test_v178.py`: 3 pruebas.

Sin migración.
