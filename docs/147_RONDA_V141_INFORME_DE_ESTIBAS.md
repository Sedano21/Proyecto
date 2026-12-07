# Ronda V141 – Informe de trabajos de externos – estiba (CP-LOG-002) (07-dic-2026)

> «Para la parte de almacén y distribución agrega ese formato, todos los perfiles lo pueden completar, en almacén (todos
> los perfiles más jefe de logística y jefe de operaciones), Distribución (asistente de distribución y coordinador de
> distribución)… cuando se seleccione si es factura o recibo pueda generar automáticamente lo siguiente: si es factura
> el costo sin IGV y luego más IGV, y si es recibo seleccionar si incluye retención por impuesto a la renta o no, y el
> monto total.»

## Qué se hizo

- Tabla nueva `estiba_reports`, con la migración aditiva `0085_v141.py`. El modelo es `EstibaReport`.
- Servicio `services/estibas.py`: `guardar`, `calculo`, `listar`, `excel` (diseño CP-LOG-002) y `excel_lista`.
- Pantallas, en **Almacén** y en **Distribución → Informe de estibas (trabajos de externos)**:
  - la lista, con filtros y totales en TN y S/ (sin contar los anulados);
  - la relación en Excel;
  - el formulario con los 19 campos del formato;
  - el reporte en Excel de cada informe.
- Permiso `estibas.registrar` para:
  - todos los perfiles de Almacén: coordinaciones 1560 y 1524, supervisión, líder, asistente, auxiliar y montacarguista;
  - Jefe de Logística;
  - Jefe de Operaciones;
  - Coordinador de Distribución;
  - Asistente de Distribución.

## Desplegables (parámetros editables en Configuración)

| Campo | Parámetro | Opciones |
|---|---|---|
| 5. Costo * TN | `estibas_costos_tn` | S/ 10, 12, 14, 15 y «Otros» (monto libre) |
| 6. Cuadrilla / proveedor | `estibas_cuadrillas` | vacía al inicio; la escrita en «Otros» se agrega sola a la lista |
| 7. Tipo de operación | `estibas_tipos_operacion` | las 12 de la imagen, más «Otros» |
| 8. Motivo | `estibas_motivos` | las 7 de la imagen, más «Otros» |
| 16. Estado | `estibas_estados` | Registrado, Entregado, Observado, Pagado, Anulado, Otros |
| 18. Tipo de documento | — | Factura o Recibo |

Los nombres de las cuadrillas de la imagen no se precargan: son nombres de personas y el repositorio solo guarda datos
ficticios. La primera vez se escriben en «Otros» y desde entonces quedan en la lista.

## Cálculo

- 12 Total kg = 3 cantidad × 4 peso por presentación.
- 13 Total TN = kg / 1000.
- 14 Costo neto = TN × costo por TN.
- **Factura**: IGV = neto × tasa del IGV (`igv_tasa`, 18 %); total = neto + IGV.
- **Recibo con retención**: retención = neto × `estibas_retencion_renta_pct` (8 %, PROPUESTO); total a pagar = neto − retención.
- **Recibo sin retención**: total = neto.
- Las tasas se guardan con cada informe, para que un cambio posterior no altere los informes ya registrados.
- La pantalla calcula mientras se escribe.

## Pruebas

`tests/test_v141.py`:

- quiénes registran;
- factura con IGV;
- recibo con y sin retención;
- costo «Otros» y validaciones;
- Excel con el diseño del formato;
- las pantallas.
