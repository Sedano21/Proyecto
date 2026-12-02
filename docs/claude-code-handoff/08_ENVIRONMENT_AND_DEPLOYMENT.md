# 08 · Entorno y despliegue

> Nunca se escriben valores de secretos. Las variables se listan **solo por nombre** (extraídas del código con
> `os.environ` y de `deploy/operaciones.env.example`).

## 1. Requisitos
- Python **3.13** (versión del `.venv` usado en la cuenta original; **[No verificado]** la versión del servidor).
- Dependencias: `requirements.txt` (Flask, SQLAlchemy, openpyxl, Werkzeug, psycopg, Alembic, msal, pypdf, fpdf2,
  python-pptx, pywebpush, py-vapid, cryptography, anthropic) y `requirements-dev.txt` (pytest). En el servidor además
  `gunicorn` (lo instala `deploy/actualizar.sh`).
- Servidor (según `deploy/instalar_ubuntu.sh` y `docs/43–44`): Ubuntu, PostgreSQL, Caddy (HTTPS Let's Encrypt), systemd,
  git; AWS Lightsail. **[No verificado]** el estado actual de esa máquina (no hay acceso desde la cuenta original).

## 2. Desarrollo local
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
python -m app.cli demo          # tablas + catálogos + datos FICTICIOS (SQLite en instance/)
python run.py                   # http://127.0.0.1:5000 (HOST/PORT configurables)
```
`instance/` (ignorado por Git) guarda `operaciones.db`, `secret_key`, `uploads/`, `vapid_privada.pem`, respaldos y el
candado `verificaciones.lock`. `python -m app.cli reset-demo` borra y recrea la base demo (solo SQLite local).

## 3. Variables de entorno (solo nombres)
| Grupo | Variables |
|---|---|
| Núcleo | `SECRET_KEY`, `DATABASE_URL`, `UPLOAD_DIR`, `MAX_UPLOAD_MB`, `SESSION_COOKIE_SECURE`, `DEMO_MODE`, `SCHEMA_AUTO_CREATE`, `APP_VERSION`, `APP_TZ`, `PROXY_HOPS`, `CHECK_INTERVAL_MIN`, `HOST`, `PORT`, `LOCAL_LOGIN`, `PASSWORD_HASH_METHOD` (solo pruebas) |
| SAP Service Layer | `SAP_SL_URL`, `SAP_SL_COMPANY`, `SAP_SL_USER`, `SAP_SL_PASSWORD`, `SAP_SL_CA`, `SAP_SL_HUELLA`, `SAP_SL_VERIFY`, `SAP_SL_TIMEOUT`, `SAP_SYNC_MIN`, `SAP_SYNC_USER`, `SAP_VIGIA_SEG` |
| Microsoft 365 | `M365_TENANT_ID`, `M365_CLIENT_ID`, `M365_CLIENT_SECRET`, `M365_REDIRECT_URI` |
| Correo | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_TLS` |
| Push | `VAPID_SUB` |
| IA (lectura de imágenes de rutas) | `ANTHROPIC_API_KEY`, `RUTAS_IMAGEN_MODELO` |
| GEOSATELITAL / mapas | `GEOSAT_API_URL`, `GEOSAT_TOKEN`, `GEOSAT_USER`, `GEOSAT_PASSWORD`, `GOOGLE_MAPS_API_KEY` |
| Rendimiento y límites | `GUNICORN_WORKERS`, `GUNICORN_THREADS`, `LIMITE_USUARIO_MIN`, `LIMITE_IP_MIN`, `LIMITE_LOGIN_MIN`, `LENTA_SEG` |
| Respaldos / simulación | `RESPALDO_DIR`, `RESPALDO_S3`, `SIMULACION_HABILITADA` (no definir en producción) |
| Pruebas | `TEST_DATABASE_URL`, `TEST_MIGRATIONS_URL` |

Ubicación en el servidor (según `deploy/operaciones.env.example`): `/etc/operaciones/operaciones.env`, permisos 600.

## 4. Comandos de administración (`python -m app.cli <comando>`) [Verificado en `app/cli.py`]
`init` (tablas y catálogos, agrega lo nuevo sin pisar lo configurado) · `demo` / `reset-demo` / `demo-dia` (solo
ficticio) · `esquema` (compara base vs modelo) · `verificar` (verificaciones periódicas) · `sap-probar`,
`sap-diagnostico`, `sap-traer TIPO USUARIO`, `sap-vigilar` (servicio), `sap-series`, `sap-consulta-stock` ·
`crear-usuario`, `usuarios`, `clave <usuario>`, `eliminar-usuario <usuario> [--confirmar]` · `cargas`, `carga <n>` ·
`muestras <carpeta>` · `simulacion generar|validar|estado|limpiar|regenerar` · `depurar [--aplicar]`.

## 5. Despliegue en el servidor (según los archivos de `deploy/`; **[No verificado]** en la máquina)
| Archivo | Función |
|---|---|
| `deploy/operaciones.service` | gunicorn `run:app` con `deploy/gunicorn.conf.py` (127.0.0.1:8000, gthread, workers = CPU+1, 4 hilos, timeout 120 s) |
| `deploy/operaciones-sap.service` | `python -m app.cli sap-vigilar` (vigilante de SAP) |
| `deploy/operaciones-actualizar.service` + `.timer` | **cada 5 minutos** ejecuta `deploy/actualizar.sh` |
| `deploy/actualizar.sh` | `git fetch` de la rama `claude/automatizacion-corporativa-app-1cu2g5` (variable `RAMA`); si hay cambios: exige `alembic_version` en la base, `git merge --ff-only`, **respaldo `pg_dump`** en `/var/backups/operaciones`, `pip install -r requirements.txt gunicorn`, `alembic upgrade head`, `app.cli init`, `app.cli esquema`, instala/reinicia servicios y comprueba `/login`; si no responde, **vuelve al commit anterior** (la base queda migrada; hay respaldo) |
| `deploy/Caddyfile` | HTTPS automático, gzip, proxy a 127.0.0.1:8000, límites de tiempo; `request_body max_size 25MB` |
| `deploy/instalar_ubuntu.sh`, `deploy/app.sh`, `deploy/verificar_servidor.sh` | instalación inicial, ejecutar comandos con las variables del servidor, verificación |
| `deploy/respaldo_s3.sh`, `scripts/respaldo_postgres.sh`, `scripts/restaurar_prueba.sh` | respaldos y prueba de restauración |
| `deploy/vpn/*`, `deploy/tunel_sap.bat`, `deploy/rdp/*` | VPN WireGuard/túnel hacia el Service Layer de SAP y guardián de sesión remota (plantillas con marcadores, sin claves) |
| `deploy/logrotate-operaciones`, `deploy/postgresql-operaciones.conf` | rotación de registros y ajustes de PostgreSQL |

```mermaid
sequenceDiagram
  participant Dev as Claude Code (rama)
  participant GH as GitHub
  participant T as timer 5 min (servidor)
  participant A as actualizar.sh
  Dev->>GH: git push (rama claude/automatizacion-corporativa-app-1cu2g5)
  T->>A: ejecutar
  A->>GH: git fetch
  A->>A: pg_dump (respaldo) → merge --ff-only → pip install → alembic upgrade head → app.cli init → esquema
  A->>A: reinicia operaciones y operaciones-sap; prueba /login
  A-->>A: si falla: git reset al commit anterior y reinicia
```

**Consecuencia crítica:** cada `git push` a esa rama llega a producción en ≤ 5 minutos y ejecuta migraciones.

## 6. Observaciones de entorno detectadas en esta transferencia
- **Límite de subida:** la app acepta hasta `MAX_UPLOAD_MB` = 300 MB (V94, muchas fotos), pero el `Caddyfile` del
  repositorio limita el cuerpo a **25 MB**. Si el servidor usa ese Caddyfile, los envíos de más de 25 MB serían
  rechazados por Caddy antes de llegar a la app (el navegador comprime fotos > 1,2 MB, `static/v94.js`, lo que reduce
  el riesgo). **[No verificado]** la configuración real del servidor.
- En el entorno de la cuenta original no se podía instalar paquetes con `pip` y no había acceso a la base de producción.
