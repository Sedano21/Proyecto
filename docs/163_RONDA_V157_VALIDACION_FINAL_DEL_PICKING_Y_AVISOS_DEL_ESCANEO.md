# Ronda V157 – Validación final del picking y avisos grandes del escaneo

## Pedido (11-dic-2026)
- «Vamos a realizar 2 validaciones: una al inicio para que revise cuál lote está asignando el sistema y al último para
  comparar lo que realizó el auxiliar con lo asignado; si coincide le debe decir *coincide* y no habría necesidad de
  revisar la 2.ª vez; si no coincide, lo debe revisar.» Validan: Líder Operativo, Coordinador de Almacén y Jefe de Logística.
- El auxiliar busca el lote reservado. Si escanea otro lote: aviso «está picando un lote que no es» con dos opciones,
  **Volver** o **Cambiar de lote** (recién ahí se habilita el cambio).
- Si escanea otra presentación (otro producto): alerta **grande, en la cara**. Solo se cambia de lote, no de producto.
- Picking incompleto u OV que no sale: lo deciden los encargados en la validación final.

## Qué se hizo
### Validación final (`services/picking_validacion.py`, migración 0089 `picking_tasks.validacion_final`)
- La 1.ª validación (planificación del sistema) no cambia.
- «Todo listo» (por OV o consolidado por cliente) compara lo picado con lo asignado:
  - **Coincide** (mismos lotes, cantidades completas) → listo, sigue solo al despacho, sin otra revisión.
  - **No coincide** (lote cambiado, lote agregado, incompleto) → «Por validar»; tarea `PICKING_POR_VALIDAR` al Líder
    Operativo, Coordinador de Almacén y Jefe de Logística. Mientras tanto no se registra ni se cambia nada.
  - Si salió incompleto, la observación (motivo) es obligatoria.
- Quien valida (permiso `picking.validar_final`):
  - **Validar**: sigue al despacho. Si salió incompleto, lo no picado se libera y el saldo se reprograma a la fecha que
    indique (misma lógica del despacho parcial: OV de saldo al confirmar la salida; aviso al ejecutivo).
  - **Devolver para corregir** con motivo: tarea `PICKING_OBSERVADO` a los auxiliares; corrigen y vuelven a marcar listo.
  - **Reprogramar la OV** (solo si no se picó nada): pasa a otra fecha con sus reservas; aviso `PICKING_OV_REPROGRAMADA`
    al ejecutivo y a Comercial (y a Logística si estaba en una ruta).
- Con un lote cambiado, la OV ya no pasa sola a «Preparada» al llegar al 100 %: espera la validación final.
- El Asistente de Almacén también valida (regla V66: tiene todo lo del Líder Operativo).

### Escaneo (`_v155_escaneo.html`)
- El código de barras, la pistola lectora y la lectura del sticker están en un solo bloque. Antes, dentro del paso 2,
  los botones del código de barras no hacían nada (su código solo estaba en la pantalla antigua): corregido.
- Aviso grande (pantalla completa, vibración):
  - **Otra presentación**: producto leído vs lo que pide la OV; solo «Volver».
  - **Lote que no es el reservado** (y se puede usar): «Volver» o «Cambiar de lote» (motivo, cantidad, observación).
  - **Lote que no se puede picar** (no verificado, sin saldo, bloqueado por Calidad…): motivo y «Volver».
  - Lote en otro almacén o que no existe en el sistema.
- Ruta de solo lectura `alm.picking_find_lot` (`/almacen/picking/<id>/buscar-lote`): de qué producto es un lote leído.
- «Picado» del escaneo ahora muestra lo picado (antes mostraba lo despachado).

## Pruebas
- `tests/test_v157.py`: coincide; lote cambiado validado al final; incompleto con saldo; OV sin picar reprogramada;
  devolver y corregir; pantalla y búsqueda de otra presentación.
- Prueba en navegador (Pixel 5): otra presentación por código y por sticker, lote no reservado con «Cambiar de lote»,
  sticker del lote reservado.
