# Ronda V134: Reporte de registros de Calidad legible, capacidad de almacenes y rutas del siguiente día hábil

**Fecha:** 05-dic-2026 · **Migración:** ninguna · **Catálogo:** bloque V134 (capacidades de los almacenes externos con `PARAMS_AGREGAR`)

## Observación
«Cuando Calidad ingresa para ver sus reportes que cargó y lo filtra por día no puede ingresar a visualizar el reporte, le
genera error.» En la captura, el registro de fumigación mostraba «Lineas [{'lot_id': 148, 'product_code': …}]» en bruto
y no había forma de abrir el registro.

## Diagnóstico
- Con datos de prueba (fumigación con varios lotes, campos de sí/no, caracteres especiales, informes de recepción subidos con llegadas), el reporte del día responde en pantalla, PDF y Excel. La ficha de cada registro también abre. **No se pudo reproducir el error**: se pidió al usuario el mensaje o código que aparece y el botón que lo produce.
- Sí había dos defectos visibles:
  - los datos compuestos (lista de lotes fumigados, llegadas, informe subido) se imprimían como texto en bruto;
  - no había enlace al registro.
- Además, una fecha mal escrita en el filtro (`?dia=04/12/2026`) terminaba en la pantalla de error.

## Cambio
- Las listas de datos (lotes fumigados, llegadas…) se muestran como **tabla**, con encabezados legibles (Producto, Lote, Cantidad, Almacén, Fecha…). Los datos compuestos se muestran como «campo: valor». No se imprime el identificador interno del lote ni el contraste interno con SAP.
- Cada registro tiene el enlace **«abrir el registro»** a su ficha. No aparece en el PDF.
- Una fecha mal escrita en el filtro muestra el aviso «Fecha inválida… Use el selector de fecha» y la página carga igual.

## Capacidad de los almacenes
**Pedido:** «La capacidad de algunos almacenes figura acá y en el Excel que te mandé: por favor registra los datos y bríndanos la opción para que desde Configuración se agregue la capacidad del 1560, que es la que faltaría, o de los demás que falten.»

**Datos del usuario**, registrados en `almacen_capacidad_ton` como capacidad instalada en toneladas:

| Almacén | Tipo | Capacidad |
|---|---|---|
| EXT-001 | propio | 275 |
| EXT-002 | alquilado | 564 |
| EXT-013 | alquilado | 1.027 |
| EXT-005, EXT-010, EXT-011 y EXT-014 | alquilados | 0 (variable) |

**Cómo se aplica:** al desplegar, una sola vez (`PARAMS_AGREGAR`). Solo agrega los almacenes que aún no tengan capacidad registrada en el módulo, sin pisar lo ya registrado, y queda en la auditoría.

**Configuración › Almacenes:** nueva columna «Capacidad (t)» con «propio / alquilado». Ahí se registra la capacidad del 1560 (ALM-001) o de cualquier otro almacén, con el permiso `config.editar`. También se puede registrar en Semáforo de inventarios › Capacidad, con el permiso `almacen.capacidad`.

## «Mi ruta» y «Carga de unidades» hasta el siguiente día hábil
**Cómo se encontró:** la suite completa del 05-dic (sábado) falló en 7 pruebas.

**Defecto real:** «Mi ruta» del chofer y la pantalla «Carga de unidades» solo mostraban las rutas de ayer a «mañana». Un sábado, la ruta del lunes no se veía.

**Cambio:** ahora muestran hasta el **siguiente día hábil** de Distribución.

**Pruebas:** tres pruebas de V124, V125 y V128 pedían la vista semanal sin fecha y fallaban según el día de la semana. Ahora pasan la fecha del picking.

## Archivos
`app/templates/cal_reporte.html`, `app/views/calidad_v13.py`, `app/catalogs.py`, `app/templates/config.html`,
`app/views/__init__.py` (`warehouse_edit`), `app/services/ruta_chofer_v73.py` (`rutas_de`), `app/services/carga_v70.py`
(`de_hoy`), `tests/test_v134.py`, `tests/test_v124.py`, `tests/test_v125.py`, `tests/test_v128.py`.
