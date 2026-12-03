# Ronda V116 (03-dic-2026): picking con el celular como RF (etiqueta escaneada o con foto, y modo manual)

Observación de la marcha blanca de Almacén del 03-dic-2026. Solo datos ficticios en pruebas (`tests/test_v116.py`; la
lectura con la API se simula). Las fotos de etiquetas del usuario se usaron solo para conocer el formato. Parte de
`6ea3610`; el punto de recuperación local es la etiqueta `recuperacion/antes-v116`.

## Observación del usuario
«En el apartado de picking vamos a usar el celular como RF. Las dos primeras imágenes son de PT y la tercera es la
etiqueta de GR y MP. Panetones y conservas, que no producimos, son manuales; por eso son dos maneras: escaneado con el
celular y semimanual, porque lo jala de SAP y solo es validarlo como se tiene ahora, y si no hay se puede cambiar de
lote. Lo escaneado igual lo deben validar por si se escaneó mal.» Maqueta: pestañas «ESCANEADO / MANUAL» y tres
formatos (unidad, paquete, GR o MP).

## Las etiquetas reales
| Formato | Qué trae | Código de barras |
|---|---|---|
| PT unidad | Producto, LOTE, FP, FV | EAN-13 con sus dígitos |
| PT paquete | Marca, producto, «PACK n UNIDADES X n kg», LOTE, FP, FV | EAN del paquete |
| GR o MP (saco) | PRODUCTO, LOTE, FECHA DE VENCIMIENTO, PESO NETO | No tiene |

El código de barras solo identifica el producto: el lote y las fechas están impresos como texto. El escaneo de V86
esperaba un código propio «SKU|LOTE» que estas etiquetas no tienen.

## Qué se hizo
- **Pestañas «ESCANEADO / MANUAL»** en el picking de cada OV:
  - ESCANEADO es la pantalla de escaneo;
  - MANUAL es la vista de siempre, con los lotes reservados de SAP, el cambio de lote y el agregar lote.
- **Leer la etiqueta con una foto** (ESCANEADO): tres tarjetas, «Formato unidad», «Formato paquete» y «Formato GR o MP».
  - **Foto:** al tocar una tarjeta se abre la cámara del celular. La foto se reduce en el celular (1600 px) y se envía.
  - **Lectura:** el servidor la lee con la API de Claude (visión, JSON con esquema fijo; servicio nuevo
    `services/etiquetas_rf.py`): producto, dígitos del código de barras, lote, FP, FV y presentación.
  - **Emparejamiento con la OV:** primero por el EAN, en la tabla GS1 del módulo; si no, por el nombre del producto
    (así se reconoce el saco de GR o MP, que no tiene código).
  - **Lote:** se compara con los reservados y los válidos de la OV.
  - **Resultado en pantalla:** «✓ reservado», «⚠ válido pero no reservado», «⚠ no se leyó o no es válido: corríjalo» o
    «✗ el producto no está en esta OV».
- **Validación obligatoria:** lo leído no se registra solo.
  - Llena el formulario con el lote **editable** («Lote (valide lo leído)»), las fechas leídas y la cantidad pendiente.
  - La persona revisa y registra.
  - Al registrar, el lote debe ser uno reservado; si no, se cambia en MANUAL.
- **Código de barras con la cámara o la pistola lectora:** además del «SKU|LOTE» de V86, ahora reconoce el **EAN** del
  producto (EAN-13/8, UPC, ITF) en la tabla GS1. Como el EAN no trae el lote, se elige el lote reservado (se propone si
  hay uno solo).
- **Sin la clave de la API en el servidor** (`ANTHROPIC_API_KEY`): la pantalla lo indica y se usan el código de barras y
  el modo MANUAL. El modelo se configura con `ETIQUETAS_MODELO` (o `RUTAS_IMAGEN_MODELO`).
- **Ruta nueva:** `alm.picking_read_label` (POST `/almacen/picking/<id>/leer-etiqueta`). Devuelve lo leído en JSON y no
  registra nada.

**Privacidad:** la foto de la etiqueta del producto se envía a la API de Anthropic para leerla (igual que la programación
en imagen de V91). La etiqueta no contiene datos de personas.

**Dónde:**
- `services/etiquetas_rf.py` (nuevo);
- `views/almacen.py` (`picking_scan`, `picking_read_label`, `_lineas_escaneo`);
- plantillas `v86_picking_escaneo.html`, `picking_task.html`, `_icons.html` (ícono de cámara);
- `style.css` (versión 1.3.8).

**Sin cambios de base de datos ni de catálogo.**

## Pruebas
- `tests/test_v116.py`: 4 pruebas.
  - Emparejamiento por código de barras y por nombre (saco sin código), lote no reservado, lote inválido y producto
    ajeno.
  - Pantalla con ESCANEADO / MANUAL y los tres formatos.
  - Leer una foto devuelve lo leído sin registrar; un formato no válido da error.
  - Sin clave de la API se indica el modo semimanual.
- Script de la pantalla verificado (sintaxis).
- Pruebas relacionadas (29 archivos de picking y escaneo): 345 aprobadas.
- Suite completa: **991 passed, 1 skipped** (18 min; línea base 987 + 4 nuevas, sin regresiones).

## Por probar en el almacén
La calidad de la lectura depende de la foto (luz, enfoque, etiqueta arrugada). Conviene probarla con las etiquetas
reales y ajustar las instrucciones si algún campo se lee mal.
