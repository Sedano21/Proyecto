# Ronda V218: «¿No encuentra el lote en ALM-001?» y lote en otro almacén (17-dic-2026)

## Pedido del usuario

> Cuando le dé allí en NO ENCUENTRA EL LOTE EN EL SISTEMA, en vez de «sistema» debe decir «en ALM-001». La pregunta es:
> si ese lote aún sigue en ALM-003, ¿lo va a poder registrar allí abajo cuando le dé en «Anotar como picado»?

Respuesta y propuesta aceptada por el usuario («sí, hazlo así»):
- Antes no se podía: el formulario decía que el lote «no está en SAP ni en el módulo».
- Si el auxiliar lo anotaba, quedaba como «por liquidar en SAP», cuando en realidad ya está liquidado en otro almacén y solo falta el traslado.

## Qué cambia

- **El título** dice «¿No encuentra el lote en ALM-001?» (el almacén del picking) en lugar de «en el sistema». La explicación distingue los tres casos.
- **Si el lote está en SAP en otro almacén** (por ejemplo ALM-003 · Tránsito de Producción):
  - el formulario lo avisa en naranja, con el almacén, su nombre y la cantidad;
  - deja **anotarlo como picado** con la **FP y FV de SAP** (se llenan solas y no se editan);
  - el lote queda «por liquidar» en el almacén del picking, marcado como **traslado pendiente desde ALM-003** (`origen = TRASLADO:ALM-003`);
  - la **alerta** dice «Trasladar en SAP de ALM-003 a ALM-001: lote … (picking)» y pide el traslado, no la liquidación. Después de 24 h se vuelve urgente, igual que antes;
  - la **validación del líder** lo muestra como «en SAP está en ALM-003, falta el traslado en SAP»;
  - la **guía espera el traslado en SAP**;
  - cuando la actualización de stock de SAP trae el lote a ALM-001, lo anotado **se une solo** al lote real y la alerta se cierra (mismo mecanismo de V177).
- **Si el lote no está en ningún almacén**, sigue igual que antes: por liquidar en SAP con las fechas del sticker.
- **Si está en el almacén del picking**, sigue igual: se pide registrarlo en la lista.

## Archivos

- `app/services/lote_por_liquidar.py` (`en_otro_almacen`, `traslado_de`, `falta_txt`, mensajes) y `app/services/picking_validacion.py`.
- `app/views/almacen.py` (búsqueda del lote y título con el almacén).
- `app/templates/_v177_sticker.html`.
- `tests/test_v218.py`: 2 pruebas.

Sin migración.
