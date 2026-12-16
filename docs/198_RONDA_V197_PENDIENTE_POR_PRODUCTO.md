# Ronda V197: pendiente por producto (despachar, picado, producir) (16-dic-2026)

## Pedido del usuario

«Necesito visualizar, por ejemplo de un producto, cuánto tengo pendiente por despachar, cuánto está picado y cuánto debería producir, y ver en el detalle a qué clientes corresponde, para una correcta planificación.»

## Qué hace

Pantalla nueva: **Almacén → «Pendiente por producto (despachar, picado, producir)»** y **Producción → «Pendiente por producto (qué producir)»** (`/almacen/pendiente-producto`, `pendiente_producto.calcular`). Muestra una fila por producto de las OV abiertas, con estas columnas:

| Columna | Cálculo |
|---|---|
| **Pendiente por despachar** | Lo pedido menos lo despachado. |
| **Picado** | Lo ya picado de esas OV que aún no sale. |
| **Stock libre** | Lo disponible que nadie ha picado. Lo solo recomendado cuenta como libre (V188). |
| **En producción** | Las solicitudes a Producción enviadas, validadas, programadas o en proceso, menos lo ya liquidado. |
| **En partes** | Lo que ya registraron los partes de producción (en proceso, pausados, pendientes o con liquidación externa pendiente) y aún no se liquida. Son las unidades del parte o, si no las tiene, los kg de salida entre los kg por unidad. Pedido del usuario: «en producción debe figurar también lo de los partes que se registran, para tener todo en tiempo real». |
| **A producir** | Pendiente − picado − stock libre − **lo mayor** entre en producción y en partes. Lo de un parte suele ser parte de una solicitud, así que no se cuenta dos veces. Si da negativo es 0 y se muestra «cubierto». |

- Al abrir un producto se ve el detalle **por cliente y OV**: cliente, OV (con enlace), fecha de despacho, pedido, despachado, picado y pendiente.
- Filtros: fecha de despacho hasta, producto (código o nombre) y grupo (PT, MQ, AB, GR, MP).
- Se ordena primero por lo que falta producir.
- Descarga en Excel con dos hojas: por producto y detalle por cliente.
- La ven quienes tienen el consolidado del picking, producción, OV o stock. Jefatura de Operaciones la ve con los permisos de V190.

## Archivos

- `app/services/pendiente_producto.py` (nuevo) y `app/views/almacen.py`.
- Plantillas: `v197_pendiente_producto.html` (nueva) y `base.html` (menú).
- `app/static/style.css` (versión 1.7.1).
- `tests/test_v197.py`: 2 pruebas.

Sin migración.
