# Ronda V144 – Estibas: varias mercaderías, PDF y cuadrillas (07-dic-2026)

> «Se cargó lo de estibas pero está faltando que aparezca el más para agregar varias mercaderías, además de configurar
> la cantidad y peso de cada uno… te adjunto nuevamente la lista de cuadrillas… para que lo añadas en la lista
> desplegable.» — «A, más una opción de otros y escribir el nombre.» — «Debe poder exportarse en PDF también.»

## Qué se hizo

### Varias mercaderías
- Columna nueva `estiba_reports.lineas` (lista), con la migración aditiva `0086_v144.py`. Cada línea tiene
  `{product_code, descripcion, cantidad, peso_presentacion}`.
- La primera mercadería se sigue guardando también en los campos del formato. Los informes anteriores, de una sola
  mercadería, se leen igual (`estibas.lineas_de`).
- En el formulario, «Mercadería» tiene una fila por producto o servicio con su cantidad de sacos o paquetes, su peso por
  presentación y sus kg. El botón **«+ Agregar otra mercadería»** agrega filas (hasta 40) y la «×» quita una.
- Total kg = suma de cantidad × peso de cada fila. TN, costo neto, IGV o retención y total salen de ese total.
- **Excel CP-LOG-002**: cada mercadería ocupa su propia fila del bloque 1-4 y los bloques siguientes bajan.
- **Relación en Excel**: una fila por informe, con los productos juntos y la cantidad total.

### PDF
- `estibas.pdf` genera el informe en A4 horizontal con el diseño del formato: logo, título, recuadro del código, versión,
  página y fecha, las filas de mercadería, las barras azules de cada bloque y el pie con los datos de la empresa.
- Se descarga con **«Reporte en PDF»**, en el informe y en cada fila de la lista.
- **«Relación en PDF»** descarga la lista filtrada (`estibas.pdf_lista`).

### Cuadrillas
- Con la autorización expresa del usuario (opción A), el parámetro `estibas_cuadrillas` agrega ELIAS QUISPE,
  ANIBAL PEREZ, PANDA, PELAYO, JUNIOR y MONTACARGAS J & R mediante `PARAMS_AGREGAR`.
- No se quita ninguna de las ya registradas, como las escritas en «Otros».
- «Otros…» sigue disponible para escribir otro nombre, que queda en la lista.

## Pruebas

`tests/test_v144.py`:

- varias mercaderías suman los kg;
- un informe anterior se lee igual;
- Excel y PDF con varias filas;
- las cuadrillas en el desplegable;
- las pantallas y las descargas.
