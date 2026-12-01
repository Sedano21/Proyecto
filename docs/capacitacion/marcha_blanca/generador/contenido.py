"""Contenido de la guía de monitoreo de la marcha blanca (Logística y Almacén, Producción y Calidad).
Basado en los permisos y pantallas reales del sistema (V78) y en docs/47."""

# --------------------------------------------------------------------------- ritmo del día
# (hora, área, quién, qué hace, evidencia en el sistema)
RITMO = [
    ("07:00", "alm", "Supervisores de Almacén", "Cargan el stock de SAP del día, lo revisan y lo autorizan.",
     "Cargas de archivos: la carga del día está AUTORIZADA; Conciliación SAP sin diferencias nuevas."),
    ("07:15", "cal", "Calidad", "Registra la higiene del personal y de los equipos antes de producir.",
     "Formatos (higiene y todos): registros de hoy de PHS-001/002/003."),
    ("07:30", "pro", "Jefatura de Producción", "Revisa el plan del día y avisa a Almacén los materiales que debe entregar.",
     "Plan: materiales y revisión: aviso enviado; Planeamiento con el plan diario."),
    ("07:45", "alm", "Líder Operativo", "Valida la programación de picking y la asigna a una persona o a un grupo.",
     "Programación de picking: ninguna tarea del día sin asignar."),
    ("08:00", "pro", "Asistentes de Producción", "Inician el parte en cada línea (producto, insumo, lote, kg de MP).",
     "Monitoreo en tiempo real: una tarjeta EN PROCESO por línea que trabaja."),
    ("08:00", "alm", "Auxiliares y montacarguistas", "Hacen el picking (foto de inicio, formato, foto de listo) y los movimientos con foto.",
     "Picking EN PROCESO con foto; Movimientos punto a punto con foto de origen y destino."),
    ("Todo el día", "cal", "Calidad", "Controla en la línea, atiende la bandeja, libera lotes y aprueba certificados.",
     "Bandeja de Calidad vacía de lo vencido; certificados de las OV de mañana aprobados."),
    ("12:00", "alm", "Supervisores de Almacén", "Validan los pedidos grandes de última hora y los pedidos fuera de horario aprobados.",
     "Pedidos de última hora: ninguno «por validar» después de la hora de corte."),
    ("Al terminar", "pro", "Asistentes de Producción", "Finalizan y liquidan cada parte (horas, operarios, kg).",
     "Partes de producción: los de hoy en LIQUIDADO; Liquidaciones con su recepción en Almacén."),
    ("Al recibir PT", "alm", "Supervisor de Almacén 1560", "Recibe el producto liquidado y registra faltantes o sobrantes.",
     "Ingresos a almacén: el PT de hoy recibido; queda «pendiente de revisión» hasta que Calidad lo libere."),
    ("17:30", "alm", "Jefatura de Logística", "Autoriza traslados y valida conteos con diferencia; revisa el nivel de servicio.",
     "Traslados sin pendientes de autorizar; Conteos físicos validados; Nivel de servicio del día."),
    ("18:00", "mon", "Jefatura de Operaciones", "Cierre del día: alertas abiertas, conciliación con SAP y observaciones de la marcha blanca.",
     "Alertas y tareas, Conciliación SAP y Observaciones (Marcha blanca)."),
]

AREAS = {
    "alm": {"t": "Logística y Almacén", "c": "#c0892b",
            "intro": "Stock, picking, movimientos, traslados, conteos, recepción del PT de Producción y carga de unidades. "
                     "Los supervisores 1560 (producto terminado) y 1524 (granel y materia prima) son el centro del control diario."},
    "pro": {"t": "Producción", "c": "#00923f",
            "intro": "Planeamiento, partes en línea, liquidaciones y su envío a SAP, OEE, rendimiento, desmedro y asistencia. "
                     "El parte se registra en la línea, en el momento: es la base de todos los indicadores."},
    "cal": {"t": "Calidad", "c": "#b8323a",
            "intro": "Registros antes, durante y después de producir, liberación de lotes, certificados, fumigación, etiquetas "
                     "y gestión (inspecciones, quejas y no conformidades). Solo Calidad libera un lote."},
}

# --------------------------------------------------------------------------- indicadores que sigue el monitor
INDICADORES = {
    "alm": [
        ("Stock de SAP cargado y autorizado antes de las 08:00", "Cargas de archivos", "almacen_cargas_area_Almac_C3_A9n"),
        ("Picking del día asignado y con foto de inicio y de listo", "Programación de picking", "almacen_picking"),
        ("Pedidos de última hora validados u observados con motivo", "Pedidos de última hora", "almacen_pedidos_ultima_hora"),
        ("Movimientos con foto de origen y destino; tiempo de respuesta", "Tiempos de respuesta y desempeño", "seguimiento_desempeno"),
        ("Traslados autorizados y recibidos el mismo día", "Traslados", "almacen_traslados"),
        ("Conteos con diferencia validados por la Jefatura de Logística", "Conteos físicos", "almacen_conteos"),
        ("OTIF, a tiempo, completas y fill rate del mes", "Nivel de servicio", "seguimiento_servicio"),
        ("Diferencias con SAP regularizadas o explicadas", "Conciliación SAP", "conciliacion"),
    ],
    "pro": [
        ("Cada línea que trabaja tiene su parte EN PROCESO", "Monitoreo en tiempo real", "produccion_monitoreo"),
        ("Partes del día liquidados el mismo día", "Partes de producción", "produccion_partes"),
        ("Pausas registradas con su causa", "Tablero OEE", "produccion_tablero"),
        ("Rendimiento y desmedro dentro de lo esperado por grano", "Comportamiento por grano", "produccion_analisis_granos"),
        ("Plan frente a lo producido (día, semana y mes)", "Control de producción", "produccion_control"),
        ("Materiales avisados a Almacén un día antes", "Plan: materiales y revisión", "produccion_plan_materiales"),
        ("Asistencia del personal registrada cada día", "Asistencia", "produccion_asistencia"),
        ("Balance de peso de las OF de SAP que no cuadran", "Balance de peso de OF", "produccion_balance_of"),
    ],
    "cal": [
        ("Higiene del personal y de los equipos registrada antes de producir", "Formatos (higiene y todos)", "calidad_formatos"),
        ("Bandeja de Calidad sin pendientes vencidos", "Bandeja de Calidad", "calidad_bandeja"),
        ("Lotes producidos liberados (o bloqueados con motivo)", "Liberación y registros", "calidad"),
        ("Certificados de las OV de mañana aprobados antes de la carga", "Certificados", "calidad_certificados"),
        ("Observaciones en la línea atendidas y cerradas con motivo", "En la línea y merma", "calidad_linea"),
        ("Solicitudes de fumigación decididas y programadas", "Solicitudes de fumigación", "calidad_fumigacion_solicitudes"),
        ("Producto fumigado sin pasar de 20 días en almacén", "Producto fumigado almacenado", "calidad_fumigados"),
        ("Informes de recepción de compras e importaciones subidos", "Informes de recepción", "calidad_informes_recepcion"),
    ],
}

# --------------------------------------------------------------------------- roles
# usuario demo, área, nombre, qué hace, cada día (lista), qué revisar el monitor (lista), no hace, pantallas destacadas
ROLES = [
    {"u": "jefe.logistica", "a": "alm", "n": "Jefatura de Logística",
     "que": "Dirige Almacén y Distribución. Autoriza los traslados, aprueba los despachos parciales, decide la alternativa "
            "ante un faltante y es quien valida los conteos físicos con diferencia. Ve la asistencia de Logística, Almacén y Distribución.",
     "dia": ["Atender primero las alertas en rojo de Inicio.", "Autorizar los traslados solicitados.",
             "Validar los conteos con diferencia.", "Revisar el semáforo de inventarios y el nivel de servicio."],
     "revisar": ["Traslados sin autorizar de un día para otro.", "Conteos cerrados sin validar.",
                 "Alertas ALTA de Almacén abiertas más de un día."],
     "no": "No hace el picking ni los movimientos: los asigna o los solicita.",
     "pant": ["almacen_traslados", "almacen_conteos", "almacen_semaforo", "seguimiento_servicio"]},
    {"u": "coord.logistica", "a": "alm", "n": "Coordinación de Logística",
     "que": "Maneja todos los almacenes salvo los de Producción. Carga el stock, asigna picking, recibe el PT de Producción y "
            "autoriza traslados junto con la Jefatura.",
     "dia": ["Revisar la carga de stock del día.", "Autorizar o coordinar traslados.", "Revisar el consolidado del picking."],
     "revisar": ["Traslados autorizados sin salida registrada.", "PT liquidado sin recibir en Almacén."],
     "no": "No valida los conteos físicos (lo hace la Jefatura de Logística).",
     "pant": ["almacen_consolidado", "almacen_ingresos", "almacen_traslados"]},
    {"u": "coord.almacen", "a": "alm", "n": "Supervisor de Almacén 1560 (producto terminado)",
     "que": "Responsable del almacén de producto terminado. Carga el stock de SAP, asigna el picking, valida los pedidos de "
            "última hora, registra la salida y la recepción de traslados, recibe el PT liquidado, abre los conteos y atiende "
            "la carga de las unidades.",
     "dia": ["07:00 cargar el stock de SAP, revisar errores y autorizar.", "Validar la programación de picking del día.",
             "Validar u observar los pedidos grandes de última hora.", "Recibir el PT liquidado con sus diferencias.",
             "Atender la carga de unidades con foto del antes y del después."],
     "revisar": ["Carga de stock autorizada antes de las 08:00.", "Pickings sin asignar o sin foto de listo.",
                 "PT liquidado sin recepción.", "Unidades listas sin carga asignada."],
     "no": "No autoriza traslados ni valida conteos (Jefatura o Coordinación de Logística).",
     "pant": ["almacen_cargas_area_Almac_C3_A9n", "almacen_picking", "almacen_pedidos_ultima_hora", "almacen_ingresos", "almacen_carga"]},
    {"u": "coord.almacen.mp", "a": "alm", "n": "Supervisor de Almacén 1524 (granel y materia prima)",
     "que": "Lo mismo que el Supervisor 1560, para el granel y la materia prima. Además entrega a Producción los materiales "
            "del plan (un día antes de producir) y atiende la carga de unidades de granel y MP.",
     "dia": ["Cargar y autorizar el stock de SAP.", "Revisar «Materiales para Producción» y preparar lo de mañana.",
             "Atender movimientos de MP hacia las líneas."],
     "revisar": ["Materiales del plan sin entregar.", "Movimientos de MP a línea con demora."],
     "no": "No autoriza traslados ni valida conteos.",
     "pant": ["produccion_plan_materiales", "suministro_movimientos", "almacen_stock"]},
    {"u": "superv.almacen", "a": "alm", "n": "Supervisión de Almacén (por almacén)",
     "que": "Supervisa uno o varios almacenes asignados (por ejemplo, externos). Ve y gestiona solo los de su alcance: stock, "
            "picking, conteos y movimientos.",
     "dia": ["Revisar el stock y el picking de sus almacenes.", "Registrar los conteos que le toquen."],
     "revisar": ["Conteos abiertos sin cerrar en sus almacenes."],
     "no": "No ve ni registra almacenes fuera de su alcance.",
     "pant": ["almacen_stock", "almacen_conteos"]},
    {"u": "lider.almacen", "a": "alm", "n": "Líder Operativo de Almacén",
     "que": "Organiza el trabajo del turno. Valida la planificación de cada picking y lo asigna a una persona o a un grupo, "
            "valida los pedidos de última hora, solicita movimientos y da el visto bueno de salida.",
     "dia": ["Revisar la Programación de picking y validar la planificación.", "Asignar cada picking (persona o grupo).",
             "Solicitar los movimientos al montacarguista.", "Dar el visto bueno de salida de la carga."],
     "revisar": ["Pickings «por validar planificación».", "Movimientos solicitados sin iniciar."],
     "no": "No carga el stock de SAP ni autoriza traslados.",
     "pant": ["almacen_picking", "det_picking_tarea", "suministro_movimientos"]},
    {"u": "asist.almacen", "a": "alm", "n": "Asistente de Almacén",
     "que": "Apoya al Líder y al Supervisor: asigna y valida picking, valida pedidos de última hora, solicita movimientos y "
            "registra conteos.",
     "dia": ["Apoyar la asignación del picking.", "Validar pedidos de última hora cuando el Líder no está."],
     "revisar": ["Pedidos de última hora pendientes de validar."],
     "no": "No carga stock ni valida conteos.",
     "pant": ["almacen_pedidos_ultima_hora", "almacen_picking"]},
    {"u": "aux.almacen", "a": "alm", "n": "Auxiliar de Almacén",
     "que": "Ejecuta el picking que le asignan desde el celular: inicia con foto, registra lo despachado en el formato (el "
            "lote viene reservado) y termina con la foto de la mercadería lista. Si pica otro lote, lo cambia con motivo.",
     "dia": ["Abrir su picking en Programación de picking.", "Iniciar con foto, registrar cada línea y marcar listo con foto.",
             "Pegar las etiquetas que indica Calidad.", "Recibir traslados cuando se lo piden."],
     "revisar": ["Pickings iniciados y no terminados.", "Cambios de lote sin motivo claro."],
     "no": "No asigna picking ni cambia las cantidades solicitadas ni las fechas.",
     "pant": ["det_picking_tarea", "almacen_picking"]},
    {"u": "montacarguista", "a": "alm", "n": "Montacarguista",
     "que": "Atiende los movimientos punto a punto: inicia con una foto del origen y termina con una foto del destino. La "
            "hora de inicio y de fin las toma el sistema de esas fotos. También puede solicitar movimientos.",
     "dia": ["Revisar los movimientos asignados al iniciar el turno.", "Iniciar y terminar cada movimiento con su foto."],
     "revisar": ["Movimientos asignados sin iniciar.", "Movimientos sin foto de destino."],
     "no": "No asigna picking ni recibe traslados.",
     "pant": ["suministro_movimientos"]},
    {"u": "jefe.produccion", "a": "pro", "n": "Jefatura de Producción",
     "que": "Valida y programa las solicitudes de producción, arma el planeamiento (diario, semanal y mensual) y avisa a "
            "Almacén los materiales. Revisa partes, OEE, control de producción y liquidaciones, y configura la producción. "
            "Registra la asistencia de su personal.",
     "dia": ["Revisar el plan del día y «Avisar a Almacén y a Producción» los materiales.",
             "Validar y programar las solicitudes nuevas.", "Revisar el monitoreo y el tablero OEE.",
             "Revisar las liquidaciones y el balance de peso de las OF."],
     "revisar": ["Líneas trabajando sin parte.", "Partes del día sin liquidar.", "OF de SAP que no cuadran."],
     "no": "No libera lotes: lo hace Calidad.",
     "pant": ["produccion_plan", "produccion_plan_materiales", "produccion_tablero", "produccion_control", "det_parte_liquidado"]},
    {"u": "asist.produccion2", "a": "pro", "n": "Asistente de Producción",
     "que": "Registra el parte en la línea: lo inicia (línea, producto, insumo sugerido por la receta, lote, kg de MP; EAN "
            "solo si es PT), registra pausas con su causa y el avance por pallet, lo finaliza y lo liquida. Corrige con "
            "motivo (queda en el historial). Registra la asistencia si se lo designan y solicita movimientos.",
     "dia": ["Iniciar el parte al arrancar cada producción.", "Registrar cada pausa con su causa.",
             "Finalizar y liquidar al terminar.", "Registrar la asistencia del día (si está designado)."],
     "revisar": ["Partes PAUSADOS por mucho tiempo.", "Partes con correcciones frecuentes.", "Liquidación sin horas ni operarios."],
     "no": "No programa, no valida el plan ni configura (el Asistente designado por el Jefe sí puede hacerlo).",
     "pant": ["produccion_partes", "det_parte_en_proceso", "produccion_monitoreo", "produccion_liquidaciones"]},
    {"u": "jefe.calidad", "a": "cal", "n": "Jefatura de Calidad",
     "que": "Libera o bloquea lotes, revisa y aprueba certificados, decide las fumigaciones, mantiene especificaciones, "
            "referencias de certificados, etiquetas y formatos, y lleva la gestión (inspecciones, visitas, quejas y no conformidades).",
     "dia": ["Revisar la Bandeja de Calidad.", "Liberar los lotes producidos o bloquearlos con motivo.",
             "Aprobar los certificados de los despachos de mañana.", "Decidir las solicitudes de fumigación."],
     "revisar": ["Lotes producidos sin liberar.", "Certificados en borrador con despacho próximo.", "Fumigados con más de 15 días."],
     "no": "—",
     "pant": ["calidad_bandeja", "calidad", "calidad_certificados", "det_certificado", "calidad_fumigacion_solicitudes"]},
    {"u": "superv.calidad", "a": "cal", "n": "Supervisor de Calidad",
     "que": "Lo mismo que la Jefatura en la operación diaria: libera lotes, revisa, corrige y aprueba certificados, aprueba "
            "fumigaciones y registra los controles. No configura los formatos.",
     "dia": ["Controlar en la línea y validar la merma.", "Aprobar certificados («Guardar avance» y «Confirmar y aprobar»).",
             "Atender las observaciones en la línea."],
     "revisar": ["Observaciones en la línea abiertas.", "Certificados pendientes."],
     "no": "No configura los formatos de Calidad.",
     "pant": ["calidad_linea", "calidad_certificados", "calidad_formatos"]},
    {"u": "asist.calidad", "a": "cal", "n": "Asistente de Calidad",
     "que": "Registra los formatos (higiene del personal y de los equipos, controles en proceso, ingreso de lotes), las "
            "observaciones en la línea y las etiquetas para el despacho. Puede bloquear un parte con motivo.",
     "dia": ["Registrar la higiene antes de producir.", "Hacer los controles en proceso.", "Registrar las etiquetas de despacho."],
     "revisar": ["Formatos del día sin registrar.", "Etiquetas faltantes en productos con marca de terceros."],
     "no": "No libera lotes ni aprueba certificados (Supervisor o Jefatura).",
     "pant": ["calidad_formatos", "calidad_etiquetas", "calidad_linea"]},
]

MONITOR = {"u": "jefe.operaciones", "n": "Jefatura de Operaciones (monitoreo general)",
           "que": "Ve todas las áreas. En la marcha blanca revisa cada día las alertas abiertas, la conciliación con SAP y las "
                  "observaciones; aprueba los pedidos fuera de horario y los despachos parciales, valida conteos y registra los "
                  "ingresos de mercadería a SAP cuando una guía de SUNAT no pasa.",
           "pant": ["conciliacion", "alertas", "almacen_fuera_horario", "seguimiento_desempeno_personas"]}

# --------------------------------------------------------------------------- pantallas: descripción propia (si no, el texto del sistema)
DESC = {
    "inicio": "Tareas designadas a la persona y alertas abiertas de su área. Es lo primero que se atiende cada día.",
    "suministro_movimientos": "Mover carga de un punto a otro (ahora o programado). Quien ejecuta inicia con foto del origen y termina con foto del destino; la hora sale de las fotos.",
    "suministro_demanda": "Proyección de demanda de Comercial por producto, para preparar el stock.",
    "produccion_partes": "Programación y partes registrados por línea, con rendimiento, desmedro y OEE de cada uno. Desde aquí se inicia un «Nuevo parte».",
    "produccion_control": "Cuadro CONTROL DE PRODUCCIÓN: lo planificado frente a lo producido por día, semana o mes. Se exporta a Excel o PDF.",
    "produccion_monitoreo": "Partes en curso y del día, con rendimiento parcial y tiempo transcurrido. Se actualiza cada minuto.",
    "produccion_tablero": "OEE por línea (disponibilidad, rendimiento y calidad), pausas por causa y recomendaciones.",
    "produccion_plan": "Plan diario, semanal y mensual por línea frente a su capacidad; registro manual o desde el Excel de Producción.",
    "calidad": "Liberación y registros de Calidad: lotes por liberar u observados, registros antes, durante y después de producir y fumigaciones.",
    "calidad_registro_nuevo_LOTE_PRODUCIDO": "Formato «Durante la producción: ingreso de nuevo lote»: lote, fechas y control del producto que entra a almacén.",
    "distribucion_incidencias": "Incidencias de la entrega (rechazos, faltantes, daños) con su flujo de atención.",
    "distribucion_rastreo": "Panel de GEOSATELITAL con la posición de las unidades.",
    "mantenimiento_tab_flota": "Plan preventivo de la flota por kilometraje o fecha.",
    "mantenimiento_tab_correctivo": "Averías reportadas de las unidades (correctivo).",
    "mantenimiento_tab_saneamiento": "Limpieza, desinfección y fumigación de zonas.",
    "mantenimiento_tab_unidades": "Fumigación de unidades de transporte, validada por Calidad.",
    "informes": "Informes de su área (PDF y Excel) y el informe personalizado con plantillas.",
    "almacen_reempaques": "Solicitudes de reempaque (origen y destino), su evaluación por Calidad y el informe con tasas.",
    "det_picking_tarea": "Una tarea de picking: 1) iniciar con foto, 2) registrar en el formato (lote reservado 🔒, despachado y bultos; «Cambiar lote» con motivo) y 3) marcar listo con foto. Muestra las etiquetas que pide Calidad.",
    "det_parte_en_proceso": "Un parte EN PROCESO: datos de inicio, pausas con causa, avance por pallet, correcciones con motivo y «Finalizar».",
    "det_parte_liquidado": "Un parte liquidado: kg, horas, operarios, rendimiento, desmedro, OEE y el historial de correcciones.",
    "det_certificado": "Precertificado generado por el sistema con los datos del lote y del pedido: Calidad revisa, corrige, «Guardar avance» y «Confirmar y aprobar».",
    "operacion_tickets_destino": "Tickets de averías y solicitudes reportados con «Reportar avería».",
}
TITULO = {"det_picking_tarea": "Detalle: tarea de picking", "det_parte_en_proceso": "Detalle: parte en proceso",
          "det_parte_liquidado": "Detalle: parte liquidado", "det_certificado": "Detalle: certificado de calidad"}
# qué revisar en la pantalla durante la marcha blanca
REVISAR = {
    "almacen_cargas_area_Almac_C3_A9n": "La carga del día está autorizada y las filas con error se corrigieron o excluyeron con motivo.",
    "almacen_picking": "Ninguna tarea del día sin asignar; las del día anterior, terminadas.",
    "det_picking_tarea": "Foto de inicio y de listo presentes; cambios de lote con motivo.",
    "almacen_pedidos_ultima_hora": "Nada «por validar» después del corte; cada observación con su motivo.",
    "suministro_movimientos": "Ningún movimiento SOLICITADO por más de una hora; todos con foto de destino.",
    "almacen_traslados": "Autorizados el mismo día; recepción registrada al llegar.",
    "almacen_conteos": "Conteos cerrados y validados; diferencias explicadas.",
    "almacen_ingresos": "PT liquidado recibido el mismo día; faltantes o sobrantes registrados.",
    "almacen_carga": "Fotos del antes y del después en cada unidad; firmas de salida completas.",
    "seguimiento_servicio": "Tendencia del OTIF y del fill rate frente a la semana anterior.",
    "seguimiento_desempeno": "Tiempo de respuesta de movimientos y traslados por área.",
    "almacen_stock": "Reservas coherentes con las OV; lotes por vencer.",
    "almacen_semaforo": "Productos en rojo (se quedan sin stock) y su llegada prevista.",
    "produccion_plan_materiales": "Aviso a Almacén enviado un día antes de producir.",
    "produccion_monitoreo": "Una tarjeta por línea que trabaja; ninguna PAUSADA mucho tiempo.",
    "produccion_partes": "Partes de ayer en LIQUIDADO; ninguno PENDIENTE de días anteriores.",
    "det_parte_en_proceso": "Pausas con causa; correcciones con motivo.",
    "produccion_liquidaciones": "Cada liquidación con su recepción en Almacén y, si corresponde, enviada a SAP.",
    "produccion_tablero": "OEE por línea y pausas sin causa.",
    "produccion_control": "Plan frente a lo real del día y del mes.",
    "produccion_asistencia": "Asistencia del día registrada para todos.",
    "produccion_balance_of": "Pestaña «No cuadran» vacía o explicada.",
    "produccion_analisis_granos": "Granos con rendimiento en caída o desmedro alto (hipótesis por verificar).",
    "calidad_formatos": "Formatos del día registrados (higiene, controles en proceso).",
    "calidad_bandeja": "Sin pendientes vencidos (devoluciones, reempaques, revisiones, lotes bloqueados).",
    "calidad": "Lotes producidos liberados o bloqueados con motivo.",
    "calidad_certificados": "Certificados aprobados antes de la carga de la OV.",
    "det_certificado": "Datos del lote y especificaciones correctos antes de aprobar.",
    "calidad_linea": "Observaciones cerradas con motivo; merma validada.",
    "calidad_fumigacion_solicitudes": "Solicitudes decididas y programadas (mar, jue, sáb).",
    "calidad_fumigados": "Ningún lote fumigado con más de 20 días.",
    "calidad_informes_recepcion": "Informe subido para cada compra e importación recibida.",
    "calidad_etiquetas": "Etiqueta registrada para los productos con marca de terceros.",
    "conciliacion": "Diferencias con SAP regularizadas o con observación levantada.",
    "alertas": "Alertas ALTA abiertas más de un día, por área.",
}
