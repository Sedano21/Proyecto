# Ronda V131: límites del semáforo por stock y Excel con el formato del modelo de Gerencia

**Fecha:** 04-dic-2026 · **Migración:** ninguna · **Catálogo:** sin cambios de valores (`semaforo_stock_meses` sigue en [3, 6])

## Aclaración del usuario
«Lo califican por tiempo en el almacén o grado de rotación: verde aquellos que están 3 meses en almacén, amarillo los
que tienen de 3 meses y un día a 6 meses en almacén, rojo los vencidos o más de 6 meses en almacén.»

## Cambio
El semáforo por stock cuenta **meses de calendario** desde la fecha de ingreso del lote (admisión de SAP). Antes contaba bloques de 30 días.

| Semáforo | Tiempo en almacén |
|---|---|
| 🟢 Verde | hasta 3 meses (inclusive) |
| 🟡 Amarillo | de 3 meses y 1 día a 6 meses |
| 🔴 Rojo | más de 6 meses, o vencido |

Por ejemplo, un lote que ingresó el 04/09 está en verde hasta el 04/12 y pasa a amarillo el 05/12. Si el día no existe en el mes de destino, se toma el último día de ese mes. Las leyendas de la pantalla dicen lo mismo.

## Excel y pantalla con el formato del modelo
El usuario pidió: «incluir la capacidad por almacén que estaba en la otra pestaña del Excel… el Excel que se exportaría deberá tener el mismo formato y verse en el módulo de la misma manera».

**Botón «Excel (formato Gerencia)»** en las pestañas Por stock, Por vencimiento y Capacidad. Descarga un libro con las dos hojas del modelo:

- **SEMAFORO DE PRODUCTOS**:
  - título en azul;
  - leyenda: NORMAL, ALERTA y CRÍTICO con sus colores;
  - totales: total, normal, alerta, crítico y toneladas;
  - la tabla «Tabla1» con las mismas columnas que el modelo: Número de Artículo, Descripción, LOTE, Almacén, Cantidad Kilos, ESTADO, fechas de vencimiento, producción, ingreso y actual, Tiempo en Almacén, Meses, Alerta Semáforo e INFO DETALLADA. Costo promedio y valorizado solo los ve quien puede ver costos;
  - cada fila va coloreada según el semáforo, y el estado (Liberado, Cuarentena o Bloqueado) va en su color;
  - el semáforo usa la regla del módulo, con meses de calendario.
- **CAPACIDAD X ALMACEN**:
  - por almacén: STATUS (propio o alquilado), código, nombre, capacidad instalada, stock actual, disponible (en toneladas), % de ocupación, estado (🟢 ÓPTIMO, 🟡 ALERTA, 🟠 CRÍTICO, 🔴 SOBRECARGA o 📊 VARIABLE) y observaciones, con el total general;
  - indicadores clave: ocupación global, almacenes en sobrecarga, espacio disponible y stock total;
  - la leyenda de estados;
  - el análisis de distribución: stock y % por almacén, el gráfico circular y el resumen con los tres almacenes de mayor stock.

**En el módulo:**
- **Pestañas Por stock y Por vencimiento:** el mismo título y leyenda que el modelo, las columnas en el mismo orden y cada fila coloreada según el semáforo.
- **Pestaña Capacidad:** las columnas del modelo, la distribución del stock por almacén (con barras), la leyenda y el ranking.
- Los estados de capacidad siguen la fórmula del modelo: alerta por encima del 70 %, crítico por encima del 90 % y sobrecarga por encima del 100 %.

**«INFO DETALLADA»:** la columna existe, pero queda vacía. El módulo no recibe ese dato de SAP.

## Archivos
`app/services/semaforo_lotes.py` (`sumar_meses`, `nivel_stock`, `excel_gerencia`, `estado_capacidad`),
`app/views/almacen.py`, `app/templates/v130_semaforo_lotes.html`, `app/static/style.css` (`v=1.4.6`), `app/catalogs.py`
(descripción del parámetro), `tests/test_v131.py`, `tests/test_v130.py` (encabezado de columna).
