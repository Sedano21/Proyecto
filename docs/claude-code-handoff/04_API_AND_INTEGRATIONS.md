# 04 · API e integraciones

**[Verificado]** en el código actual (commit `431df4c`). El apéndice §8 con las **307 rutas** se generó durante esta
transferencia a partir del `url_map` de la aplicación real (instancia temporal en el scratchpad, sin tocar `instance/`)
y del código fuente de cada vista. No contiene credenciales, tokens ni valores de configuración sensibles.

## 1. Naturaleza de la «API»
No es una API REST pública: es una aplicación web con **formularios HTML** renderizados en el servidor (GET muestra,
POST ejecuta). Convenciones verificadas:
- Un mismo endpoint suele aceptar varias acciones mediante el campo de formulario `accion` (p. ej. `dist.route_points`:
  `peso`, `cancelar`, `eliminar`; `prod.part_detail`: `pausar`, `reanudar`, `finalizar`, `corregir`, `control_calidad`,
  `ficha_granos`, `editar_control`, `eliminar_parte`, `bloquear`, `liberar`…). Una `accion` desconocida → `abort(400)`.
- Respuesta típica de un POST: `act(...)` → `commit` + `redirect` con mensaje `flash`; ante `BusinessError`, `rollback`
  y el mensaje en español del error (ver `views/common.act`).
- Descargas (Excel, PDF, PPTX, ZIP, CSV) se devuelven como archivo; con `?_dl=<token>` se fija la cookie `descarga`
  para quitar el indicador de carga (`views/__init__._aviso_descarga`).
- JSON solo en endpoints auxiliares (`jsonify` en `views/almacen.py`, `views/chat.py`, `views/comercial.py`,
  `views/produccion_mb2.py`; p. ej. `prod.product_api`, `main.alerts_status`).

## 2. Autenticación, autorización y validaciones comunes
| Mecanismo | Dónde | Comportamiento |
|---|---|---|
| Sesión | `views/common.current_user` | Cookie de sesión de Flask tras `/login` (usuario+contraseña) o Microsoft 365 (`m365.*`) |
| `perm_required(*perms)` | `views/common.py:34` | Exige **al menos uno** de los permisos; sin sesión → redirect a `main.login`; sin permiso → 403, salvo `vista.total` en GET/HEAD (solo consulta) |
| `login_required` | `views/common.py:25` | Solo exige sesión |
| `has_perm` en servicios | `services/core.py:190` | Segunda verificación dentro de la lógica de negocio |
| CSRF | `views/common.check_csrf` (en `before_request`) | Todo POST exige `_csrf` (form) o cabecera `X-CSRF`; si falta → 400 «Token CSRF inválido» |
| Pantalla obligatoria | `views/common.access_gate` | Aviso de datos personales y cambio/vigencia de contraseña antes de usar el sistema; exentos: endpoints en `_LIBRES` |
| Límites de peticiones | `services/limites.py` (en `before_request`) | 429 con `Retry-After: 30` (por usuario, por IP, por login; desactivado en pruebas) |
| Tamaño de subida | `app/__init__.py:32` | `MAX_CONTENT_LENGTH = MAX_UPLOAD_MB` (defecto 300 MB). Caddy del repositorio limita a 25 MB (ver `06` y `08`) |
| Validación de datos | servicios | Reglas de negocio con `BusinessError` (mensaje para el usuario); `abort(404)` cuando el objeto no existe (`db().get(...) or abort(404)`) |

**Clasificación de acceso de las 307 rutas** (generada): 270 con `perm_required`, 29 solo con sesión
(`login_required`), 5 públicas por diseño (`main.login`, `main.logout`, `main.manifest`, `main.service_worker`,
`static`) y 3 públicas con condición verificada en el código: `m365.start` y `m365.callback` (404 si M365 no está
configurado) y `main.demo_users` (404 si `DEMO_MODE=0`). **No existe** un enlace público de seguimiento de OV: todas
las rutas `seg.*` exigen permiso (corrección de una afirmación de la versión anterior de este documento).
Algunas rutas de «solo sesión» verifican permisos dentro de la función (p. ej. `main.export` exige el permiso de la
entidad y `export.datos`, si no → 403): la columna «Acceso» refleja solo el decorador.

## 3. Manejo de errores HTTP (`views/__init__.py`)
| Código | Origen | Respuesta |
|---|---|---|
| 400 | CSRF inválido, `accion` desconocida, datos mal formados | `error.html` con el motivo |
| 403 | Falta de permiso | `error.html` «Su rol no tiene permiso para esta función.» |
| 404 | Objeto inexistente, función desactivada (demo, M365) | `error.html` «No encontrado.» |
| 429 | Límite de peticiones | `error.html` + `Retry-After` |
| 500 | Excepción no controlada | Ventana con **código de fallo** para Sistemas; detalle en el registro y en Sistemas → Errores del sistema (`services/errores.py`) |
| — | `BusinessError` | No es error HTTP: `flash` con el mensaje y redirect (rollback de la transacción) |

## 4. Integración con SAP Business One (Service Layer) — `services/sap_sl.py`
- Cliente `ServiceLayer` (urllib, JSON): `login()` (POST `Login` con `SAP_SL_COMPANY/USER/PASSWORD`), `logout()`,
  `_req(method, path, body, headers)`, `get_all(path, params)` (paginado OData); reintentos de login
  (`sap_login_reintentos`, `sap_login_espera_seg`). TLS con CA propia (`SAP_SL_CA`), huella fija (`SAP_SL_HUELLA`) o,
  solo en pruebas, `SAP_SL_VERIFY`. Estado: `connection_state()` (aviso en la cabecera si está caída). Errores →
  `SapConnectionError` (subclase de `BusinessError`) con explicación en español.
- **Lecturas** (GET) usadas en el código: `Orders`, `DeliveryNotes`, `Invoices`, `CreditNotes`, `BusinessPartners`,
  `Items`, `ProductTrees`, `ProductionOrders`, `InventoryGenEntries`, `InventoryGenExits`, `StockTransfers`,
  `InventoryTransferRequests`, `Quotations`, `SalesPersons`, `Warehouses`, `ChartOfAccounts`, `PaymentTermsTypes`,
  `UserFieldsMD`, `SQLQueries` (consulta guardada de stock por lote).
- **Escrituras** (POST/PATCH) y su **candado** (si no se cumple, no se escribe y el documento queda PENDIENTE/ERROR):

| Documento SAP | Módulo | Candado |
|---|---|---|
| `Orders` (crear), `PATCH Orders(n)`, `Orders(n)/Close`, `Orders(n)/Cancel` | `sap_sl.push_order` (cola `push_pending_orders`) | `sap_sl.write_enabled()`: `sap_escritura_ov` + base en `sap_escritura_empresas` |
| `Quotations` | `sap_sl.push_quote` | `sap_escritura_cotizaciones` + `sap_escritura_empresas` |
| `DeliveryNotes` (crear, PATCH fecha) | `sap_sl.push_delivery`, `guias_sunat.py` | `write_enabled()` |
| `Invoices` | `prefacturas.py` | `write_enabled()` (si no, queda PENDIENTE y se reintenta) |
| `InventoryGenEntries` | `ingresos_sap.py`, `sap_liquidacion.py` | `write_enabled()` / `sap_escritura_liquidacion` + empresas |
| `StockTransfers` | `traslados_sap.py` | `write_enabled()` y `sap_traslados_activo` |
| `InventoryTransferRequests` | `traslado_modulo.py` (V103) | `sap_escritura_traslados` (defecto **False**) + empresas |
| `SQLQueries` | `sap_sl` (`python -m app.cli sap-consulta-stock`) | comando manual |

- **Sincronización:** `sap_sl.sync(tipo, user, upload_dir, sl, autoconfirmar)` crea una carga (`UploadBatch`) con lo
  leído y la confirma sola si el tipo está en `sap_autoconfirmar`. `sap_vigia.vigilar` (servicio `operaciones-sap`)
  detecta cambios cada `SAP_VIGIA_SEG` segundos (60 por defecto) dentro de `sap_sync_horario` (defecto del catálogo
  `06:00-21:00`, `sap_vigia._en_horario`; **[No verificado]** el valor configurado en el servidor) y trae solo eso;
  el botón «Actualizar con SAP» pide una actualización inmediata (`pedir_actualizacion`). `sap_vigia_pausado` lo detiene.
- **Datos extra de documentos** (V88): comentarios internos / campos de usuario de guías y facturas (`sap_doc_extras.py`,
  `sap_leer_datos_internos`, `sap_campos_comentario`).

### 4.1 Parámetros de configuración relacionados con SAP (`app/catalogs.py`, editables en Configuración)
Se listan claves, tipo y valor **por defecto del catálogo**; el valor real del servidor **[No verificado]**.

| Grupo | Parámetros (defecto) |
|---|---|
| Candados de escritura | `sap_escritura_ov` (True), `sap_escritura_cotizaciones` (True), `sap_escritura_liquidacion` (True), `sap_escritura_traslados` (**False**), `sap_traslados_activo` (True), `sap_escritura_empresas` (lista con una base de **pruebas**; el nombre no se reproduce aquí) |
| Sincronización | `sap_sync_tipos` (lista), `sap_autoconfirmar` ([]), `sap_sync_horario` (06:00-21:00), `sap_vigia_pausado` (False), `cerrar_ov_cerrada_en_sap` (True), `sap_monitor_horas_lectura` (24) |
| Ventanas de lectura | `sap_despachos_dias` (30), `sap_liquidacion_dias` (30), `sap_facturas_dias` (60), `sap_servicios_dias` (90), `sap_reservas_dias` (180), `sap_ordenes_meses` (3), `sap_historial_desde` (2025-01-01), `solicitudes_traslado_dias` (60) |
| Marcas internas (estado de la última lectura) | `sap_servicios_ultimo`, `sap_ordenes_ultimo`, `sap_balance_of_ultimo`, `sap_reservas_ultimo`, `sap_compras_ultimo`, `sap_stock_sin_lote_cache` |
| Mapeos | `sap_consultas`, `sap_series_orden_servicio`, `sap_condiciones_pago`, `sap_almacenes_equivalencia`, `ingreso_mercaderia_campos_sap`, `sap_campos_comentario` |
| Conexión | `sap_login_reintentos` (3), `sap_login_espera_seg` (2), `sap_stock_sin_lote_min` (60) |
| Traslados V103 | `traslado_cardcode` (vacío), `traslado_cardname` (vacío), `traslado_tipo_operacion` (11), `traslado_campo_tipo_operacion` (**vacío: nombre del UDF de SAP pendiente**) |
| Variables de entorno (solo nombres) | `SAP_SL_URL`, `SAP_SL_COMPANY`, `SAP_SL_USER`, `SAP_SL_PASSWORD`, `SAP_SL_CA`, `SAP_SL_HUELLA`, `SAP_SL_VERIFY`, `SAP_SL_TIMEOUT`, `SAP_SYNC_MIN`, `SAP_SYNC_USER`, `SAP_VIGIA_SEG` |

## 5. Otras integraciones
| Servicio | Módulo | Variables (solo nombres) | Comportamiento |
|---|---|---|---|
| Microsoft 365 (Entra ID) | `views/m365.py` (msal) | `M365_TENANT_ID`, `M365_CLIENT_ID`, `M365_CLIENT_SECRET`, `M365_REDIRECT_URI`, `LOCAL_LOGIN` | ingreso corporativo; `LOCAL_LOGIN=0` desactiva el ingreso local |
| Push web | `services/push.py` | `VAPID_SUB` (+ `instance/vapid_privada.pem`) | notifica alertas ALTA/MEDIA |
| Correo | `services/mailer.py`, `EmailOutbox` | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_TLS` | solo con `correo_habilitado` |
| API de Claude (Anthropic) | `services/rutas_imagen.py` | `ANTHROPIC_API_KEY`, `RUTAS_IMAGEN_MODELO` | lee la foto de la programación de distribución (salida JSON con esquema); sin clave la opción se desactiva |
| GEOSATELITAL | `services/geosat.py` | `GEOSAT_API_URL`, `GEOSAT_TOKEN`, `GEOSAT_USER`, `GEOSAT_PASSWORD` | posiciones de flota si el proveedor entrega API |
| Google Maps | `services/maps.py` | `GOOGLE_MAPS_API_KEY` | enlace/estimación de ruta |
| Respaldos S3 | `deploy/respaldo_s3.sh` | `RESPALDO_S3` (+ credenciales en el servidor) | copia externa de respaldos |

## 6. Dependencias entre servicios (importaciones verificadas en el código)
```mermaid
flowchart LR
  SL[sap_sl] --> CORE[core] & AL[alerts] & UP[uploads] & VIG[sap_vigia]
  VIG --> SL & PF[prefacturas] & TS[traslados_sap] & ST[solicitudes_traslado]
  OVS[ov_sap] --> SL & ORD[orders] & STK[stock] & SDE[sap_doc_extras]
  PF --> SL & ORD
  GS[guias_sunat] --> SL
  IS[ingresos_sap] --> SL & STK & GS
  LQ[sap_liquidacion] --> SL
  TM[traslado_modulo] --> SL
  TS --> SL
  ST --> SL
```
Módulos que importan `sap_sl` (20): `balance_of`, `compras_sap`, `entregas_produccion`, `facturacion_sap`,
`facturas_reserva`, `guias_sunat`, `guides`, `ingresos_sap`, `ov_sap`, `prefacturas`, `sap_liquidacion`, `sap_monitor`,
`sap_v29`, `sap_v31`, `sap_vigia`, `scheduler`, `simulacion`, `solicitudes_traslado`, `traslado_modulo`,
`traslados_sap`. **Cambiar la firma de `ServiceLayer`, `write_enabled`, `get_all` o `_req` afecta a todos ellos.**
Flujo de datos: SAP → cargas (`uploads`) → OV/guías/facturas/stock/liquidaciones → `ov_sap`/`stock` → indicadores
(OTIF) y alertas. Si SAP cae, el sistema sigue con lo último leído y muestra el aviso de conexión.

## 7. Funcionalidades no verificadas contra servicios reales
| Funcionalidad | Estado de la evidencia |
|---|---|
| Escrituras a SAP (OV, guías, facturas, ingresos, traslados, cotizaciones) | Probadas solo con SAP **falso** en pruebas. Hubo correcciones por errores reales de SAP en rondas pasadas (V34, V62, V65 según Git), pero **[No verificado]** el estado actual contra la base de SAP |
| `InventoryTransferRequests` (V103) | **No probado contra SAP real**; falta el nombre del UDF del tipo de operación (`traslado_campo_tipo_operacion`) y `traslado_cardcode`; candado apagado por defecto |
| Qué base de SAP usa hoy el servidor | **[Pendiente de confirmación]** |
| Lectura de imágenes con la API de Claude | Prueba con respuesta simulada; **[No verificado]** si el servidor tiene `ANTHROPIC_API_KEY` |
| Microsoft 365 | **[No verificado]** registro en el tenant (docs/09 S4) |
| Push, SMTP, GEOSATELITAL, Google Maps, respaldo S3 | **[No verificado]** en el servidor |

## 8. Apéndice · Las 307 rutas HTTP (generado del código)
Columnas: **Métodos** (sin HEAD/OPTIONS) · **Ruta** · **Endpoint** · **Funcionalidad** (primera línea del docstring de la
vista; si no tiene, el nombre de la función y la plantilla que muestra) · **Acceso** · **Parámetros de entrada**
(variables de la URL, `request.args`, campos de `request.form` —también vía los alias `f`/`fm`—, `request.files` y
valores de `accion` comparados en el código) · **Respuesta** (HTML = `render_template`, redirect = `redirect`/`act`,
JSON, archivo; y los `abort(...)` presentes) · **Errores de negocio** (`act`/`BusinessError` → mensaje) · **Código**
(archivo:línea de la función).

> Los parámetros y respuestas se extrajeron con **análisis estático por patrones** (inferencia técnica): pueden faltar
> campos leídos de forma indirecta (p. ej. dentro de servicios o con otros alias) y puede aparecer algún valor de
> `accion` falso. La fuente de verdad es el archivo:línea indicado. El permiso exigido sí es exacto (atributo
> `_perms` que `perm_required` deja en cada vista).

#### Blueprint `alm`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET,POST | `/almacen/carga` | `alm.loading` | V70: aviso de carga. El chofer avisa que la unidad está lista (limpia y dentro del almacén 1560 o 1524); al | perm: `picking.asignar`, `distribucion.carga`, `distribucion.ver`, `distribucion.entrega`, `tareas.ejecutar`, `distribucion.programar` | form: asignados, cantidad, decision, etapa, limpia, n, nota, order_line_id, otra, ov, producto, rid …; archivos: archivos; `accion`: evidencia, lista, novedad, obs_calidad, obs_calidad_decision, resolver_novedad, responder | HTML, redirect · aborta 400/404 | BusinessError→flash | `app/views/almacen.py:882` |
| GET | `/almacen/cargas` | `alm.uploads` | Cada área ve solo sus cargas (observaciones al demo v0.5): ?area=Almacén / Comercial / Producción / Configuración. | perm: `stock.cargar`, `produccion.bom_cargar`, `ov.importar`, `produccion.liquidar`, `config.editar`, `precios.editar`, `costos.cargar`, `clientes.canal`, `distribucion.documentos` | query: area | HTML |  | `app/views/almacen.py:124` |
| GET | `/almacen/cargas/<int:bid>` | `alm.upload_detail` | *(sin docstring)* función `upload_detail`; pantalla `upload_detail.html` | perm: `stock.cargar`, `produccion.bom_cargar`, `ov.importar`, `produccion.liquidar`, `config.editar`, `precios.editar`, `costos.cargar`, `clientes.canal`, `distribucion.documentos` | URL: bid; query: aviso, filtro | HTML · aborta 404 |  | `app/views/almacen.py:166` |
| POST | `/almacen/cargas/<int:bid>/<accion>` | `alm.upload_action` | *(sin docstring)* función `upload_action` | perm: `stock.cargar`, `produccion.bom_cargar`, `ov.importar`, `produccion.liquidar`, `config.editar`, `precios.editar`, `costos.cargar`, `clientes.canal`, `distribucion.documentos` | URL: accion, bid; form: motivo | redirect · aborta 404 | BusinessError→flash | `app/views/almacen.py:205` |
| POST | `/almacen/cargas/<int:bid>/fila/<int:rid>` | `alm.upload_row` | *(sin docstring)* función `upload_row` | perm: `stock.cargar`, `produccion.bom_cargar`, `ov.importar`, `produccion.liquidar`, `config.editar`, `precios.editar`, `costos.cargar`, `clientes.canal`, `distribucion.documentos` | URL: bid, rid; form: motivo; `accion`: excluir, incluir | redirect · aborta 404 | BusinessError→flash | `app/views/almacen.py:187` |
| GET,POST | `/almacen/cargas/nueva` | `alm.upload_new` | *(sin docstring)* función `upload_new`; pantalla `upload_new.html` | perm: `stock.cargar`, `produccion.bom_cargar`, `ov.importar`, `produccion.liquidar`, `config.editar`, `precios.editar`, `costos.cargar`, `clientes.canal`, `distribucion.documentos` | form: hoja; archivos: archivo | HTML, redirect · aborta 403 | BusinessError→flash | `app/views/almacen.py:136` |
| GET,POST | `/almacen/cargas/sap` | `alm.sap_sync` | Traer datos de SAP (solo lectura) y pasarlos por el flujo de cargas: validación, revisión y autorización. | perm: `stock.cargar`, `ov.importar`, `config.editar`, `produccion.liquidar`, `distribucion.documentos` | form: tipo, volver | HTML, redirect · aborta 403 | BusinessError→flash | `app/views/almacen.py:634` |
| GET | `/almacen/cargas/sap/despachos` | `alm.sap_dispatch_check` | V26: OV abiertas de SAP frente a sus guías de SAP: despachos completos, incompletos o sin despacho. | perm: `ov.ver`, `distribucion.ver`, `stock.cargar`, `ov.importar` | query: clase, estado, mes, salida, sit, vista | HTML, archivo |  | `app/views/almacen.py:729` |
| GET | `/almacen/consolidado` | `alm.consolidated` | Consolidado del picking por sede, fecha, cliente, producto y almacén (como la tabla dinámica de Almacén), en | perm: `almacen.consolidado` | — | HTML, archivo |  | `app/views/almacen.py:776` |
| GET,POST | `/almacen/conteos` | `alm.counts` | *(sin docstring)* función `counts`; pantalla `counts.html` | perm: `stock.conteo` | form: aj_cantidad, aj_comentario, aj_lot_id, aj_lote_nuevo, aj_motivo, aj_producto, base_id, codigo, lista, modo, observacion, por_producto … | HTML, redirect | BusinessError→flash | `app/views/almacen.py:222` |
| GET,POST | `/almacen/conteos/<int:cid>` | `alm.count_detail` | *(sin docstring)* función `count_detail`; pantalla `count_detail.html` | perm: `stock.conteo`, `conteo.validar` | URL: cid; form: cerrar, comentario, lote, producto | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/almacen.py:281` |
| GET | `/almacen/conteos/<int:cid>/excel` | `alm.count_excel` | V15: diferencias del conteo físico para que SAP registre el ajuste (recuento de inventario). | perm: `stock.conteo`, `stock.ver` | URL: cid | archivo · aborta 404 |  | `app/views/almacen.py:697` |
| GET | `/almacen/conteos/lotes` | `alm.count_lots` | V81: lotes de un producto en un almacén (para el ajuste de inventario), con su cantidad y ubicaciones. | perm: `stock.conteo` | query: almacen, producto | JSON |  | `app/views/almacen.py:266` |
| GET,POST | `/almacen/desembalajes` | `alm.unpackings` | Registro de lo que se desembala (PT que vuelve a proceso) con sus lotes de origen y el lote resultante. | perm: `desembalaje.registrar`, `desembalaje.ejecutar`, `calidad.liberar`, `stock.ver` | query: estado; form: d_cant, d_lot, detalle, motivo, ov, producto_destino, warehouse_destino | HTML, redirect | BusinessError→flash | `app/views/almacen.py:962` |
| GET,POST | `/almacen/desembalajes/<int:uid>` | `alm.unpacking_detail` | *(sin docstring)* función `unpacking_detail`; pantalla `v82_desembalaje.html` | perm: `desembalaje.registrar`, `desembalaje.ejecutar`, `calidad.liberar`, `stock.ver` | URL: uid; form: aprobar, comentario, empaque, kg, lote, merma, motivo, observacion; `accion`: anular, calidad, ejecutar | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/almacen.py:1015` |
| GET | `/almacen/desembalajes/lotes` | `alm.unpacking_lots` | Lotes de un PT en todos los almacenes, con lo que se puede desembalar y la sugerencia de granel o MP (receta). | perm: `desembalaje.registrar` | query: producto | JSON |  | `app/views/almacen.py:993` |
| GET | `/almacen/escaneo-prueba` | `alm.scan_practice` | V88: «quiero poder probar lo del celular escanear como RF». Página de práctica: se escanea con la cámara del | perm: `stock.ver`, `preparacion.registrar`, `picking.asignar`, `tareas.ejecutar`, `calidad.ver`, `produccion.ver` | — | HTML |  | `app/views/almacen.py:1082` |
| GET | `/almacen/escaneo-prueba/leer` | `alm.scan_practice_read` | Qué es el código leído (solo consulta, JSON). | perm: `stock.ver`, `preparacion.registrar`, `picking.asignar`, `tareas.ejecutar`, `calidad.ver`, `produccion.ver` | query: codigo | JSON |  | `app/views/almacen.py:1093` |
| GET,POST | `/almacen/fuera-horario` | `alm.out_of_hours` | V70: OV ingresadas fuera del horario: solicitud de Comercial, aprobación del Jefe de Operaciones, elevación a | perm: `ov.aprobar_fuera_horario`, `ov.decision_gg`, `ov.crear`, `ov.modificar`, `almacen.validar_ov_tardia`, `almacen.indicadores` | form: comentario, oid | HTML, redirect · aborta 400/404 | BusinessError→flash | `app/views/almacen.py:937` |
| GET | `/almacen/indicadores` | `alm.indicators` | V70: indicadores de pedidos y operación de Almacén (Líder, Asistente, Supervisor y Coordinador). | perm: `almacen.indicadores` | — | HTML |  | `app/views/almacen.py:874` |
| GET | `/almacen/ingresos` | `alm.entries` | Ingresos de producto a almacén (liquidaciones de PT recibidas o por recibir) con su estado y motivo de observación. | perm: `ingresos.ver` | query: estado | HTML |  | `app/views/almacen.py:618` |
| POST | `/almacen/lote/<int:lid>/clientes` | `alm.lot_customers` | V70: Calidad define que el lote solo se despache a ciertos clientes o que se bloquee para ciertos clientes. | perm: `lote.reglas_clientes` | URL: lid; form: cliente_id, modo, motivo | redirect · aborta 404 | BusinessError→flash | `app/views/almacen.py:110` |
| POST | `/almacen/lote/<int:lid>/estado` | `alm.lot_state` | *(sin docstring)* función `lot_state` | perm: `stock.cambiar_estado`, `calidad.liberar` | URL: lid; form: alcance, cantidad, estado, motivo, ubicacion | redirect · aborta 404 | BusinessError→flash | `app/views/almacen.py:95` |
| GET | `/almacen/lote/<int:lot_id>/etiqueta` | `alm.lot_label` | Etiqueta imprimible del lote con su código de barras (SKU/LOTE) para escanearla en el picking. | perm: `stock.ver`, `preparacion.registrar`, `calidad.ver` | URL: lot_id; query: copias | HTML, redirect · aborta 404 |  | `app/views/almacen.py:1040` |
| GET | `/almacen/lotes` | `alm.lot_review` | V21: lotes y sus variantes por puntos (cada nueva producción del mismo número), con las anomalías a corregir en SAP | perm: `stock.ver` | query: q, salida, tipo | HTML, archivo |  | `app/views/almacen.py:24` |
| GET,POST | `/almacen/pedidos-ultima-hora` | `alm.late_orders` | *(sin docstring)* función `late_orders`; pantalla `v66_ultima_hora.html` | perm: `almacen.validar_ov_tardia` | form: aprobar, comentario, oid | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/almacen.py:814` |
| GET | `/almacen/picking` | `alm.picking_schedule` | *(sin docstring)* función `picking_schedule`; pantalla `picking_schedule.html` | perm: `preparacion.registrar`, `picking.asignar`, `tareas.ejecutar` | query: almacen, cliente, desde, fecha, hasta, vista | HTML |  | `app/views/almacen.py:433` |
| GET,POST | `/almacen/picking/<int:tid>` | `alm.picking_task` | *(sin docstring)* función `picking_task`; pantalla `picking_task.html` | perm: `preparacion.registrar`, `picking.asignar`, `tareas.ejecutar` | URL: tid; form: comentario, grupo, line_id, lot_id, lote, modo, motivo, observacion, persona, reporta, reservation_id, user_id; archivos: foto; `accion`: agregar_lote, cambiar_lote, iniciar, registrar | HTML, redirect · aborta 400/403/404 | BusinessError→flash | `app/views/almacen.py:490` |
| GET | `/almacen/picking/<int:tid>/escanear` | `alm.picking_scan` | Picking con escaneo: la cámara del celular (o una pistola lectora) lee la etiqueta del lote; el módulo valida que | perm: `preparacion.registrar`, `picking.asignar`, `tareas.ejecutar` | URL: tid | HTML · aborta 403/404 |  | `app/views/almacen.py:1056` |
| GET,POST | `/almacen/picking/cliente/<int:cid>/<fecha>/<almacen>` | `alm.picking_customer` | V43: un solo picking para todas las OV de un cliente con el mismo despacho (fecha y almacén). | perm: `preparacion.registrar`, `picking.asignar`, `tareas.ejecutar` | URL: almacen, cid, fecha; form: comentario, lote, observacion, persona, producto, reporta; archivos: foto; `accion`: iniciar, registrar | HTML, redirect · aborta 400/403/404 | BusinessError→flash | `app/views/almacen.py:547` |
| GET | `/almacen/picking/formato` | `alm.picking_format` | Formato 'Seguimiento de control de despacho de producto terminado' generado por el sistema. | perm: `preparacion.registrar`, `picking.asignar`, `tareas.ejecutar` | query: almacen, fecha, tid | HTML · aborta 404 |  | `app/views/almacen.py:592` |
| POST | `/almacen/picking/preprogramar` | `alm.picking_preschedule` | V87: programa el picking de una OV lista que no lo tenía (p. ej. OV de entrega de una factura de reserva). | perm: `picking.asignar` | form: oid | redirect · aborta 404 | BusinessError→flash | `app/views/almacen.py:474` |
| GET,POST | `/almacen/reempaques` | `alm.repacks` | *(sin docstring)* función `repacks`; pantalla `repacks.html` | perm: `reempaque.ver` | form: lot_id, motivo, producto_destino, tipo; archivos: archivo; `accion`: ov | HTML, redirect | BusinessError→flash | `app/views/almacen.py:356` |
| GET,POST | `/almacen/reempaques/<int:rid>` | `alm.repack_detail` | *(sin docstring)* función `repack_detail`; pantalla `repack_detail.html` | perm: `reempaque.ver` | URL: rid; form: comentario, lote_resultante, resultado | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/almacen.py:407` |
| GET | `/almacen/rotacion-analisis` | `alm.rotation_analysis` | Cómo ha rotado una familia: venta mensual vs el año anterior, picos, presentaciones preferidas, clientes | perm: `stock.ver`, `rotacion.ver`, `tablero.empresa`, `demanda.ver` | — | HTML |  | `app/views/almacen.py:859` |
| GET | `/almacen/semaforo` | `alm.stock_light` | Semáforo de inventarios por familia y producto: lo ven todos los perfiles. | solo sesión (`login_required`) | — | HTML, archivo |  | `app/views/almacen.py:829` |
| GET | `/almacen/stock` | `alm.stock` | *(sin docstring)* función `stock`; pantalla `stock.html` | perm: `stock.ver` | query: almacen, estado, q | HTML |  | `app/views/almacen.py:65` |
| GET | `/almacen/traslados` | `alm.transfers` | *(sin docstring)* función `transfers`; pantalla `transfers.html` | perm: `traslados.ver` | — | HTML |  | `app/views/almacen.py:314` |
| GET | `/almacen/traslados/<int:tid>` | `alm.transfer_detail` | Formato de la (pre)solicitud de traslado para revisarla antes de decidir (observaciones al demo v0.6). | perm: `traslados.ver` | URL: tid | HTML · aborta 404 |  | `app/views/almacen.py:320` |
| POST | `/almacen/traslados/<int:tid>/<accion>` | `alm.transfer_action` | *(sin docstring)* función `transfer_action` | perm: `traslados.ver` | URL: accion, tid; form: llegada, observacion | redirect · aborta 404 | BusinessError→flash | `app/views/almacen.py:331` |

#### Blueprint `buy`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET,POST | `/abastecimiento/compras` | `buy.purchases` | *(sin docstring)* función `purchases`; pantalla `purchases.html` | perm: `compras.ver`, `compras.solicitar` | query: estado, todas; form: product_code | HTML, redirect | BusinessError→flash | `app/views/compras.py:16` |
| GET,POST | `/abastecimiento/compras/<int:pid>` | `buy.purchase_detail` | *(sin docstring)* función `purchase_detail`; pantalla `purchase_detail.html` | perm: `compras.ver`, `compras.solicitar` | URL: pid; form: centro_costo, comentario, cotizacion, detalle, diferencias, idx, lote, motivo, observaciones, plazo, proveedor, warehouse_code; archivos: archivo | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/compras.py:37` |
| GET,POST | `/abastecimiento/compras/precios-mercado` | `buy.market_visits` | Visitas del Coordinador de Compras (varias por semana) y reporte semanal como «VARIACIÓN PRECIOS SEMANALES». | perm: `compras.precios_mercado`, `compras.ver` | query: excel; form: fecha, lugar, observacion, v_obs, v_precio, v_prov, v_sku | HTML, redirect, archivo | BusinessError→flash | `app/views/compras.py:200` |
| GET,POST | `/abastecimiento/importaciones` | `buy.imports` | *(sin docstring)* función `imports`; pantalla `imports.html` | perm: `importaciones.ver` | form: contenedor, product_code, proveedor, referencia, tipo_contenedor, warehouse_code | HTML, redirect | BusinessError→flash | `app/views/compras.py:97` |
| GET,POST | `/abastecimiento/importaciones/<int:sid>` | `buy.import_detail` | *(sin docstring)* función `import_detail`; pantalla `import_detail.html` | perm: `importaciones.ver` | URL: sid; form: concepto, contenedor, diferencias, documento, lote, moneda, motivo, phase_id, tipo_contenedor, warehouse_code | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/compras.py:118` |
| GET,POST | `/abastecimiento/importaciones/costos` | `buy.import_costs` | Formato «CONTROL DE IMPORTACIONES» en el módulo: lo registran el Asistente y el Coordinador de Importaciones. | perm: `importaciones.costos`, `importaciones.ver` | form: id, unidad; archivos: archivo | HTML, redirect, archivo | BusinessError→flash | `app/views/compras.py:153` |
| GET,POST | `/abastecimiento/reposicion` | `buy.replenishment` | *(sin docstring)* función `replenishment`; pantalla `replenishment.html` | perm: `compras.ver`, `compras.solicitar` | — | HTML, redirect | BusinessError→flash | `app/views/compras.py:82` |

#### Blueprint `cal`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET | `/calidad/` | `cal.home` | *(sin docstring)* función `home`; pantalla `cal_home.html` | perm: `calidad.ver` | query: formato; form: parte | HTML |  | `app/views/calidad.py:19` |
| GET | `/calidad/abrir` | `cal.open_record` | Selector de formatos (lista desplegable): abre el formato elegido, opcionalmente con el lote. | perm: `calidad.registrar` | query: formato_sel, lot_id | redirect · aborta 404 |  | `app/views/calidad.py:73` |
| GET | `/calidad/bandeja` | `cal.inbox` | *(sin docstring)* función `inbox`; pantalla `cal_bandeja.html` | perm: `calidad.ver` | — | HTML |  | `app/views/calidad_v13.py:52` |
| GET,POST | `/calidad/certificados` | `cal.certificates` | *(sin docstring)* función `certificates`; pantalla `certificates.html` | perm: `calidad.ver` | form: tipo | HTML, redirect · aborta 403/404 | BusinessError→flash | `app/views/calidad.py:180` |
| GET,POST | `/calidad/certificados/<int:cid>` | `cal.certificate_detail` | *(sin docstring)* función `certificate_detail`; pantalla `certificate.html` | perm: `calidad.ver` | URL: cid; query: imprimir; form: extra_descripcion, extra_etiqueta, tipo | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/calidad.py:196` |
| GET,POST | `/calidad/consolidado` | `cal.consolidated` | *(sin docstring)* función `consolidated` | perm: `calidad.formatos_revisar` | query: formatos, solo_mp; archivos: archivo | redirect, archivo | BusinessError→flash | `app/views/calidad_v13.py:284` |
| GET,POST | `/calidad/especificaciones` | `cal.specifications` | Archivos del producto que están en la base de datos (ficha técnica, especificaciones y certificados). Calidad | perm: `calidad.ver` | form: carpeta, doc_id, reemplazar; archivos: archivos | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/calidad.py:347` |
| GET,POST | `/calidad/etiquetas` | `cal.labels` | Calidad registra la etiqueta que se pega en el despacho (marca de terceros) con su foto; Almacén la ve en el picking. | perm: `calidad.etiquetas`, `calidad.ver` | form: cliente, customer_id, eid, fecha_vencimiento, instrucciones, lote, marca, product_code; archivos: foto | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/calidad.py:323` |
| GET,POST | `/calidad/firma` | `cal.firma` | Imagen de la firma de los certificados: cada firmante autorizado (Jefatura y Supervisión de Calidad) carga la suya; | solo sesión (`login_required`) | query: u; archivos: archivo | redirect, archivo · aborta 403/404 |  | `app/views/calidad.py:249` |
| GET | `/calidad/formatos` | `cal.formats_hub` | V74: todos los formatos de Calidad en un solo lugar (higiene del personal incluida), con registrar y reporte, y | perm: `calidad.ver` | — | HTML |  | `app/views/calidad.py:421` |
| GET,POST | `/calidad/fumigacion/planificacion` | `cal.fumigation_plan` | V86: Calidad planifica las fumigaciones (producto, unidades, planta o almacén) para que Seguridad sepa quién y | perm: `fumigacion.aprobar`, `calidad.registrar`, `distribucion.seguridad` | form: empresa, hora, lugar, motivo, observacion, tipo, vid | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/calidad.py:442` |
| GET,POST | `/calidad/fumigacion/solicitudes` | `cal.fumigation_requests` | V27: solicitudes de fumigación (Calidad, Producción o Almacén), aprobación de Calidad e ingreso con checklist. | perm: `fumigacion.solicitar`, `fumigacion.aprobar`, `fumigacion.ingreso`, `calidad.ver` | query: estado; form: area, cantidad, comentario, id, lot_id, lugar, motivo, nota, observacion; `accion`: Almacén, Calidad, Producción, aprobar, fumigar, hay_espacio, ingreso, no_fumigar, rechazar, sin_espacio, solicitar | HTML, redirect · aborta 400/404 | BusinessError→flash | `app/views/calidad.py:281` |
| GET | `/calidad/fumigados` | `cal.fumigated` | V26: producto ya fumigado que sigue almacenado (máximo 20 días): seguimiento de Calidad y Almacén. | perm: `calidad.ver`, `stock.ver` | — | HTML |  | `app/views/calidad.py:273` |
| GET,POST | `/calidad/gestion` | `cal.management` | *(sin docstring)* función `management`; pantalla `cal_gestion.html` | perm: `calidad.ver` | query: tab; form: fecha, hora, observacion, tipo, warehouse_code | HTML, redirect · aborta 400 | BusinessError→flash | `app/views/calidad_v13.py:186` |
| GET | `/calidad/higiene-equipos` | `cal.equipment_hygiene` | *(sin docstring)* función `equipment_hygiene`; pantalla `cal_higiene_equipos.html` | perm: `calidad.registrar`, `calidad.ver` | — | HTML |  | `app/views/calidad_v13.py:323` |
| GET,POST | `/calidad/higiene-personal` | `cal.personal_hygiene` | *(sin docstring)* función `personal_hygiene`; pantalla `cal_higiene_personal.html` | perm: `calidad.registrar` | form: area, nombre, obs, observaciones | HTML, redirect | BusinessError→flash | `app/views/calidad_v13.py:307` |
| GET,POST | `/calidad/informes-recepcion` | `cal.reception_reports` | V74: informe de recepción de Calidad de las compras nacionales y de las importaciones (PDF o Excel). | perm: `calidad.ver`, `compras.ver`, `importaciones.ver`, `importaciones.calidad` | query: tab; form: id, nota, resultado, tipo; archivos: archivo | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/calidad.py:397` |
| GET,POST | `/calidad/inspeccion/<int:iid>` | `cal.inspection` | *(sin docstring)* función `inspection`; pantalla `cal_inspeccion.html` | perm: `calidad.ver`, `alertas.gestionar` | URL: iid; form: hora_inicio, n_hallazgos, puntaje, resultado | HTML, redirect · aborta 400/404 | BusinessError→flash | `app/views/calidad_v13.py:221` |
| GET,POST | `/calidad/linea` | `cal.line` | *(sin docstring)* función `line`; pantalla `cal_linea.html` | perm: `calidad.ver`, `produccion.liquidar` | form: decision, descripcion, fase, grano_bueno, grano_danado, linea, motivo, n, nota, observacion, pallet, pallet_detalle …; `accion`: control_calidad, editar_control, fase, ficha_granos, merma, observar, reproceso | HTML, redirect · aborta 400/404 | BusinessError→flash | `app/views/calidad_v13.py:113` |
| GET,POST | `/calidad/lote/<int:lid>/fechas` | `cal.production_dates` | *(sin docstring)* función `production_dates`; pantalla `cal_lote_fechas.html` | perm: `calidad.ver`, `stock.cambiar_estado`, `produccion.liquidar` | URL: lid; form: estado, f_cantidad, f_estado, f_fecha, f_nota, fecha, nota | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/calidad_v13.py:96` |
| POST | `/calidad/lote/<int:lid>/fumigacion` | `cal.fumigation` | *(sin docstring)* función `fumigation` | perm: `calidad.ver` | URL: lid | redirect · aborta 404 | BusinessError→flash | `app/views/calidad.py:66` |
| POST | `/calidad/lote/<int:lid>/fumigar` | `cal.fumigate` | *(sin docstring)* función `fumigate` | perm: `calidad.registrar`, `calidad.liberar` | URL: lid | redirect · aborta 404 | BusinessError→flash | `app/views/calidad_v13.py:69` |
| POST | `/calidad/lote/<int:lid>/liberar` | `cal.release` | *(sin docstring)* función `release` | perm: `calidad.liberar` | URL: lid; form: decision, estado_rechazo, motivo | redirect · aborta 404 | BusinessError→flash | `app/views/calidad.py:85` |
| POST | `/calidad/lote/<int:lid>/observar` | `cal.observe` | *(sin docstring)* función `observe` | perm: `calidad.registrar`, `calidad.liberar` | URL: lid; form: categoria, detalle | redirect · aborta 404 | BusinessError→flash | `app/views/calidad_v13.py:61` |
| POST | `/calidad/lote/<int:lid>/revision` | `cal.review_request` | *(sin docstring)* función `review_request` | perm: `calidad.revision_solicitar`, `stock.cambiar_estado` | URL: lid; form: motivo, tipo | redirect · aborta 404 | BusinessError→flash | `app/views/calidad_v13.py:78` |
| GET | `/calidad/material` | `cal.materials` | *(sin docstring)* función `materials`; pantalla `cal_material.html` | perm: `calidad.ver`, `produccion.ver` | query: dias | HTML |  | `app/views/calidad_v13.py:177` |
| POST | `/calidad/muestra/<int:pid>` | `cal.sample` | *(sin docstring)* función `sample` | perm: `calidad.evaluar_muestra` | URL: pid; form: decision, observacion | redirect · aborta 404 | BusinessError→flash | `app/views/calidad.py:95` |
| GET,POST | `/calidad/referencias` | `cal.references` | V74: tabla de referencias de los certificados por tipo de producto (la mantiene Calidad). | perm: `calidad.ver` | form: referencia, tipo | HTML, redirect | BusinessError→flash | `app/views/calidad.py:385` |
| GET | `/calidad/registro/<int:rid>` | `cal.record_detail` | *(sin docstring)* función `record_detail`; pantalla `cal_record.html` | perm: `calidad.ver`, `distribucion.seguridad` | URL: rid | HTML, redirect · aborta 404 |  | `app/views/calidad.py:165` |
| POST | `/calidad/registro/<int:rid>/corregir` | `cal.record_edit` | V103: la Jefatura y la Supervisión de Calidad corrigen lo que registró el Asistente (con historial). | perm: `calidad.editar_registros` | URL: rid | redirect · aborta 404 | BusinessError→flash | `app/views/calidad.py:155` |
| GET,POST | `/calidad/registro/nuevo/<formato>` | `cal.new_record` | *(sin docstring)* función `new_record`; pantalla `cal_form.html` | perm: `calidad.registrar`, `distribucion.seguridad`, `produccion.lote_nuevo` | URL: formato; query: lot_id, product_code, referencia_id, referencia_tipo; form: lot_id, lote, observaciones, product_code, referencia_id, referencia_tipo, resultado; archivos: adjuntos | HTML, redirect · aborta 403/404 | BusinessError→flash | `app/views/calidad.py:103` |
| GET | `/calidad/reporte` | `cal.records_report` | *(sin docstring)* función `records_report`; pantalla `cal_reporte.html` | perm: `calidad.formatos_revisar` | — | HTML, archivo |  | `app/views/calidad_v13.py:330` |
| POST | `/calidad/revision/<int:rid>` | `cal.review_resolve` | *(sin docstring)* función `review_resolve` | perm: `calidad.liberar` | URL: rid; form: comentario, resultado | redirect · aborta 404 | BusinessError→flash | `app/views/calidad_v13.py:86` |
| GET,POST | `/calidad/verificacion/<formato>` | `cal.checklist_format` | *(sin docstring)* función `checklist_format`; pantalla `cal_verificacion.html` | perm: `calidad.registrar`, `calidad.formatos_configurar` | URL: formato; form: puntos | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/calidad_v13.py:262` |
| GET,POST | `/calidad/visita/<int:vid>` | `cal.visit` | *(sin docstring)* función `visit`; pantalla `cal_visita.html` | perm: `calidad.ver`, `stock.cambiar_estado`, `stock.autorizar_carga`, `alertas.gestionar` | URL: vid; form: confirmar, fecha, hora, motivo, observacion | HTML, redirect · aborta 400/404 | BusinessError→flash | `app/views/calidad_v13.py:241` |

#### Blueprint `chat`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET,POST | `/chat/` | `chat.home` | *(sin docstring)* función `home`; pantalla `chat.html` | perm: `chat.usar` | query: ref_titulo, ref_url; form: para_id, ref_titulo, ref_url, texto; archivos: foto | HTML, redirect | BusinessError→flash | `app/views/chat.py:11` |
| GET | `/chat/no-leidos` | `chat.unread` | *(sin docstring)* función `unread` | perm: `chat.usar` | — | JSON |  | `app/views/chat.py:31` |

#### Blueprint `com`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET | `/ov/` | `com.orders` | *(sin docstring)* función `orders`; pantalla `ov_list.html` | perm: `ov.ver` | query: almacen, estado, estado_stock, mias, orden, vista | HTML |  | `app/views/comercial.py:52` |
| GET | `/ov/<int:oid>` | `com.order_detail` | *(sin docstring)* función `order_detail`; pantalla `ov_detail.html` | perm: `ov.ver` | URL: oid | HTML · aborta 404 |  | `app/views/comercial.py:256` |
| POST | `/ov/<int:oid>/accion/<accion>` | `com.order_action` | *(sin docstring)* función `order_action` | perm: `ov.ver` | URL: accion, oid; form: aprobar, causal, cerrar, comentario, comentarios, cumple, destino, documento, hora_cita, justificacion, line_id, lot_id …; archivos: archivo | redirect · aborta 403/404 | BusinessError→flash | `app/views/comercial.py:434` |
| GET | `/ov/<int:oid>/expediente` | `com.order_file` | Expediente de la OV (obs. demo v0.7, Coordinador de Distribución): OV, certificados, guía y factura juntos. | perm: `ov.ver` | URL: oid | HTML · aborta 404 |  | `app/views/comercial.py:347` |
| GET | `/ov/<int:oid>/imprimir` | `com.order_print` | Formato de OV con los logos de Corporación Productiva, Cantaclaro y Cosecha Andina (foto del 13-oct). | perm: `ov.ver` | URL: oid | HTML · aborta 404 |  | `app/views/comercial.py:425` |
| GET,POST | `/ov/<int:oid>/opciones` | `com.order_options` | Opciones para atender la OV: información completa de la OV, todas las rutas evaluadas, la recomendación del | perm: `ov.opciones` | URL: oid; form: comentario, id, motivo, producto, tipo, user_id | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/comercial.py:317` |
| GET | `/ov/api/precio` | `com.price_check_api` | V7: aviso en vivo de precio bajo el precio base, solo para quien registra la OV. | perm: `ov.crear`, `ov.regularizar` | query: canal, cantidad, cliente, precio, producto, um | JSON |  | `app/views/comercial.py:105` |
| GET,POST | `/ov/carga-plantilla` | `com.bulk_upload` | Plantilla homologada (Excel o CSV) para registrar varias OV de una vez; cada OV se valida antes de ir a SAP. | perm: `ov.crear` | query: descargar; archivos: archivo | HTML, redirect, archivo | BusinessError→flash | `app/views/comercial.py:1005` |
| GET,POST | `/ov/carga-sap` | `com.sap_excel_upload` | V8: OV desde las exportaciones de SAP: lista de pedidos (cabeceras) y detalle de cada OV. | perm: `ov.importar` | form: numero; archivos: archivos | HTML, redirect | BusinessError→flash | `app/views/comercial.py:126` |
| GET,POST | `/ov/catalogo` | `com.catalog` | *(sin docstring)* función `catalog`; pantalla `catalog.html` | perm: `catalogo.ver`, `catalogo.fotos` | query: canal, con_foto, destacado, q, tipo; form: product_code; archivos: fotos | HTML, redirect · aborta 403 | BusinessError→flash | `app/views/comercial_mb2.py:264` |
| GET,POST | `/ov/catalogo/<code>` | `com.catalog_item` | V7: carpeta del producto (ficha técnica, fotos, certificados, recetas, estrategias) y producto del mes. | perm: `catalogo.ver`, `catalogo.fotos` | URL: code; form: carpeta, destacado, doc_id, nombre, nota; archivos: archivos, foto; `accion`: destacado, documento, foto, retirar | HTML, redirect · aborta 400/404 | BusinessError→flash | `app/views/comercial_mb2.py:329` |
| GET | `/ov/certificado/<int:cid>` | `com.view_certificate` | V73: el certificado de calidad aprobado de la OV, en modo lectura e impresión, para quienes validan la carga | perm: `ov.ver`, `expedientes.ver`, `distribucion.ver`, `facturacion.cargar`, `guias.estado`, `ov.reservas_ver`, `distribucion.carga`, `distribucion.entrega`, `distribucion.seguridad`, `distribucion.visto_bueno_salida`, `distribucion.visto_bueno_calidad`, `calidad.ver`, `picking.asignar`, `tareas.ejecutar`, `finanzas.ver` | URL: cid | HTML · aborta 404 |  | `app/views/comercial.py:1152` |
| GET,POST | `/ov/clientes` | `com.customer_list` | *(sin docstring)* función `customer_list`; pantalla `customer_list.html` | perm: `clientes.ver` | query: nuevo | HTML, redirect | BusinessError→flash | `app/views/comercial.py:700` |
| GET,POST | `/ov/clientes/<int:cid>` | `com.customer_card` | *(sin docstring)* función `customer_card`; pantalla `customer_card.html` | perm: `clientes.ver` | URL: cid; form: comentario, descripcion, estado, monto, monto_pagado, ov, pen_modo, pen_nombre, pen_tipo, pen_valor, pid, site_id …; archivos: contrato; `accion`: condicion, condicion_resolver, convertir, lugar, nota_deuda, pago, pago_confirmar, penalidad, penalidad_registrar, penalidad_resolver | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/comercial.py:721` |
| GET,POST | `/ov/configuracion` | `com.commercial_config` | *(sin docstring)* función `commercial_config`; pantalla `commercial_config.html` | perm: `comercial.configurar`, `margen.ver` | query: mes; form: alcance, clave, concepto, customer_id, gtin, id, ir_pct, kg, mes, monto, product_code, soles; archivos: archivo; `accion`: gs1, gtin, gtin_asignar, gtin_baja, incentivo, inversion, objetivo, tasas | HTML, redirect · aborta 400/403 | BusinessError→flash | `app/views/comercial_mb2.py:127` |
| GET,POST | `/ov/costos` | `com.costs` | *(sin docstring)* función `costs`; pantalla `costs.html` | perm: `costos.ver` | query: dias, producto, tipo; form: fuente, mercado, producto, tipo_precio, url, variedad | HTML, redirect | BusinessError→flash | `app/views/comercial.py:667` |
| GET | `/ov/cotizacion/<int:qid>` | `com.quote_print` | *(sin docstring)* función `quote_print`; pantalla `quote_print.html` | perm: `oportunidades.registrar`, `oportunidades.ver_todas` | URL: qid; query: formato | HTML, archivo · aborta 404 |  | `app/views/comercial_mb2.py:85` |
| GET,POST | `/ov/cotizaciones` | `com.quotes` | V7: cotizaciones del módulo y de SAP en una sola lista; traer de SAP, imprimir/descargar y (si está autorizado) | perm: `oportunidades.registrar`, `oportunidades.ver_todas` | query: origen; form: id; `accion`: enviar_sap, traer_sap | HTML, redirect · aborta 400/404 | BusinessError→flash | `app/views/comercial_mb2.py:99` |
| GET | `/ov/estado` | `com.order_status` | V27: Estado de OV: etapa de cada OV con indicadores (mismo estilo que «OV abiertas vs guías de SAP»). | perm: `ov.ver` | — | HTML |  | `app/views/comercial.py:963` |
| GET | `/ov/factura-sap` | `com.sap_invoice` | V70: ver e imprimir (o PDF) una factura de SAP por su número. | perm: `ov.ver`, `expedientes.ver`, `distribucion.ver`, `facturacion.cargar`, `guias.estado`, `ov.reservas_ver`, `distribucion.carga`, `distribucion.entrega`, `distribucion.seguridad`, `distribucion.visto_bueno_salida`, `distribucion.visto_bueno_calidad`, `calidad.ver`, `picking.asignar`, `tareas.ejecutar`, `finanzas.ver` | query: doc, formato, sap | HTML, archivo · aborta 404 |  | `app/views/comercial.py:1114` |
| GET | `/ov/guia-sap` | `com.sap_guide` | V70: ver e imprimir (o descargar en PDF) una guía de remisión de SAP con sus productos, cantidades y lotes. | perm: `ov.ver`, `expedientes.ver`, `distribucion.ver`, `facturacion.cargar`, `guias.estado`, `ov.reservas_ver`, `distribucion.carga`, `distribucion.entrega`, `distribucion.seguridad`, `distribucion.visto_bueno_salida`, `distribucion.visto_bueno_calidad`, `calidad.ver`, `picking.asignar`, `tareas.ejecutar`, `finanzas.ver` | query: doc, formato, sap | HTML, archivo · aborta 404 |  | `app/views/comercial.py:1087` |
| GET | `/ov/guia-sap/<int:docentry>` | `com.sap_guide` | V70: ver e imprimir (o descargar en PDF) una guía de remisión de SAP con sus productos, cantidades y lotes. | perm: `ov.ver`, `expedientes.ver`, `distribucion.ver`, `facturacion.cargar`, `guias.estado`, `ov.reservas_ver`, `distribucion.carga`, `distribucion.entrega`, `distribucion.seguridad`, `distribucion.visto_bueno_salida`, `distribucion.visto_bueno_calidad`, `calidad.ver`, `picking.asignar`, `tareas.ejecutar`, `finanzas.ver` | URL: docentry; query: doc, formato, sap | HTML, archivo · aborta 404 |  | `app/views/comercial.py:1087` |
| GET | `/ov/imprimir-documentos` | `com.print_documents` | V70: imprime juntas (o en un solo PDF) las guías y facturas de SAP que el usuario eligió en el expediente. | perm: `ov.ver`, `expedientes.ver`, `distribucion.ver`, `facturacion.cargar`, `guias.estado`, `ov.reservas_ver`, `distribucion.carga`, `distribucion.entrega`, `distribucion.seguridad`, `distribucion.visto_bueno_salida`, `distribucion.visto_bueno_calidad`, `calidad.ver`, `picking.asignar`, `tareas.ejecutar`, `finanzas.ver` | query: f, formato, g, sap | HTML, archivo · aborta 404 |  | `app/views/comercial.py:1132` |
| GET | `/ov/incentivos` | `com.incentives` | *(sin docstring)* función `incentives`; pantalla `incentives.html` | perm: `incentivos.ver` | query: mes | HTML |  | `app/views/comercial_mb2.py:257` |
| GET,POST | `/ov/maestro-skus` | `com.sku_master` | V86: maestro de SKUs por cliente: cargarlo (Excel) y descargar el diccionario de un cliente para la IA. | perm: `ov.crear` | query: ruc; archivos: archivo | redirect, archivo | BusinessError→flash | `app/views/comercial.py:1049` |
| GET | `/ov/margen` | `com.margin_report` | *(sin docstring)* función `margin_report`; pantalla `margin.html` | perm: `margen.ver` | — | HTML |  | `app/views/comercial_mb2.py:184` |
| GET | `/ov/mercado/analisis` | `com.market_analysis` | *(sin docstring)* función `market_analysis`; pantalla `market_analysis.html` | perm: `costos.ver` | query: dias | HTML |  | `app/views/comercial.py:950` |
| GET,POST | `/ov/mercado/aprobar` | `com.market_approve` | *(sin docstring)* función `market_approve`; pantalla `market_approve.html` | perm: `mercado.aprobar` | form: decision, ids | HTML, redirect | BusinessError→flash | `app/views/comercial_mb2.py:371` |
| GET,POST | `/ov/mercado/informe` | `com.market_report` | Importa un informe (Excel o PDF) y extrae los precios de productos compatibles para revisión. | perm: `costos.cargar` | form: fila; archivos: archivo | HTML, redirect | BusinessError→flash | `app/views/comercial.py:851` |
| POST | `/ov/mercado/registrar` | `com.market_add` | *(sin docstring)* función `market_add` | perm: `costos.cargar`, `compras.gestionar`, `importaciones.gestionar` | form: categoria, competidor, fuente, mercado, presentacion, product_code, producto, tipo_precio, variedad, volver | redirect | BusinessError→flash | `app/views/comercial.py:836` |
| GET,POST | `/ov/mercado/sustitutos` | `com.market_substitutes` | Productos sustitutos: alta individual o por Excel (decisión del usuario, 15-oct-2026). | perm: `costos.ver`, `mercado.sustitutos` | form: observacion, producto_base, sid, sustituto; archivos: archivo; `accion`: desactivar, excel | HTML, redirect · aborta 403 | BusinessError→flash | `app/views/comercial.py:904` |
| GET,POST | `/ov/nueva` | `com.order_new` | *(sin docstring)* función `order_new`; pantalla `ov_new.html` | perm: `ov.crear` | form: canal_precio, comentarios, customer_id, direccion, distrito, hora_cita, lugar_otro, modalidad_entrega, oc_numero, provincia, requiere_estiba, site_id …; archivos: oc_archivo | HTML, redirect | BusinessError→flash | `app/views/comercial.py:185` |
| GET,POST | `/ov/objetivos` | `com.targets` | *(sin docstring)* función `targets`; pantalla `targets.html` | perm: `objetivos.ver`, `objetivos.registrar` | query: mes; form: alcance, clave, kg, mes, nuevos_clientes, nuevos_sku, soles | HTML, redirect | BusinessError→flash | `app/views/comercial_mb2.py:220` |
| GET,POST | `/ov/oportunidades` | `com.opportunities` | *(sin docstring)* función `opportunities`; pantalla `opportunities.html` | perm: `oportunidades.registrar`, `oportunidades.ver_todas` | form: customer_id, fecha, gasto, proxima, resultado, tipo | HTML, redirect | BusinessError→flash | `app/views/comercial_mb2.py:32` |
| GET,POST | `/ov/oportunidades/<int:oid>` | `com.opportunity_detail` | *(sin docstring)* función `opportunity_detail`; pantalla `opportunity_detail.html` | perm: `oportunidades.registrar`, `oportunidades.ver_todas` | URL: oid; form: cantidad, estado, fecha, gasto, id, motivo, observacion, precio, product_code, proxima, resultado, tipo …; `accion`: accion, cotizacion, cotizacion_estado, estado | HTML, redirect · aborta 403/404 | BusinessError→flash | `app/views/comercial_mb2.py:55` |
| GET,POST | `/ov/precios` | `com.prices` | *(sin docstring)* función `prices`; pantalla `prices.html` | perm: `precios.ver`, `precios.editar` | query: canal, costo, lista, q, sku; form: canal, lista, motivo, sku; `accion`: GENERAL | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/comercial.py:608` |
| GET | `/ov/preparacion` | `com.preparation` | *(sin docstring)* función `preparation`; pantalla `prep_list.html` | perm: `preparacion.registrar`, `ov.ver` | — | HTML |  | `app/views/comercial.py:549` |
| GET,POST | `/ov/preparacion/<int:oid>` | `com.picking` | *(sin docstring)* función `picking`; pantalla `prep_detail.html` | perm: `preparacion.registrar`, `ov.ver` | URL: oid; query: ver; form: cantidad, line_id, lot_id, lote, reservation_id; `accion`: cambiar_lote, validar_plan | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/comercial.py:575` |
| POST | `/ov/preparacion/factura-reserva` | `com.reserve_invoice_to_order` | V87: la factura de reserva aprobada para la preprogramación pasa a OV de entrega (preparación y picking). | perm: `preparacion.registrar`, `picking.asignar`, `facturas_reserva.aprobar` | form: factura | redirect | BusinessError→flash | `app/views/comercial.py:563` |
| GET,POST | `/ov/regularizacion` | `com.regularization` | Regularización de OV: pedidos de fechas PASADAS que no se registraron a tiempo. Si la mercadería ya salió se | perm: `ov.regularizar`, `distribucion.documentos` | form: canal_precio, comentario, comentarios, customer_id, hora_cita, motivo, oid, sal_line, sal_lot, sal_qty, vendedor_id; archivos: guia_archivo | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/comercial.py:361` |
| POST | `/ov/solicitud/<int:rid>/<decision>` | `com.change_request` | *(sin docstring)* función `change_request` | perm: `ov.autorizar_modificacion` | URL: decision, rid; form: comentario | redirect · aborta 404 | BusinessError→flash | `app/views/comercial.py:540` |
| GET,POST | `/ov/vendedores-sap` | `com.sap_sellers` | Cada usuario comercial ve y gestiona sus OV y, además, las que en SAP salen a nombre de los vendedores de SAP que | perm: `usuarios.administrar`, `comercial.configurar` | form: otros, user_id, vendedores | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/comercial.py:981` |

#### Blueprint `dist`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET,POST | `/distribucion/` | `dist.routes` | *(sin docstring)* función `routes`; pantalla `routes.html` | perm: `distribucion.ver`, `distribucion.visto_bueno_calidad` | — | HTML, redirect | BusinessError→flash | `app/views/distribucion.py:20` |
| GET,POST | `/distribucion/checklist-diario` | `dist.daily_checklist` | El conductor inspecciona cada vehículo que maneja al comienzo y al final del día (fotos de adelante y de atrás). | perm: `distribucion.checklist`, `distribucion.checklist_validar`, `checklist.ver` | query: momento, vehiculo; form: aprobar, cid, km, marcas, momento, nota, observaciones, vehicle_id; archivos: foto_adelante, foto_atras, fotos_otras | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/distribucion_v12.py:366` |
| GET | `/distribucion/checklists` | `dist.checklists` | V18: todos los checklists vehiculares (Distribución, Jefe de Logística, Jefatura de Operaciones). | perm: `checklist.ver`, `distribucion.checklist_validar` | query: conductor, estado, salida, vehiculo | HTML, archivo |  | `app/views/distribucion_v12.py:28` |
| GET | `/distribucion/demoras-clientes` | `dist.customer_delays` | V73: cuánto se espera y cuánto dura la atención en cada cliente (para reducir unidades de terceros). | perm: `distribucion.ver`, `distribucion.programar` | — | HTML |  | `app/views/distribucion.py:768` |
| GET,POST | `/distribucion/flota` | `dist.fleet` | *(sin docstring)* función `fleet`; pantalla `fleet.html` | perm: `distribucion.flota` | query: baja; form: anio, conductor_habitual_id, desactivar_usuario, descripcion, desvincular, disponible, externo, id, km_actual, licencia, motivo, propio …; archivos: archivo, foto_dni | HTML, redirect | BusinessError→flash | `app/views/distribucion.py:509` |
| GET | `/distribucion/flota/seguimiento` | `dist.fleet_tracking` | *(sin docstring)* función `fleet_tracking`; pantalla `fleet_tracking.html` | perm: `flota.ver`, `distribucion.flota` | — | HTML |  | `app/views/distribucion.py:597` |
| GET,POST | `/distribucion/flota/vehiculo/<int:vid>` | `dist.vehicle_detail` | *(sin docstring)* función `vehicle_detail`; pantalla `vehicle_detail.html` | perm: `flota.ver`, `distribucion.flota`, `mantenimiento.factura` | URL: vid; query: fecha; form: descripcion, estado, hora, numero, observacion, tipo; archivos: archivo | HTML, redirect · aborta 400/404 | BusinessError→flash | `app/views/distribucion.py:605` |
| GET,POST | `/distribucion/guias` | `dist.guides` | El Auxiliar de Despacho consulta las guías de remisión y reporta su estado. | perm: `guias.estado` | query: q; form: estado, fecha, nota, stop_id | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/distribucion.py:644` |
| GET,POST | `/distribucion/incidencias` | `dist.incidents` | *(sin docstring)* función `incidents`; pantalla `incidents.html` | perm: `distribucion.ver` | query: fecha; form: descripcion, entrega, ov, tipo | HTML, redirect | BusinessError→flash | `app/views/distribucion.py:478` |
| GET,POST | `/distribucion/incidencias/<int:iid>` | `dist.incident_detail` | *(sin docstring)* función `incident_detail`; pantalla `incident_detail.html` | perm: `distribucion.ver`, `stock.cambiar_estado`, `finanzas.gestionar`, `distribucion.incidencia_editar`, `calidad.ver` | URL: iid; form: cantidad, conforme, motivo, numero, observacion, procede, producto; `accion`: almacen, editar, finanzas, paso2, solicitud | HTML, redirect · aborta 400/404 | BusinessError→flash | `app/views/distribucion_v12.py:113` |
| POST | `/distribucion/mantenimiento/<tipo>/<int:mid>` | `dist.maintenance_docs` | *(sin docstring)* función `maintenance_docs` | perm: `mantenimiento.flota`, `distribucion.flota`, `mantenimiento.factura` | URL: mid, tipo; form: detalle, dias_fuera, motivo, numero, taller, tipo_doc | redirect · aborta 404 | BusinessError→flash | `app/views/distribucion_v12.py:351` |
| GET,POST | `/distribucion/mi-ruta` | `dist.my_route` | Pantalla simple, para el celular, del chofer y del auxiliar de distribución: validar la carga guía por guía, salir, | perm: `distribucion.conformidad`, `distribucion.visto_bueno_salida`, `distribucion.carga`, `distribucion.programar` | form: comprobante, desc, lugar, mal_paletizado, monto, nota, obs_calidad, observacion, oid, ref, rid, stop_id …; archivos: archivo, foto, fotos, guia_fotos; `accion`: atencion, checklist, correo_cita, descarga_fin, gasto, guia_firmada, impedimento, libre_entrega, libre_llegada, llegada, salida, zona_limpia | HTML, redirect · aborta 400/404 | BusinessError→flash | `app/views/distribucion.py:683` |
| GET | `/distribucion/mi-ruta/practica` | `dist.my_route_practice` | V79: ruta de práctica para capacitar a choferes y auxiliares: ficticia, no guarda nada ni avisa a nadie. | perm: `distribucion.conformidad`, `distribucion.visto_bueno_salida`, `distribucion.carga`, `distribucion.programar` | — | HTML |  | `app/views/distribucion.py:759` |
| GET,POST | `/distribucion/mis-entregas` | `dist.my_deliveries` | Vista simple del chofer: sus paradas en tarjetas, «Llegué» y la conformidad digital (sin reportes manuales). | perm: `distribucion.conformidad` | form: descripcion, km, severidad, stop_id, vehicle_id; archivos: foto | HTML, redirect · aborta 403/404 | BusinessError→flash | `app/views/distribucion.py:336` |
| GET,POST | `/distribucion/preguia/<int:oid>` | `dist.preguia_detail` | V18: revisión de la pre-guía como el precertificado de Calidad: todos los campos a la vista y editables; al | perm: `distribucion.ver`, `distribucion.guia_modificar` | URL: oid; query: imprimir; form: campo, idx, motivo, observacion, valor; `accion`: aprobar, lapiz, observar | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/distribucion_v12.py:173` |
| GET,POST | `/distribucion/preguias` | `dist.preguias` | *(sin docstring)* función `preguias`; pantalla `preguias.html` | perm: `distribucion.ver`, `distribucion.guia_modificar` | form: aprobar, motivo, observacion, oid | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/distribucion_v12.py:145` |
| GET,POST | `/distribucion/presupuesto` | `dist.presupuesto` | *(sin docstring)* función `presupuesto`; pantalla `presupuesto.html` | perm: `presupuesto.ver`, `presupuesto.registrar`, `presupuesto.aprobar` | query: anio; form: aprobar, comentario, lid, mes; archivos: archivo; `accion`: decidir, enviar, excel, partida, real | HTML, redirect · aborta 400/404 | BusinessError→flash | `app/views/distribucion_v12.py:308` |
| GET,POST | `/distribucion/programacion-excel` | `dist.routes_excel` | V80: el Coordinador de Distribución sube su programación de rutas en Excel (con chofer y auxiliares). | perm: `distribucion.programar` | query: descargar; form: archivo, nombre; archivos: archivo; `accion`: aplicar | HTML, JSON, archivo | BusinessError→flash | `app/views/distribucion.py:45` |
| GET,POST | `/distribucion/rastreo` | `dist.tracking` | Rastreo de unidades en movimiento (GEOSATELITAL). | perm: `distribucion.rastreo` | form: geosat_link, horas, vehicle_id | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/distribucion.py:365` |
| GET | `/distribucion/recorridos` | `dist.routes_by_vehicle` | V70: recorrido punto a punto de cada vehículo en el día (central → clientes → retorno → nueva carga…). | perm: `distribucion.ver`, `distribucion.programar` | — | HTML |  | `app/views/distribucion.py:674` |
| GET,POST | `/distribucion/ruta/<int:rid>` | `dist.route_detail` | *(sin docstring)* función `route_detail`; pantalla `route_detail.html` | perm: `distribucion.ver`, `distribucion.carga`, `distribucion.visto_bueno_calidad`, `distribucion.ruta_editar` | URL: rid; form: auxiliar_id, comentario, descripcion, detalle, driver_id, etapa, evento, guia_numero, hora, hora_salida_prog, motivo, nota …; archivos: archivo, foto; `accion`: ajustar, aprobar_discrepancia, aprobar_guia, chofer_carga, confirmar, costos, entrega, externo_no, externo_ok, factura, foto, guia, hora_seguridad, incidencia … | HTML, redirect · aborta 403/404 | BusinessError→flash | `app/views/distribucion.py:126` |
| GET,POST | `/distribucion/ruta/<int:rid>/checklist` | `dist.checklist` | *(sin docstring)* función `checklist`; pantalla `checklist.html` | perm: `distribucion.ver`, `distribucion.checklist`, `distribucion.checklist_validar`, `checklist.ver` | URL: rid; form: aprobar, cid, km, marcas, momento, nota, observaciones | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/distribucion_v12.py:71` |
| GET | `/distribucion/ruta/<int:rid>/folio` | `dist.folio` | Pre-guía / guía del sistema y folio de documentos por pedido (imprimible). | perm: `distribucion.ver`, `distribucion.carga`, `distribucion.visto_bueno_salida`, `distribucion.seguridad`, `distribucion.visto_bueno_calidad`, `calidad.ver`, `picking.asignar`, `tareas.ejecutar` | URL: rid; query: ov, tipo | HTML · aborta 404 |  | `app/views/distribucion.py:381` |
| GET | `/distribucion/ruta/<int:rid>/incidencias` | `dist.route_incident_report` | Informe de incidencias de la ruta con sus evidencias y el motivo de cada llegada tarde (imprimible como PDF) y la | perm: `distribucion.ver`, `distribucion.carga`, `distribucion.seguridad`, `ov.ver` | URL: rid; query: formato | HTML, archivo · aborta 404 |  | `app/views/distribucion.py:777` |
| POST | `/distribucion/ruta/<int:rid>/puntos` | `dist.route_points` | V99: peso de un cliente de la ruta, cancelar la visita a un cliente (alerta al chofer) o eliminar la ruta. | perm: `distribucion.programar`, `distribucion.ruta_editar`, `distribucion.ruta_eliminar` | URL: rid; form: desc, kg, motivo, ref, tipo, volver; `accion`: cancelar, eliminar, peso | redirect · aborta 400/404 | BusinessError→flash | `app/views/distribucion.py:100` |
| GET,POST | `/distribucion/seguridad/hoy` | `dist.security_today` | V79: panel del día de Seguridad: checklists vehiculares para contrastar, unidades programadas para hoy, | perm: `distribucion.seguridad`, `seguridad.llegadas`, `distribucion.checklist_validar` | query: fecha; form: ancla, chofer, cid, estado_obs, estado_ok, hora, id, incidente, km, nota, observacion, personas …; archivos: fotos | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/distribucion.py:407` |
| GET,POST | `/distribucion/seguridad/llegadas` | `dist.arrivals` | Seguridad: cuadro de llegadas de compras nacionales e importaciones (obs. demo v0.7). | perm: `seguridad.llegadas` | query: dias; form: chofer, conforme, hora, id, motivo, placa, tipo; archivos: foto | HTML, redirect | BusinessError→flash | `app/views/distribucion.py:460` |
| GET,POST | `/distribucion/terceros` | `dist.terceros` | *(sin docstring)* función `terceros`; pantalla `terceros.html` | perm: `terceros.ver`, `terceros.registrar`, `terceros.aprobar`, `terceros.finanzas`, `terceros.oc` | query: mes, salida; form: descripcion, destino, id, motivo, origen, precio, proveedor, servicio_id, tipo, tipo_vehiculo, vigente | HTML, redirect, archivo · aborta 400 | BusinessError→flash | `app/views/distribucion_v12.py:238` |
| GET,POST | `/distribucion/terceros/<int:tid>` | `dist.tercero` | *(sin docstring)* función `tercero`; pantalla `tercero_detail.html` | perm: `terceros.ver`, `terceros.registrar`, `terceros.aprobar`, `terceros.finanzas`, `terceros.oc` | URL: tid; form: aprobar, comentario, correcta, guia_numero, monto, n, observacion, oc_numero; `accion`: aprobar, factura, guia, oc, pagar, programar, validar, validar_guia | HTML, redirect · aborta 400/404 | BusinessError→flash | `app/views/distribucion_v12.py:274` |

#### Blueprint `fac`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET,POST | `/facturacion/` | `fac.prefacturas` | *(sin docstring)* función `prefacturas`; pantalla `v56_prefacturas.html` | perm: `facturacion.cargar`, `finanzas.ver` | query: ver; archivos: archivos | HTML, redirect · aborta 403 | BusinessError→flash | `app/views/facturacion.py:21` |
| GET,POST | `/facturacion/<int:pid>` | `fac.prefactura` | *(sin docstring)* función `prefactura`; pantalla `v56_prefactura.html` | perm: `facturacion.cargar`, `finanzas.ver` | URL: pid; form: guia_id, motivo, motivo_desc, motivo_reab, observacion_val, otras; `accion`: descartar, editar, juntar, observar, reabrir, reintentar, unir, validar | HTML, redirect · aborta 400/403/404 | BusinessError→flash | `app/views/facturacion.py:67` |

#### Blueprint `fin`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET,POST | `/finanzas/` | `fin.board` | *(sin docstring)* función `board`; pantalla `finance.html` | perm: `finanzas.gestionar`, `facturas.cargar`, `finanzas.ver` | form: estado, id, numeros, observacion, ok; archivos: archivo; `accion`: estado, excel, manual, pago, pdf | HTML, redirect · aborta 400/404 | BusinessError→flash | `app/views/finanzas.py:16` |

#### Blueprint `m365`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET | `/auth/microsoft/callback` | `m365.callback` | Retorno del ingreso con Microsoft 365 (OAuth) | público (flujo OAuth; 404 si M365 no está configurado) | — | redirect · aborta 404 |  | `app/views/m365.py:65` |
| GET | `/login/microsoft` | `m365.start` | Inicio del ingreso con Microsoft 365 | público (404 si M365 no está configurado) | — | redirect · aborta 404 |  | `app/views/m365.py:35` |

#### Blueprint `main`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET | `/` | `main.dashboard` | *(sin docstring)* función `dashboard`; pantalla `dashboard.html` | solo sesión (`login_required`) | query: canal, desde, hasta | HTML, redirect |  | `app/views/__init__.py:279` |
| GET | `/alertas` | `main.alerts` | *(sin docstring)* función `alerts`; pantalla `alerts.html` | solo sesión (`login_required`) | query: agrupar, buscar, dias, naturaleza, proceso | HTML |  | `app/views/__init__.py:399` |
| GET | `/alertas/<int:aid>` | `main.alert_detail` | *(sin docstring)* función `alert_detail`; pantalla `alert_detail.html` | solo sesión (`login_required`) | URL: aid | HTML · aborta 403/404 |  | `app/views/__init__.py:525` |
| POST | `/alertas/<int:aid>/<accion>` | `main.alert_action` | *(sin docstring)* función `alert_action` | solo sesión (`login_required`) | URL: accion, aid; form: acciones, comentario, inc_id, motivo, observacion, proceso_pendiente, resolucion, responsable_id, rol, situacion, user_id; archivos: evidencia, foto | redirect · aborta 404 | BusinessError→flash | `app/views/__init__.py:548` |
| GET,POST | `/alertas/configuracion` | `main.alert_config` | *(sin docstring)* función `alert_config`; pantalla `alert_config.html` | perm: `alertas.configurar` | form: activo, enviar_correo, naturaleza, prioridad, roles, usuarios, validado; `accion`: TAREA | HTML, redirect | BusinessError→flash | `app/views/__init__.py:590` |
| GET | `/alertas/estado.json` | `main.alerts_status` | Estado de alertas para el aviso sonoro: tareas abiertas que el usuario puede accionar, importantes (ALTA) y las | solo sesión (`login_required`) · exento del aviso/cambio de clave | query: desde | JSON |  | `app/views/__init__.py:468` |
| GET | `/alertas/gerencia` | `main.alerts_management` | V23: bandeja agrupada de las gerencias (entidades máximas): prioritarias de sus áreas, las que deben accionar y | solo sesión (`login_required`) | — | HTML, redirect |  | `app/views/__init__.py:458` |
| GET,POST | `/alertas/preferencias` | `main.gg_prefs` | *(sin docstring)* función `gg_prefs`; pantalla `gg_prefs.html` | solo sesión (`login_required`) | form: directo | HTML, redirect · aborta 403 | BusinessError→flash | `app/views/__init__.py:627` |
| GET | `/auditoria` | `main.audit` | *(sin docstring)* función `audit_view`; pantalla `audit.html` | perm: `auditoria.ver` | query: accion, desde, entidad, entidad_id, hasta, user_id | HTML |  | `app/views/__init__.py:1199` |
| GET,POST | `/auditoria/reportes` | `main.report_codes` | V85: auditoría de reportes: buscar un código y comprobar si un archivo es el mismo que se entregó. | perm: `auditoria.reportes`, `auditoria.ver` | query: user_id; archivos: archivo | HTML |  | `app/views/__init__.py:1227` |
| GET,POST | `/aviso-datos` | `main.privacy_notice` | Aviso de datos personales (Ley 29733) y responsabilidad por el usuario y la contraseña: se acepta al primer | solo sesión (`login_required`) · exento del aviso/cambio de clave | query: next; form: acepto_confidencialidad, acepto_datos, acepto_responsabilidad | HTML, redirect |  | `app/views/__init__.py:250` |
| GET | `/ayuda` | `main.help` | Manual de usuario por rol: el del propio rol; Sistemas y Gerencia General pueden consultar el de cualquier rol. | solo sesión (`login_required`) | query: rol | HTML · aborta 404 |  | `app/views/__init__.py:743` |
| GET,POST | `/cambiar-clave` | `main.change_password` | *(sin docstring)* función `change_password`; pantalla `change_password.html` | solo sesión (`login_required`) · exento del aviso/cambio de clave | query: next; form: actual, nombre, nueva, repetir | HTML, redirect | BusinessError→flash | `app/views/__init__.py:212` |
| GET | `/configuracion` | `main.config` | *(sin docstring)* función `config`; pantalla `config.html` | perm: `config.ver` | — | HTML |  | `app/views/__init__.py:757` |
| POST | `/configuracion/almacen` | `main.warehouse_edit` | *(sin docstring)* función `warehouse_edit` | perm: `config.editar` | form: habilitado, nombre, observacion, prioridad, reservable, uso | redirect | BusinessError→flash | `app/views/__init__.py:819` |
| GET,POST | `/configuracion/canales` | `main.channels` | Canales de precios y grupos de cliente (obs. demo v0.7): los agregan el Coordinador de Ventas, el Jefe de Ventas | perm: `canales.gestionar` | form: canal, nombre, volver | HTML, redirect | BusinessError→flash | `app/views/__init__.py:1045` |
| GET,POST | `/configuracion/clientes` | `main.customers` | *(sin docstring)* función `customers`; pantalla `customers.html` | perm: `config.ver`, `ov.crear` | form: canal_precio, id, requiere_cita, ruc, vida_util_min_dias | HTML, redirect · aborta 403 | BusinessError→flash | `app/views/__init__.py:942` |
| POST | `/configuracion/fase` | `main.phase_edit` | *(sin docstring)* función `phase_edit` | perm: `config.editar`, `importaciones.gestionar` | form: dias_desde_inicio, eliminar, estado_def, id, nombre, orden, recordatorio_dias, responsable_rol | redirect | BusinessError→flash | `app/views/__init__.py:881` |
| GET,POST | `/configuracion/feriados` | `main.holidays` | Feriados: carga anual (Excel o PDF) o uno por uno; cada feriado puede marcarse «se trabaja» (16-oct). | perm: `config.editar`, `produccion.programar` | query: anio; form: fecha, nombre, se_trabaja; archivos: archivo; `accion`: archivo, quitar, trabaja | HTML, redirect | BusinessError→flash | `app/views/__init__.py:1004` |
| POST | `/configuracion/guia` | `main.guide_data` | Datos de la guía de remisión (correo, web y dirección de partida por almacén), modificables (16-oct). | perm: `config.editar` | form: correo, web | redirect | BusinessError→flash | `app/views/__init__.py:982` |
| POST | `/configuracion/linea` | `main.line_edit` | *(sin docstring)* función `line_edit` | perm: `config.editar`, `produccion.programar` | form: activa | redirect · aborta 404 | BusinessError→flash | `app/views/__init__.py:862` |
| POST | `/configuracion/param/<key>` | `main.param_edit` | *(sin docstring)* función `param_edit` | perm: `config.editar` | URL: key; form: estado, valor | redirect · aborta 404 | BusinessError→flash | `app/views/__init__.py:797` |
| GET | `/configuracion/param/<key>/historial` | `main.param_history` | *(sin docstring)* función `param_history`; pantalla `simple_table.html` | perm: `config.ver` | URL: key | HTML |  | `app/views/__init__.py:810` |
| POST | `/configuracion/plazo` | `main.leadtime_edit` | *(sin docstring)* función `leadtime_edit` | perm: `config.editar` | form: categoria, dias_max, dias_min, id, mes_desde, mes_hasta | redirect | BusinessError→flash | `app/views/__init__.py:841` |
| GET | `/configuracion/productos` | `main.products` | *(sin docstring)* función `products`; pantalla `products.html` | perm: `config.ver` | query: q | HTML |  | `app/views/__init__.py:906` |
| POST | `/configuracion/productos/<code>` | `main.product_edit` | *(sin docstring)* función `product_edit` | perm: `config.editar` | URL: code; form: q | redirect · aborta 404 | BusinessError→flash | `app/views/__init__.py:919` |
| POST | `/configuracion/variacion-compra` | `main.variation_rule_edit` | *(sin docstring)* función `variation_rule_edit` | perm: `config.editar` | form: alcance, alerta, canal, customer_id, dias, id | redirect | BusinessError→flash | `app/views/__init__.py:779` |
| GET,POST | `/correo` | `main.outbox` | *(sin docstring)* función `outbox`; pantalla `outbox.html` | perm: `alertas.configurar` | — | HTML, redirect | BusinessError→flash | `app/views/__init__.py:732` |
| GET | `/demo/usuarios` | `main.demo_users` | V23: solo en modo demostración. Usuarios de cada perfil con la contraseña de la demostración y botón para entrar | público solo con DEMO_MODE activo (404 si DEMO_MODE=0) | — | HTML · aborta 404 |  | `app/views/__init__.py:182` |
| GET,POST | `/dias-no-laborables` | `main.days_off` | *(sin docstring)* función `days_off`; pantalla `dias_no_laborables.html` | perm: `dias.no_laborables` | form: area, id, item, motivo; `accion`: anular, registrar, replanificar | HTML, redirect · aborta 400/404 | BusinessError→flash | `app/views/__init__.py:1356` |
| GET | `/evidencias/<path:name>` | `main.evidence` | *(sin docstring)* función `evidence` | solo sesión (`login_required`) · exento del aviso/cambio de clave | URL: name | archivo |  | `app/views/__init__.py:1348` |
| GET | `/exportar/<entidad>.xlsx` | `main.export` | *(sin docstring)* función `export` | solo sesión (`login_required`) | URL: entidad | archivo · aborta 403/404 |  | `app/views/__init__.py:1322` |
| GET,POST | `/login` | `main.login` | *(sin docstring)* función `login`; pantalla `login.html` | público · exento del aviso/cambio de clave | query: next; form: password, username | HTML, redirect · aborta 403 |  | `app/views/__init__.py:123` |
| GET | `/logout` | `main.logout` | *(sin docstring)* función `logout` | público · exento del aviso/cambio de clave | — | redirect |  | `app/views/__init__.py:196` |
| GET | `/manifest.webmanifest` | `main.manifest` | *(sin docstring)* función `manifest` | público · exento del aviso/cambio de clave | — | archivo |  | `app/views/__init__.py:661` |
| GET,POST | `/notificaciones` | `main.notifications` | Dispositivos del usuario con notificaciones activas; activar, probar o quitar. | solo sesión (`login_required`) | form: sid | HTML, redirect · aborta 400 | BusinessError→flash | `app/views/__init__.py:667` |
| GET,POST | `/practica` | `main.practice` | V86: simulador de práctica por rol. Cada ensayo ejecuta la lógica real con datos ficticios y se deshace. | solo sesión (`login_required`) | form: ejercicio | HTML | BusinessError→flash | `app/views/__init__.py:372` |
| POST | `/push/baja` | `main.push_unsubscribe` | *(sin docstring)* función `push_unsubscribe` | solo sesión (`login_required`) | — | — |  | `app/views/__init__.py:713` |
| GET | `/push/clave` | `main.push_key` | *(sin docstring)* función `push_key` | solo sesión (`login_required`) | — | — |  | `app/views/__init__.py:690` |
| POST | `/push/suscribir` | `main.push_subscribe` | *(sin docstring)* función `push_subscribe` | solo sesión (`login_required`) | — | — | BusinessError→flash | `app/views/__init__.py:699` |
| GET | `/sistemas/errores` | `main.system_errors` | V19: fallos del sistema por código (el que ve el usuario en la ventana emergente), con su detalle técnico. | perm: `config.editar` | query: q | HTML |  | `app/views/__init__.py:723` |
| GET,POST | `/sistemas/inicio-marcha-blanca` | `main.pilot_cleanup` | V92: eliminar los registros de prueba (tickets, observaciones, movimientos del montacarguista) anteriores al | perm: `usuarios.administrar` | form: categoria, confirmacion | HTML, redirect | BusinessError→flash | `app/views/__init__.py:1284` |
| GET | `/sistemas/monitoreo-sap` | `main.sap_monitor` | V85: qué se trae de SAP (y cuándo) y qué quedó sin enviar a SAP o con error. | perm: `sap.monitoreo`, `auditoria.ver` | — | HTML |  | `app/views/__init__.py:1304` |
| GET,POST | `/sistemas/respaldos` | `main.backups` | V86: respaldo mensual (activar/desactivar, día del mes) y respaldo a mano con descarga (solo Sistemas). | perm: `usuarios.administrar` | query: descargar; form: activo, dia | HTML, redirect, archivo · aborta 400 | BusinessError→flash | `app/views/__init__.py:1248` |
| GET | `/sw.js` | `main.service_worker` | El service worker se sirve desde la raíz para poder recibir las notificaciones de todo el sistema. | público · exento del aviso/cambio de clave | — | archivo |  | `app/views/__init__.py:651` |
| GET,POST | `/usuarios` | `main.users` | *(sin docstring)* función `users`; pantalla `users.html` | perm: `usuarios.administrar` | form: activo, almacen, email, id, nombre, password, role_code, roles, user_id, username; archivos: archivo | HTML, redirect | BusinessError→flash | `app/views/__init__.py:1067` |
| POST | `/usuarios/permiso` | `main.perm_toggle` | *(sin docstring)* función `perm_toggle` | perm: `usuarios.administrar` | form: volver | redirect | BusinessError→flash | `app/views/__init__.py:1180` |
| GET | `/usuarios/permisos` | `main.permissions` | Permisos por rol con una vista amigable (observaciones al demo v0.5): por rol con interruptores agrupados por | perm: `usuarios.administrar` | query: area, rol, vista | HTML |  | `app/views/__init__.py:1158` |
| POST | `/verificaciones` | `main.run_checks` | *(sin docstring)* función `run_checks` | perm: `alertas.configurar`, `config.editar`, `dashboard.ver` | — | redirect | BusinessError→flash | `app/views/__init__.py:391` |

#### Blueprint `mant`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET,POST | `/mantenimiento/` | `mant.home` | *(sin docstring)* función `home`; pantalla `maintenance.html` | perm: `mantenimiento.ver`, `mantenimiento.flota`, `saneamiento.registrar` | query: tab; form: breakdown_id, certificado, costo, descripcion, equipo_id, estado, fecha, fecha_programada, km, log_id, nota, observacion …; archivos: evidencia, foto; `accion`: averia, averia_estado, equipo, equipo_quitar, plan, realizado, saneamiento, validar_fumigacion, zona | HTML, redirect · aborta 400/404 | BusinessError→flash | `app/views/mantenimiento.py:14` |

#### Blueprint `mant2`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET | `/planta/` | `mant2.panel` | Panel del Jefe de Mantenimiento: tickets, trabajos del día y próximos, limpieza de hoy, máquinas y fumigaciones. | perm: `mantenimiento.gestionar`, `tickets.ver_todos` | — | HTML |  | `app/views/planta_v22.py:23` |
| POST | `/planta/configuracion` | `mant2.config` | *(sin docstring)* función `config` | perm: `mantenimiento.gestionar` | form: dias | redirect | BusinessError→flash | `app/views/planta_v22.py:43` |
| GET | `/planta/informe` | `mant2.report` | *(sin docstring)* función `report`; pantalla `v22_mant_informe.html` | perm: `mantenimiento.gestionar`, `mantenimiento.ver` | query: salida | HTML, archivo |  | `app/views/planta_v22.py:102` |
| GET,POST | `/planta/limpieza` | `mant2.cleaning` | *(sin docstring)* función `cleaning`; pantalla `v22_limpieza.html`, `v22_mi_limpieza.html` | perm: `limpieza.gestionar`, `limpieza.marcar` | form: id, nota, turno, veces, wid, worker_id, zid, zona; archivos: foto; `accion`: asignar, copiar, marcar, persona, quitar, zona | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/planta_v22.py:133` |
| GET,POST | `/planta/maquinas` | `mant2.machines` | *(sin docstring)* función `machines`; pantalla `v22_maquinas.html` | perm: `maquinas.ver` | query: dias; form: costo, detalle, maquina, param_nombre, param_valor, pieza, proxima, tipo; archivos: fotos | HTML, redirect | BusinessError→flash | `app/views/planta_v22.py:117` |
| GET,POST | `/planta/reporte-diario` | `mant2.daily_report` | El sistema arma el reporte del día con los trabajos asignados; el técnico lo completa, valida y descarga en PDF; | perm: `mantenimiento.gestionar`, `mantenimiento.ejecutar`, `mantenimiento.ver` | query: id, salida, worker_id; form: id, observacion; `accion`: guardar, regenerar, revisar, validar | HTML, redirect, archivo · aborta 400/403/404 | BusinessError→flash | `app/views/planta_v22.py:182` |
| GET,POST | `/planta/trabajos` | `mant2.works` | *(sin docstring)* función `works`; pantalla `v22_trabajos.html` | perm: `mantenimiento.gestionar`, `mantenimiento.ejecutar` | query: estado, tipo; form: costo, id, motivo, observacion, pieza, pieza_cant, pieza_costo, worker_id; archivos: archivo, fotos; `accion`: asignar, cancelar, cronograma, fin, inicio, nuevo | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/planta_v22.py:52` |

#### Blueprint `mb`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET,POST | `/conciliacion` | `mb.conciliation` | *(sin docstring)* función `conciliation`; pantalla `conciliation.html` | perm: `conciliacion.ver`, `conciliacion.resolver` | query: area, estado, origen; form: ids, motivo | HTML, redirect | BusinessError→flash | `app/views/marcha.py:130` |
| GET,POST | `/configuracion/turnos` | `mb.shifts` | *(sin docstring)* función `shifts`; pantalla `shifts.html` | perm: `turnos.gestionar`, `usuarios.administrar` | query: dia; form: activo, area, ciclo, costo_hora, dias, fin, id, inicio, motivo, nombre, origen, refrigerio_min …; `accion`: asignar, refuerzo, retirar, turno | HTML, redirect · aborta 400/404 | BusinessError→flash | `app/views/marcha.py:85` |
| GET,POST | `/contingencia` | `mb.contingency_view` | *(sin docstring)* función `contingency_view`; pantalla `contingency.html` | perm: `contingencia.gestionar` | form: motivo; `accion`: PARAM_EDITADO | HTML, redirect | BusinessError→flash | `app/views/marcha.py:147` |
| GET,POST | `/observaciones` | `mb.observations` | *(sin docstring)* función `observations`; pantalla `observations.html` | solo sesión (`login_required`) | query: clasificacion, estado, formato, propias; form: clasificacion, estado, id, respuesta | HTML, redirect, archivo · aborta 404 | BusinessError→flash | `app/views/marcha.py:40` |
| GET | `/observaciones/captura/<int:oid>` | `mb.observation_capture` | *(sin docstring)* función `observation_capture` | solo sesión (`login_required`) | URL: oid | archivo · aborta 403/404 |  | `app/views/marcha.py:74` |
| POST | `/observaciones/nueva` | `mb.observation_new` | *(sin docstring)* función `observation_new` | solo sesión (`login_required`) | form: comentario, impide, pantalla, tipo, url; archivos: captura | redirect | BusinessError→flash | `app/views/marcha.py:22` |

#### Blueprint `prod`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET,POST | `/produccion/` | `prod.requests` | *(sin docstring)* función `requests`; pantalla `prod_list.html` | perm: `produccion.ver` | form: customer_id, observacion, ov, product_code | HTML, redirect | BusinessError→flash | `app/views/produccion.py:16` |
| GET | `/produccion/analisis-granos` | `prod.grain_analysis` | V76: comportamiento por grano: tiempo, rendimiento y desmedro por línea, evolución, comparativo y sugerencias. | perm: `produccion.ver`, `produccion.partes_ver` | query: grano, linea | HTML |  | `app/views/produccion.py:613` |
| GET | `/produccion/api/producto` | `prod.product_api` | Datos del producto para validar en pantalla (presentación, tipo, GTIN). | perm: `produccion.ver` | query: code | JSON |  | `app/views/produccion_mb2.py:41` |
| GET,POST | `/produccion/asistencia` | `prod.attendance` | *(sin docstring)* función `attendance`; pantalla `attendance.html` | perm: `produccion.ver`, `produccion.asistencia`, `asistencia.area`, `asistencia.ver_area`, `asistencia.todas`, `personal.comercial` | form: id, motivo; archivos: archivo | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/produccion_mb2.py:194` |
| GET | `/produccion/bom` | `prod.bom` | *(sin docstring)* función `bom`; pantalla `bom.html` | perm: `produccion.ver` | query: cantidad, producto | HTML |  | `app/views/produccion.py:127` |
| POST | `/produccion/bom/editar` | `prod.bom_edit` | *(sin docstring)* función `bom_edit` | perm: `produccion.bom_aprobar` | form: componente, line_id, motivo, producto | redirect · aborta 404 | BusinessError→flash | `app/views/produccion_mb2.py:251` |
| GET,POST | `/produccion/configuracion` | `prod.prod_config` | *(sin docstring)* función `prod_config`; pantalla `prod_config.html` | perm: `produccion.configurar` | form: gtin, key, product_code, valor; archivos: archivo | HTML, redirect · aborta 400/404 | BusinessError→flash | `app/views/produccion_mb2.py:322` |
| GET | `/produccion/control` | `prod.control` | *(sin docstring)* función `control`; pantalla `control_produccion.html`, `control_produccion_pdf.html` | perm: `produccion.partes_ver` | query: periodo, salida | HTML, archivo |  | `app/views/produccion_mb2.py:163` |
| GET,POST | `/produccion/historico-excel` | `prod.history_excel` | V51: subir el Excel CONTROL DE PRODUCCION completo y cargar su histórico; ver los movimientos históricos. | perm: `produccion.liquidar`, `produccion.programar` | query: tipo; archivos: archivo | HTML, redirect | BusinessError→flash | `app/views/produccion.py:477` |
| GET,POST | `/produccion/lineas` | `prod.lines_admin` | V88: líneas de producción: agregar nuevas, editar nombre, capacidad, tipo y los tipos de producto que generan. | perm: `produccion.ver` | form: activa, capacidad, code, nombre, nombres_excel, tipo, tipos_producto | HTML, redirect · aborta 403 | BusinessError→flash | `app/views/produccion.py:684` |
| GET,POST | `/produccion/liquidacion-proceso` | `prod.process_liqs` | *(sin docstring)* función `process_liqs`; pantalla `liq_proceso_lista.html` | perm: `produccion.liquidacion_proceso`, `vista.total` | form: linea, product_code, report_id, variante; archivos: archivo | HTML, redirect | BusinessError→flash | `app/views/produccion_liq.py:20` |
| GET,POST | `/produccion/liquidacion-proceso/<int:lid>` | `prod.process_liq` | *(sin docstring)* función `process_liq`; pantalla `liq_proceso.html` | perm: `produccion.liquidacion_proceso`, `vista.total` | URL: lid; query: imprimir; archivos: fotos; `accion`: cerrar, fotos, reabrir | HTML, redirect · aborta 403/404 | BusinessError→flash | `app/views/produccion_liq.py:76` |
| GET | `/produccion/liquidacion-proceso/<int:lid>/excel` | `prod.process_liq_excel` | *(sin docstring)* función `process_liq_excel` | perm: `produccion.liquidacion_proceso`, `vista.total` | URL: lid | archivo · aborta 404 |  | `app/views/produccion_liq.py:100` |
| GET,POST | `/produccion/liquidaciones` | `prod.liquidations` | *(sin docstring)* función `liquidations`; pantalla `liquidations.html` | perm: `produccion.ver`, `produccion.recibir_pt` | form: lote, motivo, numero_documento, observacion, operarios, presentacion_ok, product_code, warehouse_code; `accion`: corregir, recibir, sap_enviar, sap_traer | HTML, redirect · aborta 403/404 | BusinessError→flash | `app/views/produccion.py:156` |
| GET | `/produccion/monitoreo` | `prod.monitor` | Monitoreo en tiempo real: partes en curso y del día con rendimiento y desmedro (se actualiza cada minuto). | perm: `produccion.partes_ver` | — | HTML |  | `app/views/produccion_mb2.py:49` |
| GET,POST | `/produccion/parte/<int:pid>` | `prod.part_detail` | *(sin docstring)* función `part_detail`; pantalla `part_detail.html` | perm: `produccion.partes_ver`, `calidad.bloquear_parte` | URL: pid; form: cantidad, causa, col_fin, col_inicio, col_kg, col_merma, col_refrigerio, col_remanente, col_worker, con_personas, defecto_causa, defecto_und …; archivos: evidencias, foto; `accion`: Producción, avance, bloquear, control_calidad, corregir, editar, editar_control, eliminar_parte, estado, ficha_granos, finalizar, liberar, pausar, reanudar | HTML, redirect · aborta 400/403/404 | BusinessError→flash | `app/views/produccion_mb2.py:63` |
| POST | `/produccion/parte/nuevo` | `prod.part_new` | Formato único del parte: «Registrar» lo inicia ahora; «Programar» lo deja para la fecha y horario indicados. | perm: `produccion.liquidar` | form: parte_id | redirect | BusinessError→flash | `app/views/produccion_mb2.py:24` |
| GET,POST | `/produccion/partes` | `prod.reports` | Partes de producción: un solo formato (Registrar ahora / Programar), programación en tarjetas editables y | perm: `produccion.partes_ver` | form: hora_fin, hora_inicio, motivo, parte_id | HTML, redirect · aborta 400/403/404 | BusinessError→flash | `app/views/produccion.py:432` |
| GET,POST | `/produccion/plan` | `prod.plan` | Planeamiento diario, semanal y mensual de Producción vs liquidación (tasa de cumplimiento). | perm: `produccion.ver` | query: periodo; form: aprobar, cantidad, comentario, dia, ejecutado, fecha, fecha_e, fila_id, grupo, insumo, line_code, linea_def …; archivos: archivo | HTML, redirect · aborta 403/404 | BusinessError→flash | `app/views/produccion.py:205` |
| GET,POST | `/produccion/plan/materiales` | `prod.plan_materials` | Qué materiales debe entregar Almacén a Producción y cuándo, según el plan; y la revisión del plan (capacidad | perm: `produccion.materiales_plan`, `produccion.programar`, `produccion.ver` | — | HTML, redirect | BusinessError→flash | `app/views/produccion.py:511` |
| POST | `/produccion/plan/materiales/entregas` | `prod.plan_material_delivery` | V84: Almacén registra lo que entrega a Producción (cantidad, lote, línea, quién recibe y el traslado). | perm: `produccion.materiales_entregar` | form: componente, linea, lot_id, observacion, recibe, sap_docnum, transfer_id | redirect | BusinessError→flash | `app/views/produccion.py:538` |
| POST | `/produccion/plan/materiales/entregas/<int:eid>/<accion>` | `prod.plan_material_delivery_action` | *(sin docstring)* función `plan_material_delivery_action` | perm: `produccion.materiales_entregar`, `produccion.materiales_plan` | URL: accion, eid; form: motivo, sap_docnum, transfer_id | redirect · aborta 404 | BusinessError→flash | `app/views/produccion.py:552` |
| POST | `/produccion/plan/materiales/verificar-sap` | `prod.plan_material_verify_all` | *(sin docstring)* función `plan_material_verify_all` | perm: `produccion.materiales_entregar`, `produccion.materiales_plan` | — | redirect | BusinessError→flash | `app/views/produccion.py:569` |
| GET,POST | `/produccion/plan/semanal` | `prod.plan_week` | El plan de producción con el mismo formato de la hoja PROGRAMACION del Excel de Producción: todas las filas, | perm: `produccion.ver` | form: fila_id, motivo | HTML, redirect, archivo · aborta 403 | BusinessError→flash | `app/views/produccion.py:639` |
| GET | `/produccion/productividad` | `prod.productivity` | *(sin docstring)* función `productivity`; pantalla `productivity.html` | perm: `produccion.partes_ver` | — | HTML |  | `app/views/produccion_mb2.py:242` |
| GET,POST | `/produccion/solicitud/<int:rid>` | `prod.request_detail` | *(sin docstring)* función `request_detail`; pantalla `prod_detail.html` | perm: `produccion.ver` | URL: rid; form: comentario, line_code, lote, numero_documento | HTML, redirect · aborta 403/404 | BusinessError→flash | `app/views/produccion.py:65` |
| GET | `/produccion/tablero` | `prod.oee_dashboard` | *(sin docstring)* función `oee_dashboard`; pantalla `oee_dashboard.html` | perm: `produccion.partes_ver` | — | HTML |  | `app/views/produccion_mb2.py:147` |
| GET | `/produccion/tiempos` | `prod.product_times` | Qué productos toman más y menos tiempo (kg por hora y por operario), por línea; sobre todo en selección manual. | perm: `produccion.ver`, `produccion.partes_ver` | query: grano, linea, producto | HTML |  | `app/views/produccion.py:579` |

#### Blueprint `rep`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET | `/informes/` | `rep.home` | Portada de informes: el informe predeterminado del área y «Personalizar informe», más los demás informes | solo sesión (`login_required`) | — | HTML · aborta 403 |  | `app/views/informes.py:162` |
| GET | `/informes/<nombre>` | `rep.show` | *(sin docstring)* función `show` | solo sesión (`login_required`) | URL: nombre; query: formato | archivo · aborta 403 |  | `app/views/informes.py:195` |
| GET | `/informes/comercial/cliente/<int:cid>` | `rep.customer_behavior` | Detalle del comportamiento de un cliente: cada OV con su atención, retraso, rechazos, modificaciones y penalidad. | solo sesión (`login_required`) | URL: cid | — · aborta 403 |  | `app/views/informes.py:335` |
| GET,POST | `/informes/personalizado` | `rep.custom` | Personalizar informe (obs. demo v0.7; rediseño 28-oct-2026): fuente, columnas, periodo, filtro, agrupación e | solo sesión (`login_required`) | query: agrupar, cfg, col, elem, formato, fuente, ind, medida, plantilla, q, tipo_grafico, ver; form: compartir, id, nombre, qs | HTML, redirect, archivo · aborta 403 | BusinessError→flash | `app/views/informes.py:69` |

#### Blueprint `seg`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET | `/seguimiento/desempeno` | `seg.performance` | *(sin docstring)* función `performance`; pantalla `seg_desempeno.html` | perm: `desempeno.equipo` | — | HTML |  | `app/views/seguimiento.py:110` |
| GET | `/seguimiento/desempeno-personas` | `seg.people_performance` | V27: rendimiento e indicadores de desempeño por persona (Gestión Humana y jefaturas). | perm: `desempeno.personas`, `desempeno.equipo` | query: area | HTML |  | `app/views/seguimiento.py:125` |
| GET | `/seguimiento/expedientes` | `seg.groups` | *(sin docstring)* función `groups`; pantalla `seg_expedientes.html` | perm: `expedientes.ver` | query: cliente, vendedor | HTML |  | `app/views/seguimiento.py:16` |
| GET | `/seguimiento/expedientes/<int:cid>/<fecha>` | `seg.group` | *(sin docstring)* función `group`; pantalla `seg_expediente.html` | perm: `expedientes.ver` | URL: cid, fecha; query: certificados, imprimir | HTML · aborta 404 |  | `app/views/seguimiento.py:45` |
| GET | `/seguimiento/expedientes/cliente/<int:cid>` | `seg.customer_docs` | V30: guías, facturas y notas de crédito del cliente. | perm: `expedientes.ver` | URL: cid; query: ver | HTML · aborta 403/404 |  | `app/views/seguimiento.py:29` |
| GET | `/seguimiento/servicio` | `seg.service` | *(sin docstring)* función `service`; pantalla `seg_servicio.html` | perm: `indicadores.servicio`, `informes.comercial` | query: canal, cliente, vendedor, ver | HTML |  | `app/views/seguimiento.py:74` |

#### Blueprint `sim`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET,POST | `/admin/simulacion/` | `sim.home` | *(sin docstring)* función `home`; pantalla `simulacion.html` | perm: `simulacion.ver`, `simulacion.gestionar` | form: dias; `accion`: generar, limpiar, regenerar, validar | HTML, redirect · aborta 400/403 | BusinessError→flash | `app/views/simulacion.py:16` |

#### Blueprint `static`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET | `/static/<path:filename>` | `static` | *(sin docstring)* función `<lambda>` | público · exento del aviso/cambio de clave | URL: filename | archivo |  | `.venv/lib/python3.13/site-packages/flask/app.py:278` |

#### Blueprint `sup`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET,POST | `/suministro/demanda` | `sup.demand` | *(sin docstring)* función `demand`; pantalla `demand.html` | perm: `demanda.ver`, `demanda.cargar` | query: desde, meses; form: canal, cantidad, code, customer_id, ejecutivo_id, mes, mes_excel, observacion, product_code; archivos: archivo | HTML, redirect · aborta 400/403 | BusinessError→flash | `app/views/suministro.py:25` |
| POST | `/suministro/demanda/cambio/<int:fid>` | `sup.demand_change` | *(sin docstring)* función `demand_change` | perm: `demanda.aprobar_cambio` | URL: fid; form: comentario, decision | redirect · aborta 404 | BusinessError→flash | `app/views/suministro.py:74` |
| GET,POST | `/suministro/movimientos` | `sup.moves` | *(sin docstring)* función `moves`; pantalla `moves.html` | perm: `movimiento.solicitar`, `movimiento.ejecutar`, `movimiento.ver_todos` | form: adic_cantidad, adic_producto, adic_unidad, almacen, asignado_id, aviso_min, cantidad, cuando, detalle, equipo, lote_id, motivo …; archivos: foto, fotos; `accion`: anular, iniciar, reasignar, reprogramar, solicitar, terminar | HTML, redirect · aborta 400/404 | BusinessError→flash | `app/views/suministro.py:94` |
| POST | `/suministro/ov/<int:oid>/atraso` | `sup.order_delay` | *(sin docstring)* función `order_delay` | perm: `ov.reportar_atraso` | URL: oid; form: motivo | redirect · aborta 404 | BusinessError→flash | `app/views/suministro.py:154` |
| GET | `/suministro/rotacion` | `sup.rotation` | *(sin docstring)* función `rotation`; pantalla `rotation.html` | perm: `rotacion.ver` | query: almacen, dias, frente | HTML |  | `app/views/suministro.py:84` |

#### Blueprint `v22`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET | `/operacion/comercial/embudo` | `v22.funnel` | *(sin docstring)* función `funnel`; pantalla `v22_embudo.html` | perm: `informes.comercial`, `ov.ver` | query: vendedor | HTML |  | `app/views/operacion_v22.py:280` |
| GET,POST | `/operacion/despacho` | `v22.board` | *(sin docstring)* función `board`; pantalla `v22_board.html`, `v23_cuadro.html` | perm: `distribucion.ver` | query: salida, vista; form: auxiliar, ov, traslado | HTML, redirect, archivo · aborta 403 | BusinessError→flash | `app/views/operacion_v22.py:26` |
| GET,POST | `/operacion/devoluciones` | `v22.returns` | *(sin docstring)* función `returns`; pantalla `v22_devoluciones.html` | perm: `devoluciones.ver`, `devoluciones.recibir`, `devoluciones.dejar_en_vehiculo` | query: estado, tipo; form: id, motivo, numero, observacion; archivos: evidencias | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/operacion_v22.py:171` |
| GET | `/operacion/finanzas/gastos-por-area` | `v22.area_spending` | *(sin docstring)* función `area_spending`; pantalla `v22_gastos.html` | perm: `finanzas.gastos_areas` | — | HTML |  | `app/views/operacion_v22.py:272` |
| GET | `/operacion/flota/cargas` | `v22.vehicle_loads` | *(sin docstring)* función `vehicle_loads`; pantalla `v22_cargas.html` | perm: `distribucion.ver`, `flota.ver` | query: dias | HTML |  | `app/views/operacion_v22.py:98` |
| POST | `/operacion/flota/vehiculo/<int:vid>/capacidad` | `v22.vehicle_capacity` | *(sin docstring)* función `vehicle_capacity` | perm: `distribucion.flota` | URL: vid; form: imagen_checklist, volver | redirect · aborta 404 | BusinessError→flash | `app/views/operacion_v22.py:108` |
| GET,POST | `/operacion/guias-sunat` | `v22.sunat_guides` | *(sin docstring)* función `sunat_guides`; pantalla `guias_sunat.html` | perm: `guias.sunat_cargar`, `guias.regularizar_inventario`, `distribucion.ver` | form: decision, id, motivo, nota, order_id, sap_ov; archivos: archivos; `accion`: anular, cargar, corregir_inventario, editar, inventario, sap, unir | HTML, redirect · aborta 400/403/404 | BusinessError→flash | `app/views/operacion_v22.py:306` |
| GET | `/operacion/guias/detalle` | `v22.guides_detail` | V86: todas las guías (SUNAT regularizadas y pre-guías de las OV) con su detalle por producto y lote. | perm: `guias.sunat_cargar`, `guias.regularizar_inventario`, `distribucion.ver` | query: estado, q, salida | HTML, archivo |  | `app/views/operacion_v22.py:382` |
| GET,POST | `/operacion/ingresos-mercaderia` | `v22.goods_receipts` | V35: ingreso de mercadería a SAP (préstamo de stock para registrar una guía SUNAT y otros casos). | perm: `stock.ingreso_sap`, `guias.regularizar_inventario` | query: almacen, faltante; form: almacen, cantidad, codigo, cuenta, fecha, fp, fv, id, lote, motivo | HTML, redirect · aborta 403/404 | BusinessError→flash | `app/views/operacion_v22.py:462` |
| POST | `/operacion/ov/<int:oid>/muestra-devuelta` | `v22.sample_return` | V86: lo que vuelve de una muestra (guía interna); queda por recibir en Almacén. | solo sesión (`login_required`) | URL: oid; form: devuelto, line_id, observacion | redirect · aborta 404 | BusinessError→flash | `app/views/operacion_v22.py:212` |
| GET,POST | `/operacion/personal/disponibilidad` | `v22.absences` | *(sin docstring)* función `absences`; pantalla `v22_ausencias.html` | perm: `personal.ausencias`, `asistencia.todas` | query: area; form: id, motivo, persona, tipo; archivos: archivo | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/operacion_v22.py:129` |
| POST | `/operacion/ruta/<int:rid>` | `v22.route_action` | *(sin docstring)* función `route_action` | perm: `distribucion.programar`, `distribucion.ruta_editar`, `distribucion.seguridad`, `distribucion.carga`, `distribucion.conformidad` | URL: rid; form: agregar_ov, agregar_traslado, aux_enviado, auxiliar, driver_id, motivo, nota, peso_real_kg, quitar_stop, quitar_traslado, vehicle_id, volver; archivos: fotos; `accion`: modificar, pernocte, peso_real | redirect · aborta 404 | BusinessError→flash | `app/views/operacion_v22.py:74` |
| GET,POST | `/operacion/solicitud-traslado` | `v22.transfer_request_new` | V103: solicitud de traslado registrada en el módulo (como la llena Producción en SAP) y enviada a SAP. | perm: `traslados.solicitar` | form: enviar, id | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/operacion_v22.py:430` |
| GET,POST | `/operacion/solicitudes-traslado` | `v22.transfer_requests` | V86: solicitudes de traslado de SAP abiertas (por atender) y cerradas (con su transferencia y su guía). | perm: `distribucion.ver`, `distribucion.programar`, `guias.sunat_cargar` | query: estado, q, tipo; form: id, nota | HTML, redirect · aborta 400/404 | BusinessError→flash | `app/views/operacion_v22.py:399` |
| GET | `/operacion/sugerencias` | `v22.suggestions` | *(sin docstring)* función `suggestions`; pantalla `v22_sugerencias.html` | perm: `sugerencias.ver` | query: area | HTML |  | `app/views/operacion_v22.py:261` |
| GET,POST | `/operacion/tickets` | `v22.tickets` | *(sin docstring)* función `tickets`; pantalla `v22_tickets.html` | solo sesión (`login_required`) | query: destino, estado; form: estado, id, nota, worker_id; archivos: evidencias | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/operacion_v22.py:235` |
| POST | `/operacion/tickets/nuevo` | `v22.ticket_new` | *(sin docstring)* función `ticket_new` | solo sesión (`login_required`) | form: categoria, descripcion, destino, lugar, urgente, volver; archivos: evidencias | redirect | BusinessError→flash | `app/views/operacion_v22.py:224` |

#### Blueprint `v23`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET | `/analisis/demanda` | `v23.demand` | *(sin docstring)* función `demand`; pantalla `v23_demanda.html` | perm: `demanda.analisis` | query: clase, ejecutivo, formato, gran, mes, ov | HTML, archivo |  | `app/views/analisis_v23.py:13` |

#### Blueprint `v24`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET | `/gestion/abastecimiento` | `v24.abastecimiento` | V59: cuándo se quiebra el stock de lo que se compra (OV por fecha y OC por ingresar), de dónde conviene traerlo y | perm: `compras.ver`, `importaciones.ver`, `compras.consolidado` | query: origen, q, todos, ver | HTML |  | `app/views/gestion_v24.py:477` |
| GET | `/gestion/abastecimiento/grano` | `v24.abastecimiento_grano` | V60: un grano explicado: OV abiertas, demanda del horizonte por cliente, cálculo de la compra, destino y clientes. | perm: `compras.ver`, `importaciones.ver`, `compras.consolidado` | query: g | HTML · aborta 404 |  | `app/views/gestion_v24.py:506` |
| GET,POST | `/gestion/compras-nacionales` | `v24.purchases` | *(sin docstring)* función `purchases`; pantalla `v24_compras.html` | perm: `compras.consolidado`, `compras.cotizar`, `compras.solicitar` | query: producto; form: centro_costo, customer_id, motivo, motivo_tipo, ov, product_code, proveedor, quote_id, request_ids; archivos: archivo; `accion`: cotizaciones, elegir, solicitud | HTML, redirect · aborta 400/404 | BusinessError→flash | `app/views/gestion_v24.py:49` |
| GET | `/gestion/compras-sap` | `v24.compras_sap` | V55: órdenes de compra de SAP del periodo: valor, lo recibido y lo que falta, por proveedor, producto y orden. | perm: `tablero.empresa`, `compras.ver`, `compras.consolidado` | query: ver | HTML |  | `app/views/gestion_v24.py:381` |
| GET,POST | `/gestion/costos` | `v24.costs` | *(sin docstring)* función `costs`; pantalla `v24_costos.html` | perm: `costos.gestionar`, `costos.analisis` | query: dias; form: product_code, unidad; `accion`: costo, excel, tc, tc_sunat | HTML, redirect · aborta 400/403 | BusinessError→flash | `app/views/gestion_v24.py:242` |
| GET | `/gestion/costos/analisis-v86` | `v24.costs_v86` | *(sin docstring)* función `costs_v86`; pantalla `v86_costos.html` | perm: `costos.gestionar`, `costos.analisis` | query: q, salida, sku, tab, tipo | HTML, archivo |  | `app/views/gestion_v24.py:213` |
| GET,POST | `/gestion/empresa` | `v24.company` | *(sin docstring)* función `company`; pantalla `v24_empresa.html` | perm: `tablero.empresa`, `finanzas.necesidad_semanal` | query: canal; form: monto, motivo, nota | HTML, redirect | BusinessError→flash | `app/views/gestion_v24.py:285` |
| GET | `/gestion/entregado-sap` | `v24.entregado_sap` | V58: lo entregado (guías de SAP) en el periodo, valorizado con SAP, por guía y por cliente. | perm: `tablero.empresa`, `ov.ver`, `finanzas.ver`, `facturacion.cargar` | query: q, tipo, ver | HTML |  | `app/views/gestion_v24.py:446` |
| GET | `/gestion/facturacion-sap` | `v24.facturacion_sap` | V55: detalle de la facturación del mes (SAP): facturas − notas de crédito = neto, por documento y por cliente. | perm: `tablero.empresa`, `finanzas.ver`, `facturas.cargar`, `facturacion.cargar` | query: ver | HTML |  | `app/views/gestion_v24.py:396` |
| GET,POST | `/gestion/importaciones` | `v24.imports` | *(sin docstring)* función `imports`; pantalla `v24_importaciones.html` | perm: `importaciones.ver`, `importaciones.seguimiento`, `importaciones.calidad` | query: salida, todas; form: campo, detalle, fecha_nueva, id, moneda, monto, motivo, nombre, nota, retiro_real, tipo; `accion`: documento, excel, gasto, guardar, incidencia, informe_pdf, retraso | HTML, redirect, archivo · aborta 400/404 | BusinessError→flash | `app/views/gestion_v24.py:103` |
| GET,POST | `/gestion/importaciones/base` | `v24.imports_base` | Base de importaciones con todas las columnas del Excel RE001 (BD-IMPO) y sus reportes: llegadas, prioridades de | perm: `importaciones.ver`, `importaciones.seguimiento`, `importaciones.calidad` | query: dias, estado, item, proveedor, q, salida, tab; archivos: archivo | HTML, redirect, archivo | BusinessError→flash | `app/views/gestion_v24.py:165` |
| GET | `/gestion/margen-bruto` | `v24.gross_margin` | *(sin docstring)* función `gross_margin`; pantalla `v24_margen.html` | perm: `costos.analisis`, `costos.gestionar`, `costos.ver` | query: canal, salida | HTML, archivo |  | `app/views/gestion_v24.py:358` |
| GET | `/gestion/ov-mes-sap` | `v24.ov_mes_sap` | V55: OV de SAP con despacho en el periodo (lo que suma la tarjeta «OV con despacho en el mes»). | perm: `tablero.empresa`, `ov.ver` | query: q | HTML |  | `app/views/gestion_v24.py:412` |
| GET | `/gestion/por-despachar` | `v24.por_despachar` | V69: detalle de lo que falta despachar de las OV abiertas de SAP (vencido / en plazo). | perm: `tablero.empresa`, `ov.ver` | query: canal, q, tipo | HTML |  | `app/views/gestion_v24.py:429` |
| GET,POST | `/gestion/rendiciones` | `v24.expenses` | *(sin docstring)* función `expenses`; pantalla `v24_rendiciones.html` | perm: `compras.rendiciones`, `centros_costo.cargar`, `finanzas.gastos_areas` | — | HTML, redirect · aborta 400 | BusinessError→flash | `app/views/gestion_v24.py:332` |
| GET,POST | `/gestion/reposicion` | `v24.replenishment` | *(sin docstring)* función `replenishment`; pantalla `v24_reposicion.html` | perm: `tablero.empresa`, `compras.ver`, `compras.consolidado` | form: aid, comentario, familia, titulo; archivos: archivos | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/gestion_v24.py:309` |

#### Blueprint `v29`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| GET | `/comercial/notas-credito-ov` | `v29.credit_notes` | *(sin docstring)* función `credit_notes`; pantalla `v29_notas_credito.html` | perm: `ov.ver`, `distribucion.ver`, `preparacion.registrar`, `facturas.cargar` | query: estado | HTML |  | `app/views/v29.py:10` |
| GET | `/produccion/balance-of` | `v29.mass_balance` | *(sin docstring)* función `mass_balance`; pantalla `v29_balance_of.html` | perm: `produccion.ver`, `produccion.liquidar` | query: ver | HTML |  | `app/views/v29.py:20` |

#### Blueprint `v30`

| Métodos | Ruta | Endpoint | Funcionalidad (docstring) | Acceso | Parámetros de entrada | Respuesta | Errores de negocio | Código |
|---|---|---|---|---|---|---|---|---|
| POST | `/almacen/lote/<int:lid>/ubicacion` | `v30.lot_location` | *(sin docstring)* función `lot_location` | perm: `stock.ubicacion` | URL: lid; form: u_cant, u_ubic, ubicacion, volver | redirect · aborta 404 | BusinessError→flash | `app/views/v30.py:13` |
| GET,POST | `/comercial/clientes-sin-movimiento` | `v30.inactive_customers` | *(sin docstring)* función `inactive_customers`; pantalla `v30_clientes_inactivos.html` | perm: `clientes.inactivos` | query: ver; form: cid, motivo; `accion`: EXCLUIR | HTML, redirect · aborta 404 | BusinessError→flash | `app/views/v30.py:28` |
| GET,POST | `/logistica/facturas-reserva` | `v30.reserve_invoices` | *(sin docstring)* función `reserve_invoices`; pantalla `v30_facturas_reserva.html` | perm: `facturas_reserva.ver`, `facturas_reserva.aprobar` | query: q; form: lid, motivo | HTML, redirect | BusinessError→flash | `app/views/v30.py:54` |
