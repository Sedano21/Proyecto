# Ronda V127: GR o MP fumigado sin procesar a los 15 días

**Fecha:** 04-dic-2026 · **Migración:** ninguna · **Catálogo:** bloque V127 (destinatarios de `FUMIGADO_ESTANCADO`)

## Observación
«Si un producto ha sido fumigado en GR o MP y pasado 15 días no ha sido procesado debe llegarle la alerta a Calidad y
Almacén para la revisión correspondiente o disposición.»

## Lo que ya existía (V26)
La alerta «Fumigado estancado» llega a Calidad y Almacén para cualquier producto ya fumigado que sigue en almacén:
- un aviso a los 15 días de terminada la fumigación (parámetro `fumigado_dias_aviso`);
- una alerta al llegar a los 20 días (parámetro `fumigado_dias_max`).

## Cambio
- **Para GR y MP**, la alerta indica que el lote **no se ha procesado** y pide a Calidad y Almacén la **revisión y la disposición**: programar su proceso, una nueva fumigación o No utilizable. También muestra el estado del lote.
- **Destinatarios:** se suma el Líder de Almacén. Ya estaban Calidad (Jefatura, Supervisión y Asistente), Coordinación y Supervisión de Almacén y Jefe de Logística.
- **Frecuencia:** una vez por nivel (15 y 20 días) y por lote.

## Archivos
`app/services/fumigados.py`, `app/catalogs.py`, `tests/test_v127.py`.
