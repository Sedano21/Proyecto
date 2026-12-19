# 03 · Base de datos y modelo de datos

Todo **[Verificado]** en el código actual salvo indicación. El apéndice con las 149 tablas se generó automáticamente
desde `app/models.py` (SQLAlchemy `Base.metadata`) durante esta transferencia.

## 1. Motor y conexión
- **Desarrollo y pruebas:** SQLite (`instance/operaciones.db`; en pruebas, una base temporal por prueba). Se activa
  `PRAGMA foreign_keys=ON` (`app/db.py`).
- **Servidor:** PostgreSQL (driver `psycopg[binary]` 3; URL `postgresql+psycopg://…` en `DATABASE_URL`). La versión 16 se
  menciona en `docs/09` y `README.md` como probada; **[No verificado]** la versión instalada hoy en el servidor.
- La URL viene de `DATABASE_URL` (nunca escrita en el repositorio). Pruebas opcionales en PostgreSQL con
  `TEST_DATABASE_URL` (`tests/conftest.py`) y `TEST_MIGRATIONS_URL` (`tests/test_migraciones.py`).
- Sesión: `SessionLocal = scoped_session(sessionmaker(autoflush=False, expire_on_commit=False))`; `db()` devuelve la
  sesión del hilo/solicitud; se elimina en `teardown_appcontext`.
- Evento `before_flush` `_recorta_textos`: recorta strings de columnas `String(≥100)` al largo de la columna.

## 2. Migraciones (Alembic)
- `alembic.ini` + `migrations/env.py` (usa `DATABASE_URL`, `compare_type=True`). Revisiones en
  `migrations/versions/NNNN_<nombre>.py` con `revision = 'NNNN'` y `down_revision` = la anterior: **0001 → 0095**
  (cadena lineal; cabeza actual **0095** `0095_v255.py`).
- En el servidor: `SCHEMA_AUTO_CREATE=0` (la app no crea tablas) y `deploy/actualizar.sh` ejecuta
  `alembic upgrade head` (con respaldo `pg_dump` previo), luego `python -m app.cli init` (catálogos nuevos) y
  `python -m app.cli esquema` (compara base vs modelo).
- **Prueba obligatoria** `tests/test_migraciones.py`: `upgrade head` + `command.check` → falla si un modelo cambió sin
  migración. Toda columna/tabla nueva necesita su migración (patrón: `op.batch_alter_table(...)` para SQLite).
- Migraciones de **datos**: `0078_v100.py` corrige `products.peso_kg` según la presentación del nombre del artículo
  (no reversible: `downgrade` vacío). Por patrón, también ejecutan SQL/datos: 0006, 0007, 0010, 0011, 0012,
  0013, 0056, 0071, 0075 (ver §9; revisar cada archivo antes de suponer su efecto). Dependencias: ver §9.
- No hay procedimientos almacenados ni vistas SQL: toda la lógica está en Python. **[Verificado: no hay `CREATE
  FUNCTION/PROCEDURE/VIEW` en migraciones]** — ver comprobación en `TRANSFER_VALIDATION.md`.

## 3. Convenciones de nomenclatura
- Clases en inglés o español (`SalesOrder`, `StockLot`, `ProductionPlanRow`, `ModuleTransferRequest`); tablas en
  plural snake_case, a veces en español (`sap_ordenes`, `solicitudes_traslado_modulo`, `historico_produccion`).
- Claves primarias enteras `id` autoincrementales, salvo maestros con código natural: `products.code`,
  `warehouses.code`, `roles.code`, `permissions.code`, `alert_types.code`, `params.key`, `product_gtins.gtin`,
  `production_lines.code`.
- Estados como texto en mayúsculas (`estado`), fechas `Date`, marcas de tiempo `DateTime` (hora local de Perú).
- Mucha información flexible en `JSON` (historiales `cambios`, `hitos`, `datos`, `ediciones`, listas de ids). **Al
  modificar un JSON, asignar una copia nueva** (p. ej. `r.carga_libre = [dict(x) for x in …]`), porque las columnas
  JSON no detectan mutaciones internas (patrón usado en todo el código).

## 4. Entidades principales y relaciones

```mermaid
erDiagram
  customers ||--o{ sales_orders : "customer_id"
  sales_orders ||--o{ sales_order_lines : "order_id"
  sales_order_lines ||--o{ reservations : "ov_line_id"
  stock_lots ||--o{ reservations : "lot_id"
  products ||--o{ stock_lots : "product_code"
  warehouses ||--o{ stock_lots : "warehouse_code"
  sales_orders ||--o{ picking_tasks : "order_id"
  routes ||--o{ route_stops : "route_id"
  sales_orders ||--o{ route_stops : "order_id"
  vehicles ||--o{ routes : "vehicle_id"
  drivers ||--o{ routes : "driver_id"
  routes ||--o{ route_transfers : "route_id"
  production_plans ||--o{ production_plan_rows : "plan_id"
  production_reports ||--o{ merma_validations : "report_id"
  stock_lots ||--o{ quality_records : "lot_id"
  alert_types ||--o{ alerts : "type_code"
  alerts ||--o{ alert_events : "alert_id"
  roles ||--o{ role_permissions : "role_code"
  permissions ||--o{ role_permissions : "perm_code"
  users ||--o{ audit_log : "user_id"
```

Relaciones relevantes **sin clave foránea** (por código o por referencia genérica):
- `QualityRecord.referencia_tipo/referencia_id` (p. ej. `PARTE`, `COMPRA`, `ImportFollowup`).
- `Alert.entidad/entidad_id` y `AuditLog.entidad/entidad_id` (texto).
- `ProductionReport.product_code`/`linea` (sin FK; relación `product` de solo lectura).
- `ProductGTIN.product_code` (texto; vacío = EAN de GS1 sin código SAP).
- `Route.cancelados`, `Route.carga_libre`, `Route.auxiliares` (JSON con datos/ids).
- Tablas espejo de SAP (`sap_ordenes`, `sap_facturacion`, `sap_movimientos`, `sap_compras`, `sap_facturas_reserva`,
  `sap_transfer_requests`, `sap_doc_extras`, `sap_order_headers`): se enlazan por número de documento/código.

## 5. Reglas de integridad
- FK declaradas en el modelo (ver apéndice); SQLite las aplica con el PRAGMA.
- Antes de **eliminar** una entidad con dependencias, los servicios desvinculan o borran dependientes explícitamente
  (ejemplos: `ruta_puntos.eliminar_ruta`, `parte.eliminar`, `fleet.eliminar`, `attendance.eliminar_worker`); si hay
  historial, se prefiere **dar de baja** (`baja`, `activo=False`) en vez de borrar.
- Unicidad: p. ej. `SalesOrder.numero` (se valida en `orders.create_order`), `SapTransferRequest.docentry` (unique).

## 5.1 Inventario verificado de restricciones (generado de `Base.metadata`)
- **285 claves foráneas** declaradas (detalle por tabla en el apéndice §8). Solo una define `ondelete`:
  `production_plan_rows.plan_id → production_plans.id` con `SET NULL`. Todas las demás son **sin acción en cascada a
  nivel de base**: borrar el padre con hijos falla en PostgreSQL (y en SQLite con `PRAGMA foreign_keys=ON`).
- **Cascadas del ORM** (`cascade="all, delete-orphan"`, verificadas en `app/models.py`): `UploadBatch.rows`,
  `PhysicalCount.lines`, `SalesOrder.lines`, `BOMVersion.lines`, `ImportShipment.costs` y `.phases`, `Route.stops`,
  `Alert.events` y `.incidents`, `AreaBudget.lines`. Solo actúan cuando el borrado pasa por la sesión de SQLAlchemy.
- **Restricciones de unicidad** (columna `unique` o `UniqueConstraint`): `users.username`, `customers.ruc`,
  `sales_orders.numero`, `vehicles.placa`, `quotes.numero`, `certificates.numero`, `process_liquidations.numero`,
  `import_shipments.referencia`, `historico_produccion.clave`, `ov_notas_credito.clave`, `push_subscriptions.endpoint`,
  `report_issues.codigo`, `cost_centers.codigo`, `exchange_rates.fecha`, `weekly_revenue_needs.semana`,
  `customer_conditions.nombre_norm`, `sap_order_headers.numero`, `sap_transfer_requests.docentry`, las `clave` de
  `sap_compras`, `sap_doc_extras`, `sap_facturacion`, `sap_facturas_reserva`, `sap_movimientos`; y compuestas:
  `stock_lots(product_code, warehouse_code, lote, estado)`, `role_permissions(role_code, perm_code)`,
  `attendance(worker_id, fecha)`, `liquidations(numero_documento, lote)`, `customer_invoices(tipo, numero)`,
  `area_budgets(area, anio)`, `gg_alert_prefs(user_id, type_code)`, `maintenance_daily_reports(worker_id, fecha)`,
  `sales_targets(mes, alcance, clave)`.

## 5.2 Tablas críticas (por número de claves foráneas que las referencian)
| Tabla | FK entrantes | Por qué es crítica |
|---|---|---|
| `users` | 140 | Autor/responsable de casi todo registro; **nunca borrar usuarios con historial** (desactivar con `activo=False`; `python -m app.cli eliminar-usuario` existe para casos sin historial) |
| `sales_orders` | 23 | Centro del flujo: líneas, reservas (vía líneas), picking, rutas, guías SUNAT, prefacturas, certificados, NC, SAP |
| `customers` | 17 | OV, cotizaciones, condiciones, sedes, facturas, pagos, penalidades, etiquetas, demanda |
| `stock_lots` | 11 | Reservas, certificados, calidad, liquidaciones, traslados, reempaques, conteos |
| `products` (PK `code`) | 10 | Lotes, líneas de OV, planes, liquidaciones, importaciones, documentos |
| `routes` / `vehicles` | 8 / 8 | Paradas, transferencias, checklists, combustible, incidentes, documentos, mantenimiento |
| `warehouses` (PK `code`) | 7 | Lotes, traslados, conteos, liquidaciones, importaciones |
| `upload_batches`, `drivers`, `workers` | 5 c/u | Cargas de SAP/Excel; choferes; personal y asistencia |
| `roles`, `permissions`, `alert_types`, `params` | — | Catálogos con **PK de texto** que viven en la base del servidor y se sincronizan con `app.cli init` |

## 5.3 Relaciones que podrían romperse con cambios
1. **Claves naturales de texto** (`products.code`, `warehouses.code`, `roles.code`, `permissions.code`,
   `alert_types.code`, `params.key`): renombrarlas rompe FK, la configuración del servidor y los textos de código que
   las usan (`has_perm("…")`, `alerts.emit("…")`, `param("…")`).
2. **Relaciones sin FK** (§4): `QualityRecord.referencia_tipo/referencia_id`, `Alert.entidad/entidad_id`,
   `AuditLog.entidad/entidad_id`, `ProductionReport.product_code/linea`, `ProductGTIN.product_code`, JSON de `Route`
   (`cancelados`, `carga_libre`, `auxiliares`), y las tablas espejo de SAP enlazadas por número de documento. La base
   **no** protege su integridad: un cambio de formato de esos valores deja registros huérfanos sin error.
3. **Borrado de padres sin cascada en BD**: eliminar una `Route`, `SalesOrder`, `StockLot`, `Vehicle`, `Driver` o
   `Worker` con dependientes exige el servicio correspondiente (`ruta_puntos.eliminar_ruta`, `fleet`, `attendance`,
   `parte.eliminar`…), que desvincula o borra en orden y deja auditoría.
4. **`stock_lots` único por `(product_code, warehouse_code, lote, estado)`**: cambiar el estado de un lote puede chocar
   con otro registro existente; por eso existen cambios de estado parciales/totales en servicios (V70).
5. **Columnas JSON**: el ORM no detecta mutaciones internas; si se modifica sin reasignar, el cambio se pierde en
   silencio.
6. **Longitud de textos**: SQLite no la controla; PostgreSQL sí (`db._recorta_textos` mitiga en `String(≥100)`).

## 5.4 Precauciones antes de modificar el esquema
- Todo cambio en `app/models.py` → nueva migración `migrations/versions/NNNN_vNN.py` con `revision` siguiente y
  `down_revision` = cabeza actual (`0095`), usando `op.batch_alter_table` para compatibilidad con SQLite.
- Igualar exactamente tipo, `nullable`, defaults e índices entre modelo y migración; `tests/test_migraciones.py`
  (`upgrade head` + `command.check`) debe pasar. Errores previos por diferencias de `nullable` (0064, 0075).
- Columnas nuevas `NOT NULL` en tablas con datos necesitan `server_default` o un relleno de datos en la migración.
- Migraciones de datos (p. ej. `0078`) son **irreversibles** por diseño: documentar y probar con datos ficticios.
- **El push despliega y ejecuta `alembic upgrade head` en producción** (con `pg_dump` previo; la vuelta atrás
  automática revierte el código, **no** la base). Nunca editar una migración ya desplegada.
- Probar también con PostgreSQL cuando sea posible (`TEST_DATABASE_URL`, `TEST_MIGRATIONS_URL`).
- Ejecutar después `python -m app.cli esquema` (lo hace el despliegue) para confirmar base = modelo.

## 6. Datos de prueba
- `app/seed.py::seed_demo` + `app/demo_*.py`: **datos ficticios** (productos PT-901, MP-901…, almacenes demo,
  vehículos DEM-4T5/DEM-450, choferes «Chofer 1..5», usuarios demo como `coord.distribucion`, `jefe.produccion`, `asist.calidad`, `conductor1`, `vendedor1`, con contraseña de demostración
  documentada en el README). `sample_data/*.xlsx`: Excel ficticios. `python -m app.cli demo-dia` y la simulación
  agregan operación ficticia. **Nunca** cargar demo en producción (`DEMO_MODE=0`).

## 7. Consultas relevantes
No hay SQL crudo relevante: se usa SQLAlchemy `select(...)`. Consultas de negocio clave: `stock.lots_of`,
`stock.free_qty`, `distribution.orders_in_active_route`, `rutas_excel.ov_por_programar`, `plan_semanal.filas`,
`alerts.visible_alerts/inbox`. Rendimiento: caché por solicitud en `core._cache` (params, permisos, bandeja).

## 8. Apéndice · Las 149 tablas (generado del código)

| Clase (app/models.py) | Tabla | Columnas | Claves foráneas (columna → tabla) |
|---|---|---|---|
| `Absence` | `absences` | 13 (PK: id) | user_id→users |
| `AlertEvent` | `alert_events` | 6 (PK: id) | alert_id→alerts, user_id→users |
| `AlertIncident` | `alert_incidents` | 12 (PK: id) | alert_id→alerts, creado_por→users, responsable_id→users, resuelto_por→users |
| `AlertType` | `alert_types` | 13 (PK: code) | — |
| `Alert` | `alerts` | 26 (PK: id) | asignado_a→users, asignado_por→users, cerrado_por→users, creado_por→users, type_code→alert_types |
| `ReplenishmentAnalysis` | `analisis_reposicion` | 8 (PK: id) | user_id→users |
| `AreaBudget` | `area_budgets` | 8 (PK: id) | creado_por→users |
| `AreaDayOff` | `area_days_off` | 8 (PK: id) | user_id→users |
| `ArrivalCheck` | `arrival_checks` | 17 (PK: id) | user_id→users |
| `Attendance` | `attendance` | 8 (PK: id) | user_id→users, worker_id→workers |
| `AuditLog` | `audit_log` | 7 (PK: id) | user_id→users |
| `BOMLine` | `bom_lines` | 14 (PK: id) | version_id→bom_versions |
| `BOMVersion` | `bom_versions` | 9 (PK: id) | upload_id→upload_batches, user_id→users |
| `Breakdown` | `breakdowns` | 17 (PK: id) | user_id→users, vehicle_id→vehicles |
| `BudgetLine` | `budget_lines` | 9 (PK: id) | budget_id→area_budgets |
| `Certificate` | `certificates` | 12 (PK: id) | lot_id→stock_lots, order_id→sales_orders, revisado_por→users |
| `ChatMessage` | `chat_messages` | 9 (PK: id) | de_id→users, para_id→users |
| `CleaningAssignment` | `cleaning_assignments` | 10 (PK: id) | user_id→users, worker_id→workers, zone_id→sanitation_zones |
| `ClientSkuCode` | `client_sku_codes` | 14 (PK: id) | user_id→users |
| `CostCenter` | `cost_centers` | 10 (PK: id) | — |
| `CustomerAction` | `customer_actions` | 10 (PK: id) | customer_id→customers, opportunity_id→opportunities, user_id→users |
| `CustomerCondition` | `customer_conditions` | 18 (PK: id) | customer_id→customers |
| `CustomerInvoice` | `customer_invoices` | 17 (PK: id) | customer_id→customers, order_id→sales_orders, user_id→users |
| `CustomerPayment` | `customer_payments` | 14 (PK: id) | confirmado_por→users, customer_id→customers, invoice_id→customer_invoices, user_id→users |
| `CustomerPenalty` | `customer_penalties` | 17 (PK: id) | creado_por→users, customer_id→customers, order_id→sales_orders, resuelto_por→users, vendedor_id→users |
| `CustomerSite` | `customer_sites` | 13 (PK: id) | customer_id→customers |
| `Customer` | `customers` | 42 (PK: id) | vendedor_id→users |
| `DateChange` | `date_changes` | 8 (PK: id) | user_id→users |
| `DemandForecast` | `demand_forecasts` | 11 (PK: id) | customer_id→customers, ejecutivo_id→users, product_code→products, user_id→users |
| `Driver` | `drivers` | 11 (PK: id) | user_id→users |
| `EmailOutbox` | `email_outbox` | 9 (PK: id) | alert_id→alerts |
| `ExchangeRate` | `exchange_rates` | 6 (PK: id) | — |
| `ExpenseReport` | `expense_reports` | 14 (PK: id) | user_id→users |
| `ExternalVisit` | `external_visits` | 11 (PK: id) | user_id→users, warehouse_code→warehouses |
| `FuelLog` | `fuel_logs` | 10 (PK: id) | driver_id→drivers, route_id→routes, user_id→users, vehicle_id→vehicles |
| `FumigationRequest` | `fumigation_requests` | 13 (PK: id) | user_id→users |
| `FumigationVisit` | `fumigation_visits` | 13 (PK: id) | request_id→fumigation_requests, user_id→users |
| `GGAlertPreference` | `gg_alert_prefs` | 4 (PK: id) | type_code→alert_types, user_id→users |
| `ProductionHistory` | `historico_produccion` | 15 (PK: id) | user_id→users |
| `ImportCostControl` | `import_cost_controls` | 21 (PK: id) | shipment_id→import_shipments, user_id→users |
| `ImportCost` | `import_costs` | 9 (PK: id) | shipment_id→import_shipments, user_id→users |
| `ImportFollowup` | `import_followups` | 34 (PK: id) | shipment_id→import_shipments, user_id→users |
| `ImportPhaseTemplate` | `import_phase_templates` | 7 (PK: id) | — |
| `ImportPhase` | `import_phases` | 8 (PK: id) | shipment_id→import_shipments |
| `ImportShipment` | `import_shipments` | 18 (PK: id) | creado_por→users, product_code→products, warehouse_code→warehouses |
| `IncentiveRule` | `incentive_rules` | 13 (PK: id) | user_id→users, vendedor_id→users |
| `Incident` | `incidents` | 17 (PK: id) | alert_id→alerts, order_id→sales_orders, route_id→routes, stop_id→route_stops, user_id→users |
| `GoodsReceipt` | `ingresos_mercaderia` | 10 (PK: id) | guia_id→sunat_guides, user_id→users |
| `Inspection` | `inspections` | 17 (PK: id) | user_id→users |
| `LabelSpec` | `label_specs` | 11 (PK: id) | customer_id→customers, user_id→users |
| `LeadTime` | `lead_times` | 8 (PK: id) | — |
| `LineObservation` | `line_observations` | 11 (PK: id) | report_id→production_reports, user_id→users |
| `Liquidation` | `liquidations` | 33 (PK: id) | lot_id→stock_lots, product_code→products, recibido_por→users, request_id→production_requests, warehouse_code→warehouses |
| `MachineLog` | `machine_logs` | 11 (PK: id) | user_id→users |
| `MaintenanceDailyReport` | `maintenance_daily_reports` | 12 (PK: id) | user_id→users, worker_id→workers |
| `MaintenancePlan` | `maintenance_plans` | 10 (PK: id) | user_id→users, vehicle_id→vehicles |
| `MarginInvestment` | `margin_investments` | 7 (PK: id) | customer_id→customers, user_id→users |
| `MarketPrice` | `market_prices` | 19 (PK: id) | aprobado_por→users, user_id→users |
| `MarketVisitItem` | `market_visit_items` | 6 (PK: id) | visit_id→market_visits |
| `MarketVisit` | `market_visits` | 6 (PK: id) | user_id→users |
| `MermaValidation` | `merma_validations` | 13 (PK: id) | report_id→production_reports, validado_por→users |
| `MoveRequest` | `move_requests` | 25 (PK: id) | asignado_a→users, solicitado_por→users |
| `Observation` | `observations` | 14 (PK: id) | atendido_por→users, user_id→users |
| `Opportunity` | `opportunities` | 13 (PK: id) | customer_id→customers, vendedor_id→users |
| `OrderAttachment` | `order_attachments` | 8 (PK: id) | order_id→sales_orders, user_id→users |
| `OVChangeRequest` | `ov_change_requests` | 9 (PK: id) | order_id→sales_orders, resuelto_por→users, solicitado_por→users |
| `OVDecision` | `ov_decisions` | 8 (PK: id) | order_id→sales_orders, user_id→users |
| `OrderCreditNote` | `ov_notas_credito` | 16 (PK: id) | line_id→sales_order_lines, order_id→sales_orders |
| `ParamHistory` | `param_history` | 7 (PK: id) | user_id→users |
| `Param` | `params` | 8 (PK: key) | — |
| `Permission` | `permissions` | 4 (PK: code) | — |
| `PhysicalCountLine` | `physical_count_lines` | 13 (PK: id) | count_id→physical_counts, lot_id→stock_lots |
| `PhysicalCount` | `physical_counts` | 9 (PK: id) | user_id→users, warehouse_code→warehouses |
| `PickingRecord` | `picking_records` | 12 (PK: id) | line_id→sales_order_lines, order_id→sales_orders, task_id→picking_tasks, user_id→users |
| `PickingTask` | `picking_tasks` | 16 (PK: id) | asignado_por→users, order_id→sales_orders |
| `PlanMaterialDelivery` | `plan_material_deliveries` | 17 (PK: id) | lot_id→stock_lots, transfer_id→transfers, user_id→users |
| `Prefactura` | `prefacturas` | 28 (PK: id) | order_id→sales_orders, user_id→users |
| `PriceItem` | `price_items` | 16 (PK: id) | user_id→users |
| `PriceListMeta` | `price_lists` | 6 (PK: lista) | user_id→users |
| `ProcessLiquidation` | `process_liquidations` | 18 (PK: id) | user_id→users |
| `ProductCost` | `product_costs` | 10 (PK: id) | user_id→users |
| `ProductDocument` | `product_documents` | 8 (PK: id) | product_code→products, user_id→users |
| `ProductGTIN` | `product_gtins` | 9 (PK: gtin) | — |
| `ProductSubstitute` | `product_substitutes` | 8 (PK: id) | user_id→users |
| `ProductionLine` | `production_lines` | 9 (PK: code) | — |
| `ProductionPlanRow` | `production_plan_rows` | 26 (PK: id) | plan_id→production_plans, user_id→users |
| `ProductionPlan` | `production_plans` | 12 (PK: id) | line_code→production_lines, product_code→products, user_id→users |
| `ProductionReport` | `production_reports` | 57 (PK: id) | user_id→users |
| `ProductionRequest` | `production_requests` | 22 (PK: id) | bom_version_id→bom_versions, creado_por→users, customer_id→customers, enviado_por→users, line_code→production_lines, order_id→sales_orders, product_code→products, repack_id→repack_requests, validado_por→users |
| `Product` | `products` | 27 (PK: code) | — |
| `ProviderIncident` | `provider_incidents` | 8 (PK: id) | servicio_id→third_party_transports, user_id→users |
| `PurchaseRequest` | `purchase_requests` | 32 (PK: id) | aprobado_gerencia_por→users, aprobado_logistica_por→users, autorizacion_observacion_por→users, creado_por→users, customer_id→customers, order_id→sales_orders, product_code→products, warehouse_code→warehouses |
| `PurchaseVariationRule` | `purchase_variation_rules` | 10 (PK: id) | customer_id→customers, user_id→users |
| `PushSubscription` | `push_subscriptions` | 9 (PK: id) | user_id→users |
| `QualityRecord` | `quality_records` | 16 (PK: id) | lot_id→stock_lots, user_id→users |
| `Quote` | `quotes` | 15 (PK: id) | customer_id→customers, opportunity_id→opportunities, order_id→sales_orders, user_id→users |
| `RepackRequest` | `repack_requests` | 21 (PK: id) | ejecutado_por→users, evaluado_por→users, lot_id→stock_lots, lot_resultante_id→stock_lots, order_id→sales_orders, producto_destino→products, solicitado_por→users |
| `ReportIssue` | `report_issues` | 9 (PK: id) | user_id→users |
| `ReportTemplate` | `report_templates` | 8 (PK: id) | user_id→users |
| `Reservation` | `reservations` | 7 (PK: id) | lot_id→stock_lots, ov_line_id→sales_order_lines |
| `ReturnReceipt` | `return_receipts` | 18 (PK: id) | incident_id→incidents, order_id→sales_orders, recibido_por→users, route_id→routes |
| `ReviewRequest` | `review_requests` | 11 (PK: id) | lot_id→stock_lots, resuelto_por→users, solicitado_por→users |
| `RolePermission` | `role_permissions` | 5 (PK: id) | perm_code→permissions, role_code→roles |
| `Role` | `roles` | 5 (PK: code) | — |
| `RouteStop` | `route_stops` | 32 (PK: id) | order_id→sales_orders, route_id→routes |
| `RouteTransfer` | `route_transfers` | 7 (PK: id) | route_id→routes, transfer_id→transfers, user_id→users |
| `Route` | `routes` | 46 (PK: id) | auxiliar_id→users, creado_por→users, driver_id→drivers, salida_confirmada_por→users, vehicle_id→vehicles |
| `SalesHistory` | `sales_history` | 7 (PK: id) | upload_id→upload_batches |
| `SalesOrderLine` | `sales_order_lines` | 15 (PK: id) | order_id→sales_orders, product_code→products |
| `SalesOrder` | `sales_orders` | 64 (PK: id) | creado_por→users, customer_id→customers, parent_id→sales_orders, site_id→customer_sites, vendedor_id→users |
| `SalesTarget` | `sales_targets` | 10 (PK: id) | user_id→users |
| `SanitationLog` | `sanitation_logs` | 14 (PK: id) | user_id→users, vehicle_id→vehicles, zone_id→sanitation_zones |
| `SanitationZone` | `sanitation_zones` | 10 (PK: id) | — |
| `SapPurchaseLine` | `sap_compras` | 19 (PK: id) | — |
| `SapDiscrepancy` | `sap_discrepancies` | 17 (PK: id) | resuelto_por→users, upload_id→upload_batches |
| `SapDocExtra` | `sap_doc_extras` | 7 (PK: id) | — |
| `SapBilling` | `sap_facturacion` | 12 (PK: id) | — |
| `SapReserveInvoiceLine` | `sap_facturas_reserva` | 16 (PK: id) | — |
| `SapMovement` | `sap_movimientos` | 15 (PK: id) | — |
| `SapOrderLine` | `sap_ordenes` | 16 (PK: id) | — |
| `SapOrderHeader` | `sap_order_headers` | 17 (PK: id) | order_id→sales_orders, user_id→users |
| `SapTransferRequest` | `sap_transfer_requests` | 14 (PK: id) | — |
| `Shift` | `shifts` | 7 (PK: id) | — |
| `SimRecord` | `sim_records` | 6 (PK: id) | run_id→sim_runs |
| `SimRun` | `sim_runs` | 12 (PK: id) | user_id→users |
| `ModuleTransferRequest` | `solicitudes_traslado_modulo` | 14 (PK: id) | user_id→users |
| `StockLot` | `stock_lots` | 25 (PK: id) | product_code→products, upload_id→upload_batches, warehouse_code→warehouses |
| `SunatGuide` | `sunat_guides` | 23 (PK: id) | order_id→sales_orders, user_id→users |
| `SupplierQuote` | `supplier_quotes` | 18 (PK: id) | user_id→users |
| `ThirdPartyTransport` | `third_party_transports` | 30 (PK: id) | creado_por→users, customer_id→customers, route_id→routes |
| `Ticket` | `tickets` | 18 (PK: id) | asignado_user_id→users, asignado_worker_id→workers, creado_por→users |
| `Transfer` | `transfers` | 19 (PK: id) | autorizado_por→users, destino_code→warehouses, order_id→sales_orders, origen_lot_id→stock_lots, recibido_por→users, salida_por→users, solicitado_por→users |
| `TransportRate` | `transport_rates` | 10 (PK: id) | user_id→users |
| `Unpacking` | `unpackings` | 15 (PK: id) | customer_id→customers, lot_resultante_id→stock_lots, order_id→sales_orders, user_id→users |
| `UploadBatch` | `upload_batches` | 12 (PK: id) | confirmado_por→users, user_id→users |
| `UploadRow` | `upload_rows` | 10 (PK: id) | batch_id→upload_batches |
| `UserShift` | `user_shifts` | 18 (PK: id) | creado_por→users, shift_id→shifts, user_id→users |
| `User` | `users` | 14 (PK: id) | role_code→roles |
| `VehicleChecklist` | `vehicle_checklists` | 20 (PK: id) | driver_id→drivers, registrado_por→users, route_id→routes, validado_por→users, vehicle_id→vehicles |
| `VehicleDocument` | `vehicle_documents` | 15 (PK: id) | driver_id→drivers, route_id→routes, user_id→users, vehicle_id→vehicles |
| `VehicleMaintenance` | `vehicle_maintenances` | 14 (PK: id) | user_id→users, vehicle_id→vehicles |
| `Vehicle` | `vehicles` | 22 (PK: id) | conductor_habitual_id→drivers |
| `Warehouse` | `warehouses` | 8 (PK: code) | — |
| `WeeklyRevenueNeed` | `weekly_revenue_needs` | 8 (PK: id) | user_id→users |
| `WorkOrder` | `work_orders` | 23 (PK: id) | asignado_worker_id→workers, user_id→users, zone_id→sanitation_zones |
| `Worker` | `workers` | 13 (PK: id) | user_id→users |
| `ZoneEquipment` | `zone_equipment` | 10 (PK: id) | user_id→users, zone_id→sanitation_zones |

## 9. Apéndice · Cadena de migraciones 0001 → 0095 (generado de `migrations/versions/`)
Cadena **lineal verificada**: cada `down_revision` es la revisión inmediatamente anterior (sin ramas ni *merges*);
95 archivos; cabeza `0095`. Conteos de operaciones solo de la función `upgrade()` (análisis por patrones; la fuente de
verdad es cada archivo). «Toca datos» = la migración ejecuta SQL/escrituras de datos además de cambios de esquema
(detectado por patrón: **revisar el archivo antes de suponer su efecto**). Ninguna migración elimina tablas o columnas
en `upgrade()`.

```mermaid
flowchart LR
  A[0001 esquema inicial v0.5] --> B[0002 … 0018 oct-2026 hasta V7] --> C[0019 … 0074 rondas V7–V87] --> D[0075 V88] --> E[0076 V94] --> F[0077 V99] --> G[0078 V100 datos] --> H[0079 V103] --> I[0080 V109] --> J[0081 V111] --> K[0082 V113] --> L[0083 V133] --> M[0084 V140] --> N[0085 V141] --> O[0086 V144] --> P[0087 V148] --> Q[0088 V152] --> R[0089 V157] --> S[0090 V195] --> T[0091 V221] --> U[0092 V240] --> V[0093 V243] --> W[0094 V248] --> X[0095 V255 cabeza]
```
| Rev. | Depende de | Archivo | Tablas creadas | Columnas añadidas | Columnas alteradas | Índices/únicos | Eliminaciones | Toca datos | Tablas nuevas |
|---|---|---|---|---|---|---|---|---|---|
| `0001` | `None` | `0001_esquema_inicial_v0_5.py` | 50 | 0 | 0 | 9 | 0 |  | `alert_events`, `alert_types`, `alerts`, `audit_log`, `bom_lines`, `bom_versions`, `certificates`, `customer_conditions` … (+42) |
| `0002` | `0001` | `0002_formatos_con_logos_costos_y_mercado.py` | 2 | 8 | 0 | 4 | 0 |  | `market_prices`, `product_costs` |
| `0003` | `0002` | `0003_observaciones_demo_v05.py` | 3 | 18 | 0 | 1 | 0 |  | `customer_sites`, `import_costs`, `production_plans` |
| `0004` | `0003` | `0004_reserva_maxima_compras_mp_e_impacto_.py` | 0 | 3 | 0 | 0 | 0 |  |  |
| `0005` | `0004` | `0005_penalidad_montos_por_tipo.py` | 0 | 1 | 0 | 0 | 0 |  |  |
| `0006` | `0005` | `0006_alertas_como_tareas_y_visibilidad_por_.py` | 1 | 6 | 0 | 0 | 0 | sí | `alert_incidents` |
| `0007` | `0006` | `0007_ficha_cliente_canal_ov_y_precios_de_.py` | 0 | 12 | 0 | 0 | 0 | sí |  |
| `0008` | `0007` | `0008_picking_por_persona_y_tareas_con_foto.py` | 2 | 2 | 0 | 0 | 0 |  | `picking_records`, `picking_tasks` |
| `0009` | `0008` | `0009_flota_incidencias_por_producto_paradas_.py` | 3 | 10 | 0 | 0 | 0 |  | `fuel_logs`, `vehicle_documents`, `vehicle_maintenances` |
| `0010` | `0009` | `0010_bultos_sustitutos_y_reglas_de_variacion_.py` | 2 | 2 | 0 | 1 | 0 | sí | `product_substitutes`, `purchase_variation_rules` |
| `0011` | `0010` | `0011_observaciones_demo_v07.py` | 1 | 9 | 0 | 0 | 0 | sí | `arrival_checks` |
| `0012` | `0011` | `0012_decisiones_16oct.py` | 0 | 0 | 0 | 0 | 0 | sí |  |
| `0013` | `0012` | `0013_marcha_blanca.py` | 4 | 4 | 0 | 0 | 0 | sí | `observations`, `sap_discrepancies`, `shifts`, `user_shifts` |
| `0014` | `0013` | `0014_ronda_23oct.py` | 12 | 43 | 0 | 13 | 0 |  | `attendance`, `customer_actions`, `customer_invoices`, `customer_payments`, `incentive_rules`, `margin_investments`, `opportunities`, `order_attachments` … (+4) |
| `0015` | `0014` | `0015_almacenes_habilitados.py` | 0 | 1 | 0 | 0 | 0 |  |  |
| `0016` | `0015` | `0016_ronda_ux_24oct.py` | 6 | 10 | 0 | 6 | 0 |  | `breakdowns`, `demand_forecasts`, `maintenance_plans`, `move_requests`, `sanitation_logs`, `sanitation_zones` |
| `0017` | `0016` | `0017_ov_bloqueo_gg.py` | 0 | 1 | 0 | 0 | 0 |  |  |
| `0018` | `0017` | `0018_observaciones_v7.py` | 2 | 13 | 1 | 3 | 0 |  | `customer_penalties`, `product_documents` |
| `0019` | `0018` | `0019_v7_movimientos_carga_geosat.py` | 0 | 5 | 0 | 0 | 0 |  |  |
| `0020` | `0019` | `0020_v8_flota_sap_excel_respuestas.py` | 1 | 15 | 0 | 1 | 0 |  | `sap_order_headers` |
| `0021` | `0020` | `0021_v10_ov_a_sap.py` | 0 | 3 | 0 | 1 | 0 |  |  |
| `0022` | `0021` | `0022_v11_plantillas_informe.py` | 1 | 0 | 0 | 0 | 0 |  | `report_templates` |
| `0023` | `0022` | `0023_v12_movimiento_carga.py` | 0 | 1 | 0 | 0 | 0 |  |  |
| `0024` | `0023` | `0024_v12_distribucion.py` | 6 | 12 | 0 | 4 | 0 |  | `area_budgets`, `budget_lines`, `provider_incidents`, `third_party_transports`, `transport_rates`, `vehicle_checklists` |
| `0025` | `0024` | `0025_v13_calidad.py` | 5 | 6 | 0 | 3 | 0 |  | `external_visits`, `inspections`, `line_observations`, `merma_validations`, `review_requests` |
| `0026` | `0025` | `0026_liquidacion_proceso.py` | 1 | 0 | 0 | 3 | 0 |  | `process_liquidations` |
| `0027` | `0026` | `0027_codigo_formato_largo.py` | 0 | 0 | 1 | 0 | 0 |  |  |
| `0028` | `0027` | `0028_v14.py` | 0 | 1 | 0 | 0 | 0 |  |  |
| `0029` | `0028` | `0029_v16.py` | 0 | 2 | 0 | 0 | 0 |  |  |
| `0030` | `0029` | `0030_v17.py` | 0 | 4 | 0 | 0 | 0 |  |  |
| `0031` | `0030` | `0031_v18.py` | 0 | 2 | 0 | 0 | 0 |  |  |
| `0032` | `0031` | `0032_v20.py` | 1 | 0 | 0 | 1 | 0 |  | `push_subscriptions` |
| `0033` | `0032` | `0033_v22.py` | 7 | 15 | 0 | 12 | 0 |  | `absences`, `cleaning_assignments`, `machine_logs`, `return_receipts`, `route_transfers`, `tickets`, `work_orders` |
| `0034` | `0033` | `0034_v23.py` | 0 | 1 | 0 | 0 | 0 |  |  |
| `0035` | `0034` | `0035_v24.py` | 3 | 3 | 0 | 4 | 0 |  | `exchange_rates`, `import_followups`, `supplier_quotes` |
| `0036` | `0035` | `0036_v24b.py` | 2 | 1 | 0 | 2 | 0 |  | `cost_centers`, `expense_reports` |
| `0037` | `0036` | `0037_simulacion.py` | 2 | 0 | 0 | 2 | 0 |  | `sim_records`, `sim_runs` |
| `0038` | `0037` | `0038_v25.py` | 2 | 3 | 0 | 4 | 0 |  | `chat_messages`, `weekly_revenue_needs` |
| `0039` | `0038` | `0039_v27.py` | 3 | 1 | 0 | 3 | 0 |  | `area_days_off`, `fumigation_requests`, `sunat_guides` |
| `0040` | `0039` | `0040_v28.py` | 0 | 2 | 0 | 0 | 0 |  |  |
| `0041` | `0040` | `0041_v29.py` | 2 | 1 | 0 | 5 | 0 |  | `ov_notas_credito`, `sap_ordenes` |
| `0042` | `0041` | `0042_v30.py` | 1 | 5 | 0 | 2 | 0 |  | `sap_facturas_reserva` |
| `0043` | `0042` | `0043_v31.py` | 1 | 0 | 0 | 1 | 0 |  | `sap_movimientos` |
| `0044` | `0043` | `0044_v35.py` | 1 | 1 | 0 | 0 | 0 |  | `ingresos_mercaderia` |
| `0045` | `0044` | `0045_v46.py` | 0 | 2 | 0 | 0 | 0 |  |  |
| `0046` | `0045` | `0046_v48.py` | 0 | 1 | 0 | 0 | 0 |  |  |
| `0047` | `0046` | `0047_v51.py` | 1 | 0 | 0 | 0 | 0 |  | `historico_produccion` |
| `0048` | `0047` | `0048_v52.py` | 1 | 0 | 0 | 0 | 0 |  | `sap_facturacion` |
| `0049` | `0048` | `0049_v55.py` | 1 | 2 | 0 | 0 | 0 |  | `sap_compras` |
| `0050` | `0049` | `0050_v56.py` | 1 | 0 | 0 | 0 | 0 |  | `prefacturas` |
| `0051` | `0050` | `0051_v57.py` | 0 | 4 | 0 | 0 | 0 |  |  |
| `0052` | `0051` | `0052_v58.py` | 0 | 2 | 0 | 0 | 0 |  |  |
| `0053` | `0052` | `0053_v59.py` | 0 | 2 | 0 | 1 | 0 |  |  |
| `0054` | `0053` | `0054_v64.py` | 0 | 11 | 0 | 0 | 0 |  |  |
| `0055` | `0054` | `0055_v66.py` | 1 | 3 | 0 | 0 | 0 |  | `label_specs` |
| `0056` | `0055` | `0056_v67.py` | 0 | 3 | 1 | 0 | 0 | sí |  |
| `0057` | `0056` | `0057_v69.py` | 1 | 1 | 0 | 0 | 0 |  | `analisis_reposicion` |
| `0058` | `0057` | `0058_v70.py` | 0 | 3 | 0 | 0 | 0 |  |  |
| `0059` | `0058` | `0059_v70b.py` | 0 | 2 | 0 | 0 | 0 |  |  |
| `0060` | `0059` | `0060_v73.py` | 0 | 2 | 0 | 0 | 0 |  |  |
| `0061` | `0060` | `0061_v74.py` | 0 | 5 | 0 | 0 | 0 |  |  |
| `0062` | `0061` | `0062_v76.py` | 0 | 3 | 0 | 0 | 0 |  |  |
| `0063` | `0062` | `0063_v79.py` | 0 | 4 | 0 | 0 | 0 |  |  |
| `0064` | `0063` | `0064_v81.py` | 3 | 2 | 0 | 0 | 0 |  | `import_cost_controls`, `market_visit_items`, `market_visits` |
| `0065` | `0064` | `0065_v82.py` | 1 | 0 | 0 | 0 | 0 |  | `unpackings` |
| `0066` | `0065` | `0066_v83.py` | 0 | 1 | 0 | 0 | 0 |  |  |
| `0067` | `0066` | `0067_v84.py` | 1 | 0 | 0 | 2 | 0 |  | `plan_material_deliveries` |
| `0068` | `0067` | `0068_v85.py` | 1 | 0 | 0 | 1 | 0 |  | `report_issues` |
| `0069` | `0068` | `0069_v86.py` | 1 | 0 | 0 | 3 | 0 |  | `client_sku_codes` |
| `0070` | `0069` | `0070_v86b.py` | 1 | 0 | 0 | 1 | 0 |  | `fumigation_visits` |
| `0071` | `0070` | `0071_v86c.py` | 2 | 1 | 0 | 3 | 0 | sí | `maintenance_daily_reports`, `zone_equipment` |
| `0072` | `0071` | `0072_v86d.py` | 1 | 0 | 0 | 2 | 0 |  | `sap_transfer_requests` |
| `0073` | `0072` | `0073_v86e.py` | 0 | 4 | 0 | 0 | 0 |  |  |
| `0074` | `0073` | `0074_v87.py` | 0 | 2 | 0 | 1 | 0 |  |  |
| `0075` | `0074` | `0075_v88.py` | 2 | 4 | 0 | 0 | 0 | sí | `production_plan_rows`, `sap_doc_extras` |
| `0076` | `0075` | `0076_v94.py` | 0 | 1 | 0 | 0 | 0 |  |  |
| `0077` | `0076` | `0077_v99.py` | 0 | 1 | 0 | 0 | 0 |  |  |
| `0078` | `0077` | `0078_v100.py` | 0 | 0 | 0 | 0 | 0 | sí |  |
| `0079` | `0078` | `0079_v103.py` | 1 | 0 | 0 | 0 | 0 |  | `solicitudes_traslado_modulo` |
| `0080` | `0079` | `0080_v109.py` | 0 | 1 | 0 | 0 | 0 |  | `route_stops.viaje` (columna opcional) |
| `0081` | `0080` | `0081_v111.py` | 0 | 1 | 0 | 0 | 0 |  | `routes.viaje` (columna opcional) |
| `0082` | `0081` | `0082_v113.py` | 0 | 1 | 0 | 0 | 0 |  | `production_reports.velocidad_maquina` (columna opcional) |
| `0083` | `0082` | `0083_v133.py` | 1 | 0 | 0 | 0 | 0 |  | tabla nueva `container_reports` (informe de recepción de contenedores) |
| `0084` | `0083` | `0084_v140.py` | 0 | 1 | 0 | 0 | 0 |  | `users.canales` (canales a cargo del usuario comercial) |
| `0085` | `0084` | `0085_v141.py` | 1 | 0 | 0 | 0 | 0 |  | tabla nueva `estiba_reports` (informe de trabajos de externos – estiba) |
| `0086` | `0085` | `0086_v144.py` | 0 | 1 | 0 | 0 | 0 |  | `estiba_reports.lineas` (varias mercaderías por informe) |
| `0087` | `0086` | `0087_v148.py` | 0 | 1 | 0 | 0 | 0 |  | `customers.canales` (varios canales comerciales por cliente) |
| `0088` | `0087` | `0088_v152.py` | 0 | 1 | 0 | 0 | 0 |  | `merma_validations.accion_produccion` (acción de Producción ante merma alta) |
| `0089` | `0088` | `0089_v157.py` | 0 | 1 | 0 | 0 | 0 |  | `picking_tasks.validacion_final` (validación final del picking: coincide / por validar) |
| `0090` | `0089` | `0090_v195.py` | 0 | 1 | 0 | 0 | 0 |  | `picking_tasks.solicitudes` (correcciones de lo ya picado que pide el auxiliar y autoriza un responsable) |
| `0091` | `0090` | `0091_v221.py` | 0 | 4 | 0 | 0 | 0 |  | `import_followups.naviera`, `bl_numero`, `nave`, `rastreo` (rastreo de navieras por BL) |
| `0092` | `0091` | `0092_v240.py` | 0 | 1 | 0 | 0 | 0 |  | `stock_lots.variantes` (mismo lote con otra FP/FV en SAP) |
| `0093` | `0092` | `0093_v243.py` | 0 | 1 | 0 | 0 | 0 |  | `sales_orders.sap_creado_ts` (hora en que Comercial creó la OV en SAP) |
| `0094` | `0093` | `0094_v248.py` | 0 | 1 | 0 | 0 | 0 |  | `container_reports.cliente` (cliente del informe de contenedores) |
| `0095` | `0094` | `0095_v255.py` | 0 | 0 | 2 | 0 | 0 |  | `workers.linea` y `attendance.linea` de 20 a 60 caracteres |

