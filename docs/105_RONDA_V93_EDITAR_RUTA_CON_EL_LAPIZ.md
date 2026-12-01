# Ronda V93 (01-dic-2026): editar la ruta cargada con el lápiz

## Observación

«En la parte de distribución, cuando se cargue una ruta, se debe poder editar la ruta en todos los aspectos con el lápiz
desde el usuario de coordinador de distribución, asistente de distribución y jefe de operaciones».

## Qué se hizo

**Dónde está el lápiz**
- En el detalle de la ruta: botón «✎ Editar ruta».
- En el cuadro de despacho y en la lista de rutas: un lápiz junto a cada ruta, que abre la ruta con el editor ya abierto.

**Quién edita**
- Coordinador de Distribución, Asistente de Distribución y Jefe de Operaciones, con el nuevo permiso
  `distribucion.ruta_editar`.
- También quien ya tenía `distribucion.programar`.

**Qué se edita**, mientras la ruta no ha salido (propuesta o confirmada):
- **Fecha de la ruta:** no se acepta una fecha pasada ni un día no laborable de Distribución, y la unidad y el chofer
  deben estar libres ese día.
- **Hora de salida y zona.**
- **Transporte:** chofer de la empresa o tercero, con su costo y proveedor.
- **Vehículo:** cambiarlo o quitarlo.
- **Chofer:** cambiarlo o quitarlo.
- **Auxiliares:** agregarlos o quitarlos.
- **OV:** cambiar el **orden de visita**, quitarlas o agregar otras por despachar.
- **Traslados:** quitarlos o agregarlos.
- **Carga sin OV:** agregar, cambiar o quitar líneas (qué se lleva, destino y kg).

**Registro de los cambios**
- Cada cambio queda en «Cambios a la ruta», con quién lo hizo, qué cambió, de qué a qué y el motivo, y en la auditoría.
- Si la ruta ya estaba confirmada, el motivo es obligatorio.

Pruebas: `tests/test_v93.py`.
