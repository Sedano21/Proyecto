# Ronda V210: logo de la marca en el picking (16-dic-2026)

## Pedido del usuario

> En vez de eso de CANTACLARO sería mejor poner el logo de la marca que se pide, en vez de ponerlo en negrita.

## Qué cambia

- **Pantalla nueva «Logos de marca»** (Comercial → menú, `/ov/catalogo/logos-marca`).
  - Lista las marcas de los productos terminados (lo que va tras el último « - » de la descripción), con cuántos productos tiene cada una.
  - Permite subir el logo de cada marca (jpg, png o webp) o quitarlo.
  - Lo hacen quienes suben las fotos del catálogo (permiso `catalogo.fotos`: Jefe y Gerente Comercial) y Sistemas (`config.editar`).
  - Cada cambio queda en la bitácora.
- **En el picking por cliente** (MANUAL, incluidas las filas sin lote) se muestra el **logo** de la marca junto a la presentación (250 G, 5 KG…). Si la marca aún no tiene logo, se ve su nombre como antes.
- Parámetro nuevo `logos_marca`: marca → archivo.

Los logos los sube la empresa desde la pantalla: no se incluyen en el código.

## Archivos

- `app/services/logos_marca.py` (nuevo).
- `app/views/comercial_mb2.py` y `app/views/almacen.py` (`presentacion_de`).
- Plantillas `v210_logos_marca.html` (nueva), `picking_cliente.html`, `_v209_sin_lote.html` y `base.html`.
- `app/catalogs.py`: parámetro `logos_marca`.
- `app/static/style.css` (versión 1.7.8).
- `tests/test_v210.py`: 2 pruebas.

Sin migración.

## V212: una sola fila por marca

> Pero aquí es por marca nomás, no tiene por qué repetirse.

**Causa:** la marca se tomaba tal cual de la descripción. Por eso «CANTACLARO * PAQUETE 4 UNID» salía como otra marca, y «COSECHA ANDINA» aparecía dos veces por espacios de más o invisibles.

**Arreglo** (`logos_marca.normalizar`):
- la marca es lo que va antes del « * », en mayúsculas y con los espacios normalizados (también los invisibles);
- la lista muestra **una fila por marca**, y el logo de la marca vale para todos sus productos, también los «* PAQUETE 4 UNID»;
- los logos ya subidos se siguen usando: si una misma marca quedó guardada con dos nombres, se usa uno;
- al guardar o quitar el logo de una marca se limpian sus duplicados.
