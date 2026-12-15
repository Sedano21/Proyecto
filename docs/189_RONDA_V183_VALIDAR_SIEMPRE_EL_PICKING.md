# Ronda V183: todo picking terminado lo valida el líder (15-dic-2026)

## Pedido del usuario

Hay que aprobar cuando se termina de picar o cuando ya no hay producto para completar. Los auxiliares declaran que terminaron, y el Líder Operativo (o quien valida) verifica que lo picado sea correcto. Si no lo es, lo devuelve para que vuelvan a picar, o lo edita él mismo (V181).

A la pregunta «¿todo "Todo listo" lo aprueba quien valida, aunque coincida?» respondió: «A - sí, por seguridad».

## Qué cambia

- `picking_validacion.marcar_listo`: aunque lo picado coincida con lo asignado, la OV queda **por validar**. Antes pasaba sola al despacho (regla de V157).
- El aviso `PICKING_POR_VALIDAR` dice «(coincide con lo asignado): validar» y tiene prioridad MEDIA. Si salió incompleto sigue siendo URGENTE.
- En la tarjeta de validación se ve «Coincide con lo asignado · confirme».
- Los textos del paso 3 y del aviso «Por validar» del picking conjunto reflejan la nueva regla.
- Parámetro nuevo `picking_validar_siempre` (verdadero por defecto). En falso vuelve la regla anterior.

## Pruebas actualizadas por el cambio de regla

Estas pruebas anteriores esperaban que lo que coincide pasara solo. Ahora validan como paso adicional, sin cambiar lo que prueban:

- `test_v07_almacen`, `test_v43`, `test_v163`, `test_v164`, `test_v174`, `test_v175` y `test_v181`.
- `test_v157::test_si_coincide_sigue_solo_sin_otra_revision` prueba la regla anterior con el parámetro en falso.
- `test_v157::test_devolver_para_corregir_avisa_a_los_auxiliares` ahora espera «por validar».

## Archivos

- `app/services/picking_validacion.py` y `app/catalogs.py`.
- Plantillas: `_v157_validacion.html`, `picking_task.html` y `picking_cliente.html`.
- `app/views/almacen.py` (mensajes) y `app/simulacion_escenario.py` (la simulación valida el picking terminado).
- `tests/test_v183.py`: 1 prueba.
