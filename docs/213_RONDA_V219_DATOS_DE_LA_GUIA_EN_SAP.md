# Ronda V219: datos de la guía de remisión en la pre-guía y su envío a SAP (17-dic-2026)

## Pedido del usuario

Transcripción de la capacitación de la asistente de distribución sobre cómo arma la guía en SAP, «para lo de guías». Respuestas del usuario (17-dic-2026):
1. **Autoriza** que el módulo cree la guía en SAP al validar la pre-guía.
2. Las series son: **T001** venta que despachamos (número de SAP), **001** guía interna cuando el cliente recoge (número manual), **T003** traslado a otro lado y **07** devolución.
3. La 001 es **una sola serie para todos**; el último número se verá luego.
4. Las **muestras** se verán luego.
5. Transporte **privado** con flota propia y **público** cuando va un transportista externo.

## Qué cambia

- **La pre-guía propone** lo que hoy se escribe a mano en SAP (`services/guia_datos.py`), y Distribución lo revisa en «Datos de la guía en SAP»:
  - **tipo de operación**: 01 venta / 13 muestra (según el tipo de venta de la OV);
  - **serie**: T001; 001 si el cliente recoge (modalidad RECOJO); T003 y 07 elegibles;
  - **inicio del traslado**: la fecha de la guía, editable para reprogramar;
  - **transporte**: privado o público. El indicador solo va si es público;
  - **OC** (si falta, se escribe), **cliente**, **placa, marca, conductor, licencia y transportista**, tomados de la **ruta** de Distribución.
- **Al validar, la guía se crea en SAP** (entrega basada en la OV, como antes) y ahora lleva además:
  - la **serie de numeración de SAP** que usan las entregas de esa serie;
  - los **campos de la localización** que la asistente deja en sus entregas (tipo de operación, etc.). Se toman de las últimas entregas de SAP de la misma serie, como en las guías SUNAT (V41);
  - los **campos de la guía de remisión** (placa, conductor, licencia, marca, modalidad de transporte, motivo, fecha de inicio del traslado). Se reconocen por su descripción en SAP, como en V48;
  - la **OC** como referencia del cliente (`NumAtCard`) y en el comentario (OC primero, OV al final, V86).
  - La fecha de contabilización y la del documento las sigue poniendo SAP.
- **Guía interna 001: correlativo único** (parámetro `guia_interna_ultimo`).
  - El módulo da el siguiente número al crear la guía en SAP y solo avanza el contador si SAP la acepta.
  - Así dos personas no sacan el mismo número.
  - **Mientras no se indique el último número usado, la guía 001 queda pendiente en SAP**, con ese aviso (punto 3).
- **Muestras (13):** quedan **pendientes en SAP**, con el aviso «sus campos en SAP aún no están definidos». Se registran en SAP como hoy hasta definirlas (punto 4).
- **Ya existía y sigue igual:**
  - varias guías por OV (lo que falta sale después en otra guía, V187);
  - reprogramar la fecha de la guía, también desde SAP;
  - lotes con FP y FV;
  - la guía espera la liquidación o el traslado del lote (V177 y V218);
  - los cambios de Comercial a último momento (V205).

## Archivos

- `app/services/guia_datos.py` (nuevo), `app/services/sap_sl.py` (`push_delivery`) y `app/services/guides.py` (revisión y envío).
- `app/views/distribucion_v12.py`.
- `app/templates/preguia_detail.html` y `base.html`.
- `app/catalogs.py`: parámetro `guia_interna_ultimo`.
- `app/static/style.css` (versión 1.8.1).
- `tests/test_v219.py`: 3 pruebas.

Sin migración.

## V220: Consolidado del picking, «sin asignar» que no aparecía

> En el consolidado del picking hay partes donde sale «Asignar auxiliares», pero no sale que falta asignar con el amarillo: debería salir «sin asignar».

**Causa:** el aviso amarillo solo miraba las tareas de picking **abiertas** sin auxiliar. Una OV con todas sus tareas en «listo», pero a la que aún le falta preparar algo (por ejemplo, SAP aumentó la cantidad o quedó un saldo), no tiene tarea abierta. Por eso no se marcaba, aunque nadie estuviera a cargo de lo que falta.

**Qué cambia** (`picking.sin_asignar`, `por_validar_lider` y `asignar_consolidado`):
- Esa OV sale **«sin asignar»** en amarillo y cuenta en «OV sin auxiliar asignado».
- Al asignarla, se crea otra tarea en el mismo almacén para lo que falta, con las personas elegidas.
- Si su picking terminó y **espera la validación final del líder**, el botón dice **«por validar (líder)»**: no hay nada que asignar; lo que falte lo crea la validación como faltante (V187).
- Prueba: `tests/test_v220.py`.
