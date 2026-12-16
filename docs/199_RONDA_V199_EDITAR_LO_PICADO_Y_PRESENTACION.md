# Ronda V199: el auxiliar edita lo picado, MANUAL refleja lo escaneado y presentación clara (16-dic-2026)

## Pedido del usuario

1. Los auxiliares de almacén deben tener un botón para editar, tanto en escaneo como en manual, por cada producto de la lista de picking:
   - Se abre una ventana con lo que ya picaron.
   - Pueden eliminar un lote con su cantidad, o cambiar el lote si se equivocaron, pero solo por lotes de ese producto, junto con la cantidad.
   - Lo editado o eliminado se refleja en el total picado y en lo picado por OV.
   - Queda en el historial de ediciones que ven el Líder Operativo y el Asistente de Almacén.
2. En manual se equivocan de presentación (5 KG o 500 G). Hay que destacarla y validarla.
3. Lo que se pica por escaneo no se veía en MANUAL.

## Qué cambia

- **Editar lo picado (auxiliar):**
  - En el escaneo («Lo picado con el escaneo») cada producto tiene **«✎ Editar lo picado»**, y en la tabla MANUAL (conjunta y de la OV) cada fila picada tiene **«✎ Editar»**.
  - Se abre una ventana con los registros del producto (OV y quién picó). Por cada uno se elige el lote (solo lotes de ese producto) y la cantidad y se pulsa **Guardar**, o se pulsa **Eliminar**.
  - Se usan `picking_correccion.editar_auxiliar` y `POST /almacen/picking/registro/<id>/editar`.
  - Se puede **mientras pica**, antes de «Todo listo». Después sigue la corrección con autorización (V195).
  - Al cerrar la ventana la página se recarga, con el total y lo picado por OV al día.
- **Historial de ediciones:** en la pantalla de la OV y en el picking conjunto, quienes validan, autorizan o asignan ven «Historial de ediciones de lo picado»: fecha, OV, quién (marcado «auxiliar»), producto, antes y después (o «eliminado») y detalle.
- **Corrección de reservas:** al eliminar o corregir lo picado, la reserva de ese lote queda como lote recomendado. Antes se quitaba, y después no se podía volver a registrar («se excede lo reservado»). Lo corregido conserva a quien lo picó.
- **MANUAL refleja lo escaneado:**
  - Al pasar de ESCANEADO a MANUAL después de escanear, la lista se recarga.
  - Cada fila muestra **«Del producto (todos los lotes, escaneo y manual): X de Y»**, porque lo escaneado puede estar en otro lote que el recomendado.
- **Presentación (5 KG o 500 G):**
  - En la tabla MANUAL la presentación sale en grande y con color: naranja para 1 kg o más, azul para menos de 1 kg. También se muestra la marca.
  - Al **Registrar** se pide confirmar: «¿El empaque que tiene en la mano dice 5 KG · COSECHA ANDINA?».
  - El escaneo ya avisa cuando es otra presentación (V157).

## Archivos

- `app/services/picking_correccion.py` y `app/views/almacen.py`.
- Plantillas: `_v155_escaneo.html`, `picking_cliente.html`, `picking_task.html` y `_v199_historial.html` (nueva).
- `app/static/style.css` (versión 1.7.2).
- `tests/test_v199.py`: 3 pruebas.

Sin migración.
