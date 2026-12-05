# Ronda V136: Logística ve y descarga la programación, y plano de la planta en los movimientos

**Fecha:** 05-dic-2026 · **Migración:** ninguna · **Catálogo:** bloque V136 (`plano_planta`)

## 1. La programación que sube Distribución, para el Coordinador de Logística
**Pedido:** «Para el coordinador de logística debería salirle un botón para descargar o ver en imagen la misma programación que sube el coordinador de distribución.»

**Cambios:**
- Al **aplicar** la programación (Excel, CSV o foto), el archivo ya no se borra. Se conserva con su fecha de despacho y queda en la auditoría (`PROGRAMACION_SUBIDA`, con el nombre original y las rutas creadas).
- En «Programación de distribución», para la fecha, aparece el bloque **«Programación subida por Distribución»**. Muestra cada archivo con quién lo subió, la hora y los botones **Ver** y **Descargar**.
- **Ver:** si es Excel o CSV, cada hoja se muestra como tabla (con las celdas combinadas repetidas, como en el archivo); si es foto, se muestra la imagen.
- **Descargar:** baja el archivo con su nombre original.
- **Quién lo ve:** quien ve Distribución, el Coordinador de Logística incluido.

## 2. Plano de la planta en los movimientos punto a punto
**Pedido:** «Agregar una imagen del mapa de la planta para que marquen, por si los montacarguistas no se pueden guiar: punto 1 y luego punto 2 en la misma imagen; desde la vista del montacarguista le saldría un ojo de ver ubicaciones exactas con la imagen marcada.»

**Cambios:**
- **Subir el plano:** en Movimientos punto a punto, sección plegable «Plano de la planta», para Sistemas o quien gestiona los movimientos (`config.editar` o `movimiento.ver_todos`).
  - Se sube una imagen PNG o JPG y queda en el parámetro `plano_planta`.
  - El plano que envió el usuario no va en el código, porque es un dato de la empresa: se sube desde el módulo.
- **Marcar al solicitar:** sección opcional «Marcar en el plano de la planta».
  - El 1.er toque marca el **punto 1** (origen, verde), el 2.º el **punto 2** (destino, rojo) y un 3.er toque vuelve a empezar; también hay «Borrar marcas».
  - Los puntos se guardan en % de la imagen, así que se ven igual en el celular y en la computadora.
- **Ver ubicaciones exactas:** cada movimiento con marcas tiene un **ojo** que abre el plano con el 1 y el 2 y los nombres del origen y el destino. Sirve al montacarguista y a quien vea el movimiento.

## Archivos
`app/views/distribucion.py` (`routes_excel`, `uploaded_schedule`, `routes`), `app/services/rutas_excel.py`
(`guardar_programacion`, `programaciones_subidas`, `programacion_subida`, `leer_para_ver`), `app/templates/routes.html`,
`app/templates/v136_programacion_subida.html`, `app/services/supply.py` (`plano_planta`, `guardar_plano`, `marcas_plano`,
`request_move`), `app/views/suministro.py`, `app/templates/moves.html`, `app/static/style.css` (`v=1.5.1`), `app/catalogs.py`,
`tests/test_v136.py`. De paso, los íconos «map» y «list», que no existen, se cambiaron por «route» y «clipboard».
