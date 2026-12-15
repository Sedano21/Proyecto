# Ronda V182: la programación muestra cómo quedó la validación final (15-dic-2026)

## Pedido del usuario

El usuario preguntó, sobre la programación de picking: ¿lo que está «LISTO» fue validado por el Líder Operativo, y lo que sigue «EN PROCESO» es porque se declaró que no hay producto o porque se valida OV por OV?

## Qué cambia

Debajo del estado de cada OV, en «Programación de picking», ahora se ve:

| Lo que se ve | Qué significa |
|---|---|
| «aún no marcan «Todo listo»» | Están picando, aunque el avance esté al 100 %. |
| «por validar · marcó listo …» | El auxiliar terminó y no coincidió con lo asignado (otro lote, incompleto o no sale). Lo revisa quien valida. La tarea sigue «EN PROCESO» hasta que la validen. |
| «devuelto para corregir» | Quien valida lo devolvió a los auxiliares. |
| «coincide: pasó sin revisión» | Lo picado coincidió con lo asignado y pasó solo (regla de V157). |
| «validado por …» | Lo validó el Líder Operativo u otra persona que valida. |

## Archivos

- `app/templates/_v128_tabla.html`.
- `tests/test_v182.py`: 1 prueba.

Sin migración.
