# Ronda V122 — Calidad: subir el informe de recepción (PDF o Excel) y registrarlo en el sistema

**Fecha:** 04-dic-2026 · **Migración:** ninguna · **Catálogo:** sin cambios

## Observación
En **Calidad › Informes de recepción**, Jefatura y Supervisión de Calidad no veían ningún botón para subir su informe. El formulario
solo aparecía dentro de la tarjeta de cada compra con orden generada o de cada importación; si la lista estaba vacía, o la compra aún
no estaba en el módulo, no había dónde subirlo.

## Cambio
- Nueva sección **«Subir informe de recepción»** arriba de la pantalla, visible para quien tenga `calidad.registrar` (Jefatura y
  Supervisión de Calidad). Pide el tipo (compra nacional o importación) y el archivo PDF o Excel. Producto, lote, proveedor, fecha,
  resultado y nota son opcionales.
- El informe queda como **registro de Calidad** del formato que corresponde, con el archivo adjunto:
  - compra nacional → `RECEPCION_MP` (REG-HACCP-CAL-002);
  - importación → `RECEPCION_IMPORTADO` (REG-CAL-005).
  
  Además se registra en auditoría (`INFORME_RECEPCION_SUBIDO`) y se avisa a Compras e Importaciones con la alerta `COMPRA_INFORME_CALIDAD`.
- Botones **«Registrar en el sistema»** que abren los formularios REG-HACCP-CAL-002 y REG-CAL-005 ya cargados en el módulo.
- Lista desplegable **«Informes subidos»** con fecha, tipo, producto, lote, proveedor, resultado, enlace al archivo y quién lo registró.
- Las tarjetas por compra e importación siguen funcionando igual.

## Archivos
`app/services/calidad_v74.py` (`subir_informe_recepcion`, `informes_subidos`), `app/views/calidad.py` (rama `tipo=suelto`),
`app/templates/v74_informes_recepcion.html`, `tests/test_v122.py`.
