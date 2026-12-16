# Ronda V209: el picking manual muestra lo que falta, no solo lo picado (16-dic-2026)

## Pedido del usuario

> Te tomaste muy en serio poner lo que se está picando en scanner que se refleje en manual: solo aparece lo picado
> literalmente, no aparece lo que falta; debería salir lo que falta. Revisa las 2 imágenes.

En el escaneo se veía PT-101 «0 de 200», sin lote. En MANUAL solo aparecía PT-143, el producto ya picado.

## Causa

La lista MANUAL arma una fila por producto y **lote recomendado**. Desde V169 las reservas son solo recomendaciones, y un producto que no tenía lote recomendado al programar (por ejemplo, sin stock libre en ese momento) no tenía fila. En el escaneo sí aparecía porque ahí el lote se confirma con el primer escaneo.

## Qué cambia

- **En MANUAL aparece cada producto con cantidad sin lote recomendado** (`picking_cliente.sin_lote`):
  - fila resaltada «Sin lote recomendado», con el total y **lo que falta** (y el detalle por OV);
  - debajo, los lotes libres del producto y su ubicación.
- **Para registrar**, el auxiliar elige el lote de la lista (o lo escribe) y la cantidad (`registrar_sin_lote`):
  - la OV toma ese lote, igual que al escanear;
  - se registra repartido entre las OV en orden;
  - queda como cambio de lote para la validación final del líder.
  - Si el lote no está en el sistema, se sigue usando «¿No encuentra el lote en el sistema?».
- **Corrección al tomar un lote** (`picking.tomar_lote`), en manual y escaneo: si la línea tiene una parte sin lote recomendado, el lote nuevo cubre primero esa parte. Ya no se baja lo recomendado de los otros lotes de la línea.

## Archivos

- `app/services/picking_cliente.py` y `app/services/picking.py`.
- `app/views/almacen.py`.
- Plantillas `_v209_sin_lote.html` (nueva) y `picking_cliente.html`.
- `app/static/style.css`.
- `tests/test_v209.py`: 2 pruebas.

Sin migración.

## V211: «✎ Editar» en MANUAL

> No deja editar en manual, recién sale la pestaña cuando voy para scanner.

**Causa:** la ventana de edición estaba dentro de la pestaña ESCANEADO. En MANUAL esa pestaña está oculta, así que la ventana se abría sin verse y aparecía recién al cambiar de pestaña.

**Arreglo:** la ventana pasa al cuerpo de la página al cargar (`_v155_escaneo.html`). Se probó en un navegador: en MANUAL, «✎ Editar» abre la ventana «Editar lo picado» a la vista.
