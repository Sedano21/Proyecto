# 10 · Reglas críticas y lo que NO debe cambiarse

Cada regla indica **por qué importa**. Fuente: **[V]** verificado en código; **[C]** instrucción del usuario en la
cuenta original.

## 1. Reglas de trabajo con el usuario (obligatorias) [C]
1. **No inventar** requerimientos, reglas, datos, perfiles ni permisos; no omitir funcionalidades documentadas sin
   registrar el motivo; no modificar los documentos originales de la empresa; no afirmar que algo está implementado ni
   «listo para producción» sin verificarlo; **no hacer acciones destructivas ni conexiones productivas sin autorización**.
   Decidir lo técnico justificable sin consultar cada detalle; consultar solo decisiones de negocio o bloqueos reales.
   *Por qué:* es la condición de confianza fijada por el usuario.
2. **Datos:** solo ficticios en demo y pruebas. Nunca versionar nombres, clientes, precios, firmas, placas, correos,
   DNI, facturas, OC ni RUC reales. Los archivos que envía el usuario solo enseñan el formato: se copian al scratchpad,
   se leen con `python -I` y **no se suben**. *Por qué:* privacidad y regla expresa (hay hallazgos H1 en `06` a corregir).
3. **Credenciales solo en variables de entorno del servidor.**
4. Responder en **español**; usar «they/them» para personas; sin identificadores de modelo en artefactos.
5. «Todo debo poder verlo desde el módulo»; diseño usable en **celular**; **fotos sin límite** de cantidad.
6. No hay acceso a la base de producción: los cambios de datos en el servidor se hacen con **herramientas del sistema**
   que ejecutan los usuarios autorizados (eliminar ruta/parte, flota, limpieza de marcha blanca…).

## 2. Flujo de desarrollo (obligatorio) [C + V]
- Rama única `claude/automatizacion-corporativa-app-1cu2g5`; `git push -u origin <rama>`; **no crear PR** salvo pedido.
- **Cada push se despliega solo en producción** (`deploy/actualizar.sh`, timer de 5 min, `alembic upgrade head`).
  Antes de push: pruebas de la ronda + relacionadas + **suite completa en verde** (no ejecutarla mientras se edita).
- Ronda nueva = código + migración si cambia el modelo + bloque `V<nn>` en `catalogs.py` + `tests/test_v<nn>.py` +
  `docs/NNN_RONDA_V<nn>_*.md` + fila en `README.md`.
- Commits con las líneas de atribución que indique el entorno de trabajo.

## 3. Contratos técnicos que no deben romperse [V]
| Contrato | Dónde | Por qué |
|---|---|---|
| `act(fn, ok_msg, redirect)` hace commit/rollback; los servicios **no** hacen commit | `views/common.py` | Atomicidad: un error deja todo como estaba |
| `BusinessError` con mensaje en español para el usuario | `services/core.py` | Es la única vía de mostrar errores de negocio |
| Doble control de permisos: `perm_required` (vista) + `has_perm` (servicio) | `common.py`, servicios | Seguridad aunque se llame al servicio desde otro sitio |
| `alerts.emit(type_code, …)` exige un tipo existente en `alert_types` (si no, `BusinessError`) | `services/alerts.py` | Todo tipo nuevo debe agregarse a `catalogs.ALERT_TYPES` (bloque de la ronda) |
| `core.param(clave, defecto)` lee de la base; los defectos en `catalogs.PARAMS` | `services/core.py` | Parámetros configurables por Sistemas sin desplegar |
| Catálogos: `PARAMS += [...]`, `PARAMS_AGREGAR += [(clave, [items], fuente)]`, `PERMISSIONS += [(code, nombre, módulo, tipo)]`, `ROLE_PERMISSIONS[rol].append((code, "DEFINIDO", fuente))` en bucle con verificación de existencia, `ALERT_TYPES += [(code, nombre, área, área2, prioridad, roles, estado, fuente, descripción, bool)]` | `app/catalogs.py` | `seed.sync_catalogs`/`app.cli init` los agregan en el servidor sin pisar configuración |
| Migración por cada cambio de modelo; `revision='NNNN'` secuencial; `tests/test_migraciones.py` | `migrations/versions` | El servidor migra solo; un modelo sin migración rompe el despliegue |
| Columnas JSON: reasignar copias al modificar | modelos con JSON | Si no, el cambio no se guarda |
| Fechas con hora de Perú (`APP_TZ`) | `app/__init__.py` | Cortes horarios, plazos y alertas dependen de ello |
| SAP: no escribir sin el candado del parámetro + base autorizada | `sap_sl.write_enabled`, `sap_liquidacion`, `traslado_modulo` | Evita escribir en la base productiva de SAP sin autorización |
| Cola de OV a SAP sin duplicados (`pending_action`, `_hash`, reintentos) | `sap_sl.py` | Un duplicado en SAP es un error contable |
| Una OV de SAP con error no debe frenar la sincronización de las demás | `sap_sl.sync` (V89) | Continuidad de la marcha blanca |
| `stock.evaluate_order`: reserva solo stock físico, verificado, utilizable, del almacén principal, FEFO, con reglas del cliente | `services/stock.py` | Es el corazón de la promesa de entrega |
| Lo subido (Excel/imagen/manual) **prima** sobre las propuestas automáticas; orden de visita = orden de las filas | `rutas_excel`, `ruta_puntos`, vistas de distribución | Instrucción del usuario (V96, V99) |
| Eliminar rutas solo con `distribucion.ruta_eliminar` (Coord./Asist. Distribución, Jefatura de Operaciones, Sistemas); nunca una ruta CERRADA | `ruta_puntos.eliminar_ruta` | Instrucción del usuario (V99) |
| Cancelar un cliente de la ruta solo antes de que el chofer llegue y con alerta al chofer/auxiliares/vendedor | `ruta_puntos.cancelar` | Instrucción del usuario (V99) |
| Presentación desde el maestro (nombre del artículo) | `parte.presentacion_maestra` | Instrucción del usuario (V100) |
| JEFE_PRODUCCION y ASIST_PRODUCCION ven y registran **todas** las líneas | `parte.lines_for` | Instrucción del usuario (V103) |
| Calidad: Jefe y Supervisor corrigen lo del Asistente con motivo e historial | `calidad_v74.editar_*` | Instrucción del usuario (V103) |
| Eliminaciones: con motivo, auditoría del detalle, y «de baja» si hay historial | `fleet`, `attendance`, `parte`, `ruta_puntos` | Trazabilidad |
| Fotos ilimitadas (`save_evidences(..., maximo=None)`) | `distribution.py`, vistas | Regla general del usuario (V94) |
| `audit_trail` registra todo cambio de usuario; nunca `password_hash` | `services/audit_trail.py` | Trazabilidad y seguridad |

## 4. Estructuras que deben mantenerse
- Blueprints y nombres de endpoints (`url_for` en 274 plantillas y en pruebas).
- Códigos de roles, permisos, tipos de alerta y claves de parámetros: viven en la base del servidor; renombrarlos
  rompe la configuración real (existe `seed._rename_roles`/`_merge_roles`/`_retire_permissions` para casos explícitos).
- Formatos de Excel de la empresa que el sistema lee (programación de distribución «empresa», CONTROL DE PRODUCCIÓN
  hoja PROGRAMACIÓN, exportación de GS1, exportaciones de SAP): cambiar el lector puede dejar de reconocer los
  archivos reales que ya usan.
- `tests/conftest.py`: los parámetros que fija preservan el comportamiento antiguo probado.

## 5. Cambios de alto impacto (pensar antes de tocar)
`core.py`, `alerts.py`, `stock.py`, `orders.py`, `distribution.py`, `rutas_manual.py`, `sap_sl.py`, `uploads.py`,
`views/common.py`, `views/__init__.py`, `templates/base.html`, `models.py`, `catalogs.py`, `seed.py`, `db.py`,
`app/__init__.py`, `deploy/actualizar.sh`.

## 6. Errores anteriores que no deben repetirse
Ver `05_DEVELOPMENT_HISTORY.md` §4. En especial: migración distinta del modelo; fechas que asumen el mes en curso;
textos más largos que la columna en PostgreSQL; escribir JSON sin reasignar; ejecutar la suite completa mientras se
edita; dar por hecha una acción en el servidor que solo puede hacer el usuario.
