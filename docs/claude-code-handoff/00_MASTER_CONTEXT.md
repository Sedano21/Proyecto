# 00 · Contexto maestro del proyecto (transferencia a otra cuenta de Claude Code)

> Documento principal de continuidad. Generado el 02-dic-2026 a partir del código del repositorio, del historial de Git
> disponible y del contexto de las conversaciones de la cuenta original. **No se modificó código para producirlo.**
> Convenciones de este paquete: **[Verificado]** = comprobado en el código/Git en esta sesión; **[Conversación]** = solo
> consta en el historial de conversaciones; **[No verificado]**, **[Pendiente de confirmación]**, **[Inferencia técnica]**.

## 1. Qué es el proyecto

**Nombre:** Módulo de Operaciones – Corporación Productiva («Sistema de Automatización – Módulo de Operaciones»).
**Propósito [Verificado, README y docs/02]:** digitalizar los procesos operativos de una empresa peruana de granos,
menestras y alimentos envasados (producto terminado PT, materia prima MP, granel GR, material MQ) especificados en el
*Informe Funcional del Módulo de Operaciones v1.0 (9-oct-2026)*: órdenes de venta (OV) y su cobertura con stock,
reservas, picking y despacho, distribución (rutas, choferes, entregas), producción (plan, partes, liquidaciones),
calidad (formatos REG-*, certificados, fumigación), abastecimiento/compras/importaciones, alertas y tareas por rol,
indicadores e informes para gerencia, todo integrado con **SAP Business One (Service Layer)** de la empresa.

**Problema que resuelve:** la operación se coordinaba con Excel, correo y SAP por separado; el módulo centraliza los
flujos entre áreas (Comercial, Almacén, Producción, Calidad, Distribución, Logística, Finanzas, Gerencia, Seguridad,
Mantenimiento) con reglas de negocio, aprobaciones, trazabilidad y alertas.

**Estado actual [Verificado + Conversación]:** en **marcha blanca** (uso real por el personal desde el 01-dic-2026).
Versión funcional en la rama `claude/automatizacion-corporativa-app-1cu2g5` (último commit `431df4c`, ronda **V103**).
Suite de pruebas: **938 pasadas, 1 omitida** (corrida completa del 01/02-dic-2026 sobre el commit de V103, SQLite).
El servidor productivo (AWS Lightsail, PostgreSQL) **no es accesible desde la cuenta original**: todo cambio de datos en
producción lo hacen los usuarios con herramientas del propio sistema.

## 2. Arquitectura en una página [Verificado]

Monolito **Flask 3 + SQLAlchemy 2 + Jinja2** (render del lado del servidor, JS ligero sin framework), base **SQLite**
en desarrollo/pruebas y **PostgreSQL** en el servidor, migraciones **Alembic** (`migrations/versions/0001…0088`).
Capas: `app/views/*` (blueprints Flask, 307 reglas de URL) → `app/services/*` (170 módulos de lógica de negocio) →
`app/models.py` (149 tablas) vía `app/db.py`. Catálogos de negocio (roles, permisos, tipos de alerta, parámetros) en
`app/catalogs.py`, sembrados en la base por `app/seed.py`. Integraciones: SAP B1 Service Layer (`services/sap_sl.py`,
`sap_vigia.py`), Microsoft 365 (MSAL), notificaciones push (VAPID), GEOSATELITAL, API de Claude para leer imágenes de
programación de rutas, SMTP opcional. Despliegue: gunicorn + Caddy + systemd, actualización automática desde GitHub.

```mermaid
flowchart LR
  U[Navegador / celular PWA] -->|HTTPS| C[Caddy] --> G[gunicorn run:app]
  G --> F[Flask app/__init__.create_app]
  F --> V[app/views/* blueprints]
  V --> S[app/services/* lógica de negocio]
  S --> M[app/models.py + app/db.py]
  M --> DB[(PostgreSQL servidor / SQLite local)]
  S -->|lectura/escritura autorizada| SAP[SAP B1 Service Layer]
  VG[operaciones-sap.service\napp.cli sap-vigilar] --> S
  F -->|hilo cada minuto| SCH[services/scheduler.run_checks]
  S --> AL[services/alerts.emit → Alert/AlertEvent → push/correo]
  S --> AU[services/core.audit + audit_trail → AuditLog]
```

## 3. Tecnologías principales [Verificado, requirements.txt]
Python 3.13 (entorno local `.venv`), Flask ≥3, SQLAlchemy ≥2, Werkzeug ≥3, Alembic ≥1.13, openpyxl, psycopg 3,
msal, pypdf, fpdf2, python-pptx, pywebpush/py-vapid, cryptography, anthropic ≥1. Pruebas: pytest ≥8. Producción:
gunicorn, Caddy, PostgreSQL (16 según docs), systemd.

## 4. Módulos existentes (por blueprint) [Verificado]
| Blueprint | Prefijo | Área |
|---|---|---|
| `main` | `/` | acceso, inicio/tablero, alertas, configuración, usuarios y permisos, auditoría, exportación, Sistemas |
| `com` | `/ov` | Comercial: OV, clientes, catálogo, precios, cotizaciones, OV vs guías SAP |
| `alm` | `/almacen` | Almacén: stock y lotes, cargas Excel/SAP, picking, movimientos, carga de unidades |
| `prod` | `/produccion` | Producción: plan (diario/semanal/mensual), partes, monitoreo, liquidaciones, asistencia |
| `cal` | `/calidad` | Calidad: formatos/registros, certificados, en la línea, fumigación |
| `dist` | `/distribucion` | Distribución: programación y rutas, flota, Mi ruta (chofer), checklists, recorridos |
| `buy` | `/abastecimiento` | Compras / reposición |
| `sup` | `/suministro` | Abastecimiento/suministro |
| `v22` | `/operacion` | Rutas manuales, personal/ausencias, devoluciones, tickets, solicitudes de traslado SAP, ingresos SAP |
| `mant2` | `/planta` | Mantenimiento de planta y limpieza |
| `mant` | `/mantenimiento` | Mantenimiento |
| `v23` | `/analisis` | Demanda proyectada |
| `v24` | `/gestion` | Compras nacionales, importaciones, costos, «Cómo va la empresa» |
| `rep` | `/informes` | Informes y tableros |
| `fin` / `fac` | `/finanzas`, `/facturacion` | Finanzas, pre-facturas y regularización SUNAT |
| `seg` | `/seguimiento` | Seguimiento interno (con permiso): expedientes por cliente, desempeño del equipo y de personas, nivel de servicio |
| `chat`, `mb`, `m365`, `sim`, `v29`, `v30` | varios | chat interno, marcha blanca, Microsoft 365, simulación, rondas V29/V30 |

## 5. Funcionalidades
- **Implementadas [Verificado por pruebas]:** ver `02_BUSINESS_LOGIC.md` (flujos) y `docs/03_MATRIZ_TRAZABILIDAD.md`
  + `docs/NN_RONDA_*.md` (una por ronda, V7…V103). Las últimas rondas (V88–V103) se resumen en `05_DEVELOPMENT_HISTORY.md`.
- **Parcialmente implementadas / dependen de configuración del servidor:** envío de solicitudes de traslado a SAP
  (V103: requiere parámetros; payload no probado contra SAP real), lectura de programación por imagen (requiere
  `ANTHROPIC_API_KEY`), emparejamiento GS1↔SAP con datos reales (no probado con el maestro real), Microsoft 365
  (falta registrar la app en el tenant según docs/09 S4 — **[No verificado]** si ya se hizo). Ver `09_PENDING_WORK_AND_ROADMAP.md`.

## 6. Decisiones críticas (resumen; detalle en `10_CRITICAL_RULES_AND_DO_NOT_CHANGE.md`)
1. **Lo cargado manda:** la programación de rutas subida en Excel/imagen o a mano prima sobre las propuestas automáticas.
2. **SAP:** escritura solo si el parámetro de escritura del tipo está activo y la base figura en `sap_escritura_empresas`.
3. **Datos:** solo datos ficticios en demo y pruebas; nunca se suben al repositorio datos reales ni los archivos que
   envía el usuario (solo enseñan formatos).
4. **Permisos por rol** (catálogo + tabla `role_permissions`), doble control (vista con `perm_required` y servicio con `has_perm`).
5. **Toda acción de negocio** pasa por un servicio que valida, audita (`core.audit`) y lanza `BusinessError` con mensaje
   en español para el usuario; las vistas usan `common.act()` (commit/rollback + flash).
6. **Migraciones Alembic secuenciales** (`0001`…`0088`) y prueba `tests/test_migraciones.py` que exige coincidencia modelo↔migraciones.
7. **Hora de Perú** (`APP_TZ`, por defecto America/Lima) para toda fecha/hora.

## 7. Restricciones e instrucciones vigentes del usuario [Conversación]
- «No inventes requerimientos, reglas, datos, perfiles ni permisos. No omitas funcionalidades documentadas sin registrar
  el motivo. No modifiques los documentos originales. No afirmes que una función está implementada si no lo está. No
  afirmes que el sistema está listo para producción sin las verificaciones correspondientes. No realices acciones
  destructivas ni conexiones productivas sin autorización. Toma las decisiones técnicas que puedas justificar sin
  consultarme cada detalle. Solicita mi intervención únicamente cuando una decisión de negocio o una limitación real
  impida continuar.»
- Datos ficticios solo en demo y pruebas; nunca subir nombres, clientes, precios, firmas, placas, correos, DNI, facturas,
  OC ni RUC reales. Los archivos que sube el usuario (Excel, PDF, imágenes) solo enseñan formatos: no se suben; se
  copian al scratchpad y se leen con `python -I`.
- Credenciales solo en variables de entorno del servidor.
- Reglas de producto: «todo debo poder verlo desde el módulo»; diseño apto para celular; **fotos sin límite de cantidad
  como regla general**.
- Responder al usuario **en español**; usar «they/them» para personas; no incluir identificadores de modelo en artefactos.
- Flujo Git: rama `claude/automatizacion-corporativa-app-1cu2g5`; `git push -u origin <rama>`; **no crear PR** salvo que
  se pida; mensajes de commit con las líneas de atribución que indique el entorno.
- La cuenta original no tiene acceso a la base de producción: las eliminaciones/correcciones de datos del servidor las
  hacen los usuarios con herramientas que se construyen en el sistema (p. ej. «Eliminar ruta», «Eliminar este parte»).

## 8. Instrucciones para la segunda cuenta
1. Lea en este orden: este documento → `10_CRITICAL_RULES_AND_DO_NOT_CHANGE.md` → `01_PROJECT_ARCHITECTURE.md` →
   `02_BUSINESS_LOGIC.md` → `08_ENVIRONMENT_AND_DEPLOYMENT.md` → `07_TESTING_AND_VALIDATION.md` → `09_PENDING_WORK_AND_ROADMAP.md`.
   Como consulta según la tarea: `03_DATABASE_AND_DATA_MODEL.md` (antes de tocar el esquema), `04_API_AND_INTEGRATIONS.md`
   (rutas, permisos y SAP), `06_AUDIT_AND_SECURITY.md` (hallazgos H1–H7), `11_FILE_BY_FILE_REFERENCE.md`.
2. **Cada push a la rama se despliega solo en producción** (timer de 5 min que hace `git merge --ff-only`, `alembic
   upgrade head` y reinicia; ver `08`). Antes de hacer push: pruebas relacionadas + suite completa en verde.
3. Antes de cambiar algo, busque la ronda que lo introdujo (`grep -rn "V<nn>" app` y `docs/NN_RONDA_*.md`) y su prueba
   (`tests/test_v<nn>.py`): las reglas viejas se conservan probadas; si una nueva instrucción del usuario cambia una
   regla, actualice la prueba antigua indicando la ronda (ejemplo real: V103 cambió `tests/test_ronda_23oct.py`).
4. Para cada ronda nueva: código + migración (si hay modelo) + catálogo (`catalogs.py`, bloque «V<nn>») + prueba
   `tests/test_v<nn>.py` + documento `docs/NNN_RONDA_V<nn>_*.md` + fila en `README.md` + suite completa + commit + push.
5. No ejecute la suite completa mientras edita archivos: se obtienen fallos falsos (pasó en esta cuenta).

## 9. Documentos de esta transferencia
| Archivo | Contenido |
|---|---|
| `00_MASTER_CONTEXT.md` | este documento |
| `01_PROJECT_ARCHITECTURE.md` | estructura, capas, componentes, autenticación/autorización, flujos (Mermaid) |
| `02_BUSINESS_LOGIC.md` | lógica de negocio por módulo |
| `03_DATABASE_AND_DATA_MODEL.md` | modelo de datos: 149 tablas con PK/FK, 285 claves foráneas, unicidad y cascadas, tablas críticas, relaciones frágiles, precauciones y cadena de migraciones 0001→0088 con dependencias |
| `04_API_AND_INTEGRATIONS.md` | 307 rutas HTTP con método, funcionalidad, acceso/permisos, parámetros, respuesta y errores; autenticación y validaciones; SAP (lecturas, escrituras con candados, parámetros, dependencias); funciones no verificadas contra servicios reales |
| `05_DEVELOPMENT_HISTORY.md` | historial reconstruido (Git desde 26-oct-2026 + conversaciones) |
| `06_AUDIT_AND_SECURITY.md` | auditorías previas, controles, hallazgos H1–H7 con ficha (ubicación, evidencia, riesgo, estado, recomendación, validación en servidor), permisos por rol (tabla generada) |
| `07_TESTING_AND_VALIDATION.md` | pruebas, comandos, resultados conocidos |
| `08_ENVIRONMENT_AND_DEPLOYMENT.md` | entorno, variables (solo nombres), despliegue |
| `09_PENDING_WORK_AND_ROADMAP.md` | pendientes acordados y propuestas |
| `10_CRITICAL_RULES_AND_DO_NOT_CHANGE.md` | reglas críticas y lo que no debe romperse |
| `11_FILE_BY_FILE_REFERENCE.md` | índice técnico de archivos importantes |
| `TRANSFER_VALIDATION.md` | lista de verificación de la transferencia |

Documentación previa del repositorio que sigue siendo fuente: `README.md` (índice de rondas), `docs/02`–`docs/10`
(especificación, matriz de trazabilidad, modelo de datos, perfiles/permisos, instalación, seguridad, TO-BE),
`docs/41` (auditoría y simulación), `docs/43`–`44` (servidor Lightsail), `docs/48` (configuración de marcha blanca) y
`docs/NN_RONDA_*.md`. **Algunas de esas cifras están desactualizadas** (p. ej. el README dice «489 pruebas» y «prototipo
v0.6»): prevalece lo indicado en este paquete, verificado contra el código actual.
