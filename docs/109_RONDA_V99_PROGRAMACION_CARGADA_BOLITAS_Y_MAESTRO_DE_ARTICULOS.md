# Ronda V99 – V100 (01-dic-2026): la programación cargada manda, bolitas de avance, cancelar/eliminar y maestro de artículos

Observaciones del usuario del 01-dic-2026. Solo datos ficticios en demo y pruebas (`tests/test_v99.py`).

## V99 · Distribución

| Observación | Qué se hizo | Dónde |
|---|---|---|
| «Carga de unidades debe tener la misma vista que la ruta de práctica» | Cada ruta de Carga de unidades se muestra como en «Mi ruta»/ruta de práctica: unidad, chofer, auxiliares, barra de peso, pasos Cargar → Salir → Entregar → Terminar, bolitas y clientes en orden. Debajo siguen el aviso de unidad lista, la respuesta de Almacén, novedades y evidencias. | `v70_carga.html`, `_v99_ruta_mr.html`, `alm.loading` |
| «El recorrido debe verse con la programación cargada en Excel o a mano, para que el chofer se guíe» | El recorrido de los vehículos lista los clientes de la programación (con y sin OV) en el orden de las filas del Excel, con su bolita. No muestra las propuestas automáticas sin confirmar. | `recorrido.del_dia`, `v70_recorridos.html` |
| «En el Excel está qué chofer usa qué vehículo y a dónde va: debe figurar en el panel de cada chofer» | «Mi ruta» del chofer muestra su ruta con todos los clientes del Excel en orden (también los que no tienen OV). Los clientes sin OV se marcan **Llegué → Entregado** (con foto opcional). | `ruta_chofer_v73.vista_ruta`, `ruta_puntos.marcar_libre`, `v79_mi_ruta.html` |
| «A medida que se registra la entrega, cada bolita en verde» | Una bolita por cliente: **verde** entregado, contorno resaltado el siguiente, rojo no entregado, tachada cancelada. Se ve en Mi ruta, Carga de unidades, Programación y rutas, la ruta y el recorrido. | `_v99_bolitas.html`, `ruta_puntos.puntos` |
| «En Programación y rutas debe verse la información del Excel, no las otras» | Arriba, las rutas cargadas (Excel, imagen o a mano) como tarjetas con sus clientes en orden. Las propuestas automáticas del sistema y los pedidos por programar quedan plegados aparte. | `dist.routes`, `routes.html` |
| «Recuerda el orden» | Las filas con OV y sin OV comparten un solo orden (el del archivo); editar con el lápiz lo conserva, y una OV asignada a una línea sin OV toma su lugar. | `rutas_excel.procesar`, `rutas_manual.modify`, `ruta_puntos.renumerar` |
| «El peso debe poder modificarse en la ruta» | En cada cliente (con o sin OV) «Peso o cancelar» → peso en kg (además del lápiz). Queda en el historial de la ruta. | `ruta_puntos.cambiar_peso`, `_v99_puntos.html` |
| «Cancelar la ruta a algún cliente, que le llegue la alerta y se actualice la ruta del chofer» | «Cancelar este cliente» con motivo (antes de que el chofer llegue). La OV queda libre para reprogramarla; el chofer, los auxiliares y el vendedor reciben la alerta **RUTA_CLIENTE_CANCELADO**; en «Mi ruta» el cliente aparece cancelado con el motivo. | `ruta_puntos.cancelar`, migración 0077 (`routes.cancelados`) |
| «Opción de eliminar ruta (se subieron rutas de prueba)» | «Eliminar ruta» con motivo en Programación y rutas y en el detalle de la ruta. **Solo la eliminan la Coordinación y la Asistencia de Distribución, la Jefatura de Operaciones y Sistemas** (permiso `distribucion.ruta_eliminar`). Sus OV quedan libres; lo relacionado (checklists, incidencias…) se conserva sin la ruta; queda en auditoría con el detalle. No se elimina una ruta cerrada (cumplida). | `ruta_puntos.eliminar_ruta`, `dist.route_points` |

## V100 · Producción

| Observación | Qué se hizo | Dónde |
|---|---|---|
| «La presentación no corresponde: MQ-031 es de 0.5 kg» (el artículo es «QUINUA * 400 G») «debes jalarlo de datos maestros de artículo» | La presentación sale del **dato maestro del artículo** (su nombre en SAP, p. ej. «* 400 G» → 0.4 kg); si el nombre no la indica, del peso del maestro (SalesUnitWeight). La sincronización de artículos de SAP lo aplica, el parte corrige el artículo al registrarse y la migración 0078 corrige los artículos ya cargados cuyo peso no coincidía con su nombre. | `parte.presentacion_maestra`, `uploads._c_prod`, migración 0078 |
| «Partes en curso y del día debe reflejar la programación de hoy (línea, ítem…) y actualizarse según lo cargado» | Las tarjetas del monitoreo son ahora **lo programado hoy** en el Excel de Producción: una por ítem, agrupadas por línea, con estado, kg programados, presentación y, si ya hay parte, rendimiento y avance frente a lo programado. Cambia sola cada día. Los partes que no están en la programación van aparte. | `plan_semanal.monitor_dia`, `prod.monitor`, `prod_monitor.html` |

## Pendiente de confirmar en el servidor
- No tengo acceso a SAP ni a la base de producción: la corrección de presentaciones toma el contenido del nombre del
  artículo. Si en el maestro de SAP la presentación está en otro campo (definido por el usuario), indíquenlo para leerlo de ahí.
- Para eliminar las rutas de prueba: Programación y rutas → la ruta → «Eliminar ruta» con el motivo.

## V101 · EAN del nuevo parte desde la tabla GS1

| Observación | Qué se hizo | Dónde |
|---|---|---|
| «El EAN de nuevo parte de producción debe agarrar de ese Excel (exportación de GS1) y que permita añadir nuevo EAN» | El Excel de GS1 (columnas Estándar, Código, Marca, Descripción, Envase, Contenido, Unidad, Código interno…) se carga en **Configuración → tabla GS1 ↔ SAP** (Comercial o Jefatura de Producción); se probó con el archivo enviado: se leen sus filas y se emparejan con el código SAP por «Código interno» o por marca, grano, variedad y contenido. Al elegir el producto en el nuevo parte, la lista del EAN muestra los EAN de ese producto (si hay uno, se llena solo) y los de GS1 aún sin código SAP que parecen de él. Si el EAN escaneado no está, la casilla **«Añadir este EAN a la tabla GS1 para este producto»** lo registra al iniciar el parte (queda en auditoría). Un EAN que ya es de otro producto no se cambia desde el parte. | `parte.product_info`, `parte.registrar_ean_parte`, `parte.start`, `prod_reports.html`, `ux.js` |

El Excel enviado no se guarda en el repositorio: súbanlo en Configuración (tabla GS1 ↔ SAP) en el servidor.

## V102 · Calidad en el proceso

| Observación | Qué se hizo | Dónde |
|---|---|---|
| «Control de calidad en el proceso: son 4 pesos que ellos registran, no solo 1» | El control en el proceso tiene **Peso #1 a #4**, con el promedio y el peso nominal (la presentación del parte) a la vista. Los pesos quedan también en el registro **REG-CAL-003 (control de pesos)** del parte, con su evaluación. | `calidad_v74.registrar_desde_form`, `_v74_controles.html` |
| «Ojo, el peso puede ser por gramos o kilos (envasados por gramos)» | Unidad **gramos o kilos** al registrar: en envasado viene en gramos y en las demás líneas en kilos (se puede cambiar). En REG-CAL-003 se guarda en kg con la unidad registrada. | idem |
| «Dentro del proceso de producción debería salir la ficha de control de calidad de granos… arrastra la info de lo primero que rellenan» | En el parte (y en Calidad → En la línea), debajo de los controles del proceso, está la **Ficha de control de calidad de granos (CP-FO-CAL-14 / REG-CAL-014)**: encabezado con fecha, hora inicio, hora final y proceso (Óptica Truer, Óptica Chromex, Selección manual, Envasado automático o manual, según la línea). Cada fila ya trae hora, producto/presentación, marca/calidad, lote y lugar del parte (y la cantidad de muestra de la fila anterior). Calidad completa humedad y granos (enfermo, infectado, picado, partido, con cáscara, abierto, descascarado, arrugado/chupado, quemado, panza blanca, dañado, materias extrañas, contrastante, entero, germinado) y observaciones. Se evalúa con la referencia de calidad y queda en los registros de Calidad. | `calidad_v74.registrar_ficha_granos`, `_v102_ficha_granos.html` |
| «En su apartado de Calidad no le está jalando lo que se está actualizando de Producción» | Calidad → En la línea mostraba solo los partes en proceso o pausados. Ahora muestra **los partes en curso y todos los del día** (también los terminados), con estado, hora de inicio y fin, lote, kg de MP y controles, y **lo programado hoy que aún no tiene parte**. | `cal.line`, `cal_linea.html` |

## V103 · Calidad, EAN, Producción, personal y traslados

| Observación | Qué se hizo | Dónde |
|---|---|---|
| «Supervisora de Calidad y Jefatura de Calidad pueden editar lo que registra el Asistente de Calidad» | Permiso `calidad.editar_registros` (Jefe y Supervisor de Calidad): **«Corregir este registro»** en cada registro de Calidad (incluye las filas de la ficha de granos y el control de pesos) y **«Corregir»** en cada control del proceso (parámetro, valor o los 4 pesos, resultado, observación). Pide motivo y guarda el historial (quién, cuándo, qué cambió). | `calidad_v74.editar_registro`, `calidad_v74.editar_control`, `cal_record.html`, `_v74_controles.html` |
| «El EAN está registrado por unidades, no por paquete… sale la alerta de códigos sin producto SAP; relacionarlo cruzando la descripción, el que coincida o el similar» | El emparejamiento con SAP acepta que el contenido de GS1 sea de la unidad o del paquete (uno múltiplo del otro) y, si no hay coincidencia exacta, toma el PT de SAP **más parecido por descripción y marca** cuando la diferencia es clara. En Configuración de Producción → tabla GS1, cada EAN sin código muestra los 3 PT más parecidos (con % de parecido) para asignarlo con un clic, y **«Volver a emparejar con SAP»** asigna solos los que coinciden claramente. | `parte.sugerencias_gtin`, `parte.reemparejar_gtins`, `prod_config.html` |
| «Jefe y Asistente de Producción deben poder registrar las demás líneas (al asistente solo le sale Raumak y envasado manual)» | El Jefe y los Asistentes de Producción ven y registran **todas las líneas**; el alcance por usuario ya no los limita. | `parte.lines_for` |
| Eliminar el programado de prueba ENV_MANUAL · PT-201 y el parte de prueba TRUER · GR-205 | Permiso `produccion.parte_eliminar` (Jefe de Producción y Sistemas): **«Eliminar este parte»** con motivo en el detalle del parte (programado o registrado). No mueve stock; queda en auditoría. **No tengo acceso a la base del servidor: esos dos los elimina el Jefe de Producción con este botón.** | `parte.eliminar`, `part_detail.html` |
| «Asistente y Jefe de Producción deben poder eliminar personal, agregar y editar (así con las demás áreas)» | El Asistente de Producción registra personal y asistencia igual que el Jefe. **«Quitar a un colaborador»** (si ya tiene asistencia queda inactivo y su historial se conserva) y, al elegir a quién editar, el formulario se llena con sus datos. Las demás áreas: el jefe/coordinador y el asistente de Calidad, Distribución, Almacén y Logística (y Comercial con sus vendedores) gestionan a su propio personal. | `attendance.eliminar_worker`, `attendance.can_register`, `attendance.html`, `catalogs.py` |
| «Desde el sistema deberíamos poder manejar los traslados (solicitud de traslado de Producción)» | **Solicitud de traslado** (menú Producción y Distribución): código/RUC y nombre del socio, artículo (descripción y unidad automáticas), almacén origen y destino (por cabecera o por línea), cantidad, tipo de operación (11 por defecto) y vendedor (quien hace el movimiento). «Registrar y enviar a SAP» la crea en SAP como Solicitud de traslado (InventoryTransferRequests); la transferencia y su guía siguen en SAP con «Copiar a». Si SAP la rechaza queda con el mensaje para reenviar. | `traslado_modulo.py`, `v22.transfer_request_new`, migración 0079 |

Para activar el envío de traslados a SAP (Sistemas, en Configuración): `sap_escritura_traslados` = sí, la base en
`sap_escritura_empresas`, el código del socio en `traslado_cardcode` y, si SAP exige el tipo de operación en un campo de
usuario, su nombre en `traslado_campo_tipo_operacion` (no lo conozco: hay que tomarlo de SAP).
