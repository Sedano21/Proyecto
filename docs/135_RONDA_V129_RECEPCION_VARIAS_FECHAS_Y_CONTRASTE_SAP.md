# Ronda V129: informe de recepción con varias fechas de llegada, contrastado con lo ingresado en SAP

**Fecha:** 04-dic-2026 · **Migración:** ninguna · **Catálogo:** bloque V129 (`recepcion_tolerancia_pct`, `RECEPCION_DIFERENCIA_SAP`)

## Respuestas del usuario
- 1 = B: las fechas son **de llegada**; un ingreso puede llegar en varias entregas.
- 2: cada fecha lleva **su propia cantidad**; el lote es el mismo.
- 3: el supervisor 1524 ingresa la cantidad real **en SAP**. La alerta va al coordinador, al Jefe de Logística y al Jefe de Operaciones.

## Cambio
- **Informe de recepción** (Calidad › Informes de recepción › «Subir informe de recepción», para compra nacional o importación):
  - nueva sección **Llegadas**, con una fila por fecha de llegada y su cantidad, en la UM del artículo en SAP;
  - el botón «+ Agregar otra fecha» suma filas y la × quita una;
  - el lote es uno solo para todo el ingreso;
  - la fecha del registro es la primera llegada.
- **Contraste con SAP**, cada minuto, junto con las verificaciones:
  - para cada fecha de llegada se suman las entradas de mercancía de compra de SAP (`PurchaseDeliveryNotes`, ya leídas por el módulo) del mismo producto ese día;
  - si el informe indica proveedor, solo se cuentan las de ese proveedor; la comparación ignora puntos y espacios, así que «S.A.C.» equivale a «SAC»;
  - el resultado se ve en «Informes subidos», en la columna «Llegadas · SAP»: coincide (verde), con diferencia (rojo, con la diferencia) o «por ingresar en SAP».
- **Alerta «Recepción: lo declarado por Calidad no coincide con lo ingresado en SAP»** (`RECEPCION_DIFERENCIA_SAP`, prioridad ALTA):
  - llega al Coordinador de Logística, al Jefe de Logística y al Jefe de Operaciones;
  - se emite cuando la diferencia supera `recepcion_tolerancia_pct` (1 % por defecto);
  - incluye los números de las entradas de SAP;
  - se emite una vez por informe, fecha y cantidades.

## Archivos
`app/services/calidad_v74.py` (`leer_ingresos`, `contrastar_ingresos_sap`), `app/views/calidad.py`,
`app/templates/v74_informes_recepcion.html`, `app/services/scheduler.py`, `app/catalogs.py`, `tests/test_v129.py`.
