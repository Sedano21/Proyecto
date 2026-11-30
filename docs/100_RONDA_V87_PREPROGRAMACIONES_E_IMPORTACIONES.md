# Ronda V87 (01-dic-2026): preprogramaciones en preparación y picking; base de importaciones RE001

## 1. «Preparación por prioridad y corte» y «Programación de picking» no traían las preprogramaciones

**Causa.** Las preprogramaciones son las **facturas de reserva** de SAP que la Jefatura de Producción aprueba (V30). Se
leían de SAP, pero el módulo no creaba una OV de entrega para ellas. Por eso no entraban a la evaluación de stock, a la
preparación ni al picking.

**Qué se hizo.**
- «Preparación por prioridad y corte» muestra arriba las facturas de reserva aprobadas que aún no tienen OV de entrega.
  Cada una tiene el botón **Crear OV de entrega**, que crea la OV `FR-<factura>` (origen RESERVA_SAP) con lo pendiente
  de entregar.
- Esa OV se evalúa contra el stock como cualquier OV:
  - No se detiene por precio, porque ya se facturó en SAP.
  - No se cierra ni se marca como diferencia al cargar las OV de SAP.
- Si queda completa, entra sola a la preparación y su picking se preprograma.
- «Programación de picking» muestra las **OV listas sin picking programado** (incluidas las de factura de reserva) con
  el botón «Programar picking».

Si «preprogramación» se refería a otra cosa, indicarlo para ajustarlo.

## 2. Importaciones desde el Excel «RE001 REPORTE DE IMPORTACIÓN»

El Excel se revisó hoja por hoja y columna por columna. La base es la hoja **BD-IMPO**: un contrato, ítem y BL por
fila, con 55 columnas. Las demás hojas son reportes de esa base.

| Hoja | En el módulo |
|---|---|
| BD-IMPO (55 columnas) | **Base de importaciones (RE001)**. Se carga el Excel y se guardan todas las columnas en el seguimiento de cada contrato. Se descarga con el mismo formato. |
| REPORTE DE LLEGADAS | Pestaña «Llegadas»: lo que falta retirar, con la fecha máxima de retiro y los días que quedan. |
| PRIORIDADES DE PAGO | Pestaña «Prioridades de pago»: lo pendiente de pago ordenado por el fin de los días libres, con semana, condiciones, valor y pago final. |
| BD-RETIROS | Pestaña «Retiros»: contenedores por destino (1524, 1560, Trujillo-ATSAC, venta directa, Isabelita), con cliente y comentario. |
| REPORTE-CONTABILIDAD | Pestaña «Contabilidad»: liquidación entregada o pendiente de recibir y si está registrada en SAP. |
| MULTAS SENASA | Incidencia «MULTA SENASA» del contrato. |
| Columnas de PFI | Pestaña «PFI» y aviso **PFI por vencer** a Importaciones (`importaciones_pfi_aviso_dias`). |
| REPORTE-EXPO | No se carga: es de exportaciones. |
| Hoja1, Hoja2, Hoja3, ANULADOS, TABLA DE PRECIOS | No se cargan: hojas personales, vacías o anuladas. |
| COSTO DE REPOSICIÓN, REPORTE DE VENTAS-BROCKER | No se cargan: son cálculos sueltos. El costo se registra en «Control de costos de importación» (V81). |

**Fórmulas del Excel que el módulo repite** (solo cuando la celda viene vacía):
- vencimiento del PFI = emisión + 89 días;
- bultos = toneladas × 1000 / peso;
- zarpe = llegada − 30 días;
- fecha máxima de retiro = llegada + días libres;
- semana y mes de llegada;
- costo invoice por kg = precio por TM / 1000;
- costo aproximado en CP = costo invoice + 0,06 (`importaciones_costo_cp_adicional`);
- valor total = toneladas × precio;
- pago final = valor − (adelanto + descuento + pendiente con días de crédito).

**Cómo lo ve el rol de Importaciones.**
- Menú «Base de importaciones (RE001)» y el primer punto de «Mis actividades».
- Indicadores:
  - contratos, contenedores, toneladas y valor;
  - por retirar, SENASA pendiente;
  - PFI por vencer;
  - pendiente de pago;
  - liquidación pendiente;
  - documentos a Calidad pendientes;
  - no registrado en SAP.
- Resumen por proveedor, ítem y mes.
- Base completa con filtros: cada contrato se despliega con todas sus columnas, retiros y multas.
- Las mismas filas aparecen en el «Seguimiento de importaciones» existente: semáforo de retiro, sobreestadía y gastos.

**Prueba con el archivo enviado.** Se cargó en una base de prueba descartable, sin guardarlo en el repositorio:

| Dato | Resultado |
|---|---|
| Filas de BD-IMPO | 207 |
| Columnas reconocidas | 55 de 55 |
| Retiros | 26 |
| Por retirar | 75 |
| PFI por vencer | 7 |

Volver a cargar el Excel actualiza las filas, no las duplica: la clave es contrato + ítem + BL. Las 2 multas SENASA del
archivo son de contratos que no están en la base, por eso se informan como «sin contrato».

**Supuestos y pendientes.**
- La columna «STATUS DE PAGO» de BD-IMPO viene vacía. El estado de pago se toma de PRIORIDADES DE PAGO.
- Sin estado de pago, lo ya retirado se considera pagado. Si no es así, conviene llenar la columna en el Excel.
- La columna «INFORMACIÓN DEL ALMACÉN DE RECEPCIÓN» trae fechas en muchas filas; se guarda tal cual.

## Parámetros

| Parámetro | Valor | Estado |
|---|---|---|
| `importaciones_costo_cp_adicional` | 0.06 | DEFINIDO (fórmula del Excel) |
| `importaciones_pfi_aviso_dias` | 30 | PROPUESTO |

Migración: **0074** (`import_followups.bd`, `clave_bd`). Pruebas: `tests/test_v87.py`, con un Excel ficticio del mismo
formato.
