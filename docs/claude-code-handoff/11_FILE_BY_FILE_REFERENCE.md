# 11 · Referencia archivo por archivo (archivos clave)

Líneas contadas con `wc -l` el 02-dic-2026 (commit `431df4c`). No es un listado de los 170 servicios ni de las 274
plantillas: solo los archivos que hay que conocer para trabajar con seguridad. Para el resto, buscar por endpoint en el
apéndice de `04` o por tabla en `03`.

## 1. Núcleo de la aplicación
| Archivo | Líneas | Responsabilidad | Depende de | Precauciones |
|---|---|---|---|---|
| `run.py` | 9 | Punto de entrada (`run:app` para gunicorn) | `app` | — |
| `app/__init__.py` | 92 | Fábrica `create_app`: configuración desde variables de entorno, zona horaria, registro de blueprints, hilo de verificaciones | `db`, `views`, `services.scheduler` | Alto impacto: afecta todo el arranque |
| `app/db.py` | 69 | Motor y sesión SQLAlchemy; `_recorta_textos` (evita textos más largos que la columna en PostgreSQL) | SQLAlchemy | No quitar el recorte |
| `app/models.py` | 3 332 | Las 149 tablas | `db` | Todo cambio requiere migración + `tests/test_migraciones.py` |
| `app/catalogs.py` | 4 221 | Roles, permisos, rol-permiso, tipos de alerta, parámetros (bloques por ronda) | — | Solo agregar bloques; no renombrar códigos (viven en la base del servidor) |
| `app/seed.py` | 473 | `sync_catalogs`, demo ficticia, renombrado/fusión de roles, retiro de permisos | `catalogs`, `models` | Debe ser idempotente: corre en cada despliegue (`app.cli init`) |
| `app/cli.py` | 345 | Comandos `python -m app.cli …` (ver `08` §4) | servicios | `reset-demo` y `depurar --aplicar` son destructivos |
| `migrations/versions/*.py` | 79 archivos | Cadena Alembic `0001` → `0079` | — | Revisión secuencial; nunca editar una migración ya desplegada |

## 2. Capa web (`app/views/`)
| Archivo | Líneas | Blueprint | Notas |
|---|---|---|---|
| `common.py` | 593 | (utilidades) | `act`, `perm_required`, ayudantes de formularios, paginación. Alto impacto |
| `__init__.py` | 1 382 | `main` | Login, inicio, alertas, configuración, usuarios, limpieza de marcha blanca, registro de blueprints |
| `distribucion.py` | 789 | `dist` | Rutas, programación cargada, lápiz, puntos (`ruta_puntos`), eliminar ruta, Mi ruta |
| `distribucion_v12.py` | 407 | extiende `dist` | Funciones de la ronda V12 |
| `operacion_v22.py` | 520 | `v22` | Rutas manuales, personal, devoluciones; **solicitud de traslado V103** (`traslado_modulo`) |
| `produccion.py` | 708 | `prod` | Plan, partes, EAN/GS1, monitor |
| `produccion_mb2.py`, `produccion_liq.py` | 367 / 106 | extienden `prod` | Marcha blanca de producción, liquidación |
| `calidad.py` | 457 | `cal` | Calidad (V74/V102/V103) |
| `calidad_v13.py` | 351 | extiende `cal` | Funciones de V13 |
| `almacen.py` | 1 133 | `alm` | Stock, recepción, picking, despacho |
| `comercial.py` / `comercial_mb2.py` | 1 165 / 380 | `com` | OV, clientes, marcha blanca comercial |
| `gestion_v24.py` | 513 | `v24` | Compras/importaciones/costos y gestión |
| `informes.py` | 354 | `rep` | Informes e indicadores |
| `planta_v22.py`, `mantenimiento.py` | 228 / 70 | `mant2`, `mant` | Mantenimiento y limpieza |
| `compras.py`, `suministro.py`, `facturacion.py`, `finanzas.py`, `seguimiento.py`, `marcha.py`, `simulacion.py`, `m365.py`, `chat.py`, `analisis_v23.py`, `v29.py`, `v30.py`, `exports.py` | — | `buy`, `sup`, `fac`, `fin`, `seg`, `mb`, `sim`, `m365`, `chat`, `v23`, `v29`, `v30`, (sin blueprint propio) | Ver apéndice de rutas en `04` |

## 3. Servicios (`app/services/`, selección)
| Archivo | Líneas | Responsabilidad | Precauciones |
|---|---|---|---|
| `core.py` | 270 | `BusinessError`, `param`/`set_param`, `has_perm`, `audit`, fechas | Alto impacto |
| `alerts.py` | 697 | `emit` y destinatarios por rol | El tipo debe existir en `alert_types` |
| `audit_trail.py` | 110 | Registro de cambios de usuario | Nunca registrar `password_hash` |
| `limites.py` | 61 | Límites de peticiones por usuario/IP/login | — |
| `scheduler.py` | 233 | Verificaciones periódicas (candado en `instance/`) | Corre en segundo plano |
| `orders.py` | 1 467 | Ciclo de vida de la OV | Los estados cerrados están en `stock.ORDEN_ESTADOS_CERRADOS` |
| `stock.py` | 693 | `evaluate_order`, reservas FEFO | Núcleo de la promesa de entrega |
| `picking.py`, `despacho.py` | 406 / 424 | Preparación y despacho/carga | Vistos buenos de salida (parámetro) |
| `distribution.py` | 896 | Rutas, entregas, devoluciones, evidencias (`save_evidences`) | Fotos ilimitadas (`maximo=None`) |
| `rutas_manual.py` | 895 | Rutas manuales y propuestas | — |
| `rutas_excel.py` | 682 | Lectura de la programación en Excel (formato de la empresa) | Contiene un texto de ejemplo con datos reales (H1, `06`) |
| `rutas_imagen.py` | 169 | Lectura de la programación desde imagen (API de Claude, `ANTHROPIC_API_KEY`) | Ídem H1; sin clave no funciona |
| `ruta_puntos.py` | 282 | Puntos de la ruta: `puntos`, `resumen`, `renumerar`, `conservar`, `marcar_libre`, `cancelar`, `cambiar_peso`, `eliminar_ruta` (V99) | Orden = filas del Excel; `eliminar_ruta` exige `distribucion.ruta_eliminar` y rechaza rutas CERRADAS |
| `ruta_chofer_v73.py` | 424 | Pasos del chofer (Mi ruta) | — |
| `recorrido.py` | 64 | Recorrido/bolitas | — |
| `fleet.py` | 390 | Unidades y conductores (eliminar / dar de baja) | Baja si hay historial |
| `vehicle_checklist.py` | 355 | Checklist diario de unidades (todas las no dadas de baja, V98) | — |
| `production.py` | 1 266 | Producción general | — |
| `parte.py` | 1 431 | Partes de producción, `lines_for` (V103), `presentacion_maestra` (V100), EAN/GS1 (V101/V103), eliminar parte | Reglas del usuario: no revertir |
| `plan_semanal.py`, `plan_excel.py` | 460 / 283 | Plan semanal con el formato PROGRAMACIÓN | Granel solo por nombre en filas no-KG |
| `quality.py`, `calidad_v74.py` | 895 / 434 | Calidad; 4 pesos g/kg (V102); correcciones del Jefe/Supervisor (V103) | Historial de correcciones con motivo |
| `uploads.py` | 1 758 | Importaciones desde archivos (Excel/SAP) | Formatos reales de la empresa |
| `sap_sl.py` | 1 574 | Cliente Service Layer, cola de OV, sincronización, `write_enabled` | No escribir sin candado; sin duplicados |
| `sap_vigia.py` | 316 | Vigilante de SAP (servicio aparte) | — |
| `ov_sap.py` | 484 | OV desde SAP | — |
| `sap_liquidacion.py` | 94 | Liquidación a SAP (`sap_escritura_liquidacion`) | Candado |
| `traslado_modulo.py` | 166 | Solicitud de traslado V103: `registrar`, `enviar`, `payload`, `escritura_habilitada`, `listar` | Candado `sap_escritura_traslados`; payload **no probado** contra SAP real |
| `solicitudes_traslado.py` | 175 | Solicitudes de traslado anteriores (lectura/seguimiento) | No confundir con `traslado_modulo` |
| `attendance.py` | 368 | Personal y asistencia (alta/baja por área, V103) | Estados válidos de asistencia |

## 4. Frontend
| Archivo | Líneas | Notas |
|---|---|---|
| `app/templates/base.html` | 370 | Plantilla base, menú plegable (V77), avisos | Alto impacto |
| `app/templates/_v99_bolitas.html`, `_v99_puntos.html`, `_v99_ruta_mr.html` | — | Bolitas de entrega, puntos de ruta y Mi ruta (V99) |
| `app/templates/_v102_ficha_granos.html` | — | Ficha de control de granos en el parte |
| `app/templates/v103_solicitud_traslado.html` | — | Formulario de solicitud de traslado |
| `app/static/ux.js` | 456 | Comportamiento general de la interfaz |
| `app/static/v94.js` | 49 | Compresión de fotos > 1,2 MB en el navegador |

## 5. Pruebas y despliegue
| Archivo | Líneas | Notas |
|---|---|---|
| `tests/conftest.py` | 116 | Fixtures y parámetros que preservan reglas antiguas (`07` §2) |
| `tests/test_migraciones.py` | 14 | Modelo vs migraciones |
| `tests/test_v99.py`, `test_v102.py`, `test_v103.py` | — | Pruebas de las últimas rondas |
| `deploy/actualizar.sh` | 51 | Despliegue automático (push = producción, `08` §5) |
| `deploy/*.service`, `*.timer`, `Caddyfile`, `gunicorn.conf.py` | — | Ver `08` |
