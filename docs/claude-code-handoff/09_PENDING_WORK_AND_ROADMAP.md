# 09 · Trabajo pendiente y hoja de ruta

Se separan: **A. acordado/solicitado por el usuario y aún pendiente**, **B. errores e inconsistencias conocidos**,
**C. propuestas nuevas (no acordadas)** y **D. deuda técnica**. Nada de esto se ha ejecutado en esta transferencia.

## A. Pendientes acordados o solicitados (dependen del servidor o de datos del usuario) [Conversación]
| # | Pendiente | Quién | Estado |
|---|---|---|---|
| A1 | Eliminar los 2 registros de prueba de Producción (un parte programado de ENV_MANUAL y un parte de TRUER cargados como prueba) con «Eliminar este parte» | Jefe de Producción o Sistemas en el servidor | Herramienta hecha (V103); acción **pendiente** |
| A2 | Eliminar rutas de prueba con «Eliminar ruta» | Coord./Asist. de Distribución, Jefatura de Operaciones o Sistemas | Herramienta hecha (V99); acción **pendiente** |
| A3 | Quitar choferes de prueba y un chofer indicado por el usuario: Flota → eliminar con «Quitarlo de sus rutas» | Distribución | Herramienta hecha (V94/V97); acción **pendiente de confirmación** |
| A4 | Subir el Excel de GS1 en Configuración → tabla GS1 ↔ SAP y revisar «Volver a emparejar» | Comercial o Jefatura de Producción | **Pendiente** |
| A5 | Activar el envío de solicitudes de traslado: `sap_escritura_traslados`, base en `sap_escritura_empresas`, `traslado_cardcode`, `traslado_cardname`, y **nombre del campo de usuario de SAP** del tipo de operación en `traslado_campo_tipo_operacion` | Sistemas + confirmación de SAP | **Pendiente**; payload no probado contra SAP real |
| A6 | `ANTHROPIC_API_KEY` en el servidor para leer la programación desde imágenes | Sistemas | **[Pendiente de confirmación]** si ya se configuró |
| A7 | Confirmar si la presentación de los artículos está en otro campo del maestro de SAP (hoy se toma del nombre «* 400 G») | Usuario / SAP | **Pendiente de confirmación** |
| A8 | Verificar que la unidad reportada por el usuario que no salía en el checklist esté registrada (y no de baja) en Flota | Distribución | **Pendiente de confirmación** |
| A9 | Registro de la aplicación en el tenant de Microsoft 365 (docs/09 S4) | TI | **[No verificado]** |
| A10 | Plazo legal de retención de datos personales (docs/09 S7) | Asesoría legal | **Pendiente** |
| A11 | Un mensaje del usuario de la ronda V92 llegó cortado («…y tam»); se preguntó qué seguía y no hubo respuesta | Usuario | **Sin respuesta** |

## B. Errores e inconsistencias conocidos
- docs/41 §1.5 (07-nov) puntos 4–7 y 9 «Informado» (mover parada deja ruta vacía, indicador de entregas parciales,
  conformidad en entrega parcial, numeración de certificados por conteo, mezcla demo/simulación en indicadores):
  **[No verificado]** si se corrigieron después.
- Hallazgos H1–H7 de `06_AUDIT_AND_SECURITY.md` (datos reales en algunos documentos y en dos textos de código, `DEMO_MODE`
  por defecto 1, contraseña demo en README, `.whl` en la raíz, documentación desactualizada, `SAP_SL_VERIFY`).
- Límite de subida de Caddy (25 MB) frente a `MAX_UPLOAD_MB` (300 MB) — `08` §6.
- 29 rutas solo exigen sesión (`login_required`), sin permiso específico: confirmar con el usuario que es lo deseado (`04` §2, `06` §5).

## C. Propuestas nuevas (no acordadas; requieren autorización del usuario)
1. Reemplazar los datos reales detectados (H1) por ficticios.
2. Actualizar `README.md` (versión, número de pruebas, enlace a este paquete de transferencia).
3. Alinear el límite de Caddy con la política de fotos ilimitadas.
4. Probar en la base de **pruebas** de SAP la creación de `InventoryTransferRequests` (V103) y documentar el UDF real.
5. Prueba E2E con navegador de las pantallas críticas (Mi ruta, parte, carga de unidades) para el JavaScript.

## D. Deuda técnica (inferencia técnica, sin acuerdo de cambio)
- `app/models.py` (~3 300 líneas) y `app/catalogs.py` (~4 200 líneas) en un solo archivo cada uno.
- Módulos y blueprints nombrados por ronda (`v22`, `v24`, `v29`, `v30`, `services/v30.py`, `v33.py`, `v42.py`,
  `*_v73.py`, `*_v74.py`…): dificulta ubicar la lógica por dominio.
- Mucha lógica en columnas JSON (requiere reasignar copias para persistir cambios).
- La suite tarda ~16 min; no hay ejecución en paralelo.
- `conftest.py` acumula parámetros para preservar comportamientos antiguos: cada cambio de regla debe revisar si una
  prueba antigua depende de la regla anterior.
- Historial de Git local superficial (desde V7): para recuperar historia anterior, `git fetch --unshallow`
  **[No verificado]** si el remoto conserva la historia completa.

**No refactorizar** nada de D sin una instrucción expresa: la prioridad del usuario es la marcha blanca y la
estabilidad (ver `10`).

## E. Próximos pasos recomendados para la segunda cuenta
1. Leer `00` y `10`; ejecutar la suite completa una vez para confirmar el estado (938/1 esperado).
2. Atender la siguiente instrucción del usuario como una ronda **V104** siguiendo la convención (código + migración +
   catálogo + prueba + doc + README + suite + commit + push).
3. Recordar al usuario los pendientes A1–A8 cuando sea pertinente, sin ejecutarlos por su cuenta.
