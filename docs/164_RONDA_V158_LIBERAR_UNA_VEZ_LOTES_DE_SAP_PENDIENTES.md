# Ronda V158 – Liberar una sola vez los lotes de SAP que quedaron pendientes de revisión

## Autorización (11-dic-2026)
«Sí, los lotes que se traen o actualizan del SAP al módulo sí libéralo, pero fíjate si están pasando por algún proceso
dentro del módulo, allí debes estar mosca; también al actualizar no vayas a perder la información que se tiene en el
módulo, digamos los lotes en fumigación, el tiempo de fumigación de algunos lotes, etc.»

## Qué se hizo
- `services/liberar_lotes_sap.py` (`aplicar_una_vez`), llamado desde la sincronización de catálogos (`app.cli init`, que
  corre al actualizar el servidor). Se ejecuta **una sola vez** (marca `V158_LIBERAR_LOTES_SAP` en la auditoría).
- Libera los lotes «Pendiente de revisión» con origen **CARGA_SAP** que no están en ningún proceso del módulo. Se dejan
  como están (y se listan con el motivo) los que:
  - cambiaron de estado en el módulo (p. ej. fin de fumigación), tienen motivo de estado u observación;
  - tienen fumigación registrada o programada;
  - tienen solicitud de liberación o revisión de Calidad, registro de Calidad o certificado;
  - están en reempaque, desembalaje, traslado, liquidación, conteo físico, entrega de materiales o tienen reservas.
- Lo que entra por los flujos del propio módulo (producción, compras, importaciones, devoluciones…) no se toca.
- Si ya existe parte disponible del mismo lote, la cantidad se suma a ese segmento.
- Después se reevalúan las OV con faltante de esos productos (si fallara, no detiene la actualización).
- Aviso informativo `LOTES_SAP_LIBERADOS` (Calidad, Almacén, Logística) con lo liberado y lo que quedó pendiente.

## La carga de SAP no pierde información del módulo
- Los lotes en fumigación, pendientes tras fumigar, observados, etc. conservan su estado y sus datos (inicio y
  liberación de la fumigación, zona, fumigación programada, ubicaciones, observaciones). Solo la cantidad sigue a SAP
  (regla V119). Lo cubre `tests/test_v158.py` y `tests/test_v156.py`.

## Pruebas
- `tests/test_v158.py`: libera solo los libres y reevalúa la OV; omite fumigados, programados y solicitados a Calidad; no
  toca los de producción; una sola vez; suma al segmento disponible; la carga de SAP conserva la fumigación.

## Sin migración.
