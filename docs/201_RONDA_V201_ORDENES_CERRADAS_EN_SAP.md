# Ronda V201: órdenes cerradas en SAP que el módulo mostraba abiertas (16-dic-2026)

## Pedido del usuario

«Revisa bien, porque hay muchas órdenes que están cerradas en el SAP.» La pantalla «Órdenes de venta abiertas vs guías de SAP» mostraba 578 abiertas.

## Causa

- La lectura de SAP es incremental: trae solo las órdenes cuya **fecha de actualización (UpdateDate)** cambió desde la última lectura.
- SAP no siempre cambia esa fecha cuando la orden se cierra, por ejemplo al hacer la entrega que la completa o al cerrarla a mano.
- Por eso esas órdenes quedaban «ABIERTA» en el módulo hasta una relectura completa.

## Qué cambia

- `sap_v31.revisar_abiertas` corre en cada lectura incremental (`sync_historial`), solo leyendo de SAP:
  1. Pide a SAP **solo el número** de las órdenes abiertas: `DocumentStatus eq 'bost_Open'` y no anuladas, desde el inicio del historial.
  2. Busca las órdenes que el módulo tiene «ABIERTA» y que SAP ya no tiene abiertas.
  3. Las **relee completas**, de 20 en 20, con su estado real (cerrada o anulada) y lo entregado. Si el mismo número existe en otra serie, se toma solo la de esa orden.
- `rows_ordenes` acepta `docnums` para releer órdenes puntuales.
- El resultado de la lectura muestra cuántas se releyeron (`abiertas_releidas`). Si la consulta falla, se registra el error y lo demás se guarda igual.
- Como antes (V54), la OV del módulo toma el estado de SAP después de la lectura.
- La primera lectura después de actualizar el servidor corrige de una vez todas las que estaban mal. También se puede forzar con «Actualizar con SAP».

## Archivos

- `app/services/sap_v31.py`.
- `tests/test_v201.py`: 1 prueba.

Sin migración.
