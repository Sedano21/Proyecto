# Ronda V149 – PDF (y Excel) del informe de estibas igual al formato (07-dic-2026)

> «Te adjunto la imagen de cómo debería salir y en rojo lo que debes corregir para que figure como la imagen en el
> reporte de estibas al momento que se genera el PDF.»

## Qué se corrigió (PDF y también el Excel, para que ambos coincidan)

1. **Logo del encabezado.** El formato usa el logo de Corporación Productiva sin el «SAC» vertical, dentro de su
   recuadro. Se agregó `static/img/logo_corporacion_productiva_formato.png`, recortado del logo que ya tenía el sistema;
   no se tomó nada del archivo del usuario.
2. **N° del informe.** Ahora va en rojo, como quinta fila del recuadro del código, debajo de la fecha. Antes quedaba
   suelto fuera del recuadro.
3. **Bloque 1-4** (fecha, descripción, cantidad y peso). Tiene la barra azul de títulos y las filas celestes, como los
   demás bloques.
4. **Pie.** Logo de Cosecha Andina a la izquierda y de Cantaclaro a la derecha, con los datos de la empresa al centro.
   Los dos logos ya estaban en `static/img` y se ajustan al margen según su tamaño real.

## Pruebas

`tests/test_v149.py`:

- en el Excel: el N° en rojo en D5, la barra azul en la fila 7 y las 3 imágenes;
- en el PDF: que tenga al menos 3 imágenes.
