# Ronda V181: quienes validan corrigen al final lo picado (15-dic-2026)

## Pedido del usuario

Quienes validan el picking (Líder Operativo, Asistente de Almacén, etc.) deben poder editar al final lo que picaron los auxiliares de almacén. En la pantalla de la OV, las filas «Registrado» no dejaban cambiar el lote.

Respuestas del usuario:

- **Cuándo (opción B):** con el picking «por validar», y también si salió «coincide» o ya se validó, mientras Distribución no haya validado la pre-guía.
- **Qué:** el lote y la cantidad.
- **Dónde:** en la vista de quienes validan, que es la pantalla de cada OV.

## Qué hace

- En la pantalla de la OV, debajo de la validación final, aparece la tarjeta **«Corregir lo picado»**. Solo la ven quienes tienen el permiso `picking.validar_final`: Líder Operativo, Coordinador o Asistente de Almacén, y Jefe o Coordinador de Logística.
- Hay una fila por cada registro, con lote, cantidad picada, FP/FV y quién lo registró. Con «Corregir» se elige el lote correcto entre los de la línea y los demás lotes del producto en el almacén; los que no se pueden usar aparecen con su motivo. También se corrige la cantidad (0 quita el registro). El motivo es obligatorio.
- `picking_correccion.corregir` quita lo registrado (lo picado y su reserva en ese lote) y vuelve a registrar lo corregido con las mismas reglas del picking (`tomar_lote`): lote válido para el cliente, saldo que se puede tomar y máximo de lotes del despacho. Toma la FP y la FV del lote.
- Límites:
  - No se puede picar más de lo pedido.
  - Si la OV ya pasó como completa («coincide» o validada sin saldo), no se puede bajar la cantidad y dejarla incompleta.
  - Después de validada la pre-guía ya no se corrige: ya es la guía.
- La corrección queda en el historial de cambios (motivo `CORRECCION`), en la auditoría (`PICKING_CORREGIDO`) y en las diferencias de la validación final, como tipo «Corregido».
- Si la OV ya tenía pre-guía, se vuelve a generar con lo corregido.
- Los auxiliares siguen sin poder editar lo ya registrado.

## Archivos

- `app/services/picking_correccion.py` (nuevo).
- `app/services/picking_validacion.py` (diferencias y `comparar`).
- `app/views/almacen.py` (acción `corregir_picado` y lotes para corregir).
- Plantillas: `_v181_corregir.html` (nueva) y `picking_task.html`.
- `tests/test_v181.py`: 4 pruebas.

Sin migración.
