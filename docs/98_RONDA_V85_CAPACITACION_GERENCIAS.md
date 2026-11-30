# Ronda V85 (30-nov-2026): observaciones de la capacitación con las gerencias

Fuente: notas del usuario y transcripción de la capacitación con las gerencias (25-nov-2026). La transcripción solo se
usó para entender el contexto de cada nota; no se guarda en el repositorio.

| # | Observación | Qué se hizo | Estado |
|---|---|---|---|
| 1 | Falta la confidencialidad del usuario al inicio (política de seguridad) | El aviso que se acepta al ingresar suma la cláusula 6 «Confidencialidad de la información» y una tercera casilla obligatoria. Versión `1.1-borrador`: todos lo vuelven a aceptar al ingresar. | Hecho. El texto sigue siendo **borrador** para revisión legal. |
| 2 | Responsivo en celular, tablet, laptop y PC | Se recorrieron con navegador todas las pantallas del menú de 9 perfiles en 390, 768, 1366 y 1920 px. Se corrigieron el selector de vistas de Producción en celular y la barra superior en tablet. | Hecho (ver «Revisión responsive»). |
| 3 | Mensajes: Teams para lo administrativo; el chat del módulo es operativo | Se quita el chat a Gerencia, Comercial, Compras, Importaciones, Finanzas, Facturación y Gestión Humana. Entre operativos solo aparecen quienes usan el chat. | Hecho. La clasificación de áreas es **propuesta** (`CHAT_AREAS_ADMINISTRATIVAS`). |
| 4 | Tareas diarias: en cada perfil, lo que está encargado de hacer | «Mis actividades» en el Inicio de todos los perfiles, con enlace a cada pantalla (el mismo paso a paso del manual, sección 11). Solo muestra lo que el perfil puede abrir. | Hecho. |
| 5 | Revisar lo que se trae de SAP (información que no llega) | «Monitoreo de SAP»: qué dato se lee, cuándo fue la última lectura, filas y rechazos, y lo que no llegó a SAP. | Hecho. **Falta que el negocio indique qué dato concreto no llega** para revisarlo con la base real. |
| 6 | Descargar las evidencias como informe de incidencias de la ruta y por qué se llega tarde | «Informe de incidencias y evidencias» por ruta: salida vs programada, llegada vs cita, espera, impedimentos, incidencias, recepción y **por qué llegó tarde**. Imprimible como PDF y evidencias en ZIP. Enlazado desde la ruta y desde la OV. | Hecho. Tolerancia de 15 min **propuesta**. |
| 7 | Vista «requiere atención»: mejorar el listado | Tarjetas con resumen por urgencia (urgente, atención, seguimiento), en los informes y en «Cómo va la empresa». | Hecho. |
| 8 | Indicadores de producción en Informes | El informe de Producción suma OEE, disponibilidad, rendimiento y calidad (mismo cálculo del tablero OEE). | Hecho. |
| 9 | Estiba / no estiba obligatorio | Al registrar la OV se elige Sí o No (sin valor por defecto). Se muestra lo que dice la ficha del cliente como referencia. | Hecho. |
| 10 | Créditos, OV debajo del costo y nota de crédito: las aprueba la Gerencia de Administración y Finanzas | Crédito: lo aprueba GAF. OV con precio bajo el costo: la confirma GAF (Comercial ya no puede). Nota de crédito: primero la aprueba GAF y recién llega a Facturación. | Hecho. |
| 11 | Mapa lineal de seguimiento del cliente (mapa de relaciones) | En la OV, una línea de pasos: registrada → precio → stock → picking → despacho con guía → entrega → factura → cobro, con fecha y quién. | Hecho. |
| 12 | Expediente: guía SAP o guía SUNAT, regularizada o no, y conteos | El expediente del cliente y el de la OV dicen «Guía SAP» o «Guía SUNAT · regularizada / no regularizada» y cuántas guías SAP, guías SUNAT, facturas y notas de crédito hay. | Hecho. |
| 13 | Historial: quién lo hizo | En la OV, «Quién gestionó la OV»: fecha y hora, persona, perfil y qué hizo (visible para quien ve la OV). | Hecho. |
| 14 | Monitoreo de lo que no se sincroniza con SAP | Incluido en «Monitoreo de SAP» (OV, guías SUNAT, traslados, pre-facturas y liquidaciones pendientes o rechazadas; diferencias sin resolver). | Hecho. |
| 15 | Auditoría de sistemas: verificar si hay | Existía la bitácora de auditoría (solo Sistemas). Se suman «Auditoría de reportes» y «Monitoreo de SAP» para Sistemas, Gerencia General, GGA y GAF. | Hecho. Un agente de auditoría con IA **no** se implementó (se mencionó como pendiente en la reunión). |
| 16 | Código único por cada reporte para la auditora | Cada informe que se abre o descarga lleva al pie un código `RPT-AAAAMMDD-XXXXXX`, registrado con quién, cuándo, filtros y huella SHA-256 del archivo. En «Auditoría de reportes» se busca el código y se comprueba un archivo. | Hecho. |
| 17 | GAF: acceso a informes | GAF ya veía Informes; se suman la bandeja de gerencia, Desempeño por persona, Observaciones, el informe de reempaque, la Auditoría de reportes y el Monitoreo de SAP. | Hecho. |

## Parámetros nuevos

| Parámetro | Valor | Estado |
|---|---|---|
| `ov_estiba_obligatoria` | True | DEFINIDO |
| `aprobacion_gerencia_finanzas` | BAJO_COSTO, CREDITO, NOTA_CREDITO | DEFINIDO |
| `ruta_tolerancia_llegada_min` | 15 | PROPUESTO |
| `sap_monitor_horas_lectura` | 24 | PROPUESTO |
| `aviso_datos_version` | 1.1-borrador | PROPUESTO (texto en revisión) |

## Permisos y alertas nuevos

- `ov.aprobar_bajo_costo`, `credito.aprobar`, `nc.aprobar`: Gerencia de Administración y Finanzas.
- `auditoria.reportes`, `sap.monitoreo`: Sistemas, Gerencia General, Gerencia General Adjunta y GAF.
- `chat.usar` se retira a los perfiles de las áreas administrativas.
- Alertas `NOTA_CREDITO_POR_APROBAR` (a GAF) y `NOTA_CREDITO_RESUELTA` (a Comercial, cuando no se aprueba).
- GAF recibe también `OV_PRECIO_BAJO_COSTO` y `CONDICION_PAGO_SOLICITADA`.

## Revisión responsive

Recorrido automático con navegador de todas las opciones del menú de: Gerencia General, Líder de Almacén, Conductor,
Coordinación de Distribución, Jefatura de Producción, Ejecutivo de Ventas, Sistemas, Auxiliar de Despacho y Jefatura de
Calidad, en celular (390 px), tablet (768 px), laptop (1366 px) y PC (1920 px). Se busca desborde horizontal de la página
y elementos fuera de la pantalla que no estén dentro de una tabla con desplazamiento. Correcciones: selector de vistas de
Producción (se acomoda en varias filas en celular) y barra superior en tablet (solo íconos).

## Técnico

- Modelo `ReportIssue` (`report_issues`), migración `0068_v85`.
- Servicios: `codigo_reporte.py`, `sap_monitor.py`, `seguimiento_ov.py`, `informe_incidencias_ruta.py`; catálogo
  `app/actividades_rol.py`.
- `perm_required` guarda los permisos de cada pantalla (`_perms`) para listar solo las actividades que el perfil puede abrir.
- Pruebas: `tests/test_v85.py`. Se ajustaron `test_marcha_blanca` (tercera casilla) y `test_v25` (el chat es operativo).
  En `conftest.py` los flujos anteriores desactivan la estiba obligatoria y las aprobaciones de GAF (se prueban en V85).
