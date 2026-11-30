# Ronda V86 (30-nov-2026): observaciones del usuario y capacitaciones

## Fuentes

- Notas del usuario (dos mensajes).
- Las imágenes de referencia:
  - etiqueta de lote;
  - «REPORTE DIARIO DE MANTENIMIENTO»;
  - Excel de programación de rutas;
  - pantallas de SAP (entrega, solicitud de traslado, menú de Inventario).
- El maestro de SKUs de Comercial.
- Las transcripciones de las capacitaciones:
  - Costos y Presupuestos;
  - Coordinador de Distribución;
  - Asistente de Distribución.

Uso de esos materiales:
- Los archivos subidos (Excel, PDF e imágenes) solo se usaron para conocer los formatos. No se guardan en el
  repositorio. El maestro de SKUs trae clientes y precios reales.
- Todos los datos de las pruebas y de la demostración son ficticios.

En la columna «Estado», **Hecho** significa implementado y probado con pruebas automáticas. Las conexiones con SAP se
prueban con SAP simulado: falta verificarlas con la base real.

## 1. Cifras: ventas, facturación, entregas e indicadores

| Observación | Qué se hizo | Estado |
|---|---|---|
| «Solo se vendió un millón en este mes» | La venta del mes (OV ingresadas) ahora suma las líneas de las OV de SAP del periodo, abiertas y cerradas. Antes solo contaba las OV abiertas que el módulo tenía. El informe de gestión indica la fuente. | Hecho |
| No se jalan las facturas | La lectura de facturas ya existía (vigilante de SAP). Se agregó el tipo de nota de crédito, la factura que corrige, el comentario (sustento) y el detalle por producto. Si falta ese detalle, se relee el historial una vez. | Hecho. **Verificar con SAP real** en «Monitoreo de SAP». |
| OV «despachada completa» aunque tenga devolución | Al registrar una devolución, la OV pasa a DEVUELTA (total) o ENTREGA PARCIAL. Lo mismo al sincronizar con SAP. Una OV rechazada mantiene su estado. | Hecho |
| NC por precio vs NC por devolución; NC de otro mes | Se clasifican en dos tipos. Las que corrigen facturas de un mes anterior se muestran aparte en la tarjeta de notas de crédito. | Hecho |

## 2. Maestro de SKUs de Comercial y carga de OV con IA

| Observación | Qué se hizo | Estado |
|---|---|---|
| Diccionario consolidado por cliente | «Maestro de SKUs» en Carga de OV: se importa la hoja DICCIONARIO o IMPORTAR_CODIGOS. Se descarga el Excel de un solo cliente con la hoja PROMPT. | Hecho |
| Filtrar el cliente → IA con la OC y el prompt → subir OV_SUBIR | El prompt es el parámetro `prompt_ia_oc`. «Carga de OV» reconoce el archivo OV_SUBIR: separa IGV y exonerado y no acepta líneas REVISAR. Cada OV queda por validar por una persona. | Hecho. La IA no se conecta al módulo. |
| Estiba por cliente con validación humana | Al registrar la OV se sugiere Sí o No según las últimas OV del cliente. La persona confirma. | Hecho |

## 3. Picking y trazabilidad de ubicación

| Observación | Qué se hizo | Estado |
|---|---|---|
| Escaneo con la cámara para no equivocarse | Etiqueta del lote con código de barras Code 128 («SKU\|LOTE»). Pantalla «Picking con escaneo» con la cámara (BarcodeDetector), con pistola lectora o escribiendo. Valida que el SKU sea de la OV y que el lote sea el reservado. | Hecho. Ver la nota sobre el QR y el iPhone en «Limitaciones». |
| Picking por volumen, sin máximo de personas | Se sugiere cuántas personas asignar según los kilos (`picking_kg_por_persona`), sin tope. | Hecho |
| Movimiento manual del montacarguista → nueva ubicación | Al terminar un movimiento se actualiza la ubicación del lote. Si fue una parte, se divide entre origen y destino. | Hecho |

## 4. Seguridad y fumigación

| Observación | Qué se hizo | Estado |
|---|---|---|
| Calidad registra la planificación de fumigación | «Calidad › Planificación de fumigación». Al aprobar una solicitud de fumigación, la visita se crea sola. | Hecho |
| Seguridad registra a qué hora ingresa y sale el equipo | El panel del día de Seguridad muestra las fumigaciones del día con «Registrar ingreso» y «Registrar salida». | Hecho |

## 5. Mantenimiento

| Observación | Qué se hizo | Estado |
|---|---|---|
| Limpieza solo en áreas comunes, editables por el jefe | Las zonas tienen tipo: Área común, Planta o Racks. Al personal de limpieza solo se le asignan áreas comunes. El jefe cambia el nombre y agrega áreas en «Limpieza». | Hecho. Las zonas existentes se clasificaron por su nombre; el jefe puede corregirlo. |
| Tickets del jefe de mantenimiento solo de su área | El Jefe de Mantenimiento ya no ve los tickets de Sistemas. | Hecho |
| Zonas A y B son racks | Quedan como tipo «Racks». | Hecho |
| En cada zona con bitácora, agregar lo que contiene | «Mantenimiento › Zonas»: «Qué hay en la zona» y «Agregar equipo» (compresor, tablero o máquina de luz, máquina, rack, extintor…). | Hecho |
| El técnico solo hace lo que asigna su jefe; monitoreo | Panel de planta: «Técnicos hoy» con trabajos asignados, en proceso, terminados y atrasados por técnico. | Hecho |
| Reporte diario del técnico (formato de la imagen), validado, en PDF y para el jefe | El sistema arma el reporte con los trabajos del día. El técnico lo completa y valida; al validarlo le llega al jefe. Si no lo valida, al día siguiente se envía «sin validar». Se descarga en PDF. | Hecho |

## 6. Coordinador de Distribución

| Observación | Qué se hizo | Estado |
|---|---|---|
| Folio por cliente en la lista de la ruta | El cuadro de despacho muestra el folio de cada entrega (`R<ruta>-<orden>`). | Hecho |
| Que el despacho esté completo antes de salir | El cuadro marca cada OV como COMPLETO, INCOMPLETO o SIN PICKING, comparando lo preparado con lo pedido, y avisa si la ruta tiene despachos incompletos. La salida ya exigía la preparación completa. | Hecho |
| Punto de llegada, horario de cita, salida y personal | El cuadro muestra el punto de llegada, la cita, la hora de salida, el chofer y los auxiliares. | Hecho en el cuadro de despacho. La propuesta automática de rutas no cambió. |
| Ruta nueva: motivo de que sea adicional | «Nueva ruta manual» pide si es adicional y por qué (olvido, último momento, se completó el stock…). Se muestra en el cuadro. | Hecho |
| Compensación de horas; información de los auxiliares | Nuevo tipo de ausencia «Compensación de horas»; en la asistencia cuenta como ausencia justificada. «Disponibilidad del personal» muestra a los auxiliares de despacho con sus rutas. | Hecho |
| Chofer y auxiliar ven la guía, no la OV | «Mi ruta» muestra el número de guía (SAP, SUNAT o «por emitir»). | Hecho |
| Checklist por día filtrado y en PDF | «Checklists vehiculares»: filtro de un solo día e «Informe PDF». | Hecho |
| Documentos del vehículo (SOAT, revisión técnica, combustible) | Ya existían SOAT, tarjeta y revisión técnica; se agrega «Combustible». | Hecho |
| Presupuesto con formato («llenar datos y que me genere el mensual») | Se interpretó como el reporte mensual de transporte tercero: proveedor, motivo, cliente, toneladas, tarifa, monto y documentos, con resumen por proveedor. | Hecho. **Confirmar que es lo que pidió.** |
| Excel de rutas con el formato de envío | «Programación (formato de envío)»: TRANSPORTE \| CLIENTE \| PESO \| DIRECCIÓN \| HR CITA \| HR SALIDA PROGRAMADA \| PERSONAL, por día y unidad. | Hecho |
| Flota preventiva y correctiva registrada por Distribución | Ya la registran el Coordinador y la Asistente de Distribución (permiso «mantenimiento.flota»). | Ya existía |
| Guías por la API de SUNAT | Ver «Cómo obtener y poner en marcha la API de guías de SUNAT». | Explicado, **no implementado** |

## 7. Asistente de Distribución

| Observación | Qué se hizo | Estado |
|---|---|---|
| Rutas: quitar conductor y auxiliar | «Modificar ruta» permite «quitar el chofer». Los auxiliares se quitan con la ✕ o eligiendo «sin auxiliar». | Hecho |
| Guía SUNAT: eliminar si se subió por error | «Anular la guía» con motivo. Si su stock se descontó, vuelve a los mismos lotes. Si ya está en SAP, queda marcada «anular también en SAP». | Hecho. El módulo no anula documentos en SAP. |
| Terceros: foto del DNI del chofer externo | En Flota, el chofer externo exige DNI y foto del DNI; también se registran teléfono y empresa. | Hecho |
| Vista de carga de vehículos diaria | «Carga de los vehículos»: carga del día por unidad (kilos frente al permitido, rutas, clientes, chofer y auxiliares). | Hecho |
| Editar la guía ya generada (lote equivocado); si es cantidad, eliminarla | En una guía ya registrada en SAP se corrige el lote, la FP o la FV, y queda «corregir también en SAP». Si cambia la cantidad, el sistema pide anularla y cargarla de nuevo. | Hecho |
| Guías con detalle | «Guías con detalle»: todas las guías (SUNAT y pre-guías), una fila por producto y lote, con OC, OV, filtros y Excel. | Hecho |
| Guía relacionada con la OC: primero la OC y al final la OV | El comentario de la entrega que el módulo registra en SAP es «OC producto Basado en Pedidos de cliente OV.» (parámetro `guia_comentario_formato`). | Hecho |
| Guía de traslado desde la solicitud de traslado (Copiar a); abiertas; alerta de externos; cerrado = guía generada | «Solicitudes de traslado SAP»: se leen de SAP las solicitudes y sus transferencias. Se clasifican en recepción o salida de externos, o interno. Hay aviso de las nuevas con almacén externo. Las cerradas muestran la transferencia y su guía. | Hecho. El «Copiar a» se sigue haciendo en SAP. **Verificar con SAP real.** |
| Devolución: pre-solicitud con validación del chofer, ingreso sobre la OV | El chofer (o Distribución en su nombre) confirma lo que devuelve antes de que Almacén reciba. Después se anota el número del ingreso hecho en SAP. | Hecho |
| Guías internas de muestra; ingreso de la muestra (a veces no todo) | En la OV de muestra, «Ingreso de la muestra» registra lo que vuelve. Almacén lo recibe y la OV no cambia de estado. | Hecho |
| Simulador de prueba por rol | «Práctica de mi rol» (menú del usuario y en «Mis actividades»). Cada perfil ve solo sus ejercicios. Usan la lógica real con datos de práctica y **no se guarda nada**. | Hecho para 8 ejercicios (Distribución, Almacén, Mantenimiento, Seguridad y Vendedor). **Faltan ejercicios para los demás perfiles.** |

## 8. Costos y Presupuestos

| Observación | Qué se hizo | Estado |
|---|---|---|
| Control de importaciones (cotización, cierre, registro SAP, SKU, cantidad TM, costos, familia, estado, tipo, proveedor) | Ya existía con todas esas columnas (V81 y V83). | Ya existía |
| Costo empresa (carga gasto administrativo y de venta) y precios mínimos por canal | «Ventas con costo y auditoría › Costo empresa y precios mínimos». Los porcentajes y los márgenes por canal son parámetros. | Hecho. **Faltan los porcentajes y márgenes reales** (están en 0). |
| Reporte de ventas con costo: NC por precio no resta kilos; NC por devolución sí | «Ventas con costo»: facturado, NC por precio (solo soles), NC por devolución (kilos y soles), neto, costo y margen por producto. Se puede descargar en Excel. | Hecho. Necesita el detalle por producto de SAP; se completa en la próxima lectura. |
| Depurar NC fuera del parámetro (de otro mes) | Se listan aparte y no entran en el periodo. | Hecho |
| Muestras: gasto por canal; su retorno | «Muestras (gasto)»: valorizadas al costo, por canal y cliente; lo que volvió se descuenta. | Hecho. El registro contable en SAP sigue en SAP. |
| Auditoría de stock de un ítem | Por código: salidas de SAP (guías y consumos), traslados, conteos y ajustes, y devoluciones. | Hecho |
| Producción al almacén 3; OF para cambiar el lote está mal; reprocesos; leer el sustento de OF y NC | Al leer las OF de SAP: alerta si ingresan a otro almacén (`of_almacen_produccion`) o si el producto es también componente (cambio de lote). Se cuentan los reprocesos y se lee el comentario y los campos de usuario (`sap_campos_comentario`). | Hecho. **Falta el código del almacén 3** y el nombre de los campos de usuario. |
| Usar la fecha de registro de SAP, no la del Excel | Ventas con costo usa la fecha del documento de SAP. Importaciones ya tenía la fecha de registro en SAP. | Hecho |
| Almacenes: suministros/envases, calidad observados, almacén, observados por almacén | No implementado: falta saber qué almacenes de SAP son de cada grupo. | **Pendiente (dato del negocio)** |
| OV de servicio: costo por kilo en el módulo | No implementado: falta definir de dónde sale el costo del servicio (maquila). | **Pendiente (dato del negocio)** |
| Validar fórmulas y lógica por canal | El margen por canal usa el mismo canal de la lista de precios. No se cambiaron fórmulas sin las del Excel de Costos. | Revisión parcial |

## 9. Otros

| Observación | Qué se hizo | Estado |
|---|---|---|
| OV por almacén de despacho (PT → 1560, MP/granel → 1524) | La lista de OV filtra y cuenta por almacén de despacho, y muestra el almacén en cada OV. | Hecho |
| Backup mensual que se pueda habilitar o deshabilitar | «Sistemas › Respaldos». Se activa o desactiva y se elige el día del mes. Genera un ZIP de toda la base en el servidor (`RESPALDO_DIR`) y conserva los últimos N. Sistemas puede generarlo a mano y descargarlo. | Hecho. **Desactivado por defecto**: lo activa Sistemas. |
| Validar que no haya fallas en el código | Recorrido de todas las pantallas GET con los 60 usuarios de demostración (196 pantallas) y de las pantallas con identificador con 6 perfiles (1.248 peticiones): sin errores 500. Suite completa de pruebas. | Hecho (ver «Verificación») |

## Cómo obtener y poner en marcha la API de guías de SUNAT

SUNAT recibe la guía de remisión electrónica (GRE) por una API REST. Pasos (verificar con la documentación vigente de
SUNAT antes de usarlos):

1. **Credenciales.** En SUNAT Operaciones en Línea (clave SOL del RUC de la empresa): Empresa › Credenciales de API
   SUNAT › registrar una aplicación. SUNAT entrega un *client_id* y un *client_secret*. Conviene un usuario secundario
   SOL solo para la API.
2. **Token.** `POST https://api-seguridad.sunat.gob.pe/v1/clientessol/{client_id}/oauth2/token/` con
   `grant_type=password`, `scope=https://api-cpe.sunat.gob.pe`, el *client_id*, el *client_secret*,
   `username = RUC + usuario SOL` y la clave SOL. El token dura unos minutos.
3. **Envío.** La guía se arma en XML UBL 2.1 (*DespatchAdvice*) y se **firma con el certificado digital** de la
   empresa. Se comprime en ZIP y se envía por
   `POST https://api-cpe.sunat.gob.pe/v1/contribuyente/gem/comprobantes/{RUC}-09-{serie}-{número}`.
   El cuerpo lleva el nombre del archivo, el ZIP en base64 y su hash SHA-256. SUNAT responde con un número de ticket.
4. **Constancia (CDR).** `GET .../gem/comprobantes/envios/{ticket}` devuelve si fue aceptada y la constancia.

**Recomendación.** Hoy las guías se emiten desde SAP con su localización de facturación electrónica: los campos «FEX
GR» de la entrega, en la captura. Emitirlas también desde el módulo duplicaría la numeración y exige el certificado
digital en el servidor. El módulo debe seguir **leyendo** las guías de SAP y regularizando las de SUNAT.

Si el negocio decide usar la API, hacen falta:
- el *client_id* y *client_secret*;
- el usuario SOL secundario;
- el certificado digital (.pfx);
- la serie de guías que se usará.

Las credenciales van solo en variables de entorno del servidor.

## Parámetros nuevos

| Parámetro | Valor inicial | Estado |
|---|---|---|
| `sap_campos_comentario` | [] | PROPUESTO (nombres de los campos de usuario del sustento) |
| `prompt_ia_oc` | prompt adaptado del maestro | DEFINIDO |
| `picking_kg_por_persona` | 3000 | PROPUESTO |
| `guia_comentario_formato` | `{oc} {producto} Basado en Pedidos de cliente {ov}.` | DEFINIDO |
| `almacenes_externos` | ["EXT-"] | PROPUESTO |
| `solicitudes_traslado_dias` | 60 | PROPUESTO |
| `devolucion_validacion_chofer` | True | DEFINIDO |
| `respaldo_mensual_activo` / `_dia` / `respaldo_meses_guardados` | False / 1 / 6 | PROPUESTO |
| `costo_empresa_gasto_administrativo_pct` / `_venta_pct` | 0 / 0 | PROPUESTO (faltan los valores reales) |
| `margen_minimo_por_canal` | {} | PROPUESTO (faltan los márgenes por canal) |
| `of_almacen_produccion` | "" | PROPUESTO (falta el código del «almacén 3») |
| `of_palabras_reproceso` | ["reproceso"] | PROPUESTO |

## Migraciones

| Migración | Contenido |
|---|---|
| 0069 | Códigos de SKU por cliente |
| 0070 | Visitas de fumigación |
| 0071 | Tipo de zona, equipos por zona y reporte diario de mantenimiento |
| 0072 | Solicitudes de traslado de SAP |
| 0073 | Foto del DNI y empresa del chofer externo; validación del chofer e ingreso en SAP de la devolución |

## Limitaciones y pendientes

- El código de la etiqueta es **Code 128**, no QR: la instalación de librerías nuevas no estaba permitida en este
  entorno y el Code 128 se generó sin dependencias.
  - La lectura con la cámara usa BarcodeDetector, que **no existe en el iPhone (Safari)**. Ahí se usa una pistola
    lectora o se escribe el código.
- Todo lo que lee de SAP se probó con SAP simulado y **falta verificarlo con la base real**:
  - facturas y su detalle;
  - solicitudes de traslado;
  - OF con almacén y comentario.
- Faltan definiciones del negocio:
  - qué almacenes de SAP forman los grupos de Costos;
  - el costo de las OV de servicio;
  - los porcentajes del costo empresa y los márgenes por canal;
  - el código del almacén de producción;
  - los nombres de los campos de usuario del sustento.
- El «Copiar a» de la solicitud de traslado y la anulación de documentos siguen en SAP.
- El simulador de práctica tiene ejercicios para 8 flujos; faltan los de los demás perfiles.

## Verificación

- Pruebas nuevas en `tests/test_v86.py` (devoluciones, NC, venta SAP, maestro, carga OV_SUBIR, estiba, código de
  barras, escaneo, ubicación, fumigación, mantenimiento, guías, solicitudes de traslado, rutas, terceros, práctica,
  OV por almacén, respaldo, costos y recorrido de pantallas).
- Recorrido de pantallas sin errores 500 (ver la sección 9).
- La suite completa se ejecuta antes de cada entrega; el resultado está en el informe de la ronda.
