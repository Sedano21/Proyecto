# 01 · Arquitectura del proyecto

Todo lo de este documento está **[Verificado]** en el código actual (commit `431df4c`) salvo que se indique otra cosa.

## 1. Estructura de carpetas

```
Proyecto/
├── run.py                    # arranque de desarrollo (create_app, HOST/PORT)
├── requirements.txt          # dependencias de ejecución (gunicorn se instala aparte en el servidor)
├── requirements-dev.txt      # pytest
├── alembic.ini, migrations/  # Alembic: env.py + versions/0001…0088 (revisiones con id «NNNN» secuencial)
├── app/
│   ├── __init__.py           # create_app(): configuración por variables de entorno, zona horaria, motor BD,
│   │                         #   blueprints, push, trazabilidad, hilo de verificaciones
│   ├── db.py                 # motor SQLAlchemy, SessionLocal (scoped_session), Base, recorte de textos largos
│   ├── models.py             # 147 modelos/tablas (un solo archivo, ~3 300 líneas)
│   ├── catalogs.py           # ROLES (40), PERMISSIONS (249), ROLE_PERMISSIONS, ALERT_TYPES (243), PARAMS (376),
│   │                         #   formatos, catálogos de negocio; bloques por ronda «# --- V<nn>»
│   ├── seed.py               # seed_catalogs / sync_catalogs (agrega lo nuevo del catálogo sin pisar lo configurado),
│   │                         #   seed_demo (datos ficticios), usuarios demo
│   ├── cli.py                # comandos de administración: python -m app.cli <comando> (ver 08)
│   ├── demo_*.py, simulacion_escenario.py  # datos FICTICIOS de demostración y simulación
│   ├── manual.py, manual_roles.py, actividades_rol.py  # ayuda en pantalla y «Mis actividades» por rol
│   ├── services/             # 170 módulos de lógica de negocio (sin Flask salvo excepciones puntuales)
│   ├── views/                # 30 módulos de vistas: blueprints + common.py (sesión, permisos, CSRF, act())
│   ├── templates/            # 274 plantillas Jinja2 (base.html = menú lateral por permisos)
│   └── static/               # style.css, ux.js, app.js, sw.js (service worker/PWA), vNN.js por ronda, img/
├── tests/                    # 112 archivos pytest (conftest.py crea una base nueva por prueba)
├── deploy/                   # systemd, gunicorn, Caddy, actualización automática, respaldos, VPN/túnel SAP
├── scripts/                  # respaldo/restauración PostgreSQL, gen_docs.py
├── docs/                     # especificación, decisiones, documentos por ronda (NN_RONDA_*), capacitación
├── sample_data/              # 10 Excel FICTICIOS de ejemplo para cargas
└── instance/                 # (ignorado por Git) base SQLite local, secret_key, uploads, vapid, respaldos
```

## 2. Capas y responsabilidades

```mermaid
flowchart TB
  subgraph Presentación
    T[templates/*.html Jinja2 + static/*.js]
  end
  subgraph Vistas["app/views (Flask blueprints)"]
    C[common.py: current_user, perm_required, CSRF, act(), paginate]
    BP[blueprints: main, com, alm, prod, cal, dist, v22, v24, ...]
  end
  subgraph Servicios["app/services (reglas de negocio)"]
    CORE[core.py: param/set_param, audit, has_perm, roles_of, BusinessError]
    DOM[orders, stock, picking, distribution, production, parte, quality, ...]
    INT[sap_sl, sap_vigia, uploads, rutas_imagen, push, mailer, geosat, m365]
    AL[alerts.py]
  end
  subgraph Datos
    M[models.py] --> DBX[db.py SessionLocal]
  end
  T --> BP --> C
  BP --> DOM
  DOM --> CORE
  DOM --> AL
  DOM --> M
  INT --> M
```

- **Vistas** (`app/views`): leen el formulario/consulta, comprueban permiso (`@perm_required(...)` exige *al menos uno*
  de los permisos indicados; `vista.total` permite GET de solo consulta a gerencias), llaman a un servicio y responden.
  El patrón obligatorio para acciones es `return act(lambda: servicio(...), "mensaje OK", url_destino)`: `act()`
  hace `commit` si todo va bien, `rollback` + `flash(error)` ante `BusinessError`/`ValueError`/`TypeError`.
- **Servicios** (`app/services`): toda regla de negocio, validación y permiso fino (`has_perm(user, ...)` → doble
  control). Lanzan `core.BusinessError("mensaje en español")` para errores de usuario. Registran `core.audit(...)` y
  emiten alertas con `alerts.emit(...)`. No hacen `commit` (lo hace la vista vía `act()`), salvo procesos de fondo/CLI.
- **Modelos** (`app/models.py`): SQLAlchemy 2 tipado (`Mapped[...]`). Mucha información flexible en columnas `JSON`
  (p. ej. `Route.carga_libre`, `Route.cambios`, `ProductionReport.controles_calidad`, `QualityRecord.datos`).
- **Catálogos y parámetros**: `catalogs.py` define el catálogo inicial; en la base viven las tablas `roles`,
  `permissions`, `role_permissions`, `alert_types`, `params` (+ `param_history`). El sistema lee siempre de la base
  (`core.param(clave, defecto)` con caché por solicitud); `set_param` versiona y audita.

## 3. Arranque y ciclo de una solicitud

```mermaid
sequenceDiagram
  participant N as Navegador
  participant F as Flask (common.install)
  participant V as Vista
  participant S as Servicio
  participant D as BD
  N->>F: solicitud (cookie de sesión)
  F->>F: _load_user: g.user=current_user(), límites (limites.revisar), g.perms=user_perms(), check_csrf()
  F->>F: access_gate: aviso de datos (Ley 29733) / cambio de contraseña
  F->>V: endpoint (perm_required)
  V->>S: act(lambda: servicio(g.user, ...))
  S->>D: consultas / cambios + audit() + alerts.emit()
  V->>D: commit (o rollback ante BusinessError)
  V-->>N: redirect + flash  |  render_template
```

`create_app()` (`app/__init__.py`): fija la zona horaria (`APP_TZ`, por defecto America/Lima), configura desde
variables de entorno (ver `08`), crea tablas solo si `SCHEMA_AUTO_CREATE != "0"` (en el servidor = 0, manda Alembic),
registra blueprints (`views/__init__.register_views`), inicia push, instala la **trazabilidad general**
(`services/audit_trail.install`: todo alta/cambio/baja hecho por un usuario queda en `audit_log` con valor anterior y
nuevo; nunca el `password_hash`) y arranca el **hilo de verificaciones** (`services/scheduler.start_background`, cada
`CHECK_INTERVAL_MIN` minutos, con candado de archivo para que solo un proceso las ejecute).

## 4. Autenticación y autorización

```mermaid
flowchart LR
  L[/login/] -->|usuario+contraseña\nLOCAL_LOGIN != 0| P{hash Werkzeug\ncheck_password_hash}
  L -->|Microsoft 365| MS[views/m365.py MSAL\nM365_CLIENT_ID/SECRET/REDIRECT_URI]
  P -->|ok| SES[session uid]
  P -->|fallos| BL[bloqueo temporal\nUser.bloqueado_hasta / _FAILS]
  MS --> SES
  SES --> G[access_gate: aviso de datos / cambio de clave / vigencia]
  G --> PERM[g.perms = permisos de roles_of(user)\nrol + permisos_de (usuario dual) + roles_equivalentes]
  PERM --> V[@perm_required en vistas]
  PERM --> S2[has_perm en servicios]
```

- Usuarios en `users` (`role_code`, `activo`, `password_hash`, `debe_cambiar_clave`, `clave_ts`, `bloqueado_hasta`,
  `aviso_aceptado`, `vendedores_sap`…). Permisos = `role_permissions` de los roles devueltos por `core.roles_of(user)`.
- **Alcance por usuario** (`param produccion_alcance_usuarios`, `core.user_scope`): líneas de producción, perfil
  adicional (`permisos_de`), registro de asistencia. Desde V103 el alcance de líneas **no** limita a JEFE_PRODUCCION ni a
  ASIST_PRODUCCION (`services/parte.lines_for`).
- **Ámbito por almacén** (`core.warehouse_scopes`, `check_warehouse_scope`): p. ej. supervisores 1560 vs 1524.
- CSRF: token en sesión (`_csrf`), obligatorio en todo POST (`form _csrf` o cabecera `X-CSRF`). Las plantillas usan `{{ csrf() }}`.
- Cookies: HttpOnly, SameSite=Lax, Secure si `SESSION_COOKIE_SECURE=1`.

## 5. Base de datos
SQLite (desarrollo/pruebas; `PRAGMA foreign_keys=ON`) o PostgreSQL (servidor) según `DATABASE_URL`. Esquema por
Alembic en el servidor. Ver `03_DATABASE_AND_DATA_MODEL.md`.

## 6. Integraciones (detalle en `04`)
| Integración | Módulo | Notas |
|---|---|---|
| SAP Business One Service Layer | `services/sap_sl.py` (`ServiceLayer`, `rows_*`, `sync`, `push_*`), `sap_vigia.py` (servicio aparte), `ov_sap.py`, `guias_sunat.py`, `ingresos_sap.py`, `prefacturas.py`, `sap_liquidacion.py`, `traslado_modulo.py`, `solicitudes_traslado.py` | lectura periódica; escritura solo autorizada por parámetros |
| Microsoft 365 | `views/m365.py` (msal) | ingreso con cuenta corporativa |
| Notificaciones push | `services/push.py` (pywebpush, VAPID) | alertas ALTA/MEDIA por defecto (`push_prioridades`) |
| Correo | `services/mailer.py` + `EmailOutbox` | solo si `correo_habilitado` y SMTP configurado |
| GEOSATELITAL | `services/geosat.py` | posiciones de flota (si el proveedor entrega API) |
| API de Claude (Anthropic) | `services/rutas_imagen.py` | lectura de la programación de distribución desde una foto |
| Mapas | `services/maps.py` | enlace Google Maps; API opcional `GOOGLE_MAPS_API_KEY` |
| Tipo de cambio | `services/tipo_cambio.py` | **[No verificado]** fuente exacta (docs/40 menciona SUNAT) |

## 7. Procesos en segundo plano
- **Hilo de verificaciones** (`scheduler.run_checks`): alertas automáticas por tiempo (OV retrasadas, vencimientos,
  tipo de cambio, frescura de cargas…), cada verificación en su propia transacción.
- **Vigilante de SAP** (`python -m app.cli sap-vigilar`, unidad `deploy/operaciones-sap.service`): cada minuto pregunta
  a SAP qué cambió y trae solo eso (`services/sap_vigia.py`).
- **Actualización automática** (`deploy/operaciones-actualizar.timer`, cada 5 min): ver `08`.

## 8. Frontend
Render del servidor con Jinja2; menú lateral en `templates/base.html` filtrado por permisos (`ve('perm')`/`can('perm')`).
JS sin framework: `static/ux.js` (comportamientos generales: búsqueda en selects, validación en vivo del parte,
recarga periódica `data-refresh`, confirmaciones), `static/app.js`, `sw.js` (PWA + push) y archivos por ronda
(`v14.js` … `v94.js`; p. ej. `v94.js` acumula fotos de inputs múltiples y comprime imágenes > 1,2 MB a 1920 px).
Estilos en `static/style.css` (variables CSS; bloques por ronda al final).

## 9. Dependencias importantes entre componentes (críticas)
```mermaid
flowchart LR
  OV[orders] --> ST[stock: reservas/lotes]
  ST --> PK[picking]
  PK --> DS[despacho: carga, vistos buenos]
  DS --> DI[distribution / rutas_manual / ruta_puntos]
  DI --> RC[ruta_chofer_v73: Mi ruta]
  OV --> SAP[sap_sl push/pull]
  SAP --> OVS[ov_sap: estado con guías/facturas SAP]
  PR[production/parte/plan_semanal] --> ST
  QA[quality/calidad_v74] --> ST
  ALL[(todos)] --> AL[alerts.emit]
  ALL --> AU[core.audit]
  ALL --> PA[core.param]
```
Cualquier cambio en `core.py`, `alerts.py`, `stock.py`, `orders.py`, `distribution.py`, `sap_sl.py`, `common.py`,
`models.py` o `catalogs.py` afecta a todo el sistema: ver `10_CRITICAL_RULES_AND_DO_NOT_CHANGE.md`.
