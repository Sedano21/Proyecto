# Ronda V195: editar lo ya guardado en el picking, con autorización (16-dic-2026)

## Pedido del usuario

Una vez guardado lo picado, debe poder modificarse por un cambio de último momento: lote, fecha de producción y fecha de vencimiento. La modificación va **bajo autorización** del Líder Operativo, el Coordinador de Almacén, el Supervisor de Almacén, el Jefe de Logística o el Jefe de Operaciones. Cualquiera de ellos puede autorizar.

## Qué hace

- **El auxiliar pide la corrección.** En el picking conjunto (modo MANUAL) aparece «¿Cambió algo a último momento? Pedir corrección de lo ya guardado». Hay una fila por cada registro, con OV, producto, lote, cantidad, FP/FV y quién lo picó. En cada fila indica el lote, la cantidad, la FP o la FV correctos y el motivo (obligatorio). Se usa `picking_correccion.solicitar`.
- La solicitud queda en `picking_tasks.solicitudes` (migración **0090**).
- Llega la tarea **«Autorizar corrección del picking de la OV …»** (`PICKING_CORRECCION_SOLICITADA`, ALTA) a los cinco perfiles y a quien asignó el picking. Aparece en «Mis tareas» de esos perfiles.
- No se puede pedir otra corrección del mismo registro mientras haya una pendiente.
- **Quien autoriza la resuelve.** En la pantalla de la OV aparece «Correcciones por autorizar». Con **Autorizar** se aplica la corrección (`picking_correccion.corregir`): se ajustan la reserva, lo picado y el avance, queda en el historial y se rehace la pre-guía si ya la había. Con **Rechazar** hay que dar el motivo. Se usa `picking_correccion.resolver`.
- Al resolverse, quien la pidió recibe el aviso `PICKING_CORRECCION_RESUELTA` (informativo).
- Permiso nuevo **`picking.autorizar_correccion`** para LIDER_ALMACEN, ASIST_ALMACEN (tiene todo lo del Líder, V66), COORD_ALMACEN, COORD_ALMACEN_MP, SUPERV_ALMACEN, JEFE_LOGISTICA y JEFE_OPERACIONES.
- Quienes validan (V181) también pueden corregir directamente la FP y la FV, en la tarjeta «Corregir lo picado».
- **FP y FV:** la corrección queda en el registro del picking, y la pre-guía las toma de ahí (`guides.generate`). **El lote del sistema, que viene de SAP, no cambia.**
- Lo picado sigue siendo de quien lo picó. Al corregir el lote o la cantidad, el registro nuevo conserva a esa persona (V194).
- Se puede pedir la corrección mientras se pica y hasta que Distribución valide la pre-guía, igual que en V181 y V184.

## Archivos

- Migración `migrations/versions/0090_v195.py` y modelo `app/models.py` (`PickingTask.solicitudes`).
- `app/services/picking_correccion.py`: `solicitar`, `resolver` y `corregir` con FP y FV.
- `app/services/guides.py`.
- `app/views/almacen.py`.
- `app/catalogs.py`.
- Plantillas: `_v195_solicitudes.html` (nueva), `_v195_pedir.html` (nueva), `_v181_corregir.html`, `picking_task.html` y `picking_cliente.html`.
- `tests/test_v195.py`: 3 pruebas.

## También en esta entrega: el «Cargando…» no se quedaba al exportar

En «Control de costos de importación», «Exportar Excel» descargaba el archivo, pero la pantalla se quedaba en «Cargando…».

- **Causa:** el enlace usa `?excel=1`, que `static/v19.js` no reconocía como descarga.
- **Solución:** `esDescarga` ahora también reconoce `?excel=1`, `?pdf=1`, `?xls=1`, `?xlsx=1`, `?csv=1` y `?descargar=1`. En esos casos el aviso se quita cuando termina la descarga.
- **Seguro:** si se mostró el aviso para cambiar de página y la página no cambió en 45 s, el aviso se quita solo.
- `v19.js` pasa a la versión 1.7.
