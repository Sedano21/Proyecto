# Ronda V205: cambios de SAP en las OV (16-dic-2026)

## Pedido del usuario

> ¿Las cantidades y productos que cambian en SAP también se aplican solos a la OV? Desde que inicia el picado debe
> haber restricción rojo enorme de lo que se está agregando, o restando o cambiando de la OV que ya está iniciando
> picking; y alerta a coordinador de logística, líder operativo, asistente de almacén, jefe de logística, jefatura de
> operaciones, coordinador de distribución, porque son cosas que pasan y nos perjudican, e ir mapeando un reporte de
> esos cambios.

## Qué cambia

- **Las cantidades y productos que cambian en SAP se aplican solos a la OV** al cargar o sincronizar las OV, también en el modo de conciliación «ALERTAR».
  - Antes, en ese modo, solo se registraba una diferencia de conciliación y la OV no cambiaba.
  - Las diferencias de precio y de estado siguen yendo a la conciliación como antes.
  - La lógica está en el servicio nuevo `app/services/ov_cambios_sap.py` (`aplicar`).
- **Nunca se baja una cantidad por debajo de lo ya picado.**
  - Si SAP pide menos de lo picado, la OV queda en lo picado.
  - El cambio registra cuánto hay que **devolver** a la ubicación.
- **Cada cambio queda registrado** en la bitácora con la acción `OV_CAMBIO_SAP`.
  - Guarda la OV y el cliente.
  - Por producto guarda: antes, después, picado, a devolver y tipo (agregado, quitado, aumentado o disminuido).
  - Indica si el picking ya había iniciado.
- **Si el picking ya inició:**
  - **Aviso rojo grande** arriba de la pantalla del picking (tarea y picking por cliente) con lo que se agregó, quitó o cambió. Se queda hasta que alguien marca «Visto».
  - **Alerta urgente** `OV_CAMBIO_SAP_PICKING` (prioridad ALTA) para:
    - Coordinador de Logística;
    - Líder Operativo (Almacén);
    - Asistente de Almacén;
    - Jefe de Logística;
    - Jefatura de Operaciones;
    - Coordinador de Distribución.
  - Si el picking ya estaba listo o por validar y SAP agrega cantidad, la tarea se reabre para picar lo nuevo.
- **Reporte «Cambios de SAP en las OV»** (menú de Almacén, `/almacen/cambios-sap-ov`).
  - Filtros por fechas y búsqueda.
  - Muestra todos los cambios con antes, después, picado y a devolver, y si el picking estaba iniciado.
  - Se puede exportar a Excel.

## Prueba antigua actualizada por cambio de regla

`tests/test_marcha_blanca.py::test_conciliacion_ov_alerta_sin_modificar` esperaba que el modo ALERTAR **no** modificara la OV. Por el pedido explícito del usuario, ahora espera que:

- la cantidad se aplique;
- se registre el cambio en el reporte (`OV_CAMBIO_SAP`);
- no se cree una diferencia de conciliación por esa cantidad.

## Archivos

- `app/services/ov_cambios_sap.py` (nuevo) y `app/services/uploads.py`.
- `app/catalogs.py`: alerta `OV_CAMBIO_SAP_PICKING`.
- `app/views/almacen.py`: rutas `ov_cambio_sap_visto` y `ov_cambios_sap`, y aviso en las vistas de picking.
- Plantillas:
  - `_v205_aviso.html` y `v205_cambios_sap.html` (nuevas);
  - `picking_task.html`, `picking_cliente.html` y `base.html`.
- `app/static/style.css` (versión 1.7.6).
- `tests/test_v205.py`: 2 pruebas.

Sin migración.
