# Ronda V146 – Excel y PDF en todos los reportes e informes (07-dic-2026)

> «Aún no permite descargar en PDF; todo lo que son reportes e informes que permita descarga en Excel y PDF.»

## Qué se hizo

- **Conversión en el servidor** (`views/__init__._otro_formato`, después de cada respuesta). Solo se activa con un GET
  que trae `?pdf=1` o `?xls=1` y recibe una respuesta 200; sin esos parámetros nada cambia.
  - `?pdf=1` sobre una descarga en Excel: el mismo contenido en PDF (`pdfreport.xlsx_to_pdf`). Cada hoja es una tabla
    sin filas ni columnas vacías, en horizontal si es ancha.
  - `?pdf=1` sobre una pantalla: el informe en PDF (`html_to_pdf`).
  - `?xls=1` sobre una pantalla de informe: sus tablas en Excel (`html_to_xlsx`).
- **Botón que falta** (`static/v146.js`). Junto a cada descarga en Excel se agrega «PDF», y junto a cada informe en
  PDF se agrega «Excel», salvo que la pantalla ya tenga los dos. Reconoce los enlaces con `formato=`, `salida=`,
  `excel=1`, `/excel` y `/pdf`.
- **Documentos solo en PDF:** guía, factura, cotización e impresión de documentos llevan `data-solo`, porque son
  documentos y no reportes.
- En las pantallas paginadas que no tenían Excel propio, el Excel generado trae las filas de la página que se ve.

## Pruebas

`tests/test_v146.py`:

- de Excel a PDF;
- descargas en el otro formato y sin el parámetro;
- documentos marcados para quedarse solo en PDF.
