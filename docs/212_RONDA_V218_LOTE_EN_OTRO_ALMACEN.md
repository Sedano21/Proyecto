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

## V226: el lote está en ALM-001, pero SAP tiene menos stock del que hay en físico

> Acaban de picar una OV con PT-200, lote 320044IS. El lote sí está cargado en SAP, pero solo hay 31 en stock en SAP y en el sistema; en físico tienen más (picaron 92). También debería dejar registrar la cantidad que falta, como dijimos de la liquidación, abajo en «¿No encuentra el lote en ALM-001?», para que luego lo regularice quien tenga la responsabilidad.

- **Primero se registra lo que dice SAP**, en la lista o con el escaneo (en el ejemplo, los 31). Mientras quede stock de SAP del lote para esa OV, el formulario lo indica y pide registrarlo en la lista.
- **Lo que se picó por encima** (en el ejemplo, 61) se anota en «¿No encuentra el lote en ALM-001?»:
  - el formulario avisa que el lote está con solo N en SAP;
  - la FP y la FV se llenan con las de SAP;
  - cuenta como picado.
- Queda marcado **«falta regularizar el stock en SAP»** (`origen = FALTA_STOCK`):
  - la **alerta** dice «Regularizar stock en SAP: lote … (se picó más de lo que dice SAP)», con lo que tiene SAP y lo picado de más;
  - va a los mismos responsables de la liquidación: Jefatura de Operaciones, Coordinación de Logística y Producción;
  - la **validación del líder** lo muestra como «se picó más de lo que dice SAP, falta regularizar el stock en SAP»;
  - la **guía espera** esa regularización.
- **Cuando la actualización de stock de SAP trae el lote con stock suficiente** para todo lo picado, lo anotado se une solo al lote y el aviso se cierra. Si SAP todavía no lo tiene, no se une y la guía sigue esperando.
- Archivos:
  - `app/services/lote_por_liquidar.py` (`disponible_en`, `falta_stock`, mensajes y unión con SAP) y `app/services/picking_validacion.py`;
  - `app/views/almacen.py` (búsqueda del lote) y `app/templates/_v177_sticker.html`;
  - `tests/test_v226.py`.
