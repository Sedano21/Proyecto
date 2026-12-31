# 05 · Historial de desarrollo

Fuentes: (1) **Git** — la copia local es **superficial** (`git rev-parse --is-shallow-repository` = true): solo hay
**202 commits, del 26-oct-2026 (V7) al 01-dic-2026 (V103)**, todos con autor «Claude», en la rama
`claude/automatizacion-corporativa-app-1cu2g5`; (2) **documentos del repositorio** (`docs/01`–`docs/109`), que cubren
también lo anterior a V7; (3) **conversaciones** de la cuenta original (solo para V88–V103 y reglas de trabajo, que son
lo que consta en el contexto disponible). No se inventan fechas: las anteriores al 26-oct salen de los títulos de los
documentos y se marcan como tales.

## 1. Etapa previa a la historia de Git disponible (según documentos; **[No verificado en Git]**)
- **9-oct-2026:** *Informe Funcional del Módulo de Operaciones v1.0* (fuente principal; `docs/01`, `docs/02`).
- **12–16-oct:** decisiones del usuario (`docs/11`–`14`), prototipo v0.5–v0.6 (`docs/16`), rediseño del frontend
  (`docs/17`), observaciones de la demo v0.7 (`docs/18`), marcha blanca planificada (`docs/19`).
- **23–24-oct:** rondas «23-oct» y «UX 24-oct» (`docs/20`, `docs/21`): alcance por usuario, trazabilidad general,
  verificaciones automáticas cada minuto. Migraciones 0001–0018 corresponden a esta etapa.

## 2. Historia en Git (26-oct → 01-dic-2026), por rondas
| Periodo | Rondas | Hitos principales |
|---|---|---|
| 26–31 oct | V7–V14 | Flota GEOSATELITAL, OV desde exportaciones SAP, despliegue en la nube (Oracle/Caddy/M365/Tailscale), V10 OV del módulo creadas/actualizadas/canceladas en SAP, corte de las 12:00, rediseño de informes, V12 Producción y Distribución, V13 Calidad, liquidación de proceso, **actualización automática desde GitHub**, comando `esquema` y `SCHEMA_AUTO_CREATE=0`, correcciones para PostgreSQL |
| 2–5 nov | V16–V21 | Perfiles (sin Gerencia de Operaciones → Gerente General Adjunto, supervisores 1560/1524), numeración, asistencia, listas por páginas, **hora de Perú**, fallos con código, límites contra abusos, **notificaciones push**, lotes con puntos asignados por el sistema, autorización de cargas, VPN |
| 6–10 nov | V22–V25 | Rutas manuales, personal, devoluciones, mantenimiento/limpieza, tickets, OTIF y demanda, compras/importaciones/costos, **simulación integral y auditoría** (`docs/41`, `docs/42`), migración a **AWS Lightsail** (`docs/43`, `docs/44`), túnel/VPN a SAP, capacitación y configuración de marcha blanca (`docs/47`, `docs/48`) |
| 11–20 nov | V26–V63 | OV vs guías SAP, facturas, guías SUNAT y su envío a SAP (V34–V41: líneas por OV, préstamo por inventario negativo, ingreso de mercadería, tipo de operación y folio de localización), indicadores con SAP (V42), producción con SAP y Excel (V45–V51), facturación y pre-facturas (V52–V58), abastecimiento (V59–V60), **vigilante de SAP como servicio aparte** (V32, V62–V63) |
| 20–30 nov | V64–V87 | Marcha blanca comercial (V64) y de almacén (V66–V67), V70 semáforo/carga de unidades/recorridos, V71 expediente, V72 reempaque, V73 choferes, V74 Calidad, V75 Gerencia, V76 Producción/UX, V77 menú plegable, V79 Seguridad y Mi ruta, V80 programación de rutas en Excel, V81–V87 importaciones, desembalaje, entregas a producción, capacitación gerencias, observaciones múltiples |
| 30 nov–1 dic | V88–V103 | Ver §3 (contexto completo en la conversación original) |

## 3. Detalle de las últimas rondas (V88–V103) [Verificado en código + Conversación]
| Ronda | Cambio | Migración | Doc |
|---|---|---|---|
| V88 | Plan semanal con el formato de la hoja PROGRAMACIÓN (`ProductionPlanRow`), líneas editables, escaneo RF de prueba, datos internos de documentos SAP (`SapDocExtra`) | 0075 | 101 |
| V89 | OV abiertas de SAP entran solas (líneas de texto fuera; una OV con error no frena las demás); facturas enlazadas por OC | — | 102 |
| V90–V91 | Programación de distribución en el formato de la empresa y como imagen (API de Claude) | — | 103 |
| V92 | Limpieza de registros de prueba para la marcha blanca (`main.pilot_cleanup`) | — | 104 |
| V93 | Editar ruta con el lápiz en todos sus aspectos (`distribucion.ruta_editar`) | — | 105 |
| V94 | Eliminar/dar de baja unidades y conductores; fotos sin límite | 0076 | 106 |
| V95 | Pasos del chofer en el cliente con aviso a Comercial; guía firmada | — | 107 |
| V96 | Lo subido (Excel/imagen) prima y avisa al personal | — | 103 |
| V97 | Desvincular chofer al eliminar; peso editable; OV para carga sin OV; PERSONAL (primero el chofer); foto zona limpia; checklists visibles a Coordinación; rango de capacidad configurable; plan del día como el Excel | — | 108 |
| V98 | Checklist con todas las unidades no dadas de baja; monitoreo con la programación de hoy | — | 108 |
| V99 | Programación cargada en todas las vistas, orden del Excel, bolitas verdes, entregas sin OV, cancelar cliente con alerta, eliminar ruta (solo 4 perfiles) | 0077 | 109 |
| V100 | Presentación desde el nombre del artículo (maestro) + corrección de datos; monitoreo por tarjetas de lo programado | 0078 | 109 |
| V101 | EAN del parte desde la tabla GS1 y alta de EAN nuevo | — | 109 |
| V102 | Calidad en proceso con 4 pesos (g/kg) + REG-CAL-003; ficha de granos en el parte; Calidad ve los partes del día | — | 109 |
| V103 | Calidad corrige lo del Asistente; GS1 emparejado por descripción (unidad/paquete); Producción en todas las líneas; eliminar partes; personal por área; solicitud de traslado a SAP | 0079 | 109 |
| V104 | (segunda cuenta) Reempaque: «Producto destino» con texto libre ya no da fallo de clave foránea | — | 110 |
| V105 | Programación de Distribución en Excel: unidad combinada con viajes, columna OV, auxiliar pendiente como aviso | — | 111 |
| V106 | Calidad: zonas que no se fumigan (parámetro) y fumigaciones pasadas registradas desde Stock (histórico, sin cambiar el lote) | — | 112 |
| V107 | Programación Excel sin bloqueos (placa con marca, OV repetidas, entregas sin OV), SOAT no bloqueante con alerta que se cierra al registrarlo, panel de alertas solo con las abiertas (historial aparte) | — | 113 |
| V108 | Programación subida: OV ya despachada como saldo pendiente (entrega sin OV + alerta, sin bloquear) y unidad «EXTERNO» como ruta externa por regularizar | — | 114 |
| V109 | Viajes de la unidad: viaje por cliente (route_stops.viaje), corte «vuelve a la base» en revisión, ruta y «Mi ruta», capacidad por viaje, viaje editable con el lápiz | 0080 | 115 |
| V110 | Alertas resueltas se cierran solas (alertas_vigencia, paso «alertas_resueltas» y al cargar precios o asignar canal); búsqueda por palabras en listas con sugerencias | — | 116 |
| V111 | Candado de salida opción A (seguridad_bloquea_salida=No, alerta SALIDA_SIN_SEGURIDAD); viajes como rutas propias (routes.viaje, unidad/chofer en varios viajes, checklist del día); fumigación pasada y control de 20 días | 0081 | 117 |
| V112 | Programación subida: reemplaza rutas programadas no salidas (PROPUESTA/CONFIRMADA) y _sin_bloqueos convierte en avisos lo que impedía crear la ruta | — | 118 |
| V113 | Velocidad de la máquina en el parte (OEE), RAUMAK 1 y 2 (un parte por línea, sin merma), parte LIQUIDADO al llegar la liquidación de SAP, carga de la programación con distribucion.ruta_editar | 0082 | 119 |
| V114 | Encabezados «Nª VIAJE», «AUXILIAR(ES)», «HR SALIDA PROG» (y por palabra clave) en la programación; recorrido de vehículos por viaje | — | 120 |
| V115 | Picking: asignar por cliente desde la lista, adelantar picking, «Picking asignado» en Mis tareas (TAREAS_PERSONALES); Calidad: fumigación automática y «-» (no aplica) en campos numéricos | — | 121 |
| V116 | Picking RF: etiquetas_rf (lectura de etiqueta con foto vía API de Claude, emparejamiento por EAN/nombre y lote, validación obligatoria), EAN por cámara, pestañas ESCANEADO/MANUAL | — | 122 |
| V117 | Programación (plantilla): orden de visita de cada ruta según las filas del Excel, con y sin OV | — | 123 |
| V118 | Viaje visible junto a la ruta en todas las pantallas de rutas; daily_loads por viaje (sin sobrecarga falsa); prueba por perfil | — | 124 |
| V119 | _c_stock ajusta segmentos en otros estados a la cantidad de SAP; asistencia: «×» y «+» en la lista; asistencia.area a Supervisor, Coordinador MP y Líder de Almacén | — | 125 |
| V120 | sap_aplicar_siempre: sync aplica todo tipo tal cual (filas observadas incluidas con MOTIVO_SAP y registradas; aviso a Sistemas), confirm(desde_sap) sin doble revisión, fechas de SAP sin límite de rango, re-aplicar carga detenida, vigilante con STOCK/DESPACHOS/LIQUIDACION | — | 126 |
| V121 | Stock: estado/columna «Fumigado»; picking: panel de casillas, color por cliente, arrastre de pendientes; programación: «MUCHOS» toma OV del cliente; test_v72 sin depender del día | — | 127 |
| V122 | Calidad: subir informe de recepción suelto (PDF/Excel) como registro RECEPCION_MP/RECEPCION_IMPORTADO, botones «Registrar en el sistema», lista de informes subidos | — | 128 |
| V123 | CSS: tablas con max-height en celular sin encimarse, cabeceras que bajan de línea; programación: OV en espera con motivo visible y vínculo automático (`vincular_ov_pendientes`, paso `ov_programacion_vinculadas`) | — | 129 |
| V124 | Picking: modal de asignación, `_v124_consolidado.html` (`productos_de_ordenes`) en Programación y Preparación, `por_ov` en el consolidado, `picking_arrastre_dias`; Calidad: lotes observados/en fumigación/fumigados por liberar; RAUMAK: `cerrar_merma_lineas_sin_merma` y sin validación de merma | — | 130 |
| V125 | `DIST_PROGRAMACION` sin Calidad (+ alertas abiertas), permiso `picking.ver` (Calidad, solo consulta), alerta `PICKING_LOTE_BLOQUEADO` al iniciar o registrar picking | — | 131 |
| V126 | `es_importado` (REG-CAL-005 con lote) fuera del plan de fumigación; `restringido_para` bloquea `register_picking`; destinatarios de `PICKING_LOTE_BLOQUEADO`; `trazar_varias_por_guias` (SapMovement GUIA) | — | 132 |
| V127 | `fumigados.revisar`: mensaje de GR/MP sin procesar (revisión y disposición); `FUMIGADO_ESTANCADO` también a LIDER_ALMACEN | — | 133 |
| V128 | Picking: secciones Hoy/Mañana/Anterior, `_con_pendiente`, `_habil_atras`, `picking_arrastre_dias` 1; `_v128_tabla.html` en Programación y Preparación; Consolidado con `fecha`; datalist de productos en informes de recepción | — | 134 |
| V129 | Informe de recepción: `datos.ingresos` (fecha de llegada, cantidad); `contrastar_ingresos_sap` vs SapPurchaseLine RECEPCION; alerta `RECEPCION_DIFERENCIA_SAP`; paso `recepcion_vs_sap` | — | 135 |
| V130 | `v130.js` (sugerencias bajo `input[list]` y `data-sug="productos"` con `/api/productos/sugerencias`); `semaforo_lotes` (stock, vencimiento, capacidad) en pestañas del semáforo; permiso `almacen.capacidad` | — | 136 |
| V131 | `semaforo_lotes.nivel_stock` con meses de calendario (`sumar_meses`): verde ≤ 3 meses, ámbar hasta 6, rojo > 6 o vencido; `excel_gerencia` (hojas SEMAFORO DE PRODUCTOS y CAPACIDAD X ALMACEN) | — | 137 |
| V132 | `PARAMS_DEFINIDOS` (parámetro confirmado → DEFINIDO una vez); `semaforo_venc_dias` definido | — | 138 |
| V133 | `ContainerReport` + `contenedores.py` (formulario, resumen de pesos, Excel CP-LOG-001), permiso `contenedores.registrar`; `sin_rotacion_tipos` | 0083 | 139 |
| V134 | `cal_reporte.html`: macro `valor` (listas como tabla), enlace al registro; `records_report` tolera fecha inválida; capacidades (`PARAMS_AGREGAR` almacen_capacidad_ton) y columna en Configuración; `rutas_de`/`de_hoy` hasta el siguiente hábil | — | 140 |
| V135 | `produccion.requests`: variable local `g`→`gr` (NameError al crear); `ubicaciones_internas` en movimientos (1560 miniracks/acumulativos); `prod_pt` solo PT/MQ; `v130.js` toma la lista nueva del campo | — | 141 |
| V136 | Programación aplicada se conserva (`guardar_programacion`, auditoría PROGRAMACION_SUBIDA) con Ver/Descargar; `plano_planta` y marcas p1/p2 en `MoveRequest.carga['plano']` | — | 142 |
| V137 | `moves.html`: listas por prefijo, `data-no-search`, «Asignar a» en casillas; `v130.js` en captura (conflicto con v76); comentario de la OV (`comentarios`, actualizado desde SAP) en `_v128_tabla` y consolidado | — | 143 |
| V138 | `chat.enviar_masivo` (permiso `chat.masivo` JEFE_*/COORD_*); «recordar» → `session.permanent` (`sesion_recordar_dias`); `v14.js`: soltar archivos y cámara con campo nuevo; panel de Seguridad solo `distribucion.seguridad`/`checklist_validar` | — | 144 |
| V139 | `sap_sl.rows_clientes` con `BPAddresses` (una fila por dirección `bo_ShipTo` → `CustomerSite`); `sap_sl.listas_precios` (solo lectura, param `sap_listas_precios`) con botón en Datos de SAP para `precios.editar`/`config.editar` | — | 145 |
| V140 | `users.canales` + `services/canales_ejecutivo.py` (`asignar` solo con `canales.asignar` = JEFE_VENTAS; `por_canal`); pantalla `com.executive_channels` | 0084 | 146 |
| V141 | `EstibaReport` + `services/estibas.py` (`calculo`: factura neto+IGV, recibo con/sin retención `estibas_retencion_renta_pct`; `excel` CP-LOG-002); vistas `alm.estibas`/`estiba_form`/`estiba_excel`; permiso `estibas.registrar` | 0085 | 147 |
| V142 | campos numéricos de Calidad `type=text` + `data-guion`; `static/v142.js` (botón «–»); `quality.es_no_aplica`/`sin_guion` en ficha de granos, pesos, merma, inspección, fechas, fumigación e ingresos | — | 148 |
| V143 | `services/chofer_v143.py` (cargadores sugeridos del picking, marcar quiénes cargan, `validacion_chofer`, `requisitos_salida`); `registrar_checklist(no_sale, extras)`; Mi ruta con pasos previos, guía como botón y visto bueno del chofer; `alm.loading` redirige al chofer; CSS de casillas en `form.pila` | — | 149 |
| V144 | `estiba_reports.lineas` + `estibas.lineas_de`/`kg_linea`; Excel con una fila por mercadería; `estibas.pdf`/`pdf_lista` y vista `alm.estiba_pdf`; `PARAMS_AGREGAR` de `estibas_cuadrillas` (autorizado) | 0086 | 150 |
| V145 | `tickets.destinos_de`; «Pendientes» en el filtro; `services/fotos_heic.py` + ruta de evidencias con HEIC→JPEG (pillow-heif opcional, no agregado) | — | 151 |
| V146 | `_otro_formato` (after_request ?pdf=1/?xls=1), `pdfreport.xlsx_to_pdf`, `_PDF(orientacion)`; `static/v146.js` agrega el botón que falta; `data-solo` en documentos | — | 152 |
| V147 | alerta `LOTE_BLOQUEADO_CALIDAD` (roles de Almacén, Distribución, Producción, Logística y Jefe de Operaciones); `services/lote_bloqueado.avisar` desde `change_lot_state` y `restringir_clientes` | — | 153 |
| V148 | `customers.canales` + `canales_ejecutivo` (canales_cliente, canales_que_limitan, filtrar, asignar_canales_cliente, avisar_pendientes); filtro en lista/ficha/nueva OV/oportunidades; alerta `EJECUTIVO_SIN_CANAL`; `sap_sl._grupos_bp`/`canales_clientes` | 0087 | 154 |
| V149 | `estibas.pdf`/`excel`: logo `logo_corporacion_productiva_formato.png`, N° en rojo en el recuadro, barra azul del bloque 1-4, logos de Cosecha Andina y Cantaclaro en el pie | — | 155 |
| V150 | `services/rutas_traspaso.py` (`elegir_anterior`, `traspasar`) llamado desde `rutas_excel.procesar` al reemplazar rutas: conserva aviso de carga, guías revisadas, novedades, fotos, gastos, checklist vehicular, combustible e incidencias; validaciones y vistos buenos si la carga no cambió | — | 156 |
| V151 | `lineas_sin_merma` + R3/FAMIPACK (código o nombre); alerta `MERMA_MAL_MANEJO` (Jefe de Operaciones y Producción); `MERMA_VALIDAR` con producto y lote; `calidad_v74.puede_corregir` (autor) y fotos en la corrección; `v14.js` varias fotos por fila | — | 157 |
| V152 | `services/produccion_obs.py` (avisar/levantar control, merma fuera de rango, al_completar, pendientes_del_parte); `OBS_LINEA` y `CALIDAD_CONTROL_PROCESO` para Jefe de Producción + autor del parte; alerta `MERMA_ACCION_PRODUCCION`; `merma_validations.accion_produccion`; visor de fotos con navegación | 0088 | 158 |
| V153 | `views/almacen._asignar_consolidado` + modal en `v66_consolidado.html` (misma acción `alm.picking_customer` asignar, vuelve al consolidado) | — | 159 |
| V154 | `picking.asignar_consolidado` + ruta `alm.consolidated_assign`; `_asignar_consolidado` para todos los clientes (personal por almacén, almacén para OV sin reserva) | — | 160 |
| V155 | `_v155_escaneo.html` (OCR local tesseract.js en `static/ocr/`), pestañas ESCANEADO/MANUAL en el paso 2 de `picking_task.html`, `almacen._datos_escaneo` con `lotes_info` | — | 161 |
| V156 | `estado_lote_nuevo_carga` → DISPONIBLE (`PARAMS_CAMBIO`); Calidad libera solo tras fumigación | — | 162 |
| V157 | `services/picking_validacion.py` (coincide / por validar / validar / devolver / reprogramar), permiso `picking.validar_final`, alertas `PICKING_POR_VALIDAR`/`PICKING_OBSERVADO`/`PICKING_OV_REPROGRAMADA`; escaneo con aviso grande y ruta `alm.picking_find_lot` | 0089 | 163 |
| V158 | `services/liberar_lotes_sap.aplicar_una_vez` (desde `seed`, una vez): libera lotes CARGA_SAP pendientes sin procesos; alerta `LOTES_SAP_LIBERADOS` | — | 164 |
| V159 | `_v155_escaneo.html`: EAN-13/14 → producto, lote de la lista en vivo (`lotes_info` con ubicación y stock, `upb`); `alm.picking_find_lot?ean=`; `parte.import_gtins` busca la hoja con el EAN | — | 165 |
| V160 | `parte._emparejar_por_presentacion` (marca + tamaño de contenido o descripción + nombre ⊆ descripción; paquete ↔ unidad) en `emparejar_gtin` | — | 166 |
| V161 | permiso `gs1.corregir`; `parte.corregir_gtin` / `historial_gtin`; buscador y «Corregir enlace» en la tabla GS1 de `prod_config.html` | — | 167 |
| V162 | script `data-lote-fechas` usa `input[data-fp]`; `marcar_listo(declarado=INCOMPLETO/NO_SALE)`, `pc.finalizar(falta)`; paso «Todo listo» bloqueado con declaración | — | 168 |
| V163 | `picking.escaneo_sumar/escaneo_quitar`, ruta `alm.picking_scan_add`, `etiquetas_rf.unidades_por_codigo`; panel contador en `_v155_escaneo.html`; `register_picking(auto_preparar)` | — | 169 |
| V164 | `register_picking(requiere_plan)`; redirección del auxiliar a `alm.picking_customer`; escaneo conjunto (`picking_cliente.escaneo_sumar/quitar`, ruta `alm.picking_customer_scan`, `_datos_escaneo_cliente`) | — | 170 |
| V165 | motivo `LOTE_AGOTADO` en `MOTIVOS_CAMBIO_LOTE`; «Completar con otro lote» en la pestaña MANUAL de `picking_cliente.html` (`otro_lote`) | — | 171 |
| V166 | `attendance.elegir_area/registra_todas` (permiso `asistencia.registrar_todas`); Calidad ve 3 áreas (`asistencia_areas_por_rol`); `quality_mgmt.personal_del_dia` para la higiene | — | 172 |
| V167 | `semaforo_lotes.es_cero`, `lotes(ver_cero)`, `sin_peso`; `capacidad` con `adicionales` (param `capacidad_almacenes_adicionales`) | — | 173 |
| V168 | `_v155_escaneo.html`: lote completo → lista de lotes con el siguiente reservado | — | 174 |
| V169 | `picking.tomar_lote/tomable/_blanda`; `orders.puede_picar`; `picking_validacion._objetivo/avance` (meta = lo pedido); escaneo usa otro lote directo | — | 175 |
| V170 | `customer_conditions.plazo_produccion_meses/fuera_de_plazo` en `lot_usable`; máx. lotes por despacho (`stock._lotes_mismo_despacho`, `picking.lotes_del_despacho`); alerta `LOTES_FUERA_DE_PLAZO` | — | 176 |
| V171 | prioridad y destinatarios de `PICKING_POR_VALIDAR`; `diferencias` agrupa cambios; `picking_cliente.html` cerrada para el auxiliar; `picados` y stock en el escaneo | — | 177 |
| V172 | `picking_validacion.comparar`; nueva tarjeta por validar en `_v157_validacion.html`; detalle plegado en `picking_task.html`; «despacho» en `picking_schedule.html` y `prep_list.html` | — | 178 |
| V173 | `refresh(with_for_update=True)` en `picking.escaneo_sumar/escaneo_quitar/tomar_lote` | — | 179 |
| V174 | `alerts.can_see` (alertas técnicas, `alertas_ocultas_por_rol`), `alerts.is_assignee` (`tareas_del_cargo`) | — | 180 |
| V175 | `preguias.html`: lote, FP y FV por fila | — | 181 |
| V176 | `parte.agregar_parada/quitar_parada/ajustar_duracion`; `corregir` mueve inicio_ts/fin_ts y corrige lotes en partes liquidados; personas precargadas al terminar | — | 182 |
| V177 | `lote_por_liquidar.anotar` (estado POR_LIQUIDAR, cuenta como picado), alerta LOTE_POR_LIQUIDAR (+URGENTE 24 h), guía bloqueada, `al_cargar_stock` une al lote de SAP | — | 183 |
| V178 | `picking_cliente.unir_nuevas` (OV nuevas al picking conjunto iniciado), `_despacho_completo` en la programación, `por_ov` en el escaneo conjunto | — | 184 |
| V179 | `orders.preparation_queue(con_picking=True)` en «Preparación (picking)»; avance frente a lo pedido | — | 185 |
| V180 | `picking_customer?ov=` (Total y por OV en el picking conjunto); `_git_version` en hora de Lima | — | 186 |
| V181 | `picking_correccion.corregir` (lote y cantidad por quien valida; por validar, coincide o validado hasta la pre-guía validada) | — | 187 |
| V182 | Programación de picking: estado de la validación final bajo el estado de cada OV | — | 188 |
| V183 | `marcar_listo` siempre POR_VALIDAR (param `picking_validar_siempre`); 8 pruebas anteriores actualizadas por el cambio de regla | — | 189 |
| V184 | `puede_corregir` también EN_PROCESO; botón «Corregir» en la tabla MANUAL; reservas sin doble descuento | — | 190 |
| V185 | `kg_unidad` por prefijo (`unit_for`), consolidado en KG, `um_por_prefijo` + ME | — | 191 |
| V186 | `guides.grupos_pendientes` / `validate_group`: pre-guía por cliente, fecha y almacén | — | 192 |
| V187 | Faltante en la misma OV: `validar(faltante, fecha_faltante)`, otra tarea de picking, `generate` con guías anteriores, salida sin faltante → saldo | — | 193 |
| V188 | Stock: `reservado_picado`, `recomendado_qty`, `libre_real` | — | 194 |
| V189 | Sin asignación automática al programar; `asignar_automatico` (botón del consolidado); `desasignar_automaticas_una_vez` | — | 194 |
| V190–V194 | `_jefe_operaciones_todo`; OV del ejecutivo por canal; Stock por grupo/orden; `kg_sap_ultima_carga`; `quien_pico` | — | 195 |
| V195 | `picking_correccion.solicitar/resolver`; permiso `picking.autorizar_correccion`; FP/FV corregidas en el registro y la pre-guía | 0090 | 196 |
| V196 | `picking_cliente.validar_todas/devolver_todas`; avance % por cliente en la programación | — | 197 |
| V197 | `pendiente_producto.calcular`, pantalla «Pendiente por producto» con Excel | — | 198 |
| V198 | Grupos EN, ME y SU en Stock y en Pendiente por producto | — | 195 |
| V199 | `editar_auxiliar` + ventana de edición; historial de ediciones; reserva queda recomendada al quitar; total del producto y presentación en MANUAL | — | 199 |
| V200 | `pendiente_producto.resumen/componentes`; valorizado; programado vs. en proceso; recarga cada 5 min | — | 200 |
| V201 | `sap_v31.revisar_abiertas` en la lectura incremental: relee las órdenes que SAP ya no tiene abiertas | — | 201 |
| V202 | `ov_sap._fecha_desde_sap`; `preschedule` con `puede_picar`; `programar_pendientes`; asignar por OV | — | 202 |
| V203 | `_tablero_picking`: cuadro de avance por despacho del cliente | — | 202 |
| V204 | Bandeja de Calidad: productos en fumigación | — | 203 |
| V205 | Cambios de SAP en las OV: se aplican, aviso rojo y alerta con picking iniciado, reporte | — | 204 |
| V206 | GR/MP necesarios en kilos (unidades × presentación) con merma | — | 205 |
| V207 | Despachos del lunes se pican el sábado (día hábil anterior) | — | 206 |
| V208 | Pendiente por producto didáctico (sin lo picado, por cliente, partes terminados aparte) | — | 207 |
| V209 | Picking manual: filas «sin lote recomendado» con lo que falta | — | 208 |
| V210 | Logo de la marca en el picking | — | 209 |
| V211 | «✎ Editar» funciona en la pestaña MANUAL | — | 208 |
| V212 | Logos de marca: una sola fila por marca | — | 209 |
| V213 | GR y MP en cadena (PT → MP → GR); valorizado legible | — | 210 |
| V214 | Aviso de lote en otro almacén (falta traslado en SAP) | — | 210 |
| V215 | Pendiente por producto: totales por grupo y marca desplegables por cliente | — | 210 |
| V216 | Riesgo de no entregar; límite de picking 3/2 días hábiles por peso; plan en PDF o imagen | — | 211 |
| V217 | Planificación automática por línea y día (capacidades de la hoja del Jefe de Producción) | — | 211 |
| V218 | Lote del picking en otro almacén: se anota y se pide el traslado en SAP | — | 212 |
| V219 | Datos de la guía en SAP (serie, tipo de operación, transporte, conductor, OC); correlativo 001 | — | 213 |
| V220 | Consolidado: «sin asignar» también para OV con todo listo y algo por preparar; «por validar (líder)» | — | 213 |
| V221 | Rastreo de navieras por BL (DCSA), alertas de ETA y roleo | 0091 | 214 |
| V222 | Buscador por cliente y OV en Preparación (picking) | — | 214 |
| V223 | Plan semanal en PDF: se lee por día y línea y se carga como el Excel | — | 214 |
| V224–V225 | Avance del picking por cliente plegable y solo de hoy en adelante | — | 214 |
| V226 | Lote con menos stock en SAP que lo picado: se anota lo que excede y se pide regularizar en SAP | — | 212 |
| V227 | Carga de personal con encabezado en cualquier fila; JOP con permisos de todas las áreas | — | 215 |
| V228 | Casuísticas de picking: lote bloqueado o vida útil con aviso, EAN a Sistemas, fechas del sticker | — | 216 |
| V229 | Picking: no hay en físico (3 avisos), sobrante, otra ubicación, tolerancia en kg | — | 216 |
| V230 | Picking: sticker ilegible se separa para desmontaje (motivo nuevo en Desembalaje) | — | 216 |
| V231 | Lo que falta de un picking ya empezado no pide otra foto; el tiempo empieza al entrar | — | 216 |
| V232 | Picking tras aumento en SAP: se pica hasta lo pedido, sin doble conteo, libre como en stock | — | 216 |
| V233 | Pendiente por producto: fechas de entrega en el detalle por grupo y marca | — | 210 |
| V234 | Mismo lote con fechas distintas del sticker: filas separadas en la pre-guía | — | 216 |
| V235 | Picking sigue con OV cambiada por SAP; OV anuladas no aparecen; «Por validar» simple | — | 216 |
| V236 | Avance del picking por cliente: cerrado, validado, incompleto validado, devuelto, reabierto | — | 216 |
| V237 | Alertas con cliente y sus OV; cambio en SAP borra y vuelve a picar solo lo cambiado; urgente con pre-guía | — | 216 |
| V238 | Consolidado: estado del pedido y quién picó; sin «sin asignar» si ya está validado; error 500 de la programación | — | 216 |
| V239 | Alertas antiguas también se muestran con el cliente y sus OV (sin modificar lo guardado) | — | 216 |
| V240 | Mismo lote con otra FP/FV en SAP: se carga sumado con sus fechas; manual y escaneo eligen la del sticker | 0092 | 216 |
| V241 | Rol Asistente de Producción – Selección Manual y parte como la hoja «SEL. MANUAL» | — | 217 |
| V242 | Lista y estado de OV: hora de subida (SAP) o de registro (módulo) | — | 217 |
| V243 | Hora en que Comercial creó la OV en SAP (DocTime), autorizado | 0093 | 217 |
| V244 | Todo el stock de SAP entra: mismo lote y fecha se suma; con otra fecha se ve por separado | — | 216 |
| V245 | Avance del picking: en proceso solo mientras pican; cerrado completo/incompleto por validar; validado completo/incompleto | — | 216 |
| V246 | Informe del día del picking en PDF y Excel | — | 216 |
| V247 | Sticker con otra FP/FV de un lote que está en SAP: se pica con las fechas del sticker | — | 216 |
| V248 | Recepción de contenedores: cliente de SAP, escrito o añadido a la lista | 0094 | 217 |
| V249 | Programación de picking: una fila por OV con historial de la OV reabierta; estados con los nombres del avance | — | 216 |
| V250 | Casuísticas de picking: OV anulada con picking, Todo listo por OV/persona, reparto entre auxiliares, producto cambiado parpadeando | — | 216 |
| V251 | Selección manual: lista con fechas, Excel como la hoja y alertas al Jefe y al Asistente de Producción | — | 217 |
| V252 | Revisión general: etiqueta del lote sin error 500; estado OK de «Actualizar con SAP» | — | 216 |
| V253 | Correcciones de la revisión: lote de SAP y su otra parte sin doble conteo, parpadeo solo de lo borrado, estado con OV por picar, variante sin fechas, todo o nada | — | 216 |
| V254 | Parte de producción: editar horas y lote; al finalizar, ahora u otra hora de fin | — | 217 |
| V255 | Lista de colaboradores con líneas largas sin error; selectoras solo de selección manual | 0095 | 217 |
| V256 | Monitoreo con las pestañas del Excel; OF de SAP en el parte (liquidado); alerta si pasa un día sin OF | — | 217 |
| V257 | Calidad: eliminar un registro con motivo y aprobación del Jefe de Calidad | — | 217 |
| V258 | Consolidado del picking: el personal de 1524 solo ve GR, MP e insumos | — | 216 |
| V259 | Asistencia: gráficos por área, evolución por colaborador y sugerencias de especialización | — | 217 |
| V260 | Monitoreo: sin la pestaña CANARIO SUMAQ; cada pestaña con lo registrado en el módulo | — | 217 |
| V261 | Fumigación: al final se elige Conforme o No conforme (cambia la regla de V115) | — | 217 |
| V262 | Calidad: el Supervisor elimina registros directo con motivo (sin autorización del Jefe) | — | 217 |
| V263 | Movimientos punto a punto: filtro por etapa, resumen en tabla, productividad por persona e incidencias | — | 217 |
| V264 | 1524: alertas sin PT/MQ, montacarguista solo lo asignado, movimientos por día y más rápidos, picking por peso con calculadora, «Lo que pide Producción» | — | 216 |
| V265 | Partes: revisa en SAP si ya se liquidaron, trae la OF y la hora y la compara con el fin del proceso | — | 217 |
| V266 | Informe de estibas: botón «Productos varios» (solo con la cantidad) | — | 217 |
| V267 | Sistemas: registro y pantalla de páginas lentas; contador de alertas de 1524 en una sola consulta | — | 217 |
| V268 | Mi ruta del chofer: entra directo, «Ahora te toca», pasos con dibujos, etiquetas AHORA/LISTO | — | 217 |
| V269 | Montacarguista: solo alertas de sus movimientos asignados | — | 216 |
| V270 | Movimientos: vista simple de hoy para montacarguista y auxiliares | — | 216 |
| V271 | Alertas: lista simple en tarjetas con colores | — | 217 |
| V272 | Pantallas más rápidas: memoria por página al ver (stock, plan, riesgo, picking) | — | 216 |
| V273 | Picking: sin fallo «uq_lote_estado» al anotar dos veces el mismo lote del sticker con otras fechas | — | 216 |
| V274 | Asistencia: a tiempo + tardanza en una sola barra «en planta» | — | 217 |
| V275 | Asistencia: sin la barra «Sin marcar» | — | 217 |
| V276 | Movimientos: editar o reabrir con motivo; solo lo pedido hoy; fecha del pedido | — | 216 |
| V277 | RAUMAK 1 y 2: un parte por máquina o uno solo (línea R1+R2) | — | 217 |
| V278 | Guías con detalle: también las guías de SAP sin OV (entregas y traslados con guía) | — | 217 |
| V279 | Picking: editar lo picado de un lote anotado (ALM-003) y anotar otra fecha del mismo lote como variante | — | 216 |
| V280 | Picking: OV guiada sigue visible con GUIADO; otras fechas en el mismo lote (sin punto); traslado desde Tránsito | — | 216 |
| V281 | Guías con detalle: abrir e imprimir/descargar en PDF la guía de traslado de SAP | — | 217 |
| V282 | Guía de SAP tal cual: PDF original adjunto de SAP o el formato de la empresa como el de SAP | — | 217 |
| V283 | Guías con detalle: también las guías SUNAT y pre-guías que están en SAP abren la guía de SAP | — | 217 |
| V284 | Picking 1524: la calculadora por peso se abre para todos y hay botón en las pantallas normales | — | 216 |
| V285 | El choque al guardar (StaleDataError) se reintenta solo | — | 217 |
| V286 | Checklist vehicular: daños con foto o en el dibujo (o las dos), opcional | — | 217 |
| V287 | Pantallas más rápidas: número de alertas y aviso de nuevas reusados 30 s por usuario; páginas lentas con la tabla más consultada | — | 217 |
| V288 | Picking por peso 1524: guardar solo con la calculadora, sueltos en otro color, peso del saco sin asumir, FP/FV del sticker, por OV | — | 216 |
| V289 | Armar programación en el Cuadro de despacho: planilla como su Excel, arrastrar, guardar, Excel y crear rutas | — | 217 |
| V290 | Armar programación: panel al costado (día siguiente), check list de OV, traslados y buscador de OV/cliente fuera de fecha | — | 217 |
| V291 | Picking por peso: opción «Otro lote: escribirlo» (queda por liquidar; la pre-guía espera a SAP) | — | 216 |
| V292 | Armar programación: arreglo de Agregar vehículo, vehículos/choferes registrados, OV del día primero, menos emojis | — | 217 |
| V293 | Las fotos tomadas ya no se borran (recarga automática y recarga del celular) en todas las pantallas | — | 216 |
| V294 | Armar programación: una sola hoja como su Excel y lista «CLIENTES» con sus OV en casillas | — | 217 |
| V295 | Vista previa de la guía para SAP desde la pre-guía (sin enviar): datos, lotes, errores y guía imprimible | — | 217 |
| V296 | Páginas lentas: «¿Desde dónde?» (línea de código de las consultas repetidas); Guías con detalle sin una consulta por fila | — | 217 |
| V297 | Armar programación: motivo de «no disponible» y columna DIRECCIÓN visible en pantallas angostas | — | 217 |
| V298 | Pendiente por producto: las OV de «Por fecha de entrega» y «A qué clientes» se abren con un clic | — | 216 |
| V299 | Armar programación: vehículos fijos, EXTERNO (con empresa) y RECOJO EN PLANTA; DIRECCIÓN con ancho fijo | — | 217 |
| V300 | Armar programación: varios auxiliares por vehículo (lista y etiquetas con ✕) | — | 217 |
| V301 | Armar programación: fecha de despacho en cada OV, ojito con el detalle, dirección editable y buscador con guiadas | — | 217 |
| V302 | Pre-guías: calendario por fecha de despacho y quién picó y validó el picking | — | 217 |
| V303 | Facturación y NC: no se suma el documento de cancelación que crea SAP al anular | — | 217 |
| V304 | Cómo va la empresa: facturación y NC sin IGV y al día anterior (como el reporte de Comercial) | — | 217 |
| V305 | Programación en Excel: se crea para la fecha que dice el archivo; la pantalla abre en el siguiente día hábil | — | 217 |
| V306 | Programación: chofer escrito (externo) y apodos del personal reconocidos al subir el Excel | — | 217 |
| V307 | Indicadores comerciales (atrasado, pendiente, perdido, fill rate, OTIF) por Mayoristas y Demás canales, con detalle | — | 217 |
| V308 | Sticker con el mismo lote y otras fechas: la pantalla deja cambiar las fechas (otra parte del lote) | — | 216 |
| V309 | Lo anotado del sticker se resta con cada liquidación (sin contar dos veces lo guiado); alertas visibles 15 días salvo programadas | — | 216 |
| V310 | Facturas de la OV: también las relacionadas solo por la guía o por la OC | — | 217 |
| V311 | Páginas lentas: Despachos de SAP en bloque (35 401 → 30 consultas) y lo retenido por lote en una sola lectura | — | 217 |
| V312 | «Todo listo» del picking: la espera por la foto tiene tope (6–8 s) y no se queda cargando | — | 216 |
| V313 | Picking por peso: cantidad de paletas iguales en la calculadora | — | 216 |
| V314 | Cómo va la empresa: al día y sin IGV, Mayoristas/Demás canales, despachado sin facturar, tarjetas limpias | — | 217 |
| V315 | Picking por peso: se puede registrar más que lo recomendado del mismo lote (el resto se toma del lote) | — | 216 |
| V316 | Picking por peso: lote de SAP con otra fecha o poco stock: se anota el resto (sin error) | — | 216 |
| V317 | Picking por peso: fechas de los lotes en negrita y más grandes | — | 216 |
| V318 | Picking por peso (1524): completar una OV ya guiada con saldo | — | 216 |
| V319 | Sin el aviso de notificaciones; «ya están guiadas» dice estado, pedido, despachado y picado | — | 216 |
| V320 | Indicadores: atrasados del periodo y anteriores aparte, listas de OV por tipo; lista de lo despachado sin facturar | — | 217 |
| V321 | Indicadores comerciales: canal/ejecutivo con nombres normalizados y gráficos de barras | — | 217 |
| V322 | Conciliación despacho vs facturación; guías del mes vs OV del mes explicadas; «sin facturar» por guía | — | 217 |
| V323 | Despachado = solo guías relacionadas con OV (las sin OV aparte) | — | 217 |
| V324 | Cómo va la empresa: producción del mes = liquidado en SAP (partes del módulo como referencia) | — | 217 |
| V325 | Demanda proyectada: avance contra la demanda, sobre/debajo por grupo y producto | — | 217 |
| V326 | Indicadores comerciales: canal leído de cada OV de SAP; por despachar y perdido en gráficos separados | — | 217 |
| V327 | Guías anuladas y documentos de cancelación de SAP ya no cuentan; OV del mes vs sus guías | — | 217 |
| V328 | Órdenes de venta: vista consolidada por fecha comprometida y SKU con sus OV | — | 217 |
| V329 | Validar la pre-guía abre «Completar y enviar a SAP» (ya no se envía sola); OV de SAP ubicada por número | — | 216 |
| V330 | Guía: tipo de operación 11 (transferencia entre almacenes, T003, motivo 04); 01 solo con T001, 001 y 07 | — | 216 |
| V331 | Validación del líder: resumen de lo que picaron (producto, cantidad, lotes) en color | — | 216 |
| V332 | Pre-guía: motivo de traslado, tipo de documento 09/07, motivo otros, UM KGM, indicador M1/L | — | 216 |
| V333 | Pre-guía: fecha de entrega propia (FEX GR fecha entrega) | — | 216 |
| V334 | Guía: OC tomada de la OV en SAP (Referencia) y comentario igual que SAP | — | 216 |
| V335 | Guía: campos vaciados quedan vacíos; un solo motivo (lista) + motivo otros | — | 216 |
| V336 | Guía a SAP: fecha del documento = hoy (sin pedir tipo de cambio de mañana); rechazo en rojo | — | 216 |
| V337 | Guía: recuadro que explica fecha del documento (hoy), inicio del traslado y fecha de entrega | — | 216 |
| V338 | Guía a SAP: diagnóstico y respaldo de los campos de guía de remisión; indicador M1/L 0/1 | — | 216 |
| V339 | Guía: transportista propio fijo con transporte privado; nada con público | — | 216 |
| V340 | Guía: motivos de traslado iguales a SAP (13 = Otros) | — | 216 |
| V341 | Guía: botón «Corregir los campos en SAP» para una guía ya creada (autorizado) | — | 216 |
| V342 | Guía enviada: botón para ver/descargar el PDF con QR que genera SAP | — | 216 |
| V343 | Guía: no se repite en el expediente (T001-N = N.° interno SAP); aviso si no hay PDF con QR | — | 216 |
| V344 | Guía: transportista fijo visible, motivo de traslado sin buscador, nombres de fechas como SAP | — | 216 |
| V345 | Guía: FEX GR Ind.VH M1-L visible y al instante según transporte | — | 216 |
| V346 | QA de guías a SAP: sin doble envío, BaseLine seguro, OV del cliente correcto, fechas, tipo 11, recojo | — | 216 |
| V347 | Picking entre 2+: una sola foto inicia todo el despacho · V348: avance con decimales | — | 216 |
| V349 | Picking manual: no se muestran lotes reservados sin picar cuando el producto ya está completo | — | 216 |
| V350 | Picking manual: muestra los lotes realmente picados (como el escaneo) | — | 216 |
| V351 | Reserva en un solo lote si alcanza el 100 %; si se parte, el picking no recomienda lote | — | 216 |
| V352 | Picking: se quita el aviso «Las OV no tienen lotes reservados en este almacén» | — | 216 |
| V353 | Sin lote recomendado: lista con los lotes de SAP de la OV; registro sin doble conteo | — | 216 |
| V354 | Picking: «28 de 28 · ya tiene guía en SAP» en vez de «28 de 0» | — | 216 |
| V355 | Programación de picking: OV ya guiadas cuentan como hechas en el avance | — | 216 |
| V356 | Avance del picking: lo picado y lo ya guiado en SAP frente a todo lo pedido (sin 0 %% por guía parcial) | — | 216 |
| V363 | Picking con guía parcial hecha antes en SAP: deja picar lo que falta (sin doble conteo) | — | 216 |
| V364 | Programación de picking: en «Hoy» también los despachos de hoy programados antes | — | 216 |
| V366 | Picking: quién picó también en «Lo que picaron» (dos auxiliares en una OV) | — | 216 |
| V367 | Fotos: achicado rápido en el celular y más livianas (envío al líder sin demora) | — | 216 |
| V368 | Programación de picking: cualquier fecha muestra sus despachos, el siguiente día y los próximos días | — | 216 |
| V369 | Stock: filtro por marca (de la ficha o de la descripción) | — | 217 |
| V370 | Marca en stock: solo MQ/PT/GR/MP, sin tamaños ni buscador | — | 217 |
| V371 | 1524/EXT-002 manual: AB solo cantidad (sin lote ni calculadora); calculadora solo MP/GR | — | 216 |
| V372 | 1524 AB: cantidad en SAP y anotar sin stock; programación sin OV duplicadas | — | 216 |
| V373 | AB: asignable al personal de ALM-001 o de 1524 (sin cambiar SAP) | — | 216 |
| V374 | Supervisor de 1524 asignable al picking | — | 216 |
| V375 | Rol Supervisor de Almacén 1524 (COORD_ALMACEN_MP) asignable al picking | — | 216 |
| V376 | Jefe de Logística asignable al picking en 1524 y 1560 | — | 216 |
| V377 | Lápiz ✏️ para corregir lo picado (lote, cantidad, FP/FV) desde «Por validar» | — | 216 |
| V378 | 1524: el picking completo no pasa por validación del líder | — | 216 |
| V379 | Fill rate: solo OV que debían salir en el periodo; aviso sin canal plegado | — | 217 |
| V380 | OV con guía parcial: se relee su entregado (por despachar/atrasado inflados); relectura completa | — | 217 |
| V381 | Lo cerrado sin entregar ya no cuenta como despachado (perdido real) | — | 217 |
| V382 | Revisión V363–V381: avisos del picking solo al personal operativo; reglas y lecturas sin duplicar | — | 216 |
| V383 | Fotos: se achican al decodificar y no se espera 8 s (subida rápida) | — | 216 |
| V384 | OV: consolidado por fecha de despacho a la vista junto a la lista | — | 217 |
| V385 | Turnos rotativos: alternan bien al pasar de 2026 (53 semanas) a 2027 | — | 217 |
| V386 | Parte envasado: datos de liquidación opcionales (una vez); la liquidación lista lo que falta | — | 217 |
| V387 | Guía interna: serie 0001, Nro SUNAT siguiente de SAP, VENTA, peso, transporte y almacén de salida | — | 216 |
| V388 | Sin lupa suelta en casillas escondidas (stock) | — | 216 |
| V389 | OV: «subida» en el consolidado y OV nuevas en el reporte de cambios de SAP | — | 217 |
| V390 | Venta del mes = facturación de SAP; OV del mes sin órdenes de servicio (mismas cifras en todas las pantallas) | — | 217 |
| V391 | Guía interna: serie primero; número de documento y Nro SUNAT de la última guía interna + 1, editables | — | 216 |
| V392 | Guía: «Cambiar el almacén de salida» plegado | — | 216 |
| V393 | Liquidación SAP: almacén por componente con disponible (como SAP) y todos los campos del panel de la orden | — | 217 |
| V394 | «Revisar y liquidar en SAP» en cada parte de la lista (mismo botón que en el detalle) | — | 217 |
| V395 | Partes de unos minutos: sin OEE/velocidad absurdos y con aviso para corregir horas | — | 217 |
| V396 | Liquidación: recurso, proceso y registrado por salen del parte (sin escribir de nuevo) | — | 217 |
| V397 | Liquidación: horas reales de inicio y fin (el parte se registró a destiempo) | — | 217 |
| V398 | Calidad registra sus controles con el parte cerrado (hora real, marcado como posterior) | — | 217 |
| V399 | Guía: pre-guía lee de SAP los números de la guía interna; transporte público sin datos de choferes | — | 217 |
| V400 | Programación de partes: solo de hoy en adelante | — | 217 |
| V401 | Calidad: eliminar filas de la ficha y controles del parte con motivo (Supervisión y Jefatura) | — | 217 |
| V402 | Ficha de granos: «Eliminar» en la primera columna (a la vista) | — | 217 |
| V403 | Guía con transporte público: placa/marca/conductor/licencia visibles y en blanco | — | 216 |
| V404 | Picking avanzado recomendado para quienes validan (propuesto al 100 %, foto de la hoja, directo a pre-guía) | — | 216 |
| V405 | Armar rutas: traslados agrupados por origen-destino y plegados | — | 216 |
| V406 | Pre-guías: «ya guiada» con su número (también de SAP); faltante por picar sin «picó» | — | 216 |
| V407 | Vista SAP de la guía responsiva (sin letras partidas) | — | 216 |
| V408 | Lote anotado que SAP ya trae: se une solo (cada revisión con SAP y al abrir pre-guías) | — | 216 |
| V409 | Pre-guía: lo picado sin lote se completa con el lote, FP y FV del registro de picking | — | 216 |
| V410 | Asistente de Almacén asignable al picking sin almacén en su ficha | — | 216 |
| V411 | Lote ya liquidado: sin restar dos veces lo guiado en SAP ni quedar trabado en 0 | — | 216 |
| V412 | Pre-guías: 0 preparado fuera de la guía; marca «por liquidar» vieja se quita | — | 216 |
| V413 | Nota de Pre-guías desde la misma revisión que bloquea la guía | — | 216 |
| V414 | Guía en SAP: campos verificados y completados, vista previa con lo guardado, guía nueva visible | — | 216 |
| V415 | Comentario de la guía con el comentario de la OV (campamento) | — | 216 |
| V416 | Desempeño por persona: Calidad por sus actividades; revisión del día (corrección V411) | — | 217 |
| V417 | Desempeño por persona: Comercial por OV registradas y facturadas | — | 217 |
| V418 | Lista de partes: lápiz de parte iniciado edita horas reales (no las previstas) | — | 217 |
| V419 | Finalizar parte: hora de inicio editable | — | 217 |
| V420 | Desempeño por persona: una tabla por área con sus encabezados | — | 217 |
| V421 | Tiempos de carga: Calidad (fumigaciones) y Desempeño con mucha auditoría | — | 217 |
| V422 | Consolidado de OV con picado, % de cumplimiento y en producción | — | 217 |
| V423 | Una guía por OV: textos de pre-guías y validación sin motivo por OV en picking | — | 216 |
| V424 | Pre-guías: guías validadas por día, siguiente OV al enviar, cambiar sin clic extra | — | 216 |
| V425 | Revisión completa: 9 correcciones (picking avanzado, fin de mes, lotes, guías, horas, velocidad) | — | 217 |
| V426 | Liquidación: lote PT y vencimiento escritos se guardan al recalcular o si Crear falla | — | 217 |
| V427 | Segunda revisión: arreglo urgente de pre-guía, lotes por partes, liquidación protegida, turno de noche | — | 217 |
| V428 | Inicio: «Mis tareas de hoy» solo con las del día actual | — | 217 |
| V357 | Liquidación automática en SAP desde el parte (OF, liberar, emisión 10, recibo 19, cerrar) | — | 217 |
| V358 | Órdenes de venta: consolidado automático al buscar (fechas con 2+ OV) | — | 217 |
| V359 | Partes: rendimiento/OEE > 100 %% se avisan, no se guardan al finalizar y no entran en el promedio OEE | — | 217 |
| V360 | Al finalizar el parte se abre la liquidación para validar antes de enviar a SAP | — | 217 |
| V361 | Envasado: lote PT, vencimiento, lote MP y turno obligatorios al finalizar | — | 217 |
| V362 | Liquidación: se corrigen en pantalla unidades, lotes, vencimiento y cantidades; se guardan en el parte | — | 217 |

## 4. Errores aparecidos y cómo se resolvieron (los que constan) — **no volver a introducirlos**
| Error | Solución | Fuente |
|---|---|---|
| Entrega parcial dejaba líneas completas en «entregado 0» | `distribution._return_lines` | docs/41 §1.5 |
| Cambio de unidad/conductor no actualizaba la relación (km al vehículo equivocado) | `distribution.update_route` asigna la relación | docs/41 |
| Textos largos rechazados por PostgreSQL (SQLite no controla largo) | `db._recorta_textos` (V16) | código |
| Migración con `nullable` distinto al modelo (p. ej. `ts` en 0075, `label_specs.ts`, 0064) | igualar migración y modelo; `tests/test_migraciones.py` lo detecta | Git |
| Guía SUNAT a SAP: «Invalid value BaseLine» | una línea por línea de OV con los lotes dentro (V34) | Git |
| SAP «Switch company error -5027» | reintento y reutilización de sesión (V62, V65) | Git |
| Prueba de OTIF fallaba el día 1 de cada mes (miraba solo el mes en curso) | usar el rango de fechas de los datos | Git (01-dic) |
| Bloque de fecha del formato de la empresa tomaba la fecha del bloque anterior | buscar primero en las columnas del propio bloque | Conversación (V90) |
| OV en ruta PROPUESTA manual excluida del Excel | `ov_por_programar` incluye OV en PROPUESTA y `_reemplazar` las mueve | Conversación (V96) |
| Plan semanal emparejaba granel en filas en UNIDADES | solo el nombre del producto para filas no-KG | Conversación (V88) |
| Presentación «0,5 kg» en un artículo «* 400 G» | `parte.presentacion_maestra` + migración 0078 | Conversación (V100) |
| Prueba de lotes (test_v70) dependía del lote elegido | elegir un lote válido para ambos clientes | Git (01-dic) |
| Formulario de rango con campo `dia` en vista mensual; redirect con nombres de parámetro equivocados | campos por periodo y `r_desde/r_hasta` | Conversación (V97) |
| Suite completa ejecutada mientras se editaban archivos dio decenas de fallos falsos | no correr la suite durante ediciones | Conversación (V102/V103) |

## 5. Decisiones descartadas o reemplazadas (las que constan)
- **Gerencia de Operaciones** como perfil: se eliminó; sus funciones pasan al Gerente General Adjunto (V16).
- **Corte de las 12:00** para todo: quedó solo para producto terminado con despacho al día siguiente (28-oct).
- **Bloqueo de OV por anticipación/falta de opción**: en producción la OV solo se bloquea por precio (V44); el resto
  sigue probado con `bloquear_ov_sin_opcion=True` en `conftest`.
- **Túnel SSH** a SAP: reemplazado por VPN WireGuard (V21) con túnel de respaldo (docs/46).
- **Despliegue gratuito en Oracle**: se migró a **AWS Lightsail** (docs/43–44).
- **Alcance de líneas para el Asistente de Producción**: reemplazado en V103 (todas las líneas).
- **Propuestas automáticas de rutas como vista principal**: desde V99 la programación cargada manda.
