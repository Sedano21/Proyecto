# 02 · Lógica de negocio

Este documento explica **cómo funciona** cada módulo, con referencias exactas al código. Lo marcado **[Verificado]**
se leyó en el código actual; **[Conversación]** viene de las instrucciones del usuario en la cuenta original. Para el
detalle de cada regla introducida en una ronda, consulte `docs/NN_RONDA_V<nn>_*.md` y la prueba `tests/test_v<nn>.py`.

> Glosario de negocio: **OV** orden de venta · **OS** orden de servicio (maquila) · **PT** producto terminado (prefijos
> PT, MQ, AB), **MP** materia prima (MP, C3), **GR** granel, insumos (EN, SU) — `stock.PREFIJO_TIPO` · **FP/FV** fecha de
> producción/vencimiento · **OF** orden de fabricación SAP · **OP** orden de producción del Excel · **Guía** guía de
> remisión (SAP/SUNAT) · **Almacenes 1560/1524** almacén de PT y almacén de MP/granel · **Marcha blanca** periodo de uso
> real asistido (desde el 01-dic-2026).

## 0. Mecanismos transversales [Verificado]

| Mecanismo | Dónde | Regla que debe conservarse |
|---|---|---|
| Parámetros | `core.param(clave, defecto)` / `set_param` (tabla `params`, historial `param_history`) | Toda regla configurable se lee de la base; los defectos viven en `catalogs.PARAMS`. `set_param` incrementa versión y audita. Las pruebas cambian parámetros en `tests/conftest.py` para conservar flujos antiguos. |
| Permisos | `core.has_perm`, `core.roles_of`, `views.common.perm_required` | Doble control: vista (al menos uno de los permisos) + servicio (permiso concreto). `vista.total` = consulta (GET) de todo. |
| Errores de usuario | `core.BusinessError` | Mensaje en español, específico y accionable; la vista lo muestra con `flash` y hace rollback (`common.act`). |
| Auditoría | `core.audit(user, accion, entidad, id, datos)` + `audit_trail` (automático) | Toda acción de negocio deja registro; las eliminaciones guardan el detalle de lo borrado. |
| Alertas/tareas | `alerts.emit(type_code, titulo, mensaje, entidad, entidad_id, prioridad=None, extra_roles=None, extra_users=None, dedup_key="", creado_por=None)` | El tipo (`alert_types`) define área, prioridad y roles destinatarios; `dedup_key` evita duplicados mientras la alerta siga abierta; ALTA/MEDIA generan push. Estados de tarea: PENDIENTE → EN_EJECUCION → COMPLETADA/DESAPROBADA (+INCIDENCIA); informativas: PENDIENTE → RECONOCIDA. |
| Fechas | `create_app._set_timezone` | Hora de Perú para `date.today()`/`datetime.now()`. |
| Archivos/fotos | `distribution.save_evidences(files, upload_dir, prefix, videos=True, maximo=None)` | **Sin límite de fotos** (regla del usuario, V94). Nombres de archivo generados por el servidor; se sirven por `main.evidence`. |
| Recorte de textos | `db._recorta_textos` | Textos ≥100 caracteres se recortan antes de guardar (PostgreSQL rechazaría el exceso). |

## 1. Usuarios, roles, alcance y personal

- **Roles (40)** y **permisos (249)** en `catalogs.ROLES` / `catalogs.PERMISSIONS`; asignación inicial en
  `catalogs.ROLE_PERMISSIONS` (lista de tuplas `(perm, estado, fuente)`); en la base, la tabla `role_permissions` manda
  (Sistemas puede cambiarla desde Configuración). `seed.sync_catalogs` agrega lo nuevo sin pisar lo configurado.
- **Usuario «dual»:** `param produccion_alcance_usuarios[username].permisos_de` añade roles adicionales.
- **Asistencia y personal** (`services/attendance.py`): `area_of(user)` decide qué área registra (Producción si tiene
  `produccion.asistencia`; Comercial si `personal.comercial`; su área si `asistencia.area`). `can_register` (V103: el
  Asistente de Producción registra sin condición adicional). `save_worker` (alta/edición), `eliminar_worker` (V103: si
  tiene historial → `activo=False`; si no → se borra), `register_day` (estados de `param asistencia_estados`).
- **Ausencias/disponibilidad** (`services/ausencias.py`), **desempeño por persona** (`desempeno_personas.py`).

## 2. Comercial: órdenes de venta (OV) — `services/orders.py`

**Qué hace:** registra, modifica, cancela/cierra OV (del módulo o importadas de SAP) y decide si se pueden atender.
- **Entradas:** `create_order(user, numero, customer_id, fecha_compromiso, lines, urgente, comentarios, hora_cita, …)`;
  líneas `[{product_code, cantidad, unidad, precio, …}]`.
- **Validaciones:** permiso de registro; número único; fecha no pasada (`check_not_past`); **corte horario** para
  despachar al día siguiente (`check_cutoff`, `param hora_corte_ov_dia_siguiente`, aplica según tipo de producto);
  días no laborables del área (bloquean la fecha); unidades/presentaciones (`apply_unit_rule`, `convert_sale_units`);
  precio bajo el mínimo → OV **retenida por precio** hasta aprobación; condiciones del cliente (crédito, deuda,
  vida útil mínima). Si la validación de fecha/corte falla, **no se pierde lo digitado**: queda como BORRADOR (V7).
- **Estados (campo `SalesOrder.estado`):** BORRADOR, REGISTRADA → EVALUADA → (preparación/picking) → DESPACHADA →
  ENTREGADA / ENTREGA_PARCIAL / RECHAZADA / DEVUELTA; además BLOQUEADA, CANCELADA (con causal), CERRADA (con causal,
  «venta perdida»), REGULARIZADA… Los cerrados están en `stock.ORDEN_ESTADOS_CERRADOS`.
- **Evaluación de stock** (`stock.evaluate_order`, ver §3) al crear o modificar: calcula `cobertura_unidades`,
  `cobertura_lineas`, `estado_stock` (COMPLETA / INCOMPLETA / SIN_STOCK) y `motivo_detencion`.
- **Faltantes:** alternativas (`stock.alternatives_for_order`: otros almacenes, reempaque, producción, compra);
  despacho parcial con aprobadores (`partial_approvers`, `decide_partial`); decisión de Gerencia General
  (`request_gg_decision`, `decide_gg`).
- **Cambios con autorización:** `request_change` / `resolve_change` (`OVChangeRequest`).
- **SAP:** las OV de origen MODULO se crean/actualizan/cancelan en SAP (`sap_sl.push_order`, cola
  `push_pending_orders` con reintentos) **solo si `sap_sl.write_enabled()`** (`sap_escritura_ov` + base autorizada).
  Las OV abiertas de SAP se traen con `sap_sl.sync("OV", …)` (V89: OV con error de lectura no bloquea a las demás;
  líneas de texto y cantidades ≤0 se ignoran; `ov_sap.faltan_en_modulo` lista las que faltan).
- **Estado con SAP** (`services/ov_sap.py`): guías y facturas de SAP enlazadas a la OV (también por N.º de OC,
  V89), estado automático, OV vs guías (completos/incompletos), notas de crédito (`notas_credito_ov.py`).
- **Conservar:** el borrador ante errores de fecha; la retención por precio; la cola de envío a SAP sin duplicados
  (`pending_action`, `_hash`); que las OV de SAP con problemas no detengan la sincronización de las demás.

## 3. Almacén: stock, lotes y reservas — `services/stock.py`, `inventory.py`, `lotes*.py`, `picking*.py`

- **Estados de lote** (`stock.ESTADOS_LABEL`): DISPONIBLE, RESERVADO, NO_UTILIZABLE, DANADO, EN_FUMIGACION,
  PENDIENTE_REVISION, OBSERVADO. Solo se reserva stock **físico, verificado y utilizable** del **almacén principal**
  del tipo de producto (`principal_warehouses`, `param uso_almacen_por_tipo`).
- **`lot_usable(lot, fecha_compromiso, customer)`** (devuelve `(bool, motivo)`): almacén habilitado, estado
  DISPONIBLE, `verificado`, **regla de Calidad por cliente** (`restriccion_clientes` modo SOLO/EXCEPTO, V70), no vencido
  a la fecha comprometida, vida útil mínima del cliente (días y meses calendario).
- **`evaluate_order`** (código real, resumido):
  1. libera reservas que ya no son válidas; 2. si bajó la cantidad, libera el excedente (las más recientes primero);
  3. reserva lo que falta en orden **FEFO** (`_sort_lots`, `param politica_lotes`) respetando el máximo de lotes por
  SKU del cliente (`customer_conditions.max_lots`); 4. calcula coberturas y `estado_stock`; 5. si pasa de faltante a
  completa antes de la fecha, alerta `OV_STOCK_DISPONIBLE` al vendedor; 6. emite alertas de evaluación.
- **Reservas diferidas** (`is_deferred`, `activate_deferred`) y caducidad de reservas (`check_expired_reservations`).
- **Cargas de stock por Excel/SAP** (`services/uploads.py`): ver §8.
- **Ubicaciones múltiples por lote**, conteos físicos (`PhysicalCount`), movimientos (`MoveRequest`), traslados
  (`transfers.py`, `traslados_sap.py`), semáforo de inventarios (`semaforo.py`), sin rotación, desembalaje.
- **Picking** (`picking.py`, `picking_cliente.py`): programación por prioridad y corte (incluye OV preprogramadas,
  V87), tareas por persona, varios pickers, escaneo QR, cambio de lote con FP/FV, lotes adicionales, faltante/sobrante
  por SKU (V71), agrupado por cliente y fecha de despacho.

## 4. Despacho y carga de unidades — `services/despacho.py`, `carga_v70.py`

- Pre-guía (`despacho.preguia`), guía SAP/SUNAT (`set_guide`, `approve_guide`, `guias_sunat.py` regularización),
  facturación (`billing_status`, `prefacturas.py`).
- **Carga:** el chofer avisa «unidad lista» (limpia, en 1560/1524) → alerta al almacén que corresponde → Almacén
  responde a quién asignó → fotos/video del antes y después (`carga_v70`); checklist de carga por guía del chofer y
  auxiliar (`ruta_chofer_v73.registrar_checklist`); novedades (faltante/sobrante) que detienen la salida hasta
  resolverse; observación de calidad que requiere aprobación de Calidad.
- **Fotos por etapa** (`despacho.ETAPAS_FOTO`, p. ej. `zona_limpia` V97: el chofer fotografía la zona de carga limpia).
- **Vistos buenos de salida** (`required_exit_approvals`, `param vistos_buenos_salida`: Seguridad, Chofer, Líder de
  Almacén, Calidad opcional, Auxiliar de Despacho si va en la ruta); salida con discrepancia aprobada por Logística.
- **Conservar:** que la salida espere novedades abiertas y los vistos buenos configurados; fotos ilimitadas.

## 5. Distribución — `services/distribution.py`, `rutas_manual.py`, `rutas_excel.py`, `rutas_imagen.py`, `ruta_puntos.py`, `ruta_chofer_v73.py`, `recorrido.py`, `fleet.py`, `vehicle_checklist.py`

### 5.1 Rutas: origen y estados
- **Estados de ruta:** PROPUESTA → CONFIRMADA → EN_RUTA → CERRADA; ANULADA. Paradas (`RouteStop`): EN_CAMINO →
  LLEGADA → ENTREGADO/ENTREGADA/ENTREGA_PARCIAL o RECHAZADO/NO_ENTREGADO/DEVUELTO.
- **Propuesta automática** (`distribution.propose_routes`): agrupa por zona/distrito, capacidad, cita y prioridad
  (`Route.manual=False`).
- **Ruta manual** (`rutas_manual.create_manual`, `Route.manual=True`): OV, traslados y **carga sin OV**
  (`Route.carga_libre`: descripción, destino, kg). `sin_unidad_ok` permite crearla sin unidad/chofer (programación subida).
- **Programación subida en Excel o imagen** (`rutas_excel.procesar`): formatos «plantilla», «empresa» (bloque por
  día: TRANSPORTE · CLIENTE · PESO · DIRECCIÓN · HR CITA · HR SALIDA PROGRAMADA · PERSONAL) e «imagen»
  (`rutas_imagen.leer`: API de Claude con salida JSON de esquema fijo; requiere `ANTHROPIC_API_KEY`; lo leído se guarda
  junto al archivo para no volver a leer/cobrar al confirmar). Reglas:
  - **Lo subido prima** (V96, `_reemplazar`): anula rutas PROPUESTA del día con la misma unidad/chofer o de una carga
    anterior, y toma sus OV.
  - **PERSONAL** (V97): el primer nombre es el **chofer**, los siguientes **auxiliares**; los no registrados quedan
    como aviso (el chofer se muestra por nombre).
  - Fila con OV por despachar de ese cliente → parada con OV; si no → **línea sin OV** (`sin_ov=True`; peso no
    numérico se conserva en la descripción).
  - **Orden de visita = orden de las filas** (V99): paradas con OV y líneas sin OV comparten una secuencia
    (`RouteStop.orden` y `carga_libre[i].orden`).
  - Revisar (`aplicar=False`) **no guarda nada**; confirmar crea las rutas, avisa a Distribución (`DIST_PROGRAMACION`)
    y a cada chofer/auxiliar (`RUTA_ASIGNADA_PERSONAL`).
- **Editar con el lápiz** (`rutas_manual.modify`, permiso `distribucion.ruta_editar`, V93): fecha, hora, zona, unidad,
  chofer, auxiliares, transportista, OV y su orden, traslados, carga sin OV (V97: asignar una OV a una línea sin OV la
  convierte en parada en su mismo lugar), peso por OV (`peso_<stop>`; V97: no lo pisa el recálculo automático
  `distribution.sync_order_route` si hubo «peso OV …» manual). Al final `ruta_puntos.renumerar` deja una sola secuencia
  y `ruta_puntos.conservar` mantiene orden/cita/estado de las líneas sin OV. Ruta CONFIRMADA exige motivo.
  Solo rutas PROPUESTA/CONFIRMADA (`EDITABLES`).

### 5.2 Puntos de la ruta y avance (V99) — `services/ruta_puntos.py`
- `puntos(route)`: lista ordenada de **todos** los clientes (con OV, sin OV y cancelados) con `color`:
  `ok` (entregado, bolita verde), `mal` (no entregado/rechazado/devuelto), `cancel`, `actual` (el siguiente, solo
  EN_RUTA), `pend`.
- `marcar_libre(user, route, ref, hito)`: el chofer/auxiliar marca «llegada» y «entrega» (fotos opcionales) en líneas
  sin OV; solo con la ruta EN_RUTA.
- `cancelar(user, route, tipo, ref, motivo)`: Distribución/Jefatura de Operaciones cancela la visita a un cliente
  **antes de que el chofer llegue** (OV en PENDIENTE/EN_CAMINO); la OV queda libre; se guarda en `Route.cancelados`;
  alerta `RUTA_CLIENTE_CANCELADO` al chofer, auxiliares y vendedor.
- `cambiar_peso(...)`: peso de un cliente con o sin OV (queda en `Route.cambios`).
- `eliminar_ruta(user, route, motivo)`: **solo** permiso `distribucion.ruta_eliminar` (COORD_DISTRIBUCION,
  ASIST_DISTRIBUCION, JEFE_OPERACIONES, SISTEMAS; V99). No se elimina una ruta CERRADA. Libera OV, desvincula
  checklists/incidencias/combustible/terceros/devoluciones/documentos, borra paradas y traslados de la ruta, audita el
  detalle y avisa al personal.
- Vistas que usan estos puntos: Programación y rutas (`dist.routes`: solo rutas cargadas; propuestas automáticas
  plegadas), detalle de ruta, Carga de unidades (`alm.loading`, misma vista que la ruta de práctica), recorrido
  (`recorrido.del_dia`, excluye propuestas automáticas sin confirmar) y Mi ruta.

### 5.3 Mi ruta del chofer — `services/ruta_chofer_v73.py`
- `rutas_de(user)`: rutas de ayer a mañana donde va de chofer/auxiliar (excluye propuestas automáticas no confirmadas, V99).
- `vista_ruta(r, user)`: pasos CARGA → SALIDA → ENTREGA → FIN; guías a revisar; paradas con hitos
  (Llegué → Descargando → Terminé la descarga → Conformidad/guía firmada → Salí, V95); cada hito avisa a Comercial
  (`ENTREGA_AVANCE_CLIENTE`); gastos (peaje, combustible, parqueo); impedimentos; correo de cita.
- `vista_practica()`: ruta ficticia de capacitación (no guarda ni avisa).

### 5.4 Flota y checklists
- `fleet.eliminar(user, tipo, id, motivo, desactivar_usuario, desvincular)` (V94/V97): borra si no tiene historial,
  si no queda «de baja»; con `desvincular` quita el chofer/unidad de sus rutas activas.
- `vehicle_checklist.register_daily` (inicio/fin del día, fotos adelante/atrás y varias más); `daily_status` lista
  todas las unidades no dadas de baja (V98), primero las del chofer.

## 6. Producción — `services/production.py`, `parte.py`, `plan_excel.py`, `plan_semanal.py`, `lineas_prod.py`, `process_liq.py`

- **Líneas** (`ProductionLine` + `lineas_prod.lineas()`): editables en el módulo (V88), con tipo de producto permitido
  (envasado/Raumak solo PT y MQ). `parte.tipo_linea` → ENVASADO o SELECCION.
- **Plan:** diario/semanal/mensual (`production.add_plan`, `update_plan` con validación del Jefe para cambios de
  asistentes). **Excel CONTROL DE PRODUCCIÓN** hoja PROGRAMACION/PLANIFICACION (`plan_semanal.leer/importar`): se
  guardan las 16 columnas tal cual (`ProductionPlanRow`) y las filas reconocidas se enlazan al plan diario.
  Vista diaria «como en su Excel» con PROGRAMADO/EJECUTADO editables (`plan_semanal.marcar`, V97). Rango de referencia
  de capacidad configurable (`plan_capacidad_min_pct`/`max_pct`, V97).
- **Partes** (`parte.py`, estados `ESTADOS_PARTE`: PROGRAMADO, EN PROCESO, PAUSADO, PENDIENTE, LIQUIDADO, …):
  `start` (valida línea visible para el usuario, producto, kg MP, presentación, EAN), `pause/resume` (causas de
  parada), `finish` (pallets, unidades, defectos, colaboradores, rendimiento, desmedro), `corregir` (con historial),
  `eliminar` (V103, permiso `produccion.parte_eliminar`).
  - `lines_for(user)`: líneas del alcance; **JEFE_PRODUCCION y ASIST_PRODUCCION ven todas** (V103).
  - **Presentación** (`presentacion_maestra`, V100): sale del nombre del artículo del maestro (p. ej. «* 400 G» →
    0,4 kg); si no lo indica, `Product.peso_kg`. `check_product_for_line` corrige `peso_kg` y rechaza una presentación
    distinta en envasado.
  - **EAN** (`check_ean`, `registrar_ean_parte` V101): tabla GS1↔SAP (`ProductGTIN`); `param ean_validacion`
    ALERTAR (por defecto) o BLOQUEAR; desde el parte se puede añadir un EAN nuevo al producto (no se reasigna uno de otro producto).
  - **GS1** (`import_gtins`, `emparejar_gtin`, `sugerencias_gtin`, `reemparejar_gtins` V103): acepta la exportación
    de GS1 Perú; empareja por código interno o por marca/grano/variedad/contenido, aceptando unidad↔paquete (múltiplo)
    y la descripción más parecida si la diferencia es clara.
- **Monitoreo en tiempo real** (`parte.monitor`, `plan_semanal.monitor_dia` V98/V100): tarjetas = lo programado hoy en
  el Excel, con el avance de sus partes; partes fuera de programación aparte.
- **Liquidaciones** (`production.register_liquidation`, `correct_liquidation`, `liquidation_checks`): balance de masa
  y bloqueo, alerta al montacarguista, recepción de PT; liquidaciones y OF de SAP (`sap_liquidacion.py`, `balance_of.py`).

## 7. Calidad — `services/quality.py`, `quality_v13.py`, `calidad_v74.py`, `fumigacion_*.py`, `fumigados.py`

- **Formatos** (`quality.FORMATOS`): registros REG-* con campos tipados; `register(...)` valida permiso (formatos de
  producción vs Calidad), aplica `auto_evaluate` (límites documentados: PCC1 de humedad, especificación «calidad
  superior», criterio de pesos) y alerta `CALIDAD_NO_CONFORME`.
- **Controles en el proceso** (`calidad_v74.registrar_control`, `registrar_desde_form` V102): parámetro/valor o **4
  pesos** en g o kg (envasado en gramos por defecto); los pesos se guardan también como REG-CAL-003 ligado al parte.
- **Ficha de control de calidad de granos** CP-FO-CAL-14/REG-CAL-014 (V102): filas `QualityRecord` formato
  CONTROL_GRANOS con `referencia_tipo="PARTE"`; arrastra del parte producto, marca, lote, lugar, proceso.
- **Correcciones** (V103, permiso `calidad.editar_registros`: Jefe y Supervisor de Calidad): `editar_registro`,
  `editar_control` con motivo e historial (`datos._ediciones` / `ediciones`).
- **Liberación de lotes solo por Calidad** (`release_lot`), fumigación (solicitud → decisión de Calidad → espacio de
  Almacén → programación), certificados autogenerados con revisión y firma de Jefe/Supervisor.

## 8. Cargas de datos (Excel y SAP) — `services/uploads.py`, `sap_sl.py`, `sap_vigia.py`

- Tipos (`uploads.SPECS`): STOCK, BOM, OV, LIQUIDACION, DESPACHOS, PRODUCTOS, SALIDAS, CLIENTES_CONDICIONES, CLIENTES,
  COSTOS, MERCADO, PRECIOS, PRECIOS_GRANEL…
- Flujo: `create_batch` (lee y valida filas) → corrección: `edit_row`, `exclude_row`, `include_row` (con motivo) →
  `confirm` (**doble revisión**: quien sube puede no tener el permiso de confirmar; se alerta a los autorizadores; no se
  confirma con errores) → efectos `_c_<tipo>`.
- `sap_sl.sync(tipo, user, …, autoconfirmar)` trae de SAP las mismas cargas; `param sap_autoconfirmar` lista los tipos
  que se confirman solos. `sap_vigia.vigilar` (servicio aparte) consulta cada minuto qué cambió y trae solo eso.
- PRODUCTOS: `peso_kg` = presentación del nombre (V100) o, si no la tiene, el PPB/SalesUnitWeight de SAP.

## 9. Abastecimiento, compras, importaciones, costos

Reposición y pre-solicitudes (`supply.py`, `presolicitudes.py`, `abastecimiento*.py`: proyección de quiebre con OV
por fecha, stock de seguridad, no se compra PT/MQ/MP según `compras_no_comprables`), compras nacionales
(`compras_v24.py`, `purchasing.py`: cotización → muestra (Calidad) → OC), importaciones (`importaciones_v24.py`,
`imports.py`, `importaciones_bd.py`, costos `costos_v24/v86.py`), tipo de cambio, márgenes (`margen_bruto.py`).
**[No verificado en esta transferencia]** el detalle de cada fórmula: ver `docs/40`, `docs/73`, `docs/94`, `docs/96`.

## 10. Traslados desde el módulo hacia SAP (V103) — `services/traslado_modulo.py`

`registrar(user, form)`: socio (código/RUC, nombre), fecha, almacén origen/destino por cabecera o por línea, artículos
(descripción y unidad del maestro), cantidad > 0, tipo de operación (defecto `traslado_tipo_operacion`="11"),
vendedor (quien mueve). `enviar(user, s, sl)`: POST `InventoryTransferRequests` **solo** si `sap_escritura_traslados`
y la base está en `sap_escritura_empresas`; `SalesPersonCode` buscado por nombre en `SalesPersons`; tipo de operación
en el campo de usuario `traslado_campo_tipo_operacion` si está configurado. Error de SAP → estado ERROR con mensaje.
**[No verificado contra SAP real].** Las solicitudes de SAP se leen aparte (`solicitudes_traslado.py`).

## 11. Indicadores, informes y gerencia
`kpis.py`, `indicators.py`, `tablero_gg.py`, `reports.py`, `report_center.py`, `custom_report.py`, `pdfreport.py`,
`pptxreport.py`, `codigo_reporte.py` (código único por informe emitido, V85). OTIF/On time/In full/Fill rate con OV
vs guías de SAP (V42). **[No verificado]** cada fórmula en esta transferencia: ver `docs/26`, `docs/39`, `docs/59`.

## 12. Marcha blanca y simulación
`inicio_marcha_blanca.py` (`main.pilot_cleanup`, V92): limpieza de tickets/observaciones/movimientos de prueba.
`simulacion.py` (candado: solo con `SIMULACION_HABILITADA=1` **o con `DEMO_MODE` activo**, que por defecto vale 1 —
por eso en producción debe fijarse `DEMO_MODE=0`; ver `06`): 14 días ficticios, validar y limpiar solo lo
simulado (`docs/41`).

## 13. Diagrama del flujo principal (OV → entrega)

```mermaid
flowchart LR
  A[OV creada/importada\norders.create_order / sap_sl.sync OV] --> B[stock.evaluate_order\nreserva FEFO]
  B -->|completa| C[picking.schedule/assign]
  B -->|faltante| X[alternativas / parcial / GG / compra / producción]
  C --> D[despacho: carga, checklist por guía,\nnovedades, vistos buenos]
  D --> E[rutas: propuesta / manual / Excel-imagen\nrutas_excel.procesar]
  E --> F[confirm_route → confirm_departure EN_RUTA]
  F --> G[Mi ruta: llegada → descarga → conformidad/guía firmada → salida]
  G --> H[register_delivery: ENTREGADA / PARCIAL / RECHAZO→devolución]
  H --> I[ov_sap: guías/facturas de SAP, OTIF]
```
