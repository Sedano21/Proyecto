# Ronda V177: lote del sticker por liquidar en SAP (15-dic-2026)

## Pedido del usuario

A veces Producción no liquida a tiempo: todavía no usa el módulo o se demora en SAP. Entonces el auxiliar de almacén
tiene en la mano un producto cuyo lote no está en el sistema. Lo pedido:

- En la opción MANUAL, permitir anotar el lote, la FV y la FP del sticker que no esté en SAP ni en el módulo.
- Que el aviso llegue a la Jefatura de Operaciones, la Coordinación de Logística, la Jefatura de Producción y el
  Asistente de Producción, para que liquiden en SAP.
- La opción solo se habilita cuando el auxiliar no encuentra el lote declarado en el sistema.

Respuestas del usuario:

1. Lo anotado cuenta como picado, y la guía espera la liquidación en SAP.
2. Cuando SAP trae el lote, entra directo (como los lotes nuevos de SAP desde V156).
3. En la validación final, el líder lo ve como «lote del sticker, por liquidar».
4. Si se demora, el aviso pasa a URGENTE (24 h por defecto).
5. La FP y la FV son obligatorias.

## Qué hace

| Paso | Detalle |
|---|---|
| Pantalla | En el modo MANUAL del picking (pantalla conjunta del cliente y pantalla de la OV) aparece «¿No encuentra el lote en el sistema? Anotar el lote del sticker». Se elige el producto y se escribe el lote. Si el lote está en el sistema, el formulario lo dice y no deja seguir. Si no está, se habilitan FP, FV, cantidad y observación. |
| Validaciones | Lote obligatorio. FP y FV obligatorias. La FP no puede ser posterior a hoy. La FV debe ser posterior a la FP y no puede vencer antes del despacho. La cantidad no puede superar lo que falta picar. Se respeta el máximo de lotes por producto del cliente en todo su despacho (V170). Si el mismo lote ya fue anotado, se suma con las mismas fechas; con fechas distintas se rechaza. |
| Stock | El lote queda en el módulo en el estado **«Por liquidar en SAP (anotado del sticker)»**. No se ofrece a otras OV y no genera el aviso de lote bloqueado por Calidad. Lo recomendado y no picado de los otros lotes de la línea se libera (la reserva sigue a lo picado, V169). |
| Picking | Cuenta como picado: suma al avance y queda en el formato con la FP y la FV del sticker. Se registra como cambio de lote con el motivo `LOTE_POR_LIQUIDAR`. |
| Aviso | `LOTE_POR_LIQUIDAR` llega, con prioridad MEDIA, a JEFE_OPERACIONES, COORD_LOGISTICA, JEFE_PRODUCCION y ASIST_PRODUCCION. Aparece en «Mis tareas» de esos perfiles. Indica el lote, la FP, la FV, la cantidad y las OV. Es un solo aviso por lote; si se anota más, el texto muestra el total. |
| Urgente | El paso del programador `lotes_por_liquidar` emite «URGENTE: liquidar en SAP…» (ALTA) cuando se superan las horas del parámetro `lote_por_liquidar_horas_urgente` (24). |
| Validación final | La diferencia es de tipo `LOTE_POR_LIQUIDAR`. En la tabla, el estado es «⚠ Lote del sticker: por liquidar en SAP» y el lote picado lleva la marca «por liquidar». El aviso al líder lo menciona. |
| Guía | La pre-guía muestra el lote con la marca «por liquidar en SAP» y una nota. El botón «Validar y registrar en SAP» queda deshabilitado. `guides.validate` lo rechaza y `guides.try_push` no envía la guía a SAP mientras la OV tenga un lote por liquidar. |
| Cuando SAP lo trae | En la carga de stock de SAP (manual o automática), el lote por liquidar no se compara ni se pone en cero. Si SAP trae un lote con el mismo nombre (`lotes.misma`), pasa lo siguiente: las reservas y lo picado pasan al lote real; los registros que apuntaban al lote anotado (Calidad, certificados…) pasan al real; la pre-guía toma la FP y la FV de SAP; se cierran los avisos; y el lote anotado desaparece. Si SAP trae menos de lo picado, sale un aviso ALTA para revisar la liquidación. |

## Archivos

- `app/services/lote_por_liquidar.py` (nuevo): `anotar`, `en_sistema`, `pendientes_de_orden`, `bloquea_guia`,
  `al_cargar_stock`, `avisar_urgentes`.
- `app/services/picking_cliente.py`: `anotar_sticker`, que reparte lo anotado entre las OV del cliente en orden.
- `app/services/uploads.py` (`_c_stock`): excluye los lotes por liquidar y une los que ya llegaron.
- `app/services/guides.py`: el lote por liquidar se marca en la pre-guía y bloquea la guía.
- `app/services/picking_validacion.py`: diferencias, `comparar` y título del aviso.
- `app/services/picking.py` (`bloqueo_calidad`) y `app/services/stock.py` (etiqueta del estado).
- `app/services/scheduler.py`: paso `lotes_por_liquidar`.
- `app/views/almacen.py`: acción `anotar_sticker` en las dos pantallas, `_sticker` y la revisión
  `buscar-lote?sticker=1&producto=…`.
- Plantillas: `_v177_sticker.html` (nueva), `picking_cliente.html`, `picking_task.html`, `_v157_validacion.html` y
  `preguias.html`. El CSS pasa a la versión 1.6.5.
- `app/catalogs.py`: alerta `LOTE_POR_LIQUIDAR`, parámetro `lote_por_liquidar_horas_urgente` y la clave
  `LOTE_POR_LIQUIDAR` en `tareas_del_cargo`. En una base existente esa clave se agrega una sola vez.
- `tests/test_v177.py`: 7 pruebas.

Sin migración: el estado nuevo usa la columna `stock_lots.estado`, que ya existe.
