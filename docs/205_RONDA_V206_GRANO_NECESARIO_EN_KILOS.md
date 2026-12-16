# Ronda V206: GR y MP necesarios en kilos con merma (16-dic-2026)

## Pedido del usuario

> Con 18 kg de MP no completo mis pedidos pendientes. Si en el primer código tengo pendiente 18 und de 5 kilos cada
> uno, y en el segundo 50 unidades de 500 gr, ten en cuenta cómo calculas la información: debes multiplicar unidades
> por presentación. Incluye merma aprox de 3 % o la promedio que tengas registrado.

## Causa

En «Pendiente por producto» → «GR y MP necesarios», el grano se calculaba como unidades a producir × la cantidad de la lista de materiales. Para esos productos, la lista trae el grano **por kilo** del producto (1 kg por kg), así que 18 bolsas de 5 kg daban 18 kg en vez de 90 kg. Tampoco se sumaba la merma.

## Qué cambia (`pendiente_producto.componentes`)

- **Grano (MP, GR, C3) en kilos:** unidades a producir × presentación (kg por unidad) × cantidad por kg de la lista de materiales.
  - Ejemplo: 18 × 5 kg + 50 × 0,5 kg = 115 kg.
  - Si la lista ya trae el grano por unidad (por ejemplo 5 kg por bolsa de 5 kg), no se vuelve a multiplicar. Se considera «por kilo» cuando la lista indica 1 kg (±15 %) por unidad de un producto que no pesa 1 kg.
- **Más merma (`merma_producto`).** Se usa la primera que exista, en este orden:
  1. el promedio de los partes de producción terminados del producto en los últimos 180 días (desmedro / peso de entrada; parámetro `merma_pendiente_dias`);
  2. la merma del maestro del artículo;
  3. la merma global (`merma_pct_global`);
  4. si no hay ninguna, **3 %** (parámetro nuevo `merma_pendiente_pct`).
  - No se suma merma si la lista de materiales está marcada como que ya la incluye.
- **El desmedro (ME-…) ya no se cuenta como necesario:** es merma de salida, no material a consumir.
- **Envases, suministros y recursos** siguen por unidad, como antes.
- **En pantalla y en el Excel:**
  - cada componente de grano muestra cómo se calculó (unidades × kg + merma % y de dónde sale la merma);
  - una nota explica la fórmula.

## Prueba antigua actualizada por cambio de regla

`tests/test_v200.py`: el GR necesario ahora incluye la merma aproximada (×1,03), por el pedido explícito del usuario.

## Archivos

- `app/services/pendiente_producto.py`.
- `app/views/almacen.py`: columna del cálculo en el Excel.
- `app/templates/v197_pendiente_producto.html`.
- `app/catalogs.py`: parámetros `merma_pendiente_pct` y `merma_pendiente_dias`.
- `tests/test_v206.py`: 2 pruebas.

Sin migración.
