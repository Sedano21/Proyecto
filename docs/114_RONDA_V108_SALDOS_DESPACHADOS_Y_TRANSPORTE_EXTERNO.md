# Ronda V108 (03-dic-2026): saldos de OV ya despachadas y transporte «EXTERNO» en la programación subida

Observación de la marcha blanca del 03-dic-2026 (revisión de la programación en Excel). Solo datos ficticios en
pruebas (`tests/test_v108.py`). Parte de `9274854`; el punto de recuperación local es la etiqueta
`recuperacion/antes-v108`.

## Observación del usuario
«Si colocan una orden ya despachada es porque se está despachando un parcial que se tiene pendiente: genera alerta pero
no bloquees. Y cuando es externo, generalo como externo y luego se regulariza la placa y el chofer, porque a veces ese
dato lo dan a último momento.»

## Antes
- «La OV … está despachada: no se programa» marcaba la ruta con problemas y no se creaba.
- «La placa EXTERNO no está en Flota: regístrela primero» impedía crear la ruta.

## 1. OV ya despachada = saldo pendiente
- Si la OV del archivo ya está despachada, en ruta, entregada parcialmente o entregada, la fila va en la ruta como
  **entrega sin OV**: «OV n (saldo pendiente) · cliente», con su peso y destino. Las varias filas de esa OV (una por
  producto) son una sola entrega.
- La revisión muestra el aviso «La OV n ya está despachada: se programa como saldo pendiente…»; **no bloquea**.
- Al crear la ruta se emite la alerta **«OV n programada otra vez: saldo pendiente»** (tipo «Programación de
  distribución») para verificar el despacho parcial y regularizar la OV en la ruta.
- **La OV no se modifica** (su estado y sus cantidades siguen igual).
- Vale para la plantilla del módulo y para el formato de la empresa.

## 2. Transporte «EXTERNO»
- Si la unidad dice «EXTERNO», «TERCERO» o «TRANSPORTE EXTERNO» (también con texto después, p. ej. «EXTERNO - por
  confirmar»), la ruta **se crea como transporte externo**:
  - sin placa ni chofer, y sin costo;
  - con la advertencia de completarlos;
  - con la alerta «Ruta #n: transporte externo por regularizar».
- **Regularizar:** en la ruta (lápiz) se asigna la unidad tercera registrada en Flota, el chofer y el transportista
  tercero con su costo.
- **Antes de confirmar la ruta** siguen las mismas reglas de siempre: unidad, chofer y validación del transporte
  externo por el Coordinador de Distribución.
- Vale para la plantilla del módulo y para el formato de la empresa.

**Dónde:** `services/rutas_excel.py` (`YA_DESPACHADA`, `es_externo`, `_saldo`, `_agrupar`, `_agrupar_empresa`,
`_datos`, `procesar`) y `services/rutas_manual.py` (`create_manual`: dato `externo_pendiente`, solo para la
programación subida).

**Sin cambios de base de datos ni de catálogo.**

## Pruebas
- `tests/test_v108.py`: 3 pruebas.
  - Plantilla con OV despachada repetida y «EXTERNO»: revisión sin errores, rutas creadas, alertas de saldo y de
    externo, la OV sin cambios.
  - Regularización del externo (unidad, costo y proveedor) y pantallas de la ruta.
  - Formato de la empresa con «EXTERNO» y una OV despachada.
- Pruebas relacionadas (26 archivos de rutas, programación y transporte externo, más migraciones y configuración):
  258 aprobadas.
- Suite completa: **956 passed, 1 skipped** (15 min; línea base 953 + 3 nuevas, sin regresiones).
