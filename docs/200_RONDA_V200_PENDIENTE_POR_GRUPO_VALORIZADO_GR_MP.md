# Ronda V200: Pendiente por producto, por grupo, valorizado, programado y en proceso, y GR/MP necesarios (16-dic-2026)

## Pedido del usuario

Al filtrar, los indicadores de arriba deben actualizarse. Además se pidió ver:

- cuánto hay de cada código;
- la suma por grupo: PT, GR, MP, MQ, etc.;
- un valorizado de lo pendiente;
- «en producción» en dos listas: lo que está corriendo (partes) y lo que está en programación;
- un indicador de cuánto GR y cuánto MP se necesita para producir lo pendiente.

Todo debe estar actualizado en tiempo real con lo que suben a SAP.

## Qué cambia

- **Indicadores** (siempre con lo filtrado):
  - pendiente por despachar y a producir, en **kg**;
  - **valorizado** de lo pendiente (precio de cada OV, en S/ o US$ según la OV);
  - lo ya picado.
- **Por grupo** (`pendiente_producto.resumen`): una fila por grupo (PT, MQ, AB, GR, MP, EN, ME, SU) con cantidad de productos, pendiente, picado y a producir en su unidad, los mismos en kg, y el valorizado. El nombre del grupo filtra la lista.
- **Lista por producto:**
  - **Programado:** lo pedido a Producción por liquidar, o los partes ya programados; se toma lo mayor.
  - **En proceso (partes):** lo que se está produciendo ahora, en partes en proceso, pausados o pendientes, sin liquidar.
  - **Valorizado** por producto, y también por cada OV en el detalle.
  - **A producir** = pendiente − picado − stock libre − lo mayor entre programado y en proceso.
- **GR y MP necesarios para producir lo pendiente** (`pendiente_producto.componentes`):
  - Toma lo que falta producir de cada producto y lo multiplica por su lista de materiales vigente.
  - Lo suma por componente y lo compara con el stock libre del componente.
  - Muestra lo que falta y para qué productos se necesita.
  - Indicadores de **GR necesario** y **MP necesario** en kg.
- **Tiempo real:** se calcula al abrir la página con lo último que trajo SAP y lo registrado en el módulo (partes, picking). Muestra la hora y se recarga sola cada 5 minutos, salvo que se esté escribiendo.
- **Excel:** hojas «Por producto», con grupo, programado, en proceso y valorizado; «Por grupo»; «GR y MP necesarios»; y «Detalle por cliente».

## Archivos

- `app/services/pendiente_producto.py` y `app/views/almacen.py`.
- `app/templates/v197_pendiente_producto.html`.
- `tests/test_v200.py`: 1 prueba.

Sin migración.
