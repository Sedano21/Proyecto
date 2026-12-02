# Validación de la transferencia

Fecha: 02-dic-2026 · Commit de referencia: `431df4c` (V103) · Rama `claude/automatizacion-corporativa-app-1cu2g5`.
Revisión 2: ampliación de `03`, `04` y `06` y revalidación de todo el paquete.

## 1. Alcance
- Solo se crearon o editaron archivos dentro de `docs/claude-code-handoff/`. No se modificó código fuente,
  configuración, dependencias ni documentos previos del repositorio; no se ejecutaron migraciones ni acciones contra
  producción; **no se hizo commit ni push** (instrucción del usuario). `git status --short` muestra únicamente
  `?? docs/claude-code-handoff/`.
- Para extraer datos se creó la aplicación con una base SQLite **temporal en el scratchpad** (no se tocó `instance/`).

## 2. Documentos (13/13 presentes en `docs/claude-code-handoff/`)
| Documento | Contenido | Mermaid | Estado |
|---|---|---|---|
| `00_MASTER_CONTEXT.md` | Propósito, estado, arquitectura, reglas, orden de lectura, índice | 1 | Completo · revisado en esta pasada |
| `01_PROJECT_ARCHITECTURE.md` | Carpetas, capas, petición, autenticación, integraciones, procesos | 4 | Completo |
| `02_BUSINESS_LOGIC.md` | Reglas por módulo | 1 | Completo |
| `03_DATABASE_AND_DATA_MODEL.md` | 147 tablas (clase, PK, FK), ER, 285 FK, unicidad, cascadas ORM, tablas críticas, relaciones frágiles, precauciones, cadena 0001→0079 con dependencias | 2 | Completo · **ampliado** |
| `04_API_AND_INTEGRATIONS.md` | 307 rutas con método, funcionalidad, acceso/permisos, parámetros, respuesta, errores, archivo:línea; autenticación/validaciones; errores HTTP; SAP (lecturas, escrituras y candados, parámetros, dependencias); no verificado contra servicios reales | 1 | Completo · **ampliado** |
| `05_DEVELOPMENT_HISTORY.md` | Etapas, rondas V7–V103, errores, decisiones descartadas | 0 | Completo con límites (§5) |
| `06_AUDIT_AND_SECURITY.md` | Auditorías previas, controles, H1–H7 con ficha completa, permisos × roles | 0 | Completo · **ampliado** |
| `07_TESTING_AND_VALIDATION.md` | Inventario, conftest, comandos, resultados, huecos | 0 | Completo |
| `08_ENVIRONMENT_AND_DEPLOYMENT.md` | Requisitos, variables (solo nombres), CLI, despliegue | 1 | Completo |
| `09_PENDING_WORK_AND_ROADMAP.md` | Pendientes, errores, propuestas, deuda | 0 | Completo · nota de rutas actualizada |
| `10_CRITICAL_RULES_AND_DO_NOT_CHANGE.md` | Reglas del usuario y contratos técnicos | 0 | Completo |
| `11_FILE_BY_FILE_REFERENCE.md` | Archivos clave | 0 | Completo (selección, no exhaustivo) |
| `TRANSFER_VALIDATION.md` | Este documento | 0 | — |

## 3. Verificaciones realizadas
| Verificación | Método | Resultado |
|---|---|---|
| Existencia de los 13 documentos y del índice de `00` | `ls` + comparación con la tabla §9 de `00` | Coinciden; todos dentro de `docs/claude-code-handoff/` |
| Rutas de archivos citadas (`app/…`, `tests/…`, `deploy/…`, `migrations/…`, `docs/NN…`, nombres de documentos del paquete) | Script sobre los 13 documentos | Sin referencias rotas (solo 2 falsos positivos esperados: la plantilla `migrations/versions/NNNN_vNN.py` y el símbolo `tests/test_v64._cliente`, que existe como función `_cliente` en `tests/test_v64.py:27`) |
| Relaciones del diagrama ER de `03` | Cada arista contrastada con las FK de `Base.metadata` | Las 20 aristas son FK reales; no se añadieron relaciones no confirmadas |
| Conteos de esquema | `Base.metadata` + migraciones | 147 tablas = 147 `op.create_table` en migraciones; 285 FK; 1 `ondelete` (`SET NULL`); cadena lineal de 79 revisiones; ninguna elimina tablas/columnas en `upgrade()` |
| Rutas | `app.url_map` | 307 (116 GET, 144 GET+POST, 47 POST); acceso: 270 `perm_required`, 29 `login_required`, 8 públicas (3 con condición verificada en el código) |
| Prefijos de blueprints | `Blueprint(..., url_prefix=...)` | Coinciden con `00` §4 |
| Evidencias de H1–H7 | `grep` con número de línea, sin reproducir valores | Confirmadas; ninguna con evidencia de corrección |
| Sin secretos | `grep` de asignaciones de clave/token, prefijos de claves conocidas, llaves privadas y del nombre de la base de SAP | Ninguno |
| Sin datos reales | `grep` de placas, RUC, correos y de la contraseña demo | Ninguno (solo datos demo ficticios `DEM-…` y códigos de formato) |
| Sin identificadores de modelo | `grep` | Ninguno |
| Consistencia de cifras entre documentos | `grep` de «147 tablas», «307 rutas», «170 servicios», «249 permisos», «913 funciones», «285 claves foráneas» | Consistentes |

### Correcciones hechas en esta revisión
1. `04` y `00`: decían que había un «enlace público de seguimiento de OV (`seg.*`)». **Es falso**: todas las rutas
   `seg.*` exigen permiso. Corregido en ambos (en `00`, descripción del blueprint `seg`).
2. `06` §5 y `09` §B: «rutas sin `perm_required` por revisar» → ahora clasificadas (29 de solo sesión, 8 públicas).
3. `03` §2: migraciones que tocan datos identificadas por patrón (0006, 0007, 0010, 0011, 0012, 0013, 0056, 0071,
   0075, 0078) en lugar de «no verificado».
4. `04`: el horario del vigilante de SAP ahora indica el defecto del catálogo (`sap_sync_horario` = 06:00-21:00); el
   valor del servidor sigue sin verificar.

**No verificado:** la sintaxis Mermaid no se renderizó con una herramienta (no hay `mmdc` en el entorno). No se
ejecutaron pruebas (tarea documental; último resultado: 938 passed, 1 skipped en V103). Los parámetros y respuestas por
ruta en `04` §8 provienen de análisis estático por patrones (inferencia técnica, indicado en el documento).

## 4. Información que solo existía en la conversación (ahora documentada)
Reglas de trabajo del usuario (`10` §1), push = despliegue, convención de rondas, detalle de V88–V103 y sus errores,
pendientes en el servidor (`09` §A), «lo subido prima», los 4 perfiles que eliminan rutas, Producción en todas las
líneas, correcciones de Calidad, mensaje cortado de V92.

## 5. Pendiente de verificación (no se intentó resolver modificando código ni configuración)
| Punto | Dónde se documenta |
|---|---|
| Estado real del servidor (variables, `DEMO_MODE`, `SAP_SL_VERIFY`, usuarios demo, timer de actualización) | `06` H2, H3, H4, H7; `08` |
| Configuración actual de Caddy (25 MB del repositorio vs `MAX_UPLOAD_MB` 300) | `06` §3, `08` §6 |
| Si se realizaron las acciones pendientes en el servidor (eliminar partes y rutas de prueba, GS1, parámetros de traslados, clave de la API de imágenes…) | `09` §A |
| Si los traslados a SAP (`InventoryTransferRequests`, V103) funcionan contra SAP real | `04` §7, `09` A5 |
| Nombre del campo de usuario (UDF) de SAP para el tipo de operación | `04` §4.1 y §7 |
| Contenido del artefacto publicado de reingeniería V76-6 | `06` §1 |
| Si se corrigieron los puntos «Informado» de la auditoría `docs/41` | `06` §1, `09` §B |
| Historia de Git anterior a V7 (clon superficial) y conversaciones anteriores a V88 | `05` |

## 6. Conclusión
Los 13 documentos solicitados existen, están dentro de la carpeta de transferencia, sus referencias son válidas y no se
detectaron contradicciones entre ellos tras las correcciones del §3. **La documentación está completa para iniciar la
transferencia**, con la salvedad de los puntos del §5, que dependen del servidor, de SAP o del usuario y quedan
marcados como pendientes de verificación (no son documentos faltantes).

## 7. Lista de comprobación para la segunda cuenta
- [ ] Leer `00` → `10` → `01` → `02` → `08` → `07` → `09`; consultar `03`, `04`, `06` y `11` según la tarea.
- [ ] Ejecutar la suite completa y confirmar 938 passed / 1 skipped.
- [ ] Confirmar con el usuario si este paquete debe versionarse (commit/push), recordando que el push despliega.
- [ ] Preguntar al usuario por los pendientes del §5 y de `09` §A antes de asumir su estado.
