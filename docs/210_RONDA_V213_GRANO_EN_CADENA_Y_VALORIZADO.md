# Ronda V213: GR y MP en cadena (PT → MP → GR) y valorizado legible (16-dic-2026)

## Pedido del usuario

> Acá no se visualiza correctamente la cifra en el cuadro. También, cómo calculas MP o GR: recuerda que para PT se usa
> MP para procesar y para MP se utiliza GR para procesar; eso debes tenerlo en cuenta.

## Qué cambia

- **Cálculo en cadena** (`pendiente_producto.componentes`).
  - Lo que falta de PT/MQ se explota en su MP.
  - La MP que **falta** (necesaria − stock libre − en producción) se explota en su lista de materiales: el **GR** para procesarla, con la merma de la MP (promedio de sus partes o ≈3 %).
  - Si la MP **también se vende**, su falta = lo pendiente de sus OV (sin lo picado) + lo necesario para los PT − stock libre − en producción, sin contar dos veces el stock.
  - El GR necesario sale de esa falta.
- **La tabla** sigue el orden de la cadena: primero la MP y luego el GR. Columnas: **Necesario + Pedido en OV − Stock libre − En producción = Falta**.
  - Cada MP que falta indica con qué GR se procesa.
  - En el grano en kilos ya no dice «und» cuando el padre se mide en kilos.
- **Cuadros:**
  - «MP necesario (para PT/MQ)» y «GR necesario (para la MP que falta)», cada uno con su falta;
  - un recuadro explica la cadena.
- **Valorizado:**
  - la cifra ya no se sale del cuadro (tamaño de letra que se ajusta);
  - las monedas se unifican (USD, US$, DÓLARES → US$; soles → S/; euros → €), así que ya no salen tres montos en «S/»;
  - en el Excel, los soles y los dólares van en sus columnas correctas.

## Archivos

- `app/services/pendiente_producto.py`.
- `app/templates/v197_pendiente_producto.html` y `base.html`.
- `app/static/style.css` (versión 1.7.9).
- `tests/test_v206.py`: prueba nueva de la cadena.

Sin migración.

## V214: aviso de lote en otro almacén del sistema

> En la OV 1637403 en la realidad se picó del otro lote, y en el select solo aparece el primer lote, 000762DT. ¿O es porque no está en almacén 1?

**Respuesta:** sí, es por eso. El otro lote (260104HA, 1 520 und) figura en el sistema en **ALM-003 · Tránsito de Producción**, no en ALM-001 (1560). El picking es del ALM-001, así que solo ofrece los lotes con stock en ese almacén. Aunque físicamente esté en el 1560, en SAP falta el traslado de Producción al ALM-001. Sin ese traslado no se puede picar ni guiar desde el 1560.

**Qué cambia:** la fila «Sin lote recomendado» del MANUAL avisa en naranja qué lotes del producto están en otros almacenes del sistema, con su cantidad y almacén. También indica que falta el traslado en SAP (`picking_cliente._en_otros_almacenes`). Cuando el traslado llegue de SAP, el lote aparece en la lista para elegir.

## V215: totales claros por grupo y por marca, desplegables por cliente

> Acá debe ser más accesible, no tengo totales claros. Cuando dé clic, en la misma lista debe desplegarse a qué clientes y cuánto, y los subtotales y totales por tipo y por marca, para poder responder.

- **«Por grupo»** ahora va en **kg** para todos los productos, para que los totales sumen igual: kg sin despachar − kg ya picado = kg pendiente, más kg a producir y valorizado.
  - Al final hay una fila de **TOTAL**.
- **Al tocar una fila** se despliega en la misma lista:
  - **a qué clientes y cuánto**: cliente, número de OV y de productos, kg pendiente, kg ya picado y valorizado; el cliente lleva al filtro de ese cliente;
  - el **subtotal por marca** de ese grupo.
  - El TOTAL despliega los clientes de todo y el subtotal por grupo.
- **Tabla nueva «Por marca»**, con su logo si lo tiene, que se despliega igual (clientes y subtotal por grupo) y tiene fila de TOTAL.
- **Excel:** hoja nueva «Por marca y cliente».
- Archivos: `pendiente_producto.resumen` y `por_marca`, la vista, la plantilla, `style.css` y `tests/test_v215.py`.

## Decisión del usuario sobre C3 (16-dic-2026)

> C3 se consume.

Los artículos **C3-…** (grano de calidad 3, por ejemplo C3-020 «MAIZ CANCHA CHULLPE – CALIDAD 3») son **grano que se consume** al producir. El cálculo ya los trataba así desde V206 (`PREFIJOS_GRANO = ("MP", "GR", "C3")`):
- se piden en kilos (unidades × presentación + merma);
- si tienen lista de materiales propia, lo que falta se explota en cadena igual que la MP.

No hay cambio de código.

## V233: fechas de entrega en el detalle desplegable

> Debe figurarme también, para desplegar y visualizar, las fechas de entrega.

- Al tocar una fila de **«Por grupo»** o **«Por marca»** (o el TOTAL), el detalle muestra primero **«Por fecha de entrega»**.
  - Por cada fecha de despacho: OV, clientes, kg pendiente, kg ya picado y valorizado.
  - Las fechas pasadas salen marcadas.
- La tabla **«A qué clientes y cuánto»** tiene la columna **Entrega**: la fecha del cliente, o el rango si tiene varias.
- Archivos: `pendiente_producto` (`_sumar` y `_cerrar`) y `v197_pendiente_producto.html`. Prueba en `tests/test_v215.py`.
