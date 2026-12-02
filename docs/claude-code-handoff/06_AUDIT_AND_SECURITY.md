# 06 · Auditoría y seguridad

Se distinguen: **auditorías realizadas** (con su documento), **hallazgos confirmados** (verificados en esta
transferencia) y **recomendaciones pendientes**.

## 1. Auditorías realizadas anteriormente
| Fecha | Alcance | Documento | Resultado |
|---|---|---|---|
| ≤ oct-2026 | Requisitos de seguridad e infraestructura (controles incluidos y requisitos S1–S16 a aprobar por TI) | `docs/09_SEGURIDAD_INFRAESTRUCTURA.md` | Lista de controles y requisitos; varios marcados «Definido» |
| 07-nov-2026 | Auditoría del módulo (estados, reglas, inconsistencias) + simulación de 14 días en entorno de pruebas | `docs/41_SIMULACION_AUDITORIA.md`, `docs/42_INFORME_EJECUTIVO_SIMULACION.md` | 9 hallazgos: 2 corregidos (entrega parcial, cambio de unidad), 1 mejorado (filtros), 6 «informados» |
| 04-nov-2026 | Prueba de carga y capacidad, límites contra abusos | `docs/35_RONDA_V20_…` | Límites por usuario/IP/login |
| 26-nov-2026 (V76-6) | Reingeniería: diagnóstico y propuesta (fases 1–3) | publicada como artefacto en la cuenta original; **[No verificado]** si existe copia en el repositorio | Propuesta; **[Pendiente de confirmación]** su ejecución |
| 30-nov-2026 (V86) | «Revisión de errores en todo el código» y recorrido de pantallas con identificador sin errores 500 | Git (`V86: recorrido de pantallas…`), `docs/99` | Correcciones en V86 |

Hallazgos de `docs/41 §1.5` marcados «Informado» (no corregidos en esa fecha; **[No verificado]** si se corrigieron después):
4 «Mover parada» deja la ruta de origen vacía como PROPUESTA · 5 indicador de entregas parciales cuenta solo un subtipo ·
6 entrega parcial sin conformidad del receptor · 7 numeración de certificados por conteo (se repite si se borra uno) ·
8 `DEMO_MODE` vale 1 por defecto · 9 indicadores mezclan demostración y simulación.

## 2. Controles de seguridad implementados [Verificado en código]
- **Autenticación:** contraseñas con hash de Werkzeug (`generate_password_hash`; en pruebas `PASSWORD_HASH_METHOD`
  rápido); bloqueo tras `clave_intentos_bloqueo` (defecto 5) fallos durante `clave_minutos_bloqueo` (defecto 15; 0 =
  bloqueo hasta que Sistemas desbloquee); control adicional de intentos para usuarios inexistentes; cambio de
  contraseña obligatorio (`debe_cambiar_clave`) y vigencia (`clave_dias_vigencia`); aviso de datos personales (Ley
  29733) obligatorio (`aviso_datos_version`); ingreso con Microsoft 365 (MSAL) y `LOCAL_LOGIN=0` para desactivar el
  local. Redirección tras el ingreso solo a rutas internas (docs/09).
- **Sesión:** cookie HttpOnly, SameSite=Lax, Secure con `SESSION_COOKIE_SECURE=1`; `SECRET_KEY` por variable o archivo
  `instance/secret_key` (fuera de Git).
- **CSRF:** obligatorio en todo POST (`views/common.check_csrf`).
- **Autorización:** `perm_required` + `has_perm` (doble control); `vista.total` solo para GET; ámbito por almacén y alcance
  por usuario. Permisos «exclusivos» recientes: `distribucion.ruta_eliminar` (4 perfiles), `produccion.parte_eliminar`
  (Jefe de Producción, Sistemas), `calidad.editar_registros` (Jefe y Supervisor de Calidad), `traslados.solicitar`.
- **Límites** (`services/limites.py`): por usuario (`LIMITE_USUARIO_MIN`, 240/min), por IP (`LIMITE_IP_MIN`, 600/min),
  login (`LIMITE_LOGIN_MIN`, 20/min) → HTTP 429.
- **Auditoría:** `core.audit` en acciones de negocio + `audit_trail` automático (valor anterior/nuevo de cada campo;
  `password_hash` nunca se registra). Eliminaciones guardan el detalle de lo borrado.
- **Archivos:** extensiones validadas por tipo de carga; nombres generados por el servidor; tamaño máximo
  `MAX_UPLOAD_MB` (defecto 300 por las fotos múltiples); las evidencias se sirven por `main.evidence` (con sesión).
- **Plantillas:** escape automático de Jinja2.
- **Errores:** sin trazas al usuario; código de fallo y detalle para Sistemas (`services/errores.py`).
- **SAP:** escritura solo con candados por parámetro + base autorizada (`04` §2); TLS con CA o huella del certificado.
- **Secretos:** solo por variables de entorno (`deploy/operaciones.env.example` sin valores; `/etc/operaciones/operaciones.env`
  en el servidor con permisos 600). Verificado: **no hay claves, tokens ni contraseñas reales en los archivos
  versionados** (búsqueda de patrones en esta transferencia); `instance/` está en `.gitignore`.

## 3. Hallazgos confirmados en esta transferencia (H1–H7)
Ninguno se corrigió durante la transferencia (la tarea prohíbe modificar código, configuración y documentos
existentes). **Estado de todos: «Abierto — sin evidencia de corrección».** Las evidencias se citan por archivo y línea
**sin reproducir los valores sensibles**.

### Resumen
| ID | Hallazgo | Riesgo | Estado | ¿Validar en el servidor? |
|---|---|---|---|---|
| H1 | Nombres y placas reales en documentación y textos de ejemplo | Medio (privacidad) | Abierto | No (está en el repositorio) |
| H2 | `DEMO_MODE` vale 1 si no se define | Alto si el servidor no lo fija | Abierto en código; mitigado por plantilla `.env` | **Sí** |
| H3 | Contraseña de demostración en `README.md` | Medio/Alto según existan usuarios demo en producción | Abierto | **Sí** |
| H4 | Despliegue automático a producción en cada push | Alto (operativo) | Abierto por diseño (con mitigaciones) | **Sí** (timer activo) |
| H5 | `rarfile-4.5-py3-none-any.whl` versionado | Bajo | Abierto | No |
| H6 | Documentación desactualizada | Bajo/Medio (confusión) | Abierto (mitigado por este paquete) | No |
| H7 | Opción `SAP_SL_VERIFY=0` desactiva la verificación TLS | Alto si se usa en producción | Abierto en código; mitigado por huella/CA y aviso de verificación | **Sí** |

### H1 · Datos reales en archivos versionados
- **Descripción:** contra la regla del usuario («nunca versionar nombres, placas… reales»), hay el nombre de un chofer
  y placas reales en documentos de rondas y una placa real usada como ejemplo en el código.
- **Ubicación:** `docs/103_RONDA_V90_PROGRAMACION_DE_DISTRIBUCION_EN_SU_FORMATO.md` (l. 15),
  `docs/106_RONDA_V94_FLOTA_Y_FOTOS_SIN_LIMITE.md` (l. 5, 25),
  `docs/108_RONDA_V97_CHOFERES_PESO_PERSONAL_Y_PLAN_EN_SU_FORMATO.md` (l. 31, 34), `app/services/rutas_excel.py:434`
  (texto de ejemplo), `app/services/rutas_imagen.py:50` (instrucciones de lectura de imagen).
- **Evidencia:** búsqueda de patrones de placa en esos archivos durante esta transferencia (valores no reproducidos).
- **Riesgo:** exposición de datos personales/operativos en el repositorio y en su historial de Git.
- **Estado:** abierto.
- **Recomendación:** en una ronda autorizada, reemplazar por datos ficticios (p. ej. «DEMO-123», «Chofer de prueba»);
  el historial de Git conservaría lo anterior (limpiar historia requiere decisión expresa del usuario).
- **Validación en servidor:** no.

### H2 · `DEMO_MODE` activo por defecto
- **Descripción:** `app/__init__.py:36` → `DEMO_MODE = os.environ.get("DEMO_MODE", "1") == "1"`. Con DEMO_MODE activo:
  se muestra `/demo/usuarios` (lista de usuarios demo con su contraseña, `views/__init__.py:183`) y se desbloquea la
  simulación (`services/simulacion.py:50`, salvo `SIMULACION_HABILITADA`).
- **Ubicación:** `app/__init__.py:36`, `app/views/__init__.py:179-193`, `app/services/simulacion.py:50`.
- **Evidencia:** código citado; `deploy/operaciones.env.example:7` trae `DEMO_MODE=0`; `deploy/verificar_servidor.sh`
  revisa esa variable. También reportado en `docs/41` §1.5 punto 8.
- **Riesgo:** si el servidor no define la variable, usuarios y datos ficticios, simulación y la página de usuarios demo
  quedarían disponibles en producción.
- **Estado:** abierto en el código (defecto inseguro); **[No verificado]** el valor real del servidor.
- **Recomendación:** confirmar `DEMO_MODE=0` en `/etc/operaciones/operaciones.env` (p. ej. con `deploy/verificar_servidor.sh`);
  con autorización, cambiar el defecto a `0`.
- **Validación en servidor:** **sí**.

### H3 · Contraseña de demostración en el README
- **Descripción:** `README.md:16` publica la contraseña común de los usuarios demo (también en `app/seed.py`,
  constante `DEMO_PASSWORD`, y visible en `/demo/usuarios` con DEMO_MODE activo).
- **Ubicación:** `README.md:16`; `app/seed.py` (`DEMO_PASSWORD`).
- **Evidencia:** lectura de los archivos (valor no reproducido aquí).
- **Riesgo:** si en la base de producción existen usuarios demo activos (`python -m app.cli demo` solo se debería usar en
  local), cualquiera que lea el repositorio podría ingresar.
- **Estado:** abierto.
- **Recomendación:** verificar en el servidor que no existan usuarios demo activos (Sistemas → Usuarios o
  `python -m app.cli usuarios`); con autorización, quitar la contraseña del README.
- **Validación en servidor:** **sí**.

### H4 · Despliegue automático en cada push
- **Descripción:** `deploy/operaciones-actualizar.timer` (`OnBootSec=2min`, `OnUnitActiveSec=5min`) ejecuta
  `deploy/actualizar.sh`, que trae la rama, hace `pg_dump`, `merge --ff-only`, `pip install`, `alembic upgrade head`,
  `app.cli init`, `esquema`, reinicia y prueba `/login`.
- **Ubicación:** `deploy/operaciones-actualizar.timer`, `deploy/operaciones-actualizar.service`, `deploy/actualizar.sh`.
- **Evidencia:** archivos citados (ver `08` §5).
- **Riesgo:** un error o una migración defectuosa llega a producción en ≤ 5 min. La vuelta atrás automática revierte el
  **código**, no la base (queda migrada; hay respaldo `pg_dump`).
- **Estado:** abierto por diseño, con mitigaciones (respaldo, comprobación de `/login`, vuelta atrás).
- **Recomendación:** suite completa en verde antes de cada push (`10` §2); para cambios de esquema, revisar la migración
  con especial cuidado; evaluar con el usuario una rama de producción separada o aprobación manual.
- **Validación en servidor:** **sí** (si el timer está activo y qué rama sigue; **[No verificado]**).

### H5 · Paquete binario versionado
- **Descripción:** `rarfile-4.5-py3-none-any.whl` está en la raíz del repositorio; ya existía en el primer commit
  disponible del clon superficial (26-oct-2026, V7).
- **Ubicación:** raíz del repositorio.
- **Evidencia:** `ls` y `git log` del archivo. No figura en `requirements.txt`; **[No verificado]** si algún código lo usa
  (la búsqueda en `app/` no encontró `import rarfile` en fuentes `.py`).
- **Riesgo:** dependencia binaria sin trazabilidad ni actualización.
- **Estado:** abierto; **[Pendiente de confirmación]** el motivo de su inclusión.
- **Recomendación:** confirmar con el usuario si es necesario; si no, retirarlo en una ronda autorizada.
- **Validación en servidor:** no.

### H6 · Documentación desactualizada
- **Descripción:** `README.md:1` dice «prototipo funcional v0.6» y `README.md:19` «489 pruebas» (actual: 913 funciones,
  938 casos aprobados en V103); `docs/09` menciona valores de bloqueo de sesión distintos de los parámetros actuales.
- **Ubicación:** `README.md` (l. 1, 19), `docs/09_SEGURIDAD_INFRAESTRUCTURA.md`.
- **Evidencia:** lectura de los archivos contrastada con el código y la última ejecución de pruebas.
- **Riesgo:** decisiones basadas en información antigua.
- **Estado:** abierto; mitigado por este paquete de transferencia, que documenta los valores actuales.
- **Recomendación:** con autorización, actualizar el README y enlazar `docs/claude-code-handoff/`.
- **Validación en servidor:** no.

### H7 · `SAP_SL_VERIFY`
- **Descripción:** `app/services/sap_sl.py:58` → `verify = os.environ.get("SAP_SL_VERIFY", "1") != "0"`: con
  `SAP_SL_VERIFY=0` no se verifica el certificado TLS del Service Layer. El código ofrece alternativas seguras: CA propia
  (`SAP_SL_CA`) o certificado fijado por huella SHA-256 (`SAP_SL_HUELLA`, `sap_sl.py:70-73`).
- **Ubicación:** `app/services/sap_sl.py:17, 58, 70-73`; `deploy/operaciones.env.example:17` («solo en pruebas»);
  `deploy/verificar_servidor.sh:88` avisa si está en 0.
- **Evidencia:** código citado.
- **Riesgo:** ataque de intermediario sobre las credenciales y datos de SAP si se usa `0` en producción.
- **Estado:** abierto en código (opción disponible); por defecto la verificación está **activa**; **[No verificado]** la
  configuración real del servidor.
- **Recomendación:** usar `SAP_SL_CA` o `SAP_SL_HUELLA`; ejecutar `deploy/verificar_servidor.sh` para confirmar que no esté en 0.
- **Validación en servidor:** **sí**.

### Observación adicional (no numerada como H)
Límite de cuerpo de `deploy/Caddyfile` (25 MB) frente a `MAX_UPLOAD_MB` (300 MB) — ver `08` §6. **[No verificado]** el
Caddyfile en uso.

## 4. Información sensible que maneja el sistema
Datos personales de trabajadores, choferes (DNI, licencias, fotos), clientes (RUC, direcciones, contactos), precios y
costos, guías/facturas, fotos de evidencias y guías firmadas. Retención configurable (`retencion_datos_personales_dias`,
`python -m app.cli depurar`) **[Pendiente]**: plazo legal por definir (docs/09 S7).

## 5. Riesgos y recomendaciones pendientes (de docs/09 y de esta revisión)
- S3 HTTPS/HSTS, S4 registro de la app en el tenant de M365, S5 matriz de permisos final validada por jefaturas,
  S7 plazos legales de retención, S8–S9 resguardo de evidencias y auditoría, S10 exposición de red, S13 contingencia,
  S15 prueba de penetración: **[No verificado]** su estado actual en el servidor.
- Aplicar H1–H7.
- Rutas sin `perm_required` (revisadas en esta transferencia, `04` §2): de las 307, 37 no lo usan; 29 exigen sesión con
  `login_required` y 8 son públicas: 5 por diseño (login, logout, manifest, service worker, estáticos) y 3 con condición
  verificada (`m365.start`/`m365.callback`: 404 sin M365 configurado; `main.demo_users`: 404 con `DEMO_MODE=0`, ver H2).
  Pendiente: confirmar con el usuario que las 29 de solo sesión deben ser visibles para todo usuario autenticado.

## 6. Apéndice · Permisos y roles que los tienen (catálogo inicial `app/catalogs.py`, generado)
> En la base del servidor la tabla `role_permissions` puede diferir (Sistemas puede configurarla y `sync_catalogs`
> solo agrega lo nuevo). 249 permisos, 40 roles.

| Permiso | Descripción | Módulo | Roles que lo tienen (catálogo inicial) |
|---|---|---|---|
| `alertas.configurar` | Configurar destinatarios/canales/urgencia de alertas | Alertas | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS |
| `alertas.gestionar` | Asignar, atender, comentar y cerrar alertas | Alertas | ASIST_ALMACEN, ASIST_DISTRIBUCION, ASIST_IMPORTACIONES, AUX_ALMACEN, COMPRAS, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_FINANZAS, COORD_LOGISTICA, COORD_VENTAS, EJECUTIVO_VENTAS, FACTURACION, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, IMPORTACIONES, JEFE_ADMIN_FINANZAS, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_MANTENIMIENTO, JEFE_OPERACIONES, JEFE_PRODUCCION, JEFE_VENTAS, LIDER_ALMACEN, SEGURIDAD, SISTEMAS, SUPERV_ALMACEN, SUPERV_CALIDAD |
| `alertas.ver` | Ver alertas propias/del rol | Alertas | ASIST_ALMACEN, ASIST_CALIDAD, ASIST_DISTRIBUCION, ASIST_IMPORTACIONES, ASIST_PRODUCCION, ASIST_VENTAS, AUX_ALMACEN, AUX_DESPACHO, COMPRAS, CONDUCTOR, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_FINANZAS, COORD_LOGISTICA, COORD_VENTAS, COSTOS_PRESUPUESTOS, EJECUTIVO_VENTAS, FACTURACION, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, IMPORTACIONES, JEFE_ADMIN_FINANZAS, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_MANTENIMIENTO, JEFE_OPERACIONES, JEFE_PRODUCCION, JEFE_VENTAS, LIDER_ALMACEN, MONTACARGUISTA, PERSONAL_LIMPIEZA, SEGURIDAD, SISTEMAS, SUPERV_ALMACEN, SUPERV_CALIDAD, TECNICO_MANTENIMIENTO |
| `alertas.ver_todas` | Ver alertas de todas las áreas | Alertas | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS |
| `almacen.consolidado` | Consolidado del picking por sede, fecha, cliente, producto y almacén (PDF y Excel) | Almacén | ASIST_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, JEFE_LOGISTICA, LIDER_ALMACEN, SUPERV_ALMACEN |
| `almacen.indicadores` | Indicadores de pedidos y operación de Almacén (pedidos de hoy y mañana, atrasos, picking, movimientos, reempaques, OTIF) | Almacén | ASIST_ALMACEN, COORD_ALMACEN, LIDER_ALMACEN, SUPERV_ALMACEN |
| `almacen.validar_ov_tardia` | Validar los pedidos grandes que entran a última hora antes de prepararlos | Almacén | ASIST_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, JEFE_LOGISTICA, LIDER_ALMACEN |
| `asistencia.area` | Ver y registrar la asistencia del personal de su propia área | General | ASIST_ALMACEN, ASIST_CALIDAD, ASIST_DISTRIBUCION, COORD_ALMACEN, COORD_DISTRIBUCION, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_MANTENIMIENTO, JEFE_OPERACIONES |
| `asistencia.todas` | Ver la asistencia de todo el personal (todas las áreas) | Gerencial | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, GESTION_HUMANA, JEFE_OPERACIONES |
| `asistencia.ver_area` | Ver la asistencia del personal de su propia área | Almacén | COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, JEFE_OPERACIONES, SUPERV_ALMACEN |
| `auditoria.reportes` | Auditoría de reportes: buscar el código único de un informe y verificar el archivo | Configuración | GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_GENERAL_ADJUNTO, SISTEMAS |
| `auditoria.ver` | Consultar bitácora de auditoría (solo Sistemas) | Configuración | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS |
| `calidad.bloquear_parte` | Bloquear / liberar un parte de producción por Calidad | Calidad | ASIST_CALIDAD, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, SUPERV_CALIDAD |
| `calidad.certificado_revisar` | Revisar, corregir y aprobar certificados | Calidad | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, SUPERV_CALIDAD |
| `calidad.editar_registros` | Editar lo que registra el Asistente de Calidad (registros, controles del proceso y ficha de granos), con historial | Calidad | JEFE_CALIDAD, SUPERV_CALIDAD |
| `calidad.especificaciones` | Subir o actualizar las especificaciones y fichas técnicas por producto (PDF o Excel) | Calidad | JEFE_CALIDAD, SUPERV_CALIDAD |
| `calidad.etiquetas` | Registrar las etiquetas que se pegan en el despacho (marca de terceros) con su foto | Calidad | ASIST_CALIDAD, JEFE_CALIDAD, SUPERV_CALIDAD |
| `calidad.evaluar_muestra` | Evaluar muestras de compras/importaciones | Calidad | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, SUPERV_CALIDAD |
| `calidad.formatos_configurar` | Configurar los puntos de los formatos de verificación | Calidad | JEFE_CALIDAD |
| `calidad.formatos_revisar` | Revisión de formatos de Calidad, reportes y consolidado (exclusivo de Calidad) | Calidad | ASIST_CALIDAD, JEFE_CALIDAD, SUPERV_CALIDAD |
| `calidad.gestion` | Quejas, no conformidades, inspecciones y visitas a almacenes externos | Calidad | ASIST_CALIDAD, JEFE_CALIDAD, SUPERV_CALIDAD |
| `calidad.liberar` | Liberar producto / cambiar estado por Calidad | Calidad | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, SUPERV_CALIDAD |
| `calidad.registrar` | Registrar datos de Calidad (formatos) | Calidad | ASIST_CALIDAD, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, SISTEMAS, SUPERV_CALIDAD |
| `calidad.revision_solicitar` | Solicitar a Calidad la revisión o liberación de un lote | Almacén | ASIST_PRODUCCION, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_PRODUCCION, SUPERV_ALMACEN |
| `calidad.ver` | Consultar registros de Calidad | Calidad | ASIST_CALIDAD, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_PRODUCCION, SISTEMAS, SUPERV_CALIDAD |
| `canales.gestionar` | Agregar canales de precios cuando sea necesario | Comercial | COORD_VENTAS, JEFE_VENTAS, SISTEMAS |
| `catalogo.fotos` | Subir fotos del catálogo de productos (solo Jefe y Gerente Comercial) | Comercial | GERENTE_COMERCIAL, JEFE_VENTAS |
| `catalogo.ver` | Ver el catálogo de productos con fotos | Comercial | ASIST_VENTAS, COORD_VENTAS, EJECUTIVO_VENTAS, GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS |
| `centros_costo.cargar` | Cargar el catálogo de centros de costo (Excel) | Finanzas | COMPRAS, COSTOS_PRESUPUESTOS, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS |
| `chat.usar` | Usar el chat interno con otros usuarios | General | ASIST_ALMACEN, ASIST_CALIDAD, ASIST_DISTRIBUCION, ASIST_PRODUCCION, AUX_ALMACEN, AUX_DESPACHO, CONDUCTOR, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_LOGISTICA, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_MANTENIMIENTO, JEFE_OPERACIONES, JEFE_PRODUCCION, LIDER_ALMACEN, MONTACARGUISTA, PERSONAL_LIMPIEZA, SEGURIDAD, SISTEMAS, SUPERV_ALMACEN, SUPERV_CALIDAD, TECNICO_MANTENIMIENTO |
| `checklist.ver` | Ver los checklists vehiculares de todas las rutas | Distribución | ASIST_DISTRIBUCION, COORD_DISTRIBUCION, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES, SEGURIDAD |
| `clientes.canal` | Asignar canal de precios y cargar condiciones de clientes (penalidades, lotes) | Comercial | JEFE_VENTAS, SISTEMAS |
| `clientes.editar` | Modificar o completar fichas de clientes (solo Comercial) | Comercial | ASIST_VENTAS, COORD_VENTAS, EJECUTIVO_VENTAS, GERENTE_COMERCIAL, JEFE_VENTAS |
| `clientes.inactivos` | Revisar clientes sin movimiento (excluir, incluir o editar) | Comercial | COORD_VENTAS, JEFE_VENTAS |
| `clientes.penalidad` | Registrar penalidades de clientes y si se pagaron o desestimaron | Comercial | COORD_VENTAS, EJECUTIVO_VENTAS, GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS |
| `clientes.penalidad_desestimar` | Desestimar una penalidad de cliente (con motivo) | Comercial | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS |
| `clientes.ver` | Consultar fichas de clientes | Comercial | ASIST_DISTRIBUCION, ASIST_VENTAS, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_FINANZAS, COORD_LOGISTICA, COORD_VENTAS, EJECUTIVO_VENTAS, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS, JEFE_VENTAS, SISTEMAS |
| `comercial.configurar` | Configuración comercial: gastos y rebates por canal y cliente, objetivos, incentivos, tabla GS1 ↔ SAP (solo Jefe y Gerente Comercial) | Comercial | GERENTE_COMERCIAL, JEFE_VENTAS |
| `compras.aprobar_mayor_volumen` | Aprobar compra de mayor volumen | Gerencia | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO |
| `compras.aprobar_solicitud` | Aprobar la solicitud de compra antes de pasar a Compras | Logística | COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES |
| `compras.autorizar_bajo_observacion` | Autorizar recepción bajo observaciones | Gerencia | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO |
| `compras.consolidado` | Ver el consolidado de compras nacionales por producto, OV, cliente y stock de seguridad | Compras | COMPRAS, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES |
| `compras.cotizar` | Registrar cotizaciones de proveedores (manual o con archivo) para las solicitudes de compra nacional | Compras | COMPRAS, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO |
| `compras.gestionar` | Cotizar, generar orden y actualizar fechas | Compras | COMPRAS, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS |
| `compras.precios_mercado` | Registrar visitas y precios de mercado de compras nacionales | Compras | COMPRAS |
| `compras.recibir` | Registrar recepción de compra | Almacén | ASIST_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, LIDER_ALMACEN, SISTEMAS, SUPERV_ALMACEN |
| `compras.rendiciones` | Registrar rendiciones de facturas y planillas de movilidad (con centro de costo opcional) | Compras | COMPRAS, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_GENERAL_ADJUNTO |
| `compras.solicitar` | Originar solicitud de compra | Almacén | COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS, SUPERV_ALMACEN |
| `compras.ver` | Consultar compras | Compras | ASIST_ALMACEN, ASIST_IMPORTACIONES, COMPRAS, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, COSTOS_PRESUPUESTOS, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_GENERAL_ADJUNTO, IMPORTACIONES, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_OPERACIONES, LIDER_ALMACEN, SISTEMAS, SUPERV_ALMACEN, SUPERV_CALIDAD |
| `conciliacion.resolver` | Regularizar o levantar las diferencias con SAP de su área | Conciliación SAP | ASIST_DISTRIBUCION, ASIST_PRODUCCION, ASIST_VENTAS, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_LOGISTICA, COORD_VENTAS, FACTURACION, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_PRODUCCION, JEFE_VENTAS, SUPERV_ALMACEN |
| `conciliacion.ver` | Ver las diferencias entre SAP y el módulo | Conciliación SAP | ASIST_ALMACEN, ASIST_DISTRIBUCION, ASIST_PRODUCCION, ASIST_VENTAS, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_LOGISTICA, COORD_VENTAS, FACTURACION, GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_PRODUCCION, JEFE_VENTAS, LIDER_ALMACEN, SISTEMAS, SUPERV_ALMACEN |
| `condicion.solicitar` | Solicitar la condición de pago del cliente a Finanzas | Comercial | ASIST_VENTAS, COORD_VENTAS, EJECUTIVO_VENTAS, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS |
| `config.editar` | Editar configuración y catálogos (solo Sistemas) | Configuración | SISTEMAS |
| `config.ver` | Consultar configuración | Configuración | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS |
| `conteo.validar` | Validar el conteo físico antes de actualizar el sistema (Jefe de Logística) | Almacén | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA |
| `contingencia.gestionar` | Activar y desactivar el registro en contingencia | Sistemas | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS |
| `costos.analisis` | Ver el análisis de costos, reposición y precios | Finanzas | COSTOS_PRESUPUESTOS, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS, JEFE_OPERACIONES |
| `costos.cargar` | Cargar costos y precios de mercado | Comercial | COSTOS_PRESUPUESTOS, JEFE_VENTAS |
| `costos.gestionar` | Cargar el costo de cada SKU y analizar reposición vs costo vs precio de venta | Finanzas | COSTOS_PRESUPUESTOS, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO |
| `costos.ver` | Ver costos de la empresa y el análisis costo vs mercado | Comercial | COORD_VENTAS, COSTOS_PRESUPUESTOS, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS |
| `credito.aprobar` | Aprobar la condición de pago a crédito de un cliente | Finanzas | GERENTE_ADMIN_FINANZAS |
| `dashboard.merma` | Tablero: merma prevista vs real | Gerencial | ASIST_PRODUCCION, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_MANTENIMIENTO, JEFE_OPERACIONES, JEFE_PRODUCCION, SISTEMAS |
| `dashboard.operaciones` | Tablero: tiempos de preparación y salida, compras/producción pendientes, diferencias de inventario | Gerencial | ASIST_ALMACEN, COMPRAS, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_MANTENIMIENTO, JEFE_OPERACIONES, JEFE_PRODUCCION, LIDER_ALMACEN, SISTEMAS, SUPERV_ALMACEN |
| `dashboard.precios` | Tablero: montos de OV y OV con precio en el límite o bajo el mínimo | Gerencial | COORD_VENTAS, GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_OPERACIONES, JEFE_VENTAS, SISTEMAS |
| `dashboard.ver` | Ver tablero de indicadores | Gerencial | ASIST_IMPORTACIONES, COMPRAS, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_FINANZAS, COORD_LOGISTICA, COORD_VENTAS, COSTOS_PRESUPUESTOS, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_MANTENIMIENTO, JEFE_OPERACIONES, JEFE_PRODUCCION, JEFE_VENTAS, SISTEMAS, SUPERV_ALMACEN |
| `demanda.analisis` | Análisis de la demanda proyectada: cumplimiento, requerimiento de materiales, carga de producción y distribución e informe para el Directorio | Gerencial | GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS, JEFE_OPERACIONES, JEFE_VENTAS |
| `demanda.aprobar_cambio` | Autorizar cambios de la proyección de demanda (Gerencia General) | Comercial | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO |
| `demanda.cargar` | Cargar la proyección de demanda | Comercial | COORD_VENTAS, GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS |
| `demanda.ver` | Consultar la proyección de demanda | Logística | ASIST_IMPORTACIONES, ASIST_VENTAS, COMPRAS, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, COORD_VENTAS, EJECUTIVO_VENTAS, GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, IMPORTACIONES, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_PRODUCCION, JEFE_VENTAS |
| `demo.credenciales` | Ver los usuarios de demostración y su contraseña (solo en modo demo) | Sistemas | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS |
| `desembalaje.ejecutar` | Registrar el desembalaje hecho (kg recuperados, merma y lote resultante) | Almacén | ASIST_ALMACEN, ASIST_PRODUCCION, JEFE_PRODUCCION, LIDER_ALMACEN, SUPERV_ALMACEN |
| `desembalaje.registrar` | Registrar desembalajes de producto terminado (lotes que vuelven a proceso) | Almacén | ASIST_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_PRODUCCION, LIDER_ALMACEN, SUPERV_ALMACEN, SUPERV_CALIDAD |
| `desempeno.equipo` | Tiempos de respuesta por tipo de solicitud y desempeño del equipo operativo | Gerencial | ASIST_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES, LIDER_ALMACEN, SUPERV_ALMACEN |
| `desempeno.personas` | Rendimiento e indicadores de desempeño por persona | Gestión Humana | GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_GENERAL_ADJUNTO, GESTION_HUMANA, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_PRODUCCION |
| `devoluciones.dejar_en_vehiculo` | Reportar que no hay personal para recibir una devolución y que la mercadería queda en el vehículo | Almacén | ASIST_ALMACEN, ASIST_DISTRIBUCION, AUX_ALMACEN, CONDUCTOR, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, LIDER_ALMACEN, SUPERV_ALMACEN |
| `devoluciones.recibir` | Recibir devoluciones y contrastarlas con la guía (cantidad, presentación y daños) | Almacén | ASIST_ALMACEN, AUX_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, LIDER_ALMACEN, SUPERV_ALMACEN |
| `devoluciones.ver` | Ver las recepciones de devoluciones | Almacén | ASIST_ALMACEN, ASIST_DISTRIBUCION, AUX_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_OPERACIONES, LIDER_ALMACEN, SUPERV_ALMACEN |
| `dias.no_laborables` | Registrar días no laborables del área y replanificar lo programado | Operaciones | COMPRAS, COORD_DISTRIBUCION, COORD_LOGISTICA, COORD_VENTAS, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_MANTENIMIENTO, JEFE_OPERACIONES, JEFE_PRODUCCION, JEFE_VENTAS, SISTEMAS |
| `distribucion.aprobar_guia` | Aprobar la guía de remisión (pre-guía revisada) | Distribución | ASIST_DISTRIBUCION, COORD_DISTRIBUCION, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO |
| `distribucion.aprobar_salida_discrepancia` | Aprobar la salida con discrepancia de guía mientras se resuelve | Logística | COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES |
| `distribucion.carga` | Registrar fotos y validación de la carga (auxiliar y chofer) | Distribución | AUX_DESPACHO, CONDUCTOR, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS |
| `distribucion.checklist` | Registrar el checklist vehicular de salida y retorno | Distribución | ASIST_DISTRIBUCION, CONDUCTOR, COORD_DISTRIBUCION |
| `distribucion.checklist_validar` | Validar el checklist vehicular y registrar el kilometraje | Distribución | SEGURIDAD |
| `distribucion.confirmar_salida` | Autorizar y confirmar la salida del camión | Almacén | ASIST_ALMACEN, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, LIDER_ALMACEN |
| `distribucion.conformidad` | Registrar la conformidad de entrega (nombre, DNI, firma, foto y guía firmada) | Distribución | CONDUCTOR, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO |
| `distribucion.conformidad_producto` | Dar conformidad del estado del producto en la carga (no el chofer) | Distribución | ASIST_ALMACEN, ASIST_DISTRIBUCION, AUX_DESPACHO, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, LIDER_ALMACEN, SISTEMAS, SUPERV_CALIDAD |
| `distribucion.documentos` | Generar/cargar guía y emitir folio de documentos | Distribución | ASIST_DISTRIBUCION, COORD_DISTRIBUCION, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS |
| `distribucion.entrega` | Registrar avance y entrega con evidencia | Distribución | ASIST_DISTRIBUCION, CONDUCTOR, COORD_DISTRIBUCION, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS |
| `distribucion.flota` | Mantener flota y conductores | Distribución | ASIST_DISTRIBUCION, COORD_DISTRIBUCION, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS |
| `distribucion.guia_modificar` | Modificar guías y pre-guías (validar, cambiar fecha) | Distribución | ASIST_DISTRIBUCION, COORD_DISTRIBUCION |
| `distribucion.incidencia` | Registrar incidencias | Distribución | ASIST_DISTRIBUCION, CONDUCTOR, COORD_DISTRIBUCION, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS |
| `distribucion.incidencia_editar` | Modificar incidencias (queda registro y motivo) | Distribución | ASIST_DISTRIBUCION, COORD_DISTRIBUCION, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES |
| `distribucion.programar` | Generar/ajustar programación de rutas | Distribución | ASIST_DISTRIBUCION, COORD_DISTRIBUCION, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS |
| `distribucion.rastreo` | Ver el rastreo de unidades (GEOSATELITAL) | Distribución | ASIST_DISTRIBUCION, COORD_DISTRIBUCION, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES |
| `distribucion.ruta_editar` | Editar una ruta ya cargada en todos sus aspectos (fecha, hora, unidad, chofer, auxiliares, transporte, OV y su orden, traslados, carga sin OV) | Distribución | ASIST_DISTRIBUCION, COORD_DISTRIBUCION, JEFE_OPERACIONES |
| `distribucion.ruta_eliminar` | Eliminar una ruta de distribución (p. ej. rutas de prueba), con motivo y auditoría | Distribución | ASIST_DISTRIBUCION, COORD_DISTRIBUCION, JEFE_OPERACIONES, SISTEMAS |
| `distribucion.seguridad` | Control de Seguridad: ingreso, inspección, carga vs guía y revisión de documentos | Seguridad | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SEGURIDAD, SISTEMAS |
| `distribucion.validar_externo` | Validar el transporte externo asignado a una ruta | Distribución | COORD_DISTRIBUCION, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO |
| `distribucion.ver` | Consultar distribución | Distribución | ASIST_ALMACEN, ASIST_DISTRIBUCION, CONDUCTOR, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_LOGISTICA, COORD_VENTAS, EJECUTIVO_VENTAS, FACTURACION, GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_VENTAS, LIDER_ALMACEN, SEGURIDAD, SISTEMAS, SUPERV_ALMACEN, SUPERV_CALIDAD |
| `distribucion.visto_bueno_calidad` | Visto bueno de Calidad a la carga a despachar (día anterior o mismo día) | Calidad | ASIST_CALIDAD, JEFE_CALIDAD, SUPERV_CALIDAD |
| `distribucion.visto_bueno_salida` | Dar visto bueno a la salida del camión (Auxiliar de Despacho) | Distribución | AUX_DESPACHO, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO |
| `expedientes.ver` | Expedientes agrupados por cliente y fecha de despacho | Comercial | ASIST_ALMACEN, ASIST_CALIDAD, ASIST_DISTRIBUCION, ASIST_VENTAS, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_LOGISTICA, COORD_VENTAS, EJECUTIVO_VENTAS, GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_VENTAS, LIDER_ALMACEN, SISTEMAS, SUPERV_ALMACEN, SUPERV_CALIDAD |
| `export.datos` | Exportar registros | General | ASIST_IMPORTACIONES, COMPRAS, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_FINANZAS, COORD_LOGISTICA, COORD_VENTAS, COSTOS_PRESUPUESTOS, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_MANTENIMIENTO, JEFE_OPERACIONES, JEFE_PRODUCCION, JEFE_VENTAS, SISTEMAS, SUPERV_ALMACEN |
| `facturacion.cargar` | Evaluar pedido validado y cargar factura | Facturación | FACTURACION, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS |
| `facturas.cargar` | Cargar facturas y notas de crédito (Excel, PDF o SAP) | Finanzas | COORD_FINANZAS, FACTURACION, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS |
| `facturas_reserva.aprobar` | Aprobar las facturas de reserva para la preprogramación de producción | Producción | JEFE_PRODUCCION |
| `facturas_reserva.ver` | Ver las facturas de reserva de SAP sin entrega | Logística | COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_PRODUCCION, JEFE_VENTAS, SUPERV_ALMACEN |
| `finanzas.gastos_areas` | Ver los gastos y el presupuesto de cada área, desempeño e informes generales | Finanzas | GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS, JEFE_OPERACIONES |
| `finanzas.gestionar` | Aprobar condiciones de pago, cargar facturas y confirmar pagos | Finanzas | COORD_FINANZAS, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS |
| `finanzas.necesidad_semanal` | Registrar cuánto necesita ingresar la empresa cada semana y sus variaciones | Finanzas | GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS |
| `finanzas.ver` | Ver cuentas por cobrar, deuda y estado de pago de los clientes | Finanzas | ASIST_VENTAS, COORD_FINANZAS, COORD_VENTAS, EJECUTIVO_VENTAS, FACTURACION, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS, JEFE_VENTAS |
| `flota.ver` | Consultar seguimiento de flota (SOAT, impuestos, multas, combustible, mantenimiento) | Distribución | ASIST_DISTRIBUCION, COORD_DISTRIBUCION, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES, SISTEMAS |
| `fumigacion.aprobar` | Aprobar la fumigación: lugar y fecha de liberación | Calidad | JEFE_CALIDAD, SUPERV_CALIDAD |
| `fumigacion.ingreso` | Confirmar con checklist lo que ingresa a fumigar | Almacén | ASIST_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, JEFE_LOGISTICA, LIDER_ALMACEN, SUPERV_ALMACEN |
| `fumigacion.solicitar` | Solicitar fumigación de lotes | Calidad | ASIST_ALMACEN, ASIST_CALIDAD, ASIST_PRODUCCION, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_PRODUCCION, LIDER_ALMACEN, SUPERV_ALMACEN, SUPERV_CALIDAD |
| `guias.corregir_inventario` | Corregir la decisión de inventario de una guía SUNAT (si hubo una equivocación) | Operaciones | JEFE_OPERACIONES |
| `guias.estado` | Consultar y reportar el estado de las guías de remisión | Distribución | ASIST_DISTRIBUCION, AUX_DESPACHO, COORD_DISTRIBUCION, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO |
| `guias.regularizar_inventario` | Indicar si la guía SUNAT ya se descontó del inventario o descontarla | Operaciones | JEFE_OPERACIONES |
| `guias.sunat_cargar` | Cargar guías emitidas en SUNAT (regularización), unirlas a su OV y enviarlas a SAP | Distribución | ASIST_DISTRIBUCION, AUX_DESPACHO, COORD_DISTRIBUCION |
| `importaciones.calidad` | Ver el seguimiento de importaciones y registrar el informe de recepción (Calidad) | Calidad | ASIST_CALIDAD, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, SUPERV_CALIDAD |
| `importaciones.costos` | Registrar el control de costos de importación (cotización, contrato, ingreso a SAP) | Importaciones | ASIST_IMPORTACIONES, IMPORTACIONES |
| `importaciones.gestionar` | Registrar importaciones, fases y fechas | Importaciones | ASIST_IMPORTACIONES, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, IMPORTACIONES, SISTEMAS |
| `importaciones.recibir` | Registrar recepción de importación | Almacén | COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS, SUPERV_ALMACEN |
| `importaciones.seguimiento` | Registrar el seguimiento de importaciones (llegada, SENASA, BL, retiro, almacén), gastos extra, contratos e incidencias | Importaciones | ASIST_IMPORTACIONES, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, IMPORTACIONES |
| `importaciones.ver` | Consultar importaciones | Importaciones | ASIST_IMPORTACIONES, COMPRAS, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, COSTOS_PRESUPUESTOS, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_GENERAL_ADJUNTO, IMPORTACIONES, JEFE_ADMIN_FINANZAS, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_OPERACIONES, SISTEMAS, SUPERV_ALMACEN, SUPERV_CALIDAD |
| `incentivos.ver` | Ver el cálculo de incentivos de vendedores | Comercial | GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS |
| `indicadores.servicio` | Nivel de servicio del mes (OTIF, fill rate, a tiempo) con su detalle por OV | Gerencial | ASIST_ALMACEN, COORD_ALMACEN, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES, LIDER_ALMACEN, SUPERV_ALMACEN |
| `informes.almacen` | Informe de movimiento de stock del almacén (picos, bajas, demoras, stock de reserva) | Informes | ASIST_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS, JEFE_LOGISTICA, JEFE_OPERACIONES, LIDER_ALMACEN, SISTEMAS, SUPERV_ALMACEN |
| `informes.comercial` | Informe Comercial (ventas, comportamiento de clientes, penalidades) | Informes | ASIST_VENTAS, COORD_VENTAS, COSTOS_PRESUPUESTOS, EJECUTIVO_VENTAS, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS, JEFE_VENTAS, SISTEMAS |
| `informes.cumplimiento` | Informe de interacciones y cumplimiento de funciones por persona | Informes | ASIST_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_LOGISTICA, COORD_VENTAS, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_PRODUCCION, JEFE_VENTAS, LIDER_ALMACEN, SISTEMAS, SUPERV_ALMACEN |
| `informes.distribucion` | Informe de Distribución (a tiempo, desviación, costos de transporte y estiba) | Informes | ASIST_DISTRIBUCION, COORD_DISTRIBUCION, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS, JEFE_LOGISTICA, JEFE_OPERACIONES, SISTEMAS |
| `informes.plantillas_compartidas` | Publicar plantillas de informe para su área | Informes | COMPRAS, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_FINANZAS, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_PRODUCCION, JEFE_VENTAS, SISTEMAS |
| `informes.produccion` | Informe de Producción (capacidad, programado vs real, solicitudes) | Informes | ASIST_PRODUCCION, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS, JEFE_LOGISTICA, JEFE_MANTENIMIENTO, JEFE_OPERACIONES, JEFE_PRODUCCION, SISTEMAS |
| `informes.reempaque` | Informe de Reempaque (cómo se atendieron las solicitudes) | Informes | ASIST_ALMACEN, ASIST_PRODUCCION, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_PRODUCCION, LIDER_ALMACEN, SISTEMAS, SUPERV_ALMACEN, SUPERV_CALIDAD |
| `ingresos.ver` | Ver los ingresos de producto a almacén con su estado y motivo de observación | Almacén | ASIST_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES, LIDER_ALMACEN, SUPERV_ALMACEN |
| `limpieza.gestionar` | Programar la limpieza por persona y zona y ver el desempeño | Mantenimiento | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_MANTENIMIENTO |
| `limpieza.marcar` | Marcar las limpiezas realizadas en las zonas asignadas | Mantenimiento | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, PERSONAL_LIMPIEZA |
| `lote.reglas_clientes` | Definir que un lote solo se despache a ciertos clientes o se bloquee para ciertos clientes | Calidad | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, SUPERV_CALIDAD |
| `mantenimiento.ejecutar` | Ejecutar los trabajos asignados con foto antes y después | Mantenimiento | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_MANTENIMIENTO, TECNICO_MANTENIMIENTO |
| `mantenimiento.factura` | Registrar la factura de un mantenimiento | Compras | ASIST_DISTRIBUCION, COMPRAS, COORD_DISTRIBUCION |
| `mantenimiento.flota` | Registrar el plan preventivo y las averías (correctivo) de la flota | Mantenimiento | ASIST_DISTRIBUCION, COORD_DISTRIBUCION, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_MANTENIMIENTO, JEFE_OPERACIONES |
| `mantenimiento.gestionar` | Programar y asignar trabajos preventivos y correctivos, cronograma, alertas e informes de mantenimiento | Mantenimiento | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_MANTENIMIENTO |
| `mantenimiento.ver` | Ver mantenimiento de flota y saneamiento | Mantenimiento | ASIST_CALIDAD, ASIST_DISTRIBUCION, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_MANTENIMIENTO, JEFE_OPERACIONES, SUPERV_CALIDAD |
| `maquinas.registrar` | Registrar configuración, calibración y cambio de piezas de máquinas | Producción | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_MANTENIMIENTO, JEFE_PRODUCCION |
| `maquinas.ver` | Ver la configuración, calibraciones y cambios de piezas de las máquinas de producción | Producción | ASIST_PRODUCCION, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_MANTENIMIENTO, JEFE_OPERACIONES, JEFE_PRODUCCION, TECNICO_MANTENIMIENTO |
| `margen.ver` | Ver margen por canal, cliente y vendedor | Comercial | GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS |
| `mercado.aprobar` | Aprobar precios de mercado registrados por los vendedores | Comercial | JEFE_VENTAS |
| `mercado.registrar` | Registrar precios de mercado (quedan pendientes de aprobación) | Comercial | COORD_VENTAS, EJECUTIVO_VENTAS, GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS |
| `mercado.sustitutos` | Registrar productos sustitutos (relación con nuestros productos) | Comercial | COORD_VENTAS, GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS |
| `movimiento.ejecutar` | Ejecutar movimientos punto a punto con foto de validación | Almacén | AUX_ALMACEN, AUX_DESPACHO, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, MONTACARGUISTA |
| `movimiento.solicitar` | Solicitar un movimiento punto a punto al montacarguista | Almacén | ASIST_ALMACEN, ASIST_PRODUCCION, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_PRODUCCION, LIDER_ALMACEN, MONTACARGUISTA, SUPERV_ALMACEN, SUPERV_CALIDAD |
| `movimiento.ver_todos` | Ver las solicitudes de movimiento de todas las áreas | Almacén | ASIST_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES, LIDER_ALMACEN, SUPERV_ALMACEN |
| `nc.aprobar` | Aprobar o desaprobar la nota de crédito que solicita Comercial | Finanzas | GERENTE_ADMIN_FINANZAS |
| `nc.solicitar` | Solicitar nota de crédito | Comercial | COORD_VENTAS, EJECUTIVO_VENTAS, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS |
| `objetivos.registrar` | Registrar objetivos de venta (general, por canal y por vendedor) | Comercial | COORD_VENTAS, GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS |
| `objetivos.ver` | Ver avance contra objetivos de venta | Comercial | COORD_VENTAS, EJECUTIVO_VENTAS, GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS |
| `observaciones.gestionar` | Clasificar y atender las observaciones reportadas por los usuarios | Sistemas | GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_GENERAL_ADJUNTO, SISTEMAS |
| `oportunidades.registrar` | Registrar oportunidades, acciones con el cliente y cotizaciones | Comercial | COORD_VENTAS, EJECUTIVO_VENTAS, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS |
| `oportunidades.ver_todas` | Ver las oportunidades de todos los vendedores | Comercial | COORD_VENTAS, GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS |
| `ov.aprobar_bajo_costo` | Aprobar o desaprobar una OV con precio por debajo del costo | Finanzas | GERENTE_ADMIN_FINANZAS |
| `ov.aprobar_fuera_horario` | Aprobar o desestimar una OV ingresada fuera del horario (después de la hora de corte) | Operaciones | JEFE_OPERACIONES |
| `ov.aprobar_parcial` | Aprobar despacho parcial | Logística | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES |
| `ov.aprobar_precio` | Liberar una OV retenida por precio en el límite o bajo el mínimo | Comercial | COORD_VENTAS, JEFE_VENTAS |
| `ov.autorizar_modificacion` | Autorizar modificación de OV solicitada por Asistente | Comercial | COORD_VENTAS, EJECUTIVO_VENTAS, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS |
| `ov.cancelar` | Cancelar OV | Comercial | COORD_VENTAS, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS |
| `ov.compromiso` | Responder CUMPLE / NO CUMPLE a una OV | Logística | ASIST_PRODUCCION, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_PRODUCCION |
| `ov.crear` | Registrar OV | Comercial | ASIST_VENTAS, COORD_VENTAS, EJECUTIVO_VENTAS, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS, SISTEMAS |
| `ov.decidir_alternativa` | Decidir uso de stock de otros almacenes | Logística | COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES |
| `ov.decision_gg` | Decidir si va una OV que no cumple la fecha y su prioridad (Gerencia General) | Comercial | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO |
| `ov.importar` | Importar OV desde exportación SAP | Comercial | ASIST_VENTAS, COORD_VENTAS, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS, SISTEMAS |
| `ov.modificar` | Modificar OV directamente (solo Ejecutivo de cuenta, Coordinador y Jefe Comercial) | Comercial | COORD_VENTAS, EJECUTIVO_VENTAS, JEFE_VENTAS |
| `ov.opciones` | Ver las opciones evaluadas por el sistema para una OV y aprobar/derivar sus pre-solicitudes | Almacén | COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES, SISTEMAS |
| `ov.regularizar` | Regularización de OV con fecha pasada u hora transcurrida (sin reserva de stock) | Comercial | ASIST_VENTAS, COORD_VENTAS, EJECUTIVO_VENTAS, GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS, SISTEMAS |
| `ov.regularizar_cerrar` | Cerrar una regularización de OV (descuenta el inventario con la guía) | Comercial | COORD_VENTAS, GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS |
| `ov.renegociar` | Registrar renegociación de fecha / cambio de producto | Comercial | COORD_VENTAS, EJECUTIVO_VENTAS, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS, SISTEMAS |
| `ov.reportar_atraso` | Avisar a Comercial que la OV no llegará a tiempo (día de creación o siguiente, con motivo) | Logística | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES |
| `ov.reservas_ver` | Ver líneas, reservas y lotes de la OV | Comercial | ASIST_ALMACEN, ASIST_VENTAS, AUX_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, COORD_VENTAS, EJECUTIVO_VENTAS, FACTURACION, GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_PRODUCCION, JEFE_VENTAS, LIDER_ALMACEN, SISTEMAS, SUPERV_ALMACEN, SUPERV_CALIDAD |
| `ov.solicitar_cambio_fecha` | Solicitar a Comercial el cambio de la fecha de despacho de una OV | Logística | COORD_DISTRIBUCION, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES |
| `ov.solicitar_modificacion` | Solicitar modificación de OV (requiere autorización) | Comercial | ASIST_VENTAS, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS |
| `ov.ver` | Consultar órdenes de venta | Comercial | ASIST_ALMACEN, ASIST_DISTRIBUCION, ASIST_VENTAS, AUX_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_FINANZAS, COORD_LOGISTICA, COORD_VENTAS, EJECUTIVO_VENTAS, FACTURACION, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_PRODUCCION, JEFE_VENTAS, LIDER_ALMACEN, SISTEMAS, SUPERV_ALMACEN, SUPERV_CALIDAD |
| `pagos.reportar` | Subir comprobantes de pago de sus clientes | Finanzas | COORD_FINANZAS, COORD_VENTAS, EJECUTIVO_VENTAS, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS, JEFE_VENTAS |
| `personal.ausencias` | Registrar la disponibilidad del personal: vacaciones, descanso médico, faltas justificadas o injustificadas | General | ASIST_DISTRIBUCION, COORD_DISTRIBUCION, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, GESTION_HUMANA, JEFE_LOGISTICA, JEFE_MANTENIMIENTO, JEFE_OPERACIONES, JEFE_PRODUCCION |
| `personal.comercial` | Registrar al personal comercial (vendedores) con su canal | Comercial | ASIST_VENTAS, COORD_VENTAS, GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS |
| `picking.asignar` | Asignar el picking preprogramado a auxiliares o grupos | Almacén | ASIST_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, LIDER_ALMACEN, SISTEMAS, SUPERV_ALMACEN |
| `precios.editar` | Cargar y modificar listas de precios mínimos y su vigencia (solo Jefe Comercial) | Comercial | JEFE_VENTAS |
| `precios.ver` | Consultar listas de precios | Comercial | COORD_VENTAS, GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_VENTAS, SISTEMAS |
| `preparacion.registrar` | Registrar preparación/picking | Almacén | ASIST_ALMACEN, AUX_ALMACEN, AUX_DESPACHO, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, LIDER_ALMACEN, SISTEMAS, SUPERV_ALMACEN |
| `presupuesto.aprobar` | Aprobar u observar el presupuesto del área | Finanzas | COORD_FINANZAS, GERENTE_ADMIN_FINANZAS, JEFE_ADMIN_FINANZAS |
| `presupuesto.registrar` | Registrar el presupuesto del área y su gasto real | Distribución | COORD_DISTRIBUCION |
| `presupuesto.ver` | Consultar el presupuesto y su consumo | Distribución | ASIST_DISTRIBUCION, COORD_DISTRIBUCION, COORD_FINANZAS, COSTOS_PRESUPUESTOS, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS, JEFE_LOGISTICA, JEFE_OPERACIONES |
| `produccion.asistencia` | Registrar la asistencia del personal de Producción | Producción | ASIST_PRODUCCION, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_PRODUCCION |
| `produccion.bom_aprobar` | Revisar y aprobar/modificar la lista de materiales usada para producir | Producción | ASIST_PRODUCCION, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_PRODUCCION |
| `produccion.bom_cargar` | Cargar lista de materiales (Excel) | Producción | ASIST_PRODUCCION, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_PRODUCCION, SISTEMAS |
| `produccion.configurar` | Configuración de Producción: velocidades nominales, causas, tolerancias, alcance de asistentes | Producción | JEFE_PRODUCCION, SISTEMAS |
| `produccion.liquidacion_proceso` | Liquidación de proceso CP-OPE-004: registrar, editar y ver (solo Producción) | Producción | ASIST_PRODUCCION, JEFE_PRODUCCION |
| `produccion.liquidar` | Registrar/cargar liquidación | Producción | ASIST_PRODUCCION, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_PRODUCCION, SISTEMAS |
| `produccion.lote_nuevo` | Registrar el ingreso de nuevo lote (formato de Producción) | Producción | ASIST_PRODUCCION, JEFE_PRODUCCION |
| `produccion.materiales_entregar` | Registrar lo que Almacén entrega a Producción según el plan (y su traslado en SAP) | Almacén | ASIST_ALMACEN, AUX_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, JEFE_LOGISTICA, JEFE_OPERACIONES, LIDER_ALMACEN, SUPERV_ALMACEN |
| `produccion.materiales_plan` | Ver los materiales que pide el plan de producción (qué entregar y cuándo) | Almacén | ASIST_ALMACEN, ASIST_PRODUCCION, AUX_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_PRODUCCION, LIDER_ALMACEN, SUPERV_ALMACEN |
| `produccion.parte_eliminar` | Eliminar un parte de producción (p. ej. de prueba), con motivo y auditoría | Producción | JEFE_PRODUCCION, SISTEMAS |
| `produccion.partes_ver` | Ver partes de producción, control de producción, monitoreo y tablero OEE | Producción | ASIST_ALMACEN, ASIST_CALIDAD, ASIST_PRODUCCION, COORD_ALMACEN, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, JEFE_MANTENIMIENTO, JEFE_OPERACIONES, JEFE_PRODUCCION, LIDER_ALMACEN, SISTEMAS, SUPERV_ALMACEN, SUPERV_CALIDAD |
| `produccion.plan_validar` | Validar los cambios al programa propuestos por los asistentes | Producción | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_PRODUCCION |
| `produccion.programar` | Programar producción | Producción | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_PRODUCCION, SISTEMAS |
| `produccion.recibir_pt` | Validar recepción de PT y diferencias | Almacén | COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS, SUPERV_ALMACEN |
| `produccion.registrar` | Registrar inicio/fin de producción | Producción | ASIST_PRODUCCION, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_PRODUCCION, SISTEMAS |
| `produccion.solicitud` | Crear/revisar/enviar solicitud preliminar de producción | Almacén | ASIST_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, LIDER_ALMACEN, SISTEMAS, SUPERV_ALMACEN |
| `produccion.validar` | Validar solicitud (lista, disponibilidad real, capacidad, plazo) | Producción | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_PRODUCCION |
| `produccion.ver` | Consultar producción | Producción | ASIST_ALMACEN, ASIST_CALIDAD, ASIST_PRODUCCION, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, JEFE_MANTENIMIENTO, JEFE_OPERACIONES, JEFE_PRODUCCION, LIDER_ALMACEN, SISTEMAS, SUPERV_ALMACEN, SUPERV_CALIDAD |
| `reempaque.ejecutar` | Ejecutar y registrar reempaque | Producción | ASIST_ALMACEN, ASIST_PRODUCCION, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_PRODUCCION, LIDER_ALMACEN, SISTEMAS, SUPERV_ALMACEN |
| `reempaque.evaluar` | Evaluar y aprobar/desaprobar reempaque | Calidad | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, SUPERV_CALIDAD |
| `reempaque.presolicitud` | Aprobar o desestimar la pre-solicitud automática de reempaque y enviarla a Calidad (Q12) | Almacén | COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SUPERV_ALMACEN |
| `reempaque.solicitar` | Solicitar reempaque y aprobar/enviar la pre-solicitud a Calidad | Almacén | ASIST_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_LOGISTICA, COORD_VENTAS, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_PRODUCCION, JEFE_VENTAS, LIDER_ALMACEN, SUPERV_ALMACEN |
| `reempaque.ver` | Consultar reempaques | Calidad | ASIST_ALMACEN, ASIST_CALIDAD, ASIST_PRODUCCION, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_LOGISTICA, COORD_VENTAS, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_PRODUCCION, JEFE_VENTAS, LIDER_ALMACEN, SISTEMAS, SUPERV_ALMACEN, SUPERV_CALIDAD |
| `rotacion.ver` | Consultar el stock sin rotación | Almacén | ASIST_ALMACEN, ASIST_VENTAS, AUX_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, COORD_VENTAS, EJECUTIVO_VENTAS, GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_VENTAS, LIDER_ALMACEN, SUPERV_ALMACEN |
| `saneamiento.registrar` | Registrar limpieza, desinfección y fumigación de zonas y unidades | Mantenimiento | ASIST_CALIDAD, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, JEFE_MANTENIMIENTO, SUPERV_CALIDAD |
| `saneamiento.validar` | Validar el registro de fumigación de las unidades (conforme / no conforme) | Calidad | JEFE_CALIDAD, SUPERV_CALIDAD |
| `sap.monitoreo` | Monitoreo de la sincronización con SAP (lo que no se leyó o no se envió) | Configuración | GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_GENERAL_ADJUNTO, SISTEMAS |
| `seguridad.llegadas` | Cuadro de llegadas de compras e importaciones: validar lo que ingresa y notificar incidentes | Seguridad | ASIST_CALIDAD, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, SEGURIDAD, SISTEMAS, SUPERV_CALIDAD |
| `simulacion.gestionar` | Generar, validar y limpiar la simulación de 14 días (solo entorno de pruebas) | Sistemas | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS |
| `simulacion.ver` | Ver el escenario simulado, su validación y el informe (solo entorno de pruebas) | Sistemas | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES, SISTEMAS |
| `stock.autorizar_carga` | Autorizar/confirmar carga de stock | Almacén | COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO |
| `stock.cambiar_estado` | Cambiar estado de stock (dañado, no utilizable, etc.) | Almacén | AUX_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES, MONTACARGUISTA, SISTEMAS, SUPERV_ALMACEN |
| `stock.cargar` | Cargar archivos de stock/movimientos (validación previa) | Almacén | COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS, SUPERV_ALMACEN |
| `stock.conteo` | Registrar conteos físicos | Almacén | ASIST_ALMACEN, AUX_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES, LIDER_ALMACEN, SISTEMAS, SUPERV_ALMACEN |
| `stock.ingreso_sap` | Registrar ingresos de mercadería en SAP (p. ej. préstamo para una guía SUNAT) | Operaciones | JEFE_OPERACIONES |
| `stock.ubicacion` | Editar la ubicación de los lotes en el almacén | Almacén | ASIST_ALMACEN, AUX_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, JEFE_LOGISTICA, JEFE_OPERACIONES, LIDER_ALMACEN, MONTACARGUISTA, SUPERV_ALMACEN |
| `stock.ver` | Consultar stock y reservas | Almacén | ASIST_ALMACEN, ASIST_CALIDAD, ASIST_IMPORTACIONES, ASIST_PRODUCCION, ASIST_VENTAS, AUX_ALMACEN, COMPRAS, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_LOGISTICA, COORD_VENTAS, EJECUTIVO_VENTAS, GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, IMPORTACIONES, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_PRODUCCION, JEFE_VENTAS, LIDER_ALMACEN, MONTACARGUISTA, SISTEMAS, SUPERV_ALMACEN, SUPERV_CALIDAD |
| `sugerencias.ver` | Ver las sugerencias automáticas de eficiencia | Gerencial | COORD_DISTRIBUCION, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS, JEFE_LOGISTICA, JEFE_MANTENIMIENTO, JEFE_OPERACIONES, JEFE_PRODUCCION, JEFE_VENTAS |
| `tablero.empresa` | Ver el tablero «Cómo va la empresa» y el informe consolidado de reposición | Gerencial | COSTOS_PRESUPUESTOS, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS, JEFE_OPERACIONES, JEFE_VENTAS |
| `tareas.ejecutar` | Registrar inicio y fin de tareas operativas con foto (picking, traslado interno) | Almacén | ASIST_ALMACEN, AUX_ALMACEN, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, LIDER_ALMACEN, MONTACARGUISTA, SISTEMAS |
| `terceros.aprobar` | Aprobar la contratación de transporte tercero | Gerencia | GERENTE_GENERAL_ADJUNTO |
| `terceros.finanzas` | Validar expedientes de terceros, programar y registrar pagos | Finanzas | COORD_FINANZAS, GERENTE_ADMIN_FINANZAS, JEFE_ADMIN_FINANZAS |
| `terceros.oc` | Registrar la orden de compra del transporte tercero | Compras | COMPRAS |
| `terceros.registrar` | Registrar servicios de transporte tercero, facturas y tarifario | Distribución | ASIST_DISTRIBUCION, COORD_DISTRIBUCION |
| `terceros.tarifario` | Modificar el tarifario de transporte tercero | Distribución | COORD_DISTRIBUCION |
| `terceros.ver` | Consultar transporte tercero, expedientes e indicadores de proveedores | Distribución | ASIST_DISTRIBUCION, COMPRAS, COORD_DISTRIBUCION, COORD_FINANZAS, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS, JEFE_LOGISTICA, JEFE_OPERACIONES |
| `tickets.mantenimiento` | Atender los tickets de averías de todas las áreas (Mantenimiento) | Mantenimiento | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_MANTENIMIENTO |
| `tickets.sistemas` | Atender las solicitudes y fallas de equipos y red (Sistemas) | Sistemas | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS |
| `tickets.ver_todos` | Ver los tickets de todas las áreas | Mantenimiento | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_OPERACIONES, SISTEMAS |
| `tipo_cambio.registrar` | Registrar a mano el tipo de cambio del día si no se pudo obtener de SUNAT | Finanzas | COORD_FINANZAS, COSTOS_PRESUPUESTOS, GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_GENERAL_ADJUNTO, JEFE_ADMIN_FINANZAS, SISTEMAS |
| `traslado.autorizar` | Autorizar traslado | Logística | COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES |
| `traslado.recibir` | Confirmar recepción de traslado en destino | Almacén | AUX_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES, SISTEMAS, SUPERV_ALMACEN |
| `traslado.salida` | Registrar salida de traslado | Almacén | COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES, SISTEMAS, SUPERV_ALMACEN |
| `traslado.solicitar` | Solicitar traslado | Logística | COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES, SISTEMAS |
| `traslados.solicitar` | Registrar solicitudes de traslado en el módulo y enviarlas a SAP (InventoryTransferRequests) | Logística | ASIST_DISTRIBUCION, ASIST_PRODUCCION, COORD_DISTRIBUCION, JEFE_OPERACIONES, JEFE_PRODUCCION |
| `traslados.ver` | Consultar traslados | Logística | ASIST_ALMACEN, AUX_ALMACEN, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_LOGISTICA, GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, JEFE_LOGISTICA, JEFE_OPERACIONES, LIDER_ALMACEN, MONTACARGUISTA, SEGURIDAD, SISTEMAS, SUPERV_ALMACEN |
| `turnos.gestionar` | Configurar turnos, asignarlos al personal y agregar refuerzos de emergencia | Configuración | ASIST_ALMACEN, ASIST_PRODUCCION, COORD_ALMACEN, COORD_ALMACEN_MP, COORD_DISTRIBUCION, COORD_LOGISTICA, COORD_VENTAS, GERENCIA_GENERAL, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO, JEFE_CALIDAD, JEFE_LOGISTICA, JEFE_OPERACIONES, JEFE_PRODUCCION, JEFE_VENTAS, LIDER_ALMACEN, SISTEMAS, SUPERV_ALMACEN, SUPERV_CALIDAD |
| `usuarios.administrar` | Administrar usuarios y matriz de permisos | Configuración | GERENCIA_GENERAL, GERENTE_GENERAL_ADJUNTO, SISTEMAS |
| `vista.total` | Visualizar todas las funciones, informes y movimientos de todas las áreas (solo consulta) | Gerencial | GERENCIA_GENERAL, GERENTE_ADMIN_FINANZAS, GERENTE_COMERCIAL, GERENTE_GENERAL_ADJUNTO |
