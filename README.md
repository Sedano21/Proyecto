# Módulo de Operaciones – Corporación Productiva (prototipo funcional v0.6)

Primera versión funcional del sistema especificado en el **Informe Funcional del Módulo de Operaciones v1.0**
(9-oct-2026), construida para probar los procesos digitalizados y presentarlos a la gerencia. Ejecuta la lógica real
(reservas, cobertura, alternativas, BOM y merma, aprobaciones, alertas, rutas, certificados, indicadores) sobre una base
de datos, con perfiles y permisos. Usa **datos ficticios**; no está conectado a SAP ni a sistemas productivos.

> **Este prototipo no está listo para producción.** Ver decisiones pendientes y requisitos de seguridad.

## Inicio rápido

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m app.cli demo
python run.py                                          # http://127.0.0.1:5000  · contraseña demo: Demo2026!
```

Pruebas: `pip install -r requirements-dev.txt && python -m pytest tests -v` (489 pruebas; verificadas también en PostgreSQL 16 con TEST_DATABASE_URL).

## Documentación entregada (`docs/`)

| Documento | Contenido |
|---|---|
| [24_RONDA_V8_DESPLIEGUE_NUBE](docs/24_RONDA_V8_DESPLIEGUE_NUBE.md) | Flota de GEOSATELITAL, OV desde las exportaciones de SAP, respuestas del cuestionario y propuesta de despliegue gratuito en la nube con conexión al Service Layer |
| [25_PASO_A_PASO_DESPLIEGUE_AWS](docs/25_PASO_A_PASO_DESPLIEGUE_AWS.md) | Rondas V9 y V10: AWS Lightsail vs Oracle, paso a paso de servidor, DuckDNS, Microsoft 365 (qué se necesita), Tailscale y SAP; OV del módulo creadas en SAP; corte de las 12:00 solo MP y granel; carga de usuarios por Excel; regularización con guía (C01/C02), alerta de precio solo bajo la base (C03) y penalidades vencidas a 7 días (C05) |
| [26_REDISENO_INFORMES_MATRIZ_INDICADORES](docs/26_REDISENO_INFORMES_MATRIZ_INDICADORES.md) | Rediseño de informes y tableros: matriz de indicadores por área (qué ve cada perfil y por qué), informe predeterminado por área, «Personalizar informe» con plantillas, cabecera institucional |
| [27_RONDA_V12_PRODUCCION_DISTRIBUCION](docs/27_RONDA_V12_PRODUCCION_DISTRIBUCION.md) | Producción: inicio con la operación del día, merma y remanente de MP por línea y persona, recomendaciones, PDF vertical, movimientos por tipo de carga, proyección con preprogramación. Distribución: checklist vehicular, pre-guía y guía en SAP, corte de rutas, transporte tercero, presupuesto, flujo de incidencias, flota |
| [28_RONDA_V13_CALIDAD](docs/28_RONDA_V13_CALIDAD.md) | Calidad: lote observado con motivo y alertas, solo Calidad libera, solicitudes de revisión, fumigación con liberación, fechas de producción por lote, bandeja (devoluciones, reempaques), observaciones en línea, validación de merma y reproceso, formatos (hora, zona, verificación por puntos, consolidado Excel), certificado, inspecciones, visitas a almacenes externos, quejas y NC |
| [29_RONDA_V14](docs/29_RONDA_V14.md) | Hora práctica, fotos con galería/cámara y «+», miniaturas; higiene del personal PHS-003 y de equipos PHS-001/002; reportes PDF/Excel por fecha o rango; muestreo de compras; precertificado y firma; calificación de inspecciones; capacidad real vs programada vs ejecutada; movimientos de granel y MP; Gerente General Adjunto; contactos por lugar de entrega |
| [30_CONEXION_SAP_Y_PASO_A_PRODUCCION](docs/30_CONEXION_SAP_Y_PASO_A_PRODUCCION.md) | Cola de envíos a SAP sin duplicados ni sobrescritura, estado y alerta de conexión, túnel estable, diagnóstico, inventario sincerado y lista para pasar a la base real |
| [31_RONDA_V16_PERFILES_Y_AVISOS](docs/31_RONDA_V16_PERFILES_Y_AVISOS.md) | Sin Gerencia de Operaciones (pasa al Gerente General Adjunto), Supervisores de Almacén 1560 y 1524, Jefe de Administración y Finanzas, ejecutivos comerciales, avisos en rojo y sonidos por urgencia |
| [32_RONDA_V17_OBSERVACIONES](docs/32_RONDA_V17_OBSERVACIONES.md) | Numeración automática, inicio del ejecutivo, expedientes por cliente y despacho, recojo, saldo, Jefatura de Operaciones, conteo validado, nivel de servicio, tiempos de respuesta y desempeño |
| [33_RONDA_V18_OBSERVACIONES](docs/33_RONDA_V18_OBSERVACIONES.md) | Indicadores con color por estado, almacenes del Jefe de Logística, asistencia (Excel, puesto, línea del día), averías del chofer, checklist con imagen, despachos por cliente y fecha, picking en una pantalla, plazo de producción, plan múltiple, liquidación de proceso manual y con merma, pre-guía revisada y guía con rastro de cambios |
| [34_RONDA_V19_EXPERIENCIA_DE_USUARIO](docs/34_RONDA_V19_EXPERIENCIA_DE_USUARIO.md) | Listas por páginas, alta de cliente en ventana, indicador de carga (gato), fallos con código, hora de Perú, lotes con puntos de SAP y fotos de movimientos en celular |
| [35_RONDA_V20_RENDIMIENTO_NOTIFICACIONES_LOTES](docs/35_RONDA_V20_RENDIMIENTO_NOTIFICACIONES_LOTES.md) | Prueba de carga y capacidad, optimizaciones, límites contra abusos, DNS y dominio, notificaciones en el celular, lotes con variantes por puntos y tablas que se acomodan |
| [36_RONDA_V21_LOTES_SAP_VPN_INVENTARIO](docs/36_RONDA_V21_LOTES_SAP_VPN_INVENTARIO.md) | Lotes con puntos asignados por el sistema y revisión para el inventario, autorización de cargas con aviso, liquidaciones y entregas desde SAP, verificación de OV antes de enviarla, VPN WireGuard en lugar del túnel |
| [37_PROPUESTA_SERVIDOR_DIRECTORIO.pdf](docs/37_PROPUESTA_SERVIDOR_DIRECTORIO.pdf) | Propuesta de servidor para el Directorio: cuadro comparativo de costos, especificaciones y recomendación |
| [38_RONDA_V22_DISTRIBUCION_MANTENIMIENTO_PERSONAL](docs/38_RONDA_V22_DISTRIBUCION_MANTENIMIENTO_PERSONAL.md) | Rutas manuales y cambios, traslados en ruta, peso permitido/real, varios auxiliares, disponibilidad del personal, devoluciones, pernocte, mantenimiento de planta y limpieza, tickets, Jefe de Mantenimiento, Gestión Humana, sugerencias, embudo y día de operación ficticio (`demo-dia`) con guía de recorrido por perfil |
| [39_RONDA_V23_OTIF_GERENCIA_DEMANDA](docs/39_RONDA_V23_OTIF_GERENCIA_DEMANDA.md) | OTIF del mes con la fórmula de la empresa, indicadores comerciales (recompra, clientes y SKU nuevos, DSO, precio realizado, margen por kg, lead time, renegociación), bandeja de gerencia, devoluciones sin hora de corte, usuarios de la demo, flujo ficticio completo, demanda proyectada con informe para Directorio, cuadro de rutas y tablero del embudo |
| [40_RONDA_V24_COMPRAS_IMPORTACIONES_COSTOS](docs/40_RONDA_V24_COMPRAS_IMPORTACIONES_COSTOS.md) | «Reportar avería» más claro, alta de personal por área, compras nacionales por OV/cliente/motivo con consolidado y cotizaciones, seguimiento de importaciones con alertas y penalidades, perfil de Costos y Presupuestos, tipo de cambio SUNAT, «Cómo va la empresa», informe de reposición y margen bruto con la metodología de los cierres MB |
| [41_SIMULACION_AUDITORIA](docs/41_SIMULACION_AUDITORIA.md) | Auditoría del módulo (estados, reglas, inconsistencias) y simulación de 14 días en ENTORNO DE PRUEBAS: generar, validar y limpiar solo lo simulado |
| [42_INFORME_EJECUTIVO_SIMULACION](docs/42_INFORME_EJECUTIVO_SIMULACION.md) | Informe ejecutivo de la simulación: funcionalidades verificadas, defectos corregidos, pendientes, riesgos y prioridades antes de producción |
| [43_MIGRACION_AWS_LIGHTSAIL](docs/43_MIGRACION_AWS_LIGHTSAIL.md) | Migración a AWS Lightsail: revisión de la instancia en la consola, sistema, DNS, instalación, variables, migración de datos, SAP por VPN, respaldos (S3 sin rol IAM), Microsoft 365, verificación automática (`deploy/verificar_servidor.sh`) y plan de retorno |
| [44_PUESTA_EN_MARCHA_LIGHTSAIL](docs/44_PUESTA_EN_MARCHA_LIGHTSAIL.md) | Continuar la configuración de Lightsail (instalación nueva, sin datos del servidor académico): subdominio operaciones.corporacionproductiva.com, variables, base, actualización automática desde GitHub, SAP por VPN, respaldos y verificación |
| [45_RONDA_V25_CALIDAD_EMPRESA_CHAT_DISTRIBUCION](docs/45_RONDA_V25_CALIDAD_EMPRESA_CHAT_DISTRIBUCION.md) | Ronda V25: informe de recepción de importaciones (subir PDF o generar REG-CAL-005), documentos de importación, fumigación con varios lotes, stock sin rotación en el inicio, venta vs meta y necesidad semanal de ingresos, chat entre usuarios, diagnóstico de notificaciones, checklist del chofer, ruta manual sin OV y recomendaciones de la preprogramación |
| [46_CONEXION_SAP_SIN_ADMINISTRADOR](docs/46_CONEXION_SAP_SIN_ADMINISTRADOR.md) | Conexión con SAP sin administrador en la VM: solución definitiva a pedir al proveedor (regla de firewall o WireGuard) y túnel de respaldo con el ssh de Windows y llave restringida |
| [47_INSTRUCTIVO_CAPACITACION_MARCHA_BLANCA](docs/47_INSTRUCTIVO_CAPACITACION_MARCHA_BLANCA.md) | Instructivo de capacitación y marcha blanca: parte general para todo el personal e instructivos por área con tareas diarias, paso a paso, ejercicios y lista de entrega |
| [capacitacion/](docs/capacitacion/) | PDF para entregar: instructivo general y uno por área (portada, instructivo, lista de entrega y registro de asistencia). Se regeneran con `docs/capacitacion/generar_manuales.py` |
| [48_CONFIGURACION_MARCHA_BLANCA](docs/48_CONFIGURACION_MARCHA_BLANCA.md) | Qué configurar para la marcha blanca: datos maestros, orden de las cargas de SAP (stock, OV, guías, liquidaciones), parámetros de integración y de cada área, decisiones pendientes y comprobación final |
| [49_RONDA_V26_DESPACHOS_FACTURAS_CANALES_FUMIGADOS](docs/49_RONDA_V26_DESPACHOS_FACTURAS_CANALES_FUMIGADOS.md) | Ronda V26: OV abiertas vs guías de SAP (completos/incompletos), facturas desde SAP, canal único en OV/catálogo/clientes con alta en ventana, filtros que buscan al escribir, catálogo por tipo, producto fumigado almacenado (20 días) y picking con lote bloqueado |
| [50_RONDA_V27_GUIAS_SUNAT_FUMIGACION_CHECKLIST](docs/50_RONDA_V27_GUIAS_SUNAT_FUMIGACION_CHECKLIST.md) | Ronda V27: Gerente de Adm. y Finanzas, nombre propio, días no laborables con replanificación, regularización de guías SUNAT, facturas y órdenes de servicio en OV vs guías, solicitudes de fumigación, firmas por persona, Estado de OV, desempeño por persona, checklist vehicular diario y vistos buenos de la carga |
| [51_RONDA_V28_DEMANDA_IMPORTACIONES_FLOTA](docs/51_RONDA_V28_DEMANDA_IMPORTACIONES_FLOTA.md) | Ronda V28: ejecución de la demanda por rango (OV abiertas, incompletas y cerradas), historial con día y hora de SENASA/BL y retrasos de importaciones, conductores con usuario en Flota |
| [52_RONDA_V29_NOTAS_CREDITO_SERVICIO_BALANCE](docs/52_RONDA_V29_NOTAS_CREDITO_SERVICIO_BALANCE.md) | Ronda V29: notas de crédito de SAP sobre OV (no despachar y liberar reservas), órdenes de venta y de servicio aparte, desviación de la demanda con órdenes abiertas y cerradas, balance de peso de órdenes de fabricación y la simulación frente a la base de pruebas de SAP |
| [53_RONDA_V30_UBICACION_RESERVAS_CANAL](docs/53_RONDA_V30_UBICACION_RESERVAS_CANAL.md) | Ronda V30: ubicación de lotes, guías/facturas/notas de crédito por cliente, clientes sin movimiento (18 meses), incluir filas de carga con motivo, facturas de reserva sin entrega, indicadores por canal, listas plegables, recordatorio de salida de fumigación y desmedro |
| [54_RONDA_V31_BUSCADOR_HISTORIAL_ROTACION_REPOSICION](docs/54_RONDA_V31_BUSCADOR_HISTORIAL_ROTACION_REPOSICION.md) | Ronda V31: buscador con Enter y lupa, paginador fuera del scroll, alertas por fecha, historial de SAP desde julio (abiertas y cerradas, por mes), «Actualizar con SAP», rotación con venta y producción, compras sin PT/MQ/MP, reposición anticipada y OTIF día a día |
| [55_RONDA_V32_VIGILANTE_SAP_LISTAS_ALERTAS](docs/55_RONDA_V32_VIGILANTE_SAP_LISTAS_ALERTAS.md) | Ronda V32: vigilante de SAP en su propio servicio (cada minuto, solo lo que cambió; el botón responde en segundos), listas con fecha/mes/orden y paginador, buscador de clientes al costado, alertas por área y compras de GR y eventualmente MP/MQ |
| [56_RONDA_V33_ORDENES_SERVICIO_FILTROS_DIAS_GUIA](docs/56_RONDA_V33_ORDENES_SERVICIO_FILTROS_DIAS_GUIA.md) | Ronda V33: órdenes de servicio de SAP en el historial, un solo filtro de fechas en órdenes vs guías, alertas por proceso, días no laborables de varias áreas con aviso y bloqueo de OV, y guía firmada verificada del conductor |
| [57_RONDA_V34_GUIA_SUNAT_SAP_FILTROS](docs/57_RONDA_V34_GUIA_SUNAT_SAP_FILTROS.md) | Ronda V34: la guía SUNAT con varios lotes del mismo producto se envía a SAP en una línea por línea de OV; «Órdenes vs guías» con una sola fila de pestañas y filtros que se aplican al elegirlos |
| [58_RONDA_V35_PRESTAMO_INGRESO_GUIAS_SAP](docs/58_RONDA_V35_PRESTAMO_INGRESO_GUIAS_SAP.md) | Ronda V35: guías SUNAT y OV que se actualizan con las guías de SAP, préstamo cuando SAP responde inventario negativo e ingreso de mercadería a SAP (producto, lote, cantidad, FP, FV) por la Jefatura de Operaciones |
| [59_RONDA_V42_INDICADORES_SAP_PRODUCCION_UX](docs/59_RONDA_V42_INDICADORES_SAP_PRODUCCION_UX.md) | Ronda V42: tipo de documento en la guía SUNAT, corrección de la decisión de inventario, OTIF/on time/in full/fill rate con OV vs guías de SAP, indicadores con clic, producción del mes (SAP y módulo), planeamiento por línea con alerta < 80 %, vencimientos a 3 y 6 meses con varios almacenes y vistas por cliente |
| [60_RONDA_V43_LEGIBILIDAD_PICKING_CLIENTE_HISTORIAL](docs/60_RONDA_V43_LEGIBILIDAD_PICKING_CLIENTE_HISTORIAL.md) | Ronda V43: gráficos sin rótulos encimados, tablas legibles en computadora, un solo picking por cliente y fecha de despacho (lista consolidada), vistas por cliente en preparación y OV vs guías, historial de SAP desde enero de 2025 y comparación con el mismo periodo del año anterior |
| [61_RONDA_V44_ENCABEZADO_SAP_PRESTAMO_BLOQUEOS](docs/61_RONDA_V44_ENCABEZADO_SAP_PRESTAMO_BLOQUEOS.md) | Ronda V44: encabezado con el último cambio de SAP, OTIF de «Cómo va la empresa» con SAP, préstamo con lo que falta (editable), la OV solo se bloquea por precio, serie EG07 en la guía de SAP, filtro «En riesgo» y nivel de servicio por rango de fechas |
| [62_RONDA_V45_PRODUCCION_SAP_EXCEL](docs/62_RONDA_V45_PRODUCCION_SAP_EXCEL.md) | Ronda V45: recetas (listas de materiales) desde SAP, liquidaciones de SAP automáticas, plan de producción desde Excel y liquidaciones por línea desde el Excel de Producción |
| [63_RONDA_V46_RECETAS_SAP_GUIA_EDITABLE](docs/63_RONDA_V46_RECETAS_SAP_GUIA_EDITABLE.md) | Ronda V46: recetas de SAP que se aplican (filas no aceptadas excluidas con motivo) con su estado en pantalla y guía SUNAT editable con observación e historial |
| [64_RONDA_V48_STOCK_SAP_GUIA_REMISION_PLAN](docs/64_RONDA_V48_STOCK_SAP_GUIA_REMISION_PLAN.md) | Ronda V48: lo que falta para el préstamo con el stock de SAP en el momento, datos de transporte de la guía al panel «Guía de remisión» de SAP y plan del Excel visible en las vistas diaria, semanal y mensual |
| [65_RONDA_V51_HISTORICO_EXCEL_PLAN_RANGOS](docs/65_RONDA_V51_HISTORICO_EXCEL_PLAN_RANGOS.md) | Ronda V51: carga del histórico del Excel CONTROL DE PRODUCCION (partes por línea, paradas, producción por persona, asistencia y movimientos) y planeamiento semanal/mensual por rango de fechas |
| [66_RONDA_V52_FACTURACION_SAP](docs/66_RONDA_V52_FACTURACION_SAP.md) | Ronda V52: facturación del mes desde SAP (facturas − notas de crédito, con y sin IGV) sin depender del maestro de clientes, en «Cómo va la empresa» y en Comercial |
| [67_RONDA_V53_COMPRAS_OV_ATENDIDAS](docs/67_RONDA_V53_COMPRAS_OV_ATENDIDAS.md) | Ronda V53: las compras por OV se actualizan solas cuando la OV ya tiene sus guías en SAP o se cerró o anuló |
| [68_RONDA_V54_OV_AL_DIA_CON_SAP](docs/68_RONDA_V54_OV_AL_DIA_CON_SAP.md) | Ronda V54: la OV toma el estado de SAP (guías, cierre, anulación), cumplimiento del cliente con SAP, motivo de bloqueo en expedientes |
| [69_RONDA_V55_OV_DEL_MES_NC_COMPRAS_SAP](docs/69_RONDA_V55_OV_DEL_MES_NC_COMPRAS_SAP.md) | Ronda V55: OV con despacho en el mes (valor de SAP), facturación neta, notas de crédito aparte y compras desde las órdenes de compra de SAP |
| [70_RONDA_V56_PREFACTURAS_Y_REGULARIZACION_SUNAT](docs/70_RONDA_V56_PREFACTURAS_Y_REGULARIZACION_SUNAT.md) | Ronda V56: pre-facturas desde las guías de SAP validadas por Facturación, regularización de facturas SUNAT y quitar ítems de la pre-guía |
| [71_RONDA_V57_FACTURA_FORMA_PAGO_STOCK_SIN_LOTE_VIGILANTE](docs/71_RONDA_V57_FACTURA_FORMA_PAGO_STOCK_SIN_LOTE_VIGILANTE.md) | Ronda V57: forma de pago, OC y varias guías en la factura; métricas de notas de crédito; stock de artículos sin lote; el vigilante detecta compras, traslados, artículos y clientes |
| [72_RONDA_V58_ENTREGADO_DEL_MES](docs/72_RONDA_V58_ENTREGADO_DEL_MES.md) | Ronda V58: lo entregado del mes (guías de SAP: completas, parciales y sin OV) valorizado con SAP, con su detalle |
| [73_RONDA_V59_ABASTECIMIENTO_QUIEBRE_E_INGRESOS_SAP](docs/73_RONDA_V59_ABASTECIMIENTO_QUIEBRE_E_INGRESOS_SAP.md) | Ronda V59: quiebre de stock con OV por fecha y OC por ingresar de SAP, origen nacional o importado, ingresos registrados en SAP; Importación ve la proyección de demanda |
| [74_RONDA_V60_PLAN_ABASTECIMIENTO_POR_GRANO](docs/74_RONDA_V60_PLAN_ABASTECIMIENTO_POR_GRANO.md) | Ronda V60: plan de abastecimiento por grano (método del Excel Maestro), proyección de Comercial tal cual, Compras sin PT/MQ (MP solo harinas y quinua) |
| [75_RONDA_V61_LISTAS_Y_TARJETAS](docs/75_RONDA_V61_LISTAS_Y_TARJETAS.md) | Ronda V61: parámetros de lista escritos a mano y tarjetas de la proyección de demanda responsivas |
| [76_RONDA_V62_SESION_SAP_Y_SWITCH_COMPANY](docs/76_RONDA_V62_SESION_SAP_Y_SWITCH_COMPANY.md) | Ronda V62: «Switch company error -5027» explicado; el vigilante reutiliza la sesión de SAP y espacia los reintentos |
| [77_RONDA_V64_MARCHA_BLANCA_COMERCIAL](docs/77_RONDA_V64_MARCHA_BLANCA_COMERCIAL.md) | Ronda V64: marcha blanca comercial: IGV por línea y totales de la OV, cerrar vs cancelar con causal, kilos reales, vendedores de SAP por usuario, OTIF único, clientes y carga de OV con plantilla |
| [78_RONDA_V65_REINTENTO_LOGIN_SAP](docs/78_RONDA_V65_REINTENTO_LOGIN_SAP.md) | Ronda V65: el ingreso a SAP reintenta el «-5027» (el segundo intento entra); el módulo no crea facturas de proveedor |
| [79_RONDA_V66_MARCHA_BLANCA_ALMACEN](docs/79_RONDA_V66_MARCHA_BLANCA_ALMACEN.md) | Ronda V66: marcha blanca de almacén: movimientos con varios productos y personas, lote adicional en el picking, traslados a SAP, pedidos de última hora, consolidado PDF, etiquetas de Calidad y rol Asistente de Almacén |
| [80_RONDA_V67_MONTACARGUISTA_Y_MANUALES_ALMACEN](docs/80_RONDA_V67_MONTACARGUISTA_Y_MANUALES_ALMACEN.md) | Ronda V67: montacarguista (varias fotos, ubicación del lote en varios lugares, aviso del dato faltante, chat con foto, usuarios duales) y manuales con capturas por rol de Almacén |
| [81_RONDA_V68_SIN_ROTACION_POR_ALMACEN](docs/81_RONDA_V68_SIN_ROTACION_POR_ALMACEN.md) | Ronda V68: el stock sin rotación muestra en qué almacén está cada producto y cuánto hay en cada uno |
| [82_RONDA_V69_DEMANDA_POR_DESPACHAR_Y_ADJUNTOS](docs/82_RONDA_V69_DEMANDA_POR_DESPACHAR_Y_ADJUNTOS.md) | Ronda V69: ítems por comprar con código, sin RE- en faltantes, avance por ejecutivo, por despachar vencido/en plazo, fecha de despacho en Estado de OV, análisis adjuntos y carga Excel de importaciones |
| [83_RONDA_V70_ALMACEN_CARGA_SEMAFORO](docs/83_RONDA_V70_ALMACEN_CARGA_SEMAFORO.md) | Ronda V70: semáforo de inventarios, rotación y stock de seguridad, lotes (cambio parcial, reglas por cliente), carga de unidades, recorrido de vehículos, OV fuera de horario y Excel de producción |
| [84_RONDA_V71_EXPEDIENTE_CARGA_RECEPCION](docs/84_RONDA_V71_EXPEDIENTE_CARGA_RECEPCION.md) | Ronda V71: guías y facturas de SAP enlazadas, visibles e imprimibles en el expediente; SKU por cliente y despacho; faltante o sobrante en la carga; recepción en el cliente con inconformidad por SKU |
| [85_RONDA_V72_REEMPAQUE_GERENCIAS_PLAN](docs/85_RONDA_V72_REEMPAQUE_GERENCIAS_PLAN.md) | Ronda V72: reempaque para líderes, supervisores, jefes y coordinadores; vista total de gerencias; el plan de producción avisa a Almacén qué entregar y cuándo; revisión del plan (capacidad, entregas no incluidas, horario extendido); tiempos por producto |
| [86_RONDA_V73_CHOFERES](docs/86_RONDA_V73_CHOFERES.md) | Ronda V73 (capacitación de choferes): Mi ruta paso a paso en el celular, checklist de carga por guía (lote/FP/FV, cantidades, mal paletizado), llegada/atención/salida, impedimento de ingreso, peaje/combustible/parqueo, correo de la cita, peso vs capacidad, demoras en clientes, cancelación tardía, checklist vehicular (conos, luces diurnas, lo nuevo en rojo) |
| [87_RONDA_V74_CALIDAD](docs/87_RONDA_V74_CALIDAD.md) | Ronda V74 (Calidad): especificaciones por producto (PDF/Excel), referencias de certificados por tipo de producto, detalle del picking en el certificado, observación de calidad en la carga (Calidad aprueba la salida), controles de Calidad en el proceso en tiempo real, etiquetas solo MP/PT con lote y vencimiento, fumigación por pasos (decide, espacio, programa mar/jue/sáb), fumigación de unidades validada, informes de recepción de compras e importaciones, todos los formatos |
| [88_RONDA_V75_GERENCIA_GENERAL](docs/88_RONDA_V75_GERENCIA_GENERAL.md) | Ronda V75 (Gerencia General): solo devoluciones generales en el inicio, resumen de Calidad y de Compras e Importaciones, OV con entrega en el mes, sugerencias de productividad por área, venta del año anterior junto al OTIF |
| [89_RONDA_V76_PRODUCCION_CALIDAD_UX](docs/89_RONDA_V76_PRODUCCION_CALIDAD_UX.md) | Ronda V76: comportamiento por grano, parte con insumo sugerido y EAN solo PT, correcciones con historial, OEE robusto, asistencia sin filas de resumen, plan con granel y rotación vs año anterior, GS1 desde la exportación de GS1, liquidaciones con SAP, certificado de harinas, referencias por grano, menú anclado, búsqueda al escribir, hora digitable, quién generó la alerta; propuesta de reingeniería (fases 1–3) |
| [90_RONDA_V77_MENU_PLEGABLE](docs/90_RONDA_V77_MENU_PLEGABLE.md) | Ronda V77: menú lateral plegable por área (título de siempre con flecha a la derecha), panel general con Inicio y Alertas siempre a la vista, «Áreas» para plegar todo y buscador del menú |
| [91_RONDA_V78_ASISTENCIA_MANTENIMIENTO](docs/91_RONDA_V78_ASISTENCIA_MANTENIMIENTO.md) | Ronda V78: el Jefe de Mantenimiento ve en Asistencia, Trabajos y Limpieza a los técnicos de mantenimiento y al personal de limpieza con usuario (con su usuario y rol) (alta automática ligada al usuario, sin duplicados; parámetro «asistencia_roles_por_area») |
| [92_RONDA_V79_SEGURIDAD_MI_RUTA_DOCUMENTOS](docs/92_RONDA_V79_SEGURIDAD_MI_RUTA_DOCUMENTOS.md) | Ronda V79: panel diario de Seguridad (contraste del checklist vehicular, unidades del día, traslados y llegadas con cantidad, estado, vehículo e incidente con foto), Mi ruta rediseñada con ruta de práctica, documentos como hoja A4 con zoom, botones de volver, lista de sugerencias dentro de los diálogos |
| [93_RONDA_V80_PROGRAMACION_RUTAS_EXCEL](docs/93_RONDA_V80_PROGRAMACION_RUTAS_EXCEL.md) | Ronda V80: el Coordinador de Distribución sube su programación de rutas en Excel (plantilla llena con las OV y la propuesta del sistema, listas de placas, choferes y auxiliares; revisión sin guardar y creación de las rutas que están bien) |
| [94_RONDA_V81_IMPORTACIONES_PRECIOS_CONTEO_UBICACIONES](docs/94_RONDA_V81_IMPORTACIONES_PRECIOS_CONTEO_UBICACIONES.md) | Ronda V81: control de costos de importación (como el Excel), precios de mercado de compras nacionales por visitas con reporte semanal, conteo físico didáctico y ajuste de inventario por validar, ubicaciones del lote (varias, con cantidad) para Almacén, Logística y Operaciones, visibles en el picking |
| [95_RONDA_V82_DESEMBALAJE](docs/95_RONDA_V82_DESEMBALAJE.md) | Ronda V82: desembalaje de PT para volver a proceso (motivo, OV, lotes de origen retenidos, decisión de Calidad, kg recuperados, merma y lote resultante con trazabilidad) |
| [96_RONDA_V83_DECISIONES_COSTOS_IMPORTACION](docs/96_RONDA_V83_DECISIONES_COSTOS_IMPORTACION.md) | Ronda V83: OTIF a la salida, precio de mercado promedio, envío de liquidaciones a SAP activo (solo base de pruebas), toneladas y kilos en costos de importación, alerta de variación de costo a Costos y Presupuestos |
| [97_RONDA_V84_ENTREGAS_A_PRODUCCION](docs/97_RONDA_V84_ENTREGAS_A_PRODUCCION.md) | Ronda V84: entregas de Almacén a Producción según el plan (recordatorio del día, registro parcial, pendiente) y si el traslado está en SAP o solo en el módulo (verificación de solo lectura) |
| [23_OBSERVACIONES_V7](docs/23_OBSERVACIONES_V7.md) | Observaciones del módulo V7: regularización, penalidades, informe de gestión comercial, catálogo, cotizaciones SAP, metas, proyección, turnos, movimientos, carga chofer→auxiliar, GEOSATELITAL |
| [01_INVENTARIO_FUENTES](docs/01_INVENTARIO_FUENTES.md) | Los 30 archivos analizados, qué contiene cada uno y cómo se usó |
| [02_ESPECIFICACION_CONSOLIDADA](docs/02_ESPECIFICACION_CONSOLIDADA.md) | Alcance consolidado, contradicciones, vacíos, dependencias, decisiones técnicas y **preguntas Q1–Q17** (Q1, Q3, Q4 resueltas) |
| [03_MATRIZ_TRAZABILIDAD](docs/03_MATRIZ_TRAZABILIDAD.md) | 184 requerimientos (IF + TO-BE + decisiones): fuente → implementación → prueba → estado |
| [04_RESULTADOS_PRUEBAS](docs/04_RESULTADOS_PRUEBAS.md) | 104 pruebas automatizadas (SQLite y PostgreSQL), recorridos en navegador y compatibilidad con los archivos reales |
| [05_ESTADO_FUNCIONALIDADES](docs/05_ESTADO_FUNCIONALIDADES.md) | Implementado, parcial, pendiente y bloqueado |
| [17_REDISENO_FRONTEND](docs/17_REDISENO_FRONTEND.md) | v0.8: rediseño integral del frontend con la identidad verde de Corporación Productiva (diagnóstico, sistema visual, navegación, responsive y verificación) |
| [18_OBSERVACIONES_DEMO_V07](docs/18_OBSERVACIONES_DEMO_V07.md) | v0.9: observaciones al demo v0.7 (formularios que no se borran, alertas con sonido y actualización inmediata, informes PDF y personalizados, regularización de OV, picking con cambio de lote, compras agrupadas con cotizaciones y GO, Calidad antes/durante/después, Seguridad, guía de remisión, manual por rol) |
| [16_OBSERVACIONES_DEMO_V06](docs/16_OBSERVACIONES_DEMO_V06.md) | v0.7: observaciones al demo v0.6 por rol (alertas como tareas, visibilidad por área, comportamiento del cliente, mercado en dos niveles, picking por persona, flota, capacidad de producción) y preguntas abiertas |
| [15_DIAGNOSTICO_ESPECIFICACION_MAESTRA](docs/15_DIAGNOSTICO_ESPECIFICACION_MAESTRA.md) | Diagnóstico de la especificación funcional maestra (14-oct): matriz, contradicciones y plan por etapas |
| [14_DECISIONES_13OCT_PARTE3_Y_OBSERVACIONES_DEMO](docs/14_DECISIONES_13OCT_PARTE3_Y_OBSERVACIONES_DEMO.md) | v0.6: formatos con logos (OV, guía, certificados PT/MP/CA), vida útil, costos y mercado, observaciones al demo v0.5 y preguntas abiertas; §5–6 decisiones del 14-oct (reserva 7 días, compras MP con GO, impacto de cotizaciones, verificado obligatorio y panel de opciones) |
| [06_MODELO_DATOS](docs/06_MODELO_DATOS.md) | Estructura de almacenamiento (generado desde el código) |
| [07_PERFILES_PERMISOS_ALERTAS](docs/07_PERFILES_PERMISOS_ALERTAS.md) | Roles, permisos, alertas, parámetros y su origen (generado desde el código) |
| [08_INSTALACION_DESPLIEGUE](docs/08_INSTALACION_DESPLIEGUE.md) | Instalación, configuración, puesta en marcha y despliegue |
| [09_SEGURIDAD_INFRAESTRUCTURA](docs/09_SEGURIDAD_INFRAESTRUCTURA.md) | Requisitos a aprobar antes del uso en la organización |
| [10_ANALISIS_TO_BE](docs/10_ANALISIS_TO_BE.md) | TO-BE L5 actividad por actividad, aplicación de Q3/Q4 y nuevas preguntas Q12–Q17 |
| [13_DECISIONES_13OCT_PARTE2](docs/13_DECISIONES_13OCT_PARTE2.md) | Decisiones del 13-oct (2.ª parte), lista de clientes con penalidades, **preguntas abiertas y lo que falta para producción** |
| [12_DECISIONES_13OCT_Y_PRODUCCION](docs/12_DECISIONES_13OCT_Y_PRODUCCION.md) | Decisiones del 13-oct, validación de las listas de precios reales y **preguntas para pasar a producción** |
| [11_DECISIONES_12OCT](docs/11_DECISIONES_12OCT.md) | Respuestas del 12-oct aplicadas (interpretación, implementación, prueba) y **preguntas pendientes detalladas** |

## Guion de demostración (≈20 minutos)

1. **Faltante y alternativas** – `coord.ventas` → *Registrar OV*: cliente "CLIENTE DEMO AUTOSERVICIOS", PT-901 × 450,
   PT-903 × 60, PT-905 × 200. El sistema reserva por FEFO solo stock apto (excluye el lote que vence antes de los 180 días
   que exige ese cliente), calcula 70 % de unidades / 33 % de líneas y muestra otros almacenes, reempaque, producción y compra.
2. **Alertas** – `gerente.general` → *Alertas* agrupadas por área y urgencia; asignar, atender, comentar y cerrar.
3. **Traslado** – `coord.logistica` solicita usar el lote del almacén 767; `jefe.logistica` autoriza en *Traslados*;
   `coord.almacen` registra salida y recepción → la OV se reevalúa sola.
4. **Despacho parcial (Q3)** – `jefe.logistica` **o** `gerente.operaciones` aprueba el parcial indicando la fecha del
   saldo → alerta a Distribución y ruta. (`coord.ventas` y `sistemas` no pueden aprobar; `gerente.general` sí, registrado
   "en nombre de".) En la OV se ven las pre-solicitudes que el sistema generó ante el faltante (Q15).
5. **Preparación** – `lider.almacen` → *Preparación*: valida (o cambia el lote de) el plan de picking y registra el
   picking por lote; alerta al 80 %. Los certificados se pre-elaboran al quedar reservada la OV y `superv.calidad` los
   aprueba en *Certificados*.
6. **Despacho TO-BE** – en la ruta: `coord.distribucion` confirma; `aux.despacho` sube la foto del vehículo; `seguridad`
   la de inicio de carga y valida carga vs guía; `aux.despacho` la de mercadería cargada y valida la carga (aviso a
   Facturación); `coord.distribucion` registra la guía (o imprime la pre-guía/folio); `facturacion` carga la factura;
   `seguridad` revisa documentos y `aux.despacho` da su visto bueno; `lider.almacen` (Líder Operativo) autoriza la salida (Q16). Si Seguridad registró una
   diferencia con la guía, la salida se bloquea hasta que `coord.logistica` o `jefe.logistica` la apruebe (Q8); `aux.despacho` registra
   llegada, entrega con foto y guía firmada (o incidencia) y retorno. La OV muestra el saldo `-S1` reprogramado.
7. **Producción** – `coord.almacen` crea y envía una solicitud preliminar de PT-903; `jefe.produccion` la valida,
   programa, inicia, termina y liquida; `coord.almacen` recibe el PT; `jefe.calidad` libera el lote.
8. **Cargas** – `coord.almacen` sube `sample_data/demo_stock_lote_con_errores.xlsx`: el sistema muestra errores,
   permite corregir/excluir y solo entonces autoriza.
9. **Gerencia** – `gerente.general` → *Inicio*: indicadores (pendientes, cobertura, OTIF en dos variantes, detenidos,
   tiempos, incidencias, merma, monto y volumen).
10. **Precios mínimos (Q11)** – `jefe.ventas` modifica un precio en *Listas de precios*; `coord.ventas` registra una OV
    con precio igual o menor al mínimo de su canal (o sin precio) → alerta y la OV queda **detenida** hasta que
    `coord.ventas` o `jefe.ventas` la confirme. Los clientes con penalidades muestran sus condiciones (lotes por SKU).
    `asist.produccion` registra partes de producción con rendimiento y desmedro.
11. **Configuración** – `sistemas`: parámetros con estado DEFINIDO/PROPUESTO/PENDIENTE/AS-IS/DEMO y su fuente,
    matriz de permisos y destinatarios de alertas.

## Decisiones que requieren su intervención

Q1–Q17 y P1–P10 resueltas. Abiertas: R1 (significado de la vida útil del cliente), R2 (RUC en la lista de clientes),
R3 (pesos de penalidad), R4 (formato del costo), R5 (fuente de precios de mercado), R6 (nueva exportación de OV), más lo
que falta para producción: `docs/13_DECISIONES_13OCT_PARTE2.md` §4-§5.

## Documentos originales

Los archivos fuente (incluido el TO-BE recibido el 11-oct-2026) no se modificaron ni se incluyen en el repositorio porque contienen datos reales de clientes,
precios, conductores y placas. Colóquelos en `documentacion_fuente/` (ignorada por git) si desea conservarlos junto al proyecto.
