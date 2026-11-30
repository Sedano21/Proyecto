# Ronda V88 (01-dic-2026): plan de producción con el formato de Producción, líneas nuevas, receta por línea, prueba del escaneo y datos internos de SAP

## 1. «Te he pasado este Excel muchas veces y no me deja subir»

**Causa.** El Excel CONTROL DE PRODUCCION sí se leía (pestaña PROGRAMACION, encabezado en la fila 7). Pero la carga
anterior solo guardaba las filas cuyo producto coincidía con un artículo del maestro del módulo. El resto lo descartaba
como «sin producto», así que la pantalla no mostraba lo que Producción registra. Con el Excel recibido, hoja PROGRAMACION:

| | Antes | Ahora |
|---|---|---|
| Filas con datos | 202 | 202 |
| Filas guardadas | 35 | 202 |

**Qué se hizo.** Nueva pantalla **Producción → Plan semanal (formato Producción)**, en `/produccion/plan/semanal`.
También aparece como sección plegable en Planeamiento.

**Columnas.** Muestra y permite editar las 16 columnas de la hoja, con el mismo nombre y en el mismo orden:

> FECHA · SEMANA · # OP · LINEA · PROGRAMADO · EJECUTADO · CLIENTE · PLANIFICADO MP- KG · PRESENTACION · U.M · CODIGO ·
> PRODUCTO · PRESENTACION / GRANEL · CANTIDAD / SACOS · DATOS DE GRANEL · OBSERVACION

**Subir el Excel.**
- Se usa «Actualizar con Excel» en Planeamiento o «Subir el Excel de Producción» en el Plan semanal.
- Se lee la hoja PROGRAMACION (o PLANIFICACION) y se guardan **todas** las filas, aunque el producto no coincida con el
  maestro o la línea no se reconozca. Esas filas quedan marcadas con su aviso.
- Las filas vacías (solo fórmulas) no se guardan.
- Las celdas con error de Excel (`#DIV/0!`, `#N/A`…) se guardan vacías y se avisan en la fila.
- Si se vuelve a subir, se reemplazan las filas cargadas desde Excel en las fechas del archivo. Lo agregado a mano en el
  módulo no se toca.

**Enlace con el plan diario.** Las filas cuyo CODIGO (o nombre) coincide con un artículo entran al plan diario. Con eso
cuentan para el cumplimiento, la capacidad por línea, la receta y los materiales que entrega Almacén. La cantidad del plan
va en la unidad del artículo:
- Artículos que se venden en kilos: los kg planificados.
- Envasados: kg planificados ÷ kg por unidad (por ejemplo, 50 kg de un producto de 500 g = 100 unidades).
- En selección (U.M = KG), el producto puede reconocerse por DATOS DE GRANEL.
- En envasado (UNIDADES), el producto se reconoce solo por su código o su nombre: el granel es lo que se usa, no lo que
  se genera.

**Editar desde el módulo.**
- **Agregar fila** y **editar** abren el mismo formulario con las 16 columnas.
- **Quitar** pide motivo. Si la fila estaba en el plan diario, esa entrada también se ajusta o se quita, con el flujo de
  siempre: el cambio de un asistente lo valida el Jefe de Producción.
- **Excel** descarga el plan con el mismo formato, más tres columnas: código y línea reconocidos, y avisos.

**Con el Excel real, en la base demo:** se guardan las 202 filas. Solo 11 entran al plan diario, porque la base demo no
tiene los códigos reales (MP-052, PT-200…). Con el maestro de artículos real (SAP), los códigos coinciden y entran al
plan.

## 2. «Poder agregar nueva línea»

Nueva pantalla **Producción → Líneas de producción**, en `/produccion/lineas`. El Jefe de Producción (permiso
`produccion.configurar`) puede:
- agregar líneas;
- editar el nombre, la capacidad kg/día y el proceso (ENVASADO o SELECCIÓN);
- definir los tipos de producto que genera cada línea;
- registrar cómo se escribe la línea en el Excel, por ejemplo «RAUMAK 4; R4»;
- desactivar una línea.

Una línea no se borra, porque queda en el historial de planes y partes. Las líneas nuevas aparecen en:
- planeamiento;
- partes;
- asistencia;
- análisis por grano;
- mantenimiento;
- la carga del Excel.

## 3. «Raumak 1 y 2; Raumak 3 y envasado manual SOLO generan PT y MQ»

R1, R2, R3 y ENV_MANUAL quedan con «genera: PT, MQ». Se valida al:
- registrar o modificar el plan;
- cambiar de línea;
- programar una solicitud;
- cargar el Excel.

Si no cumple, el sistema muestra este mensaje:

> «La línea R3 solo genera PT y MQ: MP-… es MP».

En el Excel, una fila así se guarda igual, con ese aviso, y no entra al plan diario.

TRUER, CIMBRIA y SEL_MANUAL no tienen restricción, porque no se indicó ninguna para ellas. El tipo de producto es el del
maestro o, si falta, el prefijo del código.

## 4. Receta en «Programación por línea»

En Planeamiento → Programación por línea, cada producto programado muestra, debajo de su fila, la **receta (lista de
materiales activa)** calculada para la cantidad programada. Por cada componente se ve:
- código y descripción;
- cantidad y UM.

Al pasar el cursor, se ve la cantidad por unidad y el almacén. Esto está aparte de los requerimientos y materiales de
abajo. Si el producto no tiene receta, se indica.

## 5. «Quiero poder probar lo del celular escanear como RF»

Nueva pantalla **Almacén → Probar el escaneo (celular / RF)**, en `/almacen/escaneo-prueba`.
- **Con celular:** el botón «Escanear con la cámara» lee códigos Code 128, QR, EAN-13 y Code 39. Funciona en Chrome de
  Android.
- **Con pistola RF** configurada como teclado: se dispara sobre el campo «Código leído». La pistola escribe el código y
  Enter.

El módulo dice qué es lo leído (producto, lote, almacén, cantidad, estado, FV y ubicaciones) y lleva un historial de
lecturas de la práctica. **No registra nada.**

Para practicar hay dos opciones:
- una **etiqueta de práctica** con código ficticio `PRUEBA-RF|LOTE-PRUEBA-01`;
- enlaces a la etiqueta imprimible de lotes reales.

Para el picking real se usa «Escanear» dentro de la tarea de picking (V86).

## 6. Comentarios internos de guías y facturas (panel «Guía de remisión» de SAP)

**Qué se lee.** El panel de la foto son los **campos de usuario (U_…) de la cabecera** del documento en SAP:
- transportista: código, nombre, RUC y dirección;
- tipo de operación y motivo de traslado;
- conductor: licencia y nombre;
- vehículo: placa y marca;
- modalidad de traslado;
- fechas de entrega y de inicio de traslado;
- motivo «otros»;
- peso neto / carga total;
- FEX GR Ind. VH M1-L y UM del peso bruto.

Su nombre técnico depende de la localización. Por eso se leen **todos los campos de usuario con valor** y se muestran con
la **descripción que tienen en SAP** (UserFieldsMD de ODLN, OINV y ORIN). Los valores de lista se traducen, por ejemplo
«02» → «Transporte privado (02)». También se lee el comentario del documento.

**Cuándo se lee.** Es solo lectura y se guarda para verlo aunque SAP no responda:
- **Guías:** con el historial del vigilante (solo lo que cambió) y cada vez que se abre la guía de SAP.
- **Facturas y notas de crédito:** al leer la facturación y al abrir la factura de SAP.

**Dónde se ve.**
- La guía de SAP (`/ov/guia-sap/…`) y la factura de SAP (`/ov/factura-sap`): sección «Datos de la guía de remisión
  registrados en SAP» o «Comentarios y datos internos de la factura».
- La OV: en «Guías de esta OV en SAP», el desplegable «Datos internos de las guías y facturas en SAP».
- El detalle de guías (Distribución): enlace «datos SAP» en las guías que ya están en SAP.

El parámetro `sap_leer_datos_internos` (DEFINIDO) permite apagar esta lectura.

## Técnico

- Migración `0075`:
  - `production_lines` gana las columnas `tipo`, `tipos_producto`, `nombres_excel` y `orden`.
  - Tablas nuevas: `production_plan_rows` y `sap_doc_extras`.
- Servicios nuevos: `lineas_prod.py`, `plan_semanal.py` y `sap_doc_extras.py`.
- Las listas de líneas que antes salían del catálogo (`PRODUCTION_LINES`) ahora incluyen las líneas agregadas en el
  módulo.
- Pruebas: `tests/test_v88.py`, con datos ficticios.
