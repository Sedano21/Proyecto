# Ronda V83 (30-nov-2026): decisiones de negocio, toneladas y kilos, alerta de variación de costo

## Decisiones recibidas y cómo quedan en el módulo

| Decisión | Parámetro | Estado |
|---|---|---|
| El OTIF se mide a la salida | `otif_definicion = SALIDA` | DEFINIDO |
| Precio de mercado: promedio del rango de fechas elegido | `precio_mercado_semana = PROMEDIO` | DEFINIDO |
| La revisión de Calidad antes del desembalaje sigue activa | `desembalaje_requiere_calidad = True` | DEFINIDO |
| Se activa el envío de liquidaciones a SAP | `sap_escritura_liquidacion = True` (antes False) | DEFINIDO |
| El desembalaje no genera documento SAP por ahora | (sin cambio: no hay envío) | DEFINIDO |
| La meta de ventas la define Gerencia | «Objetivos de venta» | DEFINIDO |

**Límite vigente:** el envío de liquidaciones solo escribe en las bases que figuran en `sap_escritura_empresas`, que hoy
contiene únicamente la base de pruebas. Para escribir en la base productiva, Sistemas debe agregarla allí con la
autorización correspondiente. No se hizo ninguna conexión productiva.

## Control de costos de importación en toneladas y kilos

- Nuevo campo `import_cost_controls.unidad` (TM o KG; migración `0066_v83`, valor por omisión TM).
- El formulario permite elegir la unidad y muestra la conversión (TM ↔ kg). La tabla muestra «Cantidad (TM)» y
  «Cantidad (kg)». El total se calcula siempre como TM × costo por TM.
- La importación desde Excel pide la unidad del archivo y reconoce también una columna «cantidad_kg».
- La exportación agrega la columna «CANTIDAD (KG)» después de «CANTIDAD (TM)».

## Alerta de variación de costo a Costos y Presupuestos

- Nueva alerta `COSTO_VARIACION` (prioridad alta, rol Costos y Presupuestos).
- Importaciones: compara el costo en planta por kg con el registro anterior del mismo SKU.
- Precios de mercado: compara el precio de cada producto con el registrado antes o en la fecha de la visita.
- Umbral: parámetro `variacion_costo_alerta_pct = 5.0` %, en estado **PROPUESTO** (requiere confirmación del negocio).
- Las alertas no se duplican: una por registro de importación y una por producto y visita.

## Manual

La sección 11 del manual general («Paso a paso por usuario») detalla cada actividad que registra cada perfil.

## Pruebas

`tests/test_v83.py` (6 pruebas). Se ajustaron `test_v81` (índice de la columna TOTAL exportada) y `test_v76` (el envío de
liquidaciones ahora está activo). Solo datos ficticios.
