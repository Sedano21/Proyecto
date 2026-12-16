# Ronda V208: Pendiente por producto más didáctico y bien calculado (16-dic-2026)

## Pedido del usuario

> Esto debe ser más didáctico, y calcula correctamente lo pendiente. Ejemplo: si tengo MERKAT, ver siempre la suma de
> cada uno y qué clientes, para poder revisar. Recuerda que descuentes lo ya picado y lo demás sí debe estar como
> pendiente. Y sí tener un cuadro si en parte en tiempo real se tiene, porque si ya terminó el parte entonces eso
> probablemente ya se haya entregado.

## Causa de lo mal calculado

«En proceso (partes)» sumaba también los partes **terminados** sin liquidar (estados PENDIENTE y LIQ. EXT. PENDIENTE), sin límite de fecha. Lo producido en esos partes normalmente ya se entregó al almacén y está en el stock libre, así que se descontaba dos veces y el producto salía «cubierto» sin estarlo.

Ejemplo de la captura: el PT-200 mostraba 5 491 «en proceso» frente a 999 pedidos.

## Qué cambia

- **Pendiente descontando lo picado.** Cada producto, grupo y OV muestra:
  - **Pedido sin despachar**;
  - **− Ya picado**;
  - **= Pendiente**, lo que falta preparar.
- **«En proceso ahora (partes)»** solo cuenta los partes que están corriendo: EN PROCESO o PAUSADO.
  - Los **partes terminados sin liquidar** se muestran aparte en cada producto, como «probablemente ya entregado».
  - Esos partes terminados **no se descuentan** de lo que falta producir.
- **A producir** = pendiente − stock libre − lo mayor entre programado y en proceso ahora.
- **Más didáctico:**
  - recuadro «¿Cómo se calcula?» con los pasos;
  - en cada producto, la cuenta en una línea (por ejemplo: 999 − 24 picado = 975 pendiente − 915 stock libre → producir 60).
- **Suma de cada cliente siempre visible.** En cada producto, una tabla por cliente con número de OV, pendiente y picado. El detalle de las OV sigue en «Ver las OV».
- **Filtro nuevo «Cliente (nombre o RUC)»**, por ejemplo MERKAT. Muestra solo lo de ese cliente, con sus totales.
- **Excel:** columnas nuevas:
  - pendiente sin lo picado;
  - partes terminados (no se descuentan);
  - suma por cliente.

## Prueba antigua actualizada

`tests/test_v200.py`: la columna cambió de nombre a «En proceso ahora (partes)», porque ya no incluye los partes terminados.

## Archivos

- `app/services/pendiente_producto.py`.
- `app/views/almacen.py`.
- `app/templates/v197_pendiente_producto.html`.
- `app/static/style.css` (versión 1.7.7).
- `tests/test_v208.py`: 2 pruebas.

Sin migración.
