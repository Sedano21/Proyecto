# Ronda V204: productos en fumigación en la Bandeja de Calidad (16-dic-2026)

## Pedido del usuario

En la Bandeja de Calidad debe figurar una parte con los productos en fumigación. Debe indicar:

- qué productos y en qué cantidad;
- dónde se encuentran (por ejemplo, contenedor 1, contenedor 2, patio);
- la fecha de inicio y la fecha de liberación de la fumigación;
- el tiempo de fumigación.

## Qué cambia

- Nueva sección **«Productos en fumigación (N)»** en la Bandeja de Calidad, antes de «Lotes bloqueados». Usa `productos_en_fumigacion` en `app/views/calidad_v13.py`.
- Lista los lotes en estado EN_FUMIGACION con cantidad.
- Muestra por cada lote:
  - artículo y lote, almacén y cantidad;
  - **dónde se encuentra**: el lugar de la fumigación (zona: contenedor, patio…) y, si no lo tiene, la ubicación del lote;
  - **inicio** y **liberación**;
  - **tiempo de fumigación**: los días que lleva y los días previstos, más «faltan N» o «por liberar» si ya llegó la fecha.
- Se ordena por fecha de liberación. Los que ya deben liberarse quedan marcados en rojo.

## Archivos

- `app/views/calidad_v13.py`.
- `app/templates/cal_bandeja.html`.
- `app/static/style.css` (versión 1.7.5).
- `tests/test_v204.py`: 1 prueba.

Sin migración.
