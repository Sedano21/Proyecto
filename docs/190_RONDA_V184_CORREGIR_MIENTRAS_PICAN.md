# Ronda V184: quien valida corrige lo registrado también mientras pican (15-dic-2026)

## Pedido del usuario

En la tabla MANUAL (datos de SAP), donde los auxiliares registran el picking en tiempo real, el Líder Operativo o el Asistente de Almacén deben poder editar el lote que picaron para corregirlo. Antes (V181) solo se corregía al final.

## Qué cambia

- `picking_correccion.puede_corregir` permite corregir también con el picking EN PROCESO. Sigue siendo solo para quienes validan (`picking.validar_final`).
- En la tabla MANUAL de la pantalla de la OV, las filas que ya tienen algo registrado muestran el botón **«Corregir»**. Abre la tarjeta «Corregir lo picado», donde se elige el lote correcto y la cantidad, con motivo. Mientras pican, la tarjeta aparece plegada; al final, abierta.
- Corrección del cálculo de reservas: al corregir mientras pican, la reserva recomendada de lo que aún falta picar ya no se descuenta dos veces. La línea queda con lo reservado antes, menos lo quitado, más lo corregido, sin pasar de lo pedido. Así los auxiliares siguen picando normalmente.
- Lo demás de V181 no cambia:
  - Al final se puede corregir hasta que Distribución valide la pre-guía.
  - Los auxiliares no editan lo ya registrado.
  - Todo queda en el historial y en la auditoría.

## Archivos

- `app/services/picking_correccion.py`.
- Plantillas: `picking_task.html` y `_v181_corregir.html`.
- `tests/test_v181.py`: la prueba que impedía corregir mientras pican se actualizó por el cambio de regla, y se agregó 1 prueba nueva.

Sin migración.
