# Ronda V89 (01-dic-2026): las OV de SAP en la lista de OV, igual que en «OV vs guías de SAP»

## Observación

«No me están saliendo las últimas OV que están cargando en la vista de la izquierda… debe coincidir en las vistas…
recuerda traer todas las guías… además de las facturas, que creo que las relacionan por orden de compra, orden de venta
o guía».

## Causa

Las dos vistas leen SAP por caminos distintos:

| Vista | De dónde sale | Cómo se actualizaba |
|---|---|---|
| **OV vs guías de SAP** | Historial de SAP (órdenes de venta y de servicio, guías, consumos). | Se guarda solo al detectar cambios. |
| **Órdenes de venta** (lista del módulo) | La «carga de OV» que el vigilante crea con las OV abiertas de SAP. | La carga **solo se aplicaba sola si «OV» estaba en el parámetro `sap_autoconfirmar`**. Por defecto solo estaban LIQUIDACION y BOM, así que la carga quedaba esperando autorización. Además, **una sola línea con error frenaba toda la carga**, por ejemplo una línea de texto sin código o una línea con cantidad 0. |

## Qué se hizo

**Carga de OV desde SAP**
- La carga se aplica sola: «OV» se agregó a `sap_autoconfirmar`, sin quitar lo que ya estaba configurado. Para volver a
  revisarla a mano, quite «OV» de ese parámetro.
- Las líneas de texto y las líneas sin cantidad de la OV de SAP ya no entran a la carga.
- Si una OV trae un dato que la carga no acepta (por ejemplo, sin fecha de entrega), **solo esa OV queda fuera**, con su
  motivo, y las demás entran.

**Aviso en la lista «Órdenes de venta»**
- Cuando hay OV de venta abiertas en SAP que aún no están en la lista, aparece arriba el aviso **«N OV abiertas en SAP
  aún no están en esta lista»**.
- Al abrirlo se ve, por cada OV: número, emisión, entrega, cliente y **por qué no está**. Por ejemplo: carga de SAP sin
  aplicar, OV excluida por un error o todavía no traída. También se ve un enlace a la última carga de OV.
- El aviso no se muestra a los ejecutivos de ventas.

**Guías**
- Se leen **todas** las guías (entregas) de SAP desde la fecha de inicio del historial, no solo las de la OV. Incluye las
  que salen de una factura de reserva.
- De cada guía se guardan también los datos internos de SAP (V88).

**Facturas**
- Ya se enlazaban a la OV por la OV de origen y por la guía, tanto la guía en que se basa la factura como la factura que
  cita la guía.
- Ahora también se enlazan por la **orden de compra del cliente**: el campo «Referencia / N° de OC» de la factura en SAP
  (NumAtCard) se compara con la OC de la OV del mismo cliente.
- Las facturas ya leídas se vuelven a leer una vez para tomar ese dato.

## Pendiente de confirmar en el servidor

En el servidor real hay que confirmar:
- que el parámetro `sap_autoconfirmar` quedó con «OV»: se agrega solo al iniciar la aplicación actualizada;
- que, tras la siguiente revisión del vigilante, el aviso de la lista queda en cero.

Si el aviso sigue mostrando OV, su motivo dice qué falta.
