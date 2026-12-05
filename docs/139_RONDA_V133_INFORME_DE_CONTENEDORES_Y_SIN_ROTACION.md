# Ronda V133: informe de recepción de contenedores y stock sin rotación solo de MP, GR, PT, MQ y AB

**Fecha:** 05-dic-2026 · **Migración:** `0083_v133.py` (tabla nueva `container_reports`) · **Catálogo:** bloque V133
(`sin_rotacion_tipos`, permiso `contenedores.registrar`)

## 1. Informe de recepción de contenedores (CP-LOG-001)
**Pedido:** «Añade este informe y registro al panel de Almacén: debe ser visible y poder ser registrado por los supervisores de almacén 1560 y 1524, el coordinador de logística, el coordinador de almacén, el asistente de almacén, el jefe de logística, el jefe de operaciones y gerencias, para que puedan llenar la información y se genere el reporte.»

**Dónde está:** Almacén › «Informe de recepción de contenedores».
- **Lista:** filtros por fecha, almacén y texto (producto, proveedor, lote, contenedor o precinto) y relación en Excel.
- **Por informe:** se ve, se completa y se descarga el reporte.

**Formulario**, en el orden del formato:
- **Datos de almacén:** almacén de recepción, responsable, fecha, hora de llegada y hora de término.
- **Datos del producto:** producto (con sugerencias), proveedor, procedencia, lote, calidad, FP, FV, empaque primario y secundario.
- **Control de recepción:** ticket de pesaje (kg), bultos totales, peso del saco vacío, peso neto, bultos no conformes y observación.
- **Control de transporte:** transporte, N° de contenedor, N° de precinto, tamaño de carreta y observación.
- **Control de la descarga:** cuadrilla, tipo de descarga, costo por tonelada y por contenedor, y observación. El tiempo de descarga se calcula como término − llegada.
- **Control de pesos:**
  - **Muestras:** se agregan con «+»; cada una lleva su peso bruto.
  - **Peso ideal:** si se deja vacío, es peso neto + saco vacío.
  - **Resumen**, como en el formato: tamaño de muestra, peso promedio, desviación, conformes (peso bruto ≥ ideal) y no conformes, con sus %.
- **Cierre:** referencias gráficas (texto y fotos, con la cámara del celular), datos adicionales y quitar fotos.
- **Numeración:** «001 - NNN». Queda quién registró y quién actualizó, con auditoría (`CONTENEDOR_INFORME_REGISTRADO` / `EDITADO`).

**Reporte en Excel**, hoja «INFORME_RM», con el diseño del formato:
- encabezado: logo, título y código CP-LOG-001, versión, página, fecha y número;
- las secciones con sus encabezados;
- la tabla de muestras con peso ideal y desviación, y el resumen de pesos;
- las referencias gráficas y los datos adicionales, con las fotos;
- pie con la razón social, el RUC y la dirección, tomados de los parámetros de la empresa.

**Quién lo ve y registra:** permiso `contenedores.registrar`.
- **Almacén:** supervisión (1560 y 1524/externos), coordinación (1560 y 1524) y asistente.
- **Logística y Operaciones:** coordinación y jefatura de Logística, y jefatura de Operaciones.
- **Gerencias:** general, adjunta y comercial.

## 2. Stock sin rotación: solo MP, GR, PT, MQ y AB
«En stock sin rotación considera solo MP, GR, PT, MQ, AB, pero no consideres láminas y esas cosas, pero sí alertas por ejemplo para compra de bobinas.»
- El stock sin rotación (pantalla, resumen del inicio, tablero de la empresa y aviso mensual) solo cuenta los artículos con prefijo MP, GR, PT, MQ o AB. El parámetro es `sin_rotacion_tipos`.
- No cuentan láminas, bobinas, sobreempaques ni suministros (EN, SU…).
- Las alertas de compra y reposición de bobinas y láminas siguen igual.

## 3. Barra superior
Una ruta de navegación larga ahora se acorta con «…» y ya no empuja los botones fuera de la pantalla. Pasaba con un título largo y un perfil de nombre largo en 1366 px.

## Archivos
`app/models.py` (`ContainerReport`), `migrations/versions/0083_v133.py`, `app/services/contenedores.py`, `app/views/almacen.py`
(`containers`, `container_form`, `container_excel`), `app/templates/v133_contenedores.html`, `app/templates/v133_contenedor.html`,
`app/templates/base.html`, `app/static/style.css` (`v=1.5.0`), `app/services/supply.py` (`tipo_rotacion`, `no_rotation`),
`app/catalogs.py`, `tests/test_v133.py`.
