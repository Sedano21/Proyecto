# Ronda V132: umbrales del semáforo por vencimiento confirmados

**Fecha:** 05-dic-2026 · **Migración:** ninguna · **Catálogo:** bloque V132 (`PARAMS_DEFINIDOS`)

## Respuestas del usuario
- «Los umbrales del semáforo por vencimiento está bien»:
  - 🔴 vencido o vence en 30 días o menos;
  - 🟡 vence en 31 a 90 días;
  - 🟢 más de 90 días.
- «Es coordinador en la alerta de recepción contra SAP»: la alerta `RECEPCION_DIFERENCIA_SAP` (V129) sigue dirigida al Coordinador de Logística, al Jefe de Logística y al Jefe de Operaciones. No hay cambio.

## Cambio
- `semaforo_venc_dias` queda **DEFINIDO** en el catálogo.
- Mecanismo nuevo `PARAMS_DEFINIDOS` en `seed._apply_param_changes`:
  - un parámetro propuesto que el usuario confirma pasa a DEFINIDO **una sola vez** al desplegar;
  - no toca el valor y queda en la auditoría (`PARAMETRO_CAMBIO_CATALOGO`);
  - si después alguien lo cambia, no se vuelve a pisar.

## Archivos
`app/seed.py`, `app/catalogs.py`, `tests/test_v132.py`.
