# Ronda V123: tablas encimadas en celular y OV de la programación «en espera»

**Fecha:** 04-dic-2026 · **Migración:** ninguna · **Catálogo:** sin cambios (nuevo paso del programador `ov_programacion_vinculadas`)

## 1. Pantallas que se encimaban en celular
**Observación:** en Stock y en el inicio de Calidad, en el celular, el bloque siguiente («Lotes», «Planeamiento de fumigación»)
quedaba encima de la tabla.

**Causa:** esas tablas tienen una altura máxima escrita en la plantilla (`style="max-height:300px"`). En celular la tabla se
vuelve tarjetas, más altas, y la regla del celular (`.tbl{max-height:none;overflow:visible}`) no le ganaba al estilo
escrito en la plantilla. El contenido se salía de la caja sin desplazarse y quedaba encima de lo que sigue.

**Cambio en `style.css`, bloque V123:**
- Hasta 760 px, ninguna caja de tabla (`.tbl`, ni una `.tw` con tabla apilada) conserva una altura máxima, aunque venga escrita en la plantilla.
- Las cabeceras de tarjeta (`.card-head`) bajan de línea cuando no caben sus botones. En Flota, «Agregar unidad» se salía de la pantalla.
- El código de barras de la prueba de escaneo se desplaza dentro de su caja.

**Verificación:**
- Se recorrieron todas las pantallas del menú de varios perfiles en 360, 768 y 1024 px, buscando cajas cuyo contenido se sale y páginas más anchas que la pantalla.
- Se simularon tablas con muchas filas en 360, 412, 768, 820, 1024 y 1366 px. Con el CSS anterior el problema se reproduce exactamente; con el nuevo no.

## 2. OV de la programación que «no se leían»
**Observación:** en la programación del 04/12 faltaban OV, por ejemplo una de las dos de un cliente, o las del 1er y 2do viaje de una unidad.

**Diagnóstico:**
- El archivo se lee completo: con OV ficticias que llevan esos mismos números entran las 18 OV, en sus 15 rutas por unidad y viaje.
- Cuando una OV de la programación aún no está en el módulo (no llegó de SAP) o no se puede programar (bloqueada, en borrador, en otra ruta activa…), la ruta se crea igual. Esa OV va como **carga sin OV**, para no detener la carga, como se pidió en V112.
- Esa línea solo decía «sin OV»: no se veía qué OV era ni por qué, y no se vinculaba después.

**Cambio:**
- Cada línea sin OV de la programación guarda el **n.° de OV esperado y el motivo**, por ejemplo «la OV aún no está en el módulo (no llegó de SAP)», «La OV … está bloqueada» o «saldo de la OV …».
- En la programación del día y en el detalle de la ruta se ven:
  - un aviso «N OV de la programación en espera» con sus números;
  - en cada cliente, «OV … en espera: motivo».
- **Se vincula sola:** cada minuto, junto con las demás verificaciones, se revisan esas líneas en las rutas que aún no salen.
  - Cuando la OV ya está en el módulo y se puede programar, pasa a ser parada de la ruta, en su viaje y su lugar, con su peso.
  - Queda en el historial de la ruta («OV vinculada sola a la carga sin OV») y en auditoría (`RUTA_OV_VINCULADA`).
  - Las filas repetidas de la misma OV (otro producto) en el mismo viaje se unen en esa parada.

## Archivos
`app/static/style.css`, `app/templates/base.html` (`v=1.4.0`), `app/templates/v88_escaneo_prueba.html`,
`app/services/rutas_excel.py` (`_marcar_libres`, `vincular_ov_pendientes`, `MOTIVO_NO_LLEGO`),
`app/services/ruta_puntos.py`, `app/services/scheduler.py`, `app/templates/_v99_puntos.html`, `app/templates/routes.html`,
`tests/test_v123.py`.
