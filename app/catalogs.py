"""Catálogos iniciales derivados de la documentación fuente.

Convenciones de origen (IF = Informe Funcional, v1.0, 9-oct-2026):
- DEFINIDO: regla expresamente indicada en la documentación.
- PROPUESTO: organización derivada (p.ej. del alcance por área, IF §3) que requiere validación.
- PENDIENTE: valor/decisión que la documentación declara pendiente; se deja configurable y vacío o inactivo.
- proceso actual: valor observado en archivos operativos actuales (Excel/PDF/diagrama); no es regla aprobada.
- DEMO: valor colocado solo para demostrar el prototipo; debe reemplazarse.
"""

IF = "Informe Funcional"
TOBE = "Diagrama de procesos COPROD-ONE (L5)"
Q3 = "Decisión del usuario Q3 (11 y 12-oct-2026)"
Q4 = "Decisión del usuario Q4 (11-oct-2026)"
R12 = "Decisión del usuario (12-oct-2026)"
R13 = "Decisión del usuario (13-oct-2026)"
R14 = "Decisión del usuario (13-oct-2026, segunda parte)"
O6 = "Observaciones al demo v0.6 (14-oct-2026)"
CANAL_GRANEL = "MAYORISTA GRANEL"
VIRTUALES = ["ALM-002", "ALM-004", "ALM-005", "ALM-006", "ALM-007", "ALM-012", "EXT-007", "EXT-013", "PRO-*"]

# ---------------------------------------------------------------------------
# Roles (IF §15)
# ---------------------------------------------------------------------------
ROLES = [
    # code, nombre, area, fuente, observacion
    ("GERENCIA_GENERAL", "Gerencia General", "Gerencia", f"{IF} §3, §14, §15", "Acceso completo; puede aprobar en nombre de otros roles (Q4)."),
    ("GERENCIA_OPERACIONES", "Gerencia de Operaciones", "Gerencia", f"{IF} §3, §15", "Vista y autorizaciones de su ámbito."),
    ("SISTEMAS", "Sistemas", "Sistemas", f"{IF} §3, §15, §16", "Acceso completo sin aprobar en nombre de otros roles (Q4)."),
    ("GERENTE_COMERCIAL", "Gerente Comercial", "Comercial", f"{IF} §15", ""),
    ("JEFE_VENTAS", "Jefe Comercial (Jefe de Ventas)", "Comercial", f"{IF} §5, §15; {R13}",
     "Único rol que modifica las listas de precios (Q11)."),
    ("COORD_VENTAS", "Coordinador de Ventas", "Comercial", f"{IF} §5, §15", ""),
    ("ASIST_VENTAS", "Asistente de Ventas", "Comercial", f"{IF} §5, §15", "Modifica OV solo con autorización."),
    ("EJECUTIVO_VENTAS", "Ejecutivo de Ventas (vendedor por canal)", "Comercial", f"{IF} §5, §15", "Vendedor responsable de la OV."),
    ("COORD_ALMACEN", "Coordinación de Almacén 1560 (producto terminado)", "Almacén", f"{IF} §6, §15; decisión Q17 (12-oct-2026)",
     "Maneja el almacén 1560 (ALM-001) y el tránsito de Producción ALM-003."),
    ("COORD_ALMACEN_MP", "Coordinación de Almacén 1524 (materia prima, granel e insumos)", "Almacén",
     f"{TOBE} (dos coordinadores); decisión Q17 (12-oct-2026)", "Maneja el almacén 1524 (EXT-002)."),
    ("SUPERV_ALMACEN", "Supervisión de Almacén (por almacén)", "Almacén", f"{IF} §15", ""),
    ("LIDER_ALMACEN", "Líder Operativo de Almacén", "Almacén", f"{IF} §15; diagrama de proceso actual L5", "Autoriza la salida del camión (Q16)."),
    ("AUX_ALMACEN", "Auxiliar / Asistente de Almacén", "Almacén", f"{IF} §6.2, §15", ""),
    ("MONTACARGUISTA", "Montacarguista", "Almacén", f"{IF} §8.3, §15", ""),
    ("COORD_DISTRIBUCION", "Coordinador de Distribución", "Distribución", f"{IF} §12, §15", ""),
    ("ASIST_DISTRIBUCION", "Asistente de Distribución", "Distribución", f"{IF} §15", ""),
    ("CONDUCTOR", "Conductor", "Distribución", f"{IF} §15", ""),
    ("AUX_DESPACHO", "Auxiliar de Despacho", "Distribución", f"{IF} §12.3, §15", ""),
    ("JEFE_LOGISTICA", "Jefatura de Logística", "Logística", f"{IF} §6.2, §13, §15", ""),
    ("COORD_LOGISTICA", "Coordinación de Logística", "Logística", f"{IF} §15", ""),
    ("JEFE_PRODUCCION", "Jefatura de Producción", "Producción", f"{IF} §8, §15", ""),
    ("ASIST_PRODUCCION", "Asistente de Producción", "Producción", f"{IF} §15; {R14}", "Hoy son dos asistentes; no existe Coordinación de Producción."),
    ("JEFE_CALIDAD", "Jefatura de Calidad", "Calidad", f"{IF} §9, §15", ""),
    ("SUPERV_CALIDAD", "Supervisor de Calidad", "Calidad", f"{IF} §9.3, §15", ""),
    ("ASIST_CALIDAD", "Asistente de Calidad", "Calidad", f"{IF} §9.3, §15", ""),
    ("COMPRAS", "Coordinador de Compras", "Compras", f"{IF} §10, §15", ""),
    ("IMPORTACIONES", "Coordinador de Importación", "Importaciones", f"{IF} §11, §15; {R13} Q10", "Responsable de las fases de importación."),
    ("SEGURIDAD", "Seguridad", "Seguridad", f"{IF} §12.2, §13, §15", ""),
    ("FACTURACION", "Facturación", "Facturación", "Diagrama de procesos COPROD-ONE (carril Facturación)", "Evalúa el pedido validado y carga la factura."),
]

# ---------------------------------------------------------------------------
# Permisos (separación consulta/edición/aprobación/administración, IF §19)
# ---------------------------------------------------------------------------
PERMISSIONS = [
    ("dashboard.ver", "Ver tablero de indicadores", "Gerencial", "consulta"),
    ("ov.ver", "Consultar órdenes de venta", "Comercial", "consulta"),
    ("ov.crear", "Registrar OV", "Comercial", "edicion"),
    ("ov.modificar", "Modificar OV directamente (solo Ejecutivo de cuenta, Coordinador y Jefe Comercial)", "Comercial", "exclusivo"),
    ("ov.solicitar_modificacion", "Solicitar modificación de OV (requiere autorización)", "Comercial", "edicion"),
    ("ov.autorizar_modificacion", "Autorizar modificación de OV solicitada por Asistente", "Comercial", "aprobacion"),
    ("ov.cancelar", "Cancelar OV", "Comercial", "aprobacion"),
    ("ov.renegociar", "Registrar renegociación de fecha / cambio de producto", "Comercial", "edicion"),
    ("ov.aprobar_parcial", "Aprobar despacho parcial", "Logística", "aprobacion"),
    ("ov.decidir_alternativa", "Decidir uso de stock de otros almacenes", "Logística", "aprobacion"),
    ("ov.importar", "Importar OV desde exportación SAP", "Comercial", "edicion"),
    ("precios.ver", "Consultar listas de precios", "Comercial", "consulta"),
    ("precios.editar", "Cargar y modificar listas de precios mínimos y su vigencia (solo Jefe Comercial)", "Comercial", "exclusivo"),
    ("costos.ver", "Ver costos de la empresa y el análisis costo vs mercado", "Comercial", "exclusivo"),
    ("costos.cargar", "Cargar costos y precios de mercado", "Comercial", "exclusivo"),
    ("ov.aprobar_precio", "Liberar una OV retenida por precio en el límite o bajo el mínimo", "Comercial", "exclusivo"),
    ("clientes.canal", "Asignar canal de precios y cargar condiciones de clientes (penalidades, lotes)", "Comercial", "exclusivo"),
    ("stock.ver", "Consultar stock y reservas", "Almacén", "consulta"),
    ("stock.cargar", "Cargar archivos de stock/movimientos (validación previa)", "Almacén", "edicion"),
    ("stock.autorizar_carga", "Autorizar/confirmar carga de stock", "Almacén", "aprobacion"),
    ("stock.cambiar_estado", "Cambiar estado de stock (dañado, no utilizable, etc.)", "Almacén", "edicion"),
    ("stock.conteo", "Registrar conteos físicos", "Almacén", "edicion"),
    ("preparacion.registrar", "Registrar preparación/picking", "Almacén", "edicion"),
    ("traslados.ver", "Consultar traslados", "Logística", "consulta"),
    ("traslado.solicitar", "Solicitar traslado", "Logística", "edicion"),
    ("traslado.autorizar", "Autorizar traslado", "Logística", "aprobacion"),
    ("traslado.salida", "Registrar salida de traslado", "Almacén", "edicion"),
    ("traslado.recibir", "Confirmar recepción de traslado en destino", "Almacén", "edicion"),
    ("reempaque.ver", "Consultar reempaques", "Calidad", "consulta"),
    ("reempaque.solicitar", "Solicitar reempaque y aprobar/enviar la pre-solicitud a Calidad", "Almacén", "aprobacion"),
    ("reempaque.evaluar", "Evaluar y aprobar/desaprobar reempaque", "Calidad", "aprobacion"),
    ("reempaque.ejecutar", "Ejecutar y registrar reempaque", "Producción", "edicion"),
    ("produccion.ver", "Consultar producción", "Producción", "consulta"),
    ("produccion.bom_cargar", "Cargar lista de materiales (Excel)", "Producción", "edicion"),
    ("produccion.solicitud", "Crear/revisar/enviar solicitud preliminar de producción", "Almacén", "edicion"),
    ("produccion.validar", "Validar solicitud (lista, disponibilidad real, capacidad, plazo)", "Producción", "aprobacion"),
    ("produccion.programar", "Programar producción", "Producción", "edicion"),
    ("produccion.registrar", "Registrar inicio/fin de producción", "Producción", "edicion"),
    ("produccion.liquidar", "Registrar/cargar liquidación", "Producción", "edicion"),
    ("produccion.recibir_pt", "Validar recepción de PT y diferencias", "Almacén", "edicion"),
    ("calidad.ver", "Consultar registros de Calidad", "Calidad", "consulta"),
    ("calidad.registrar", "Registrar datos de Calidad (formatos)", "Calidad", "edicion"),
    ("calidad.liberar", "Liberar producto / cambiar estado por Calidad", "Calidad", "aprobacion"),
    ("calidad.certificado_revisar", "Revisar, corregir y aprobar certificados", "Calidad", "aprobacion"),
    ("calidad.evaluar_muestra", "Evaluar muestras de compras/importaciones", "Calidad", "aprobacion"),
    ("compras.ver", "Consultar compras", "Compras", "consulta"),
    ("compras.solicitar", "Originar solicitud de compra", "Almacén", "edicion"),
    ("compras.aprobar_solicitud", "Aprobar la solicitud de compra antes de pasar a Compras", "Logística", "aprobacion"),
    ("compras.gestionar", "Cotizar, generar orden y actualizar fechas", "Compras", "edicion"),
    ("compras.aprobar_mayor_volumen", "Aprobar compra de mayor volumen", "Gerencia", "aprobacion"),
    ("compras.recibir", "Registrar recepción de compra", "Almacén", "edicion"),
    ("compras.autorizar_bajo_observacion", "Autorizar recepción bajo observaciones", "Gerencia", "aprobacion"),
    ("importaciones.ver", "Consultar importaciones", "Importaciones", "consulta"),
    ("importaciones.gestionar", "Registrar importaciones, fases y fechas", "Importaciones", "edicion"),
    ("importaciones.recibir", "Registrar recepción de importación", "Almacén", "edicion"),
    ("distribucion.ver", "Consultar distribución", "Distribución", "consulta"),
    ("distribucion.programar", "Generar/ajustar programación de rutas", "Distribución", "edicion"),
    ("distribucion.flota", "Mantener flota y conductores", "Distribución", "edicion"),
    ("distribucion.validar_externo", "Validar el transporte externo asignado a una ruta", "Distribución", "aprobacion"),
    ("distribucion.confirmar_salida", "Autorizar y confirmar la salida del camión", "Almacén", "aprobacion"),
    ("distribucion.visto_bueno_salida", "Dar visto bueno a la salida del camión (Auxiliar de Despacho)", "Distribución", "aprobacion"),
    ("distribucion.aprobar_salida_discrepancia", "Aprobar la salida con discrepancia de guía mientras se resuelve", "Logística", "aprobacion"),
    ("distribucion.seguridad", "Control de Seguridad: ingreso, inspección, carga vs guía y revisión de documentos", "Seguridad", "edicion"),
    ("distribucion.entrega", "Registrar avance y entrega con evidencia", "Distribución", "edicion"),
    ("distribucion.incidencia", "Registrar incidencias", "Distribución", "edicion"),
    ("distribucion.documentos", "Generar/cargar guía y emitir folio de documentos", "Distribución", "edicion"),
    ("distribucion.carga", "Registrar fotos y validación de la carga (auxiliar y chofer)", "Distribución", "edicion"),
    ("facturacion.cargar", "Evaluar pedido validado y cargar factura", "Facturación", "edicion"),
    ("alertas.ver", "Ver alertas propias/del rol", "Alertas", "consulta"),
    ("alertas.gestionar", "Asignar, atender, comentar y cerrar alertas", "Alertas", "edicion"),
    ("alertas.ver_todas", "Ver alertas de todas las áreas", "Alertas", "consulta"),
    ("alertas.configurar", "Configurar destinatarios/canales/urgencia de alertas", "Alertas", "administracion"),
    ("config.ver", "Consultar configuración", "Configuración", "consulta"),
    ("config.editar", "Editar configuración y catálogos (solo Sistemas)", "Configuración", "exclusivo"),
    ("usuarios.administrar", "Administrar usuarios y matriz de permisos", "Configuración", "administracion"),
    ("auditoria.ver", "Consultar bitácora de auditoría (solo Sistemas)", "Configuración", "exclusivo"),
    # Observaciones al demo v0.6: visibilidad por área
    ("dashboard.precios", "Tablero: montos de OV y OV con precio en el límite o bajo el mínimo", "Gerencial", "consulta"),
    ("dashboard.operaciones", "Tablero: tiempos de preparación y salida, compras/producción pendientes, diferencias de inventario", "Gerencial", "consulta"),
    ("dashboard.merma", "Tablero: merma prevista vs real", "Gerencial", "consulta"),
    ("informes.comercial", "Informe Comercial (ventas, comportamiento de clientes, penalidades)", "Informes", "consulta"),
    ("informes.reempaque", "Informe de Reempaque (cómo se atendieron las solicitudes)", "Informes", "consulta"),
    ("informes.produccion", "Informe de Producción (capacidad, programado vs real, solicitudes)", "Informes", "consulta"),
    ("informes.distribucion", "Informe de Distribución (a tiempo, desviación, costos de transporte y estiba)", "Informes", "consulta"),
    ("informes.almacen", "Informe de movimiento de stock del almacén (picos, bajas, demoras, stock de reserva)", "Informes", "consulta"),
    ("ov.opciones", "Ver las opciones evaluadas por el sistema para una OV y aprobar/derivar sus pre-solicitudes", "Almacén", "consulta"),
    ("clientes.ver", "Consultar fichas de clientes", "Comercial", "consulta"),
    ("clientes.editar", "Modificar o completar fichas de clientes (solo Comercial)", "Comercial", "exclusivo"),
    ("produccion.bom_aprobar", "Revisar y aprobar/modificar la lista de materiales usada para producir", "Producción", "aprobacion"),
    ("flota.ver", "Consultar seguimiento de flota (SOAT, impuestos, multas, combustible, mantenimiento)", "Distribución", "consulta"),
    ("tareas.ejecutar", "Registrar inicio y fin de tareas operativas con foto (picking, traslado interno)", "Almacén", "edicion"),
    ("picking.asignar", "Asignar el picking preprogramado a auxiliares o grupos", "Almacén", "edicion"),
    ("export.datos", "Exportar registros", "General", "consulta"),
]
ALL_PERMS = [p[0] for p in PERMISSIONS]

_VIEW_OPS = ["dashboard.ver", "ov.ver", "stock.ver", "traslados.ver", "reempaque.ver", "produccion.ver",
             "calidad.ver", "compras.ver", "importaciones.ver", "distribucion.ver", "alertas.ver",
             "alertas.gestionar", "export.datos"]

# role -> list of (perm, origen, fuente)
def _d(perms, fuente):
    return [(p, "DEFINIDO", fuente) for p in perms]


def _p(perms, fuente=f"{IF} §3 (alcance por área) – propuesto"):
    return [(p, "PROPUESTO", fuente) for p in perms]


ROLE_PERMISSIONS = {
    "GERENCIA_GENERAL": _p(["costos.ver"], "Respuestas del 13-oct (R4): visibilidad del costo – propuesto") + _d([p for p, _, _, t in PERMISSIONS if t != "exclusivo"] + ["precios.ver"],
                           f"{IF} §15; {Q4}: acceso completo, incluso aprobar en nombre de otros roles "
                           f"(salvo los permisos exclusivos: precios y venta bajo mínimo del Jefe Comercial, {R13} Q11; "
                           f"configuración de Sistemas, {R14})"),
    "SISTEMAS": _d(["config.editar", "clientes.canal"], f"{R14}: Sistemas tiene todo el panel de configuración") + _d(
        [p for p, _, _, t in PERMISSIONS if t not in ("aprobacion", "exclusivo")] + ["precios.ver"],
                   f"{IF} §15-§16; {Q4}: acceso completo pero NO aprueba en nombre de otros roles"),
    "GERENCIA_OPERACIONES": _p(_VIEW_OPS + ["config.ver"]) + _d(
        ["ov.renegociar"], f"{IF} §4.5, §5 (participa en renegociación)") + _d(
        ["ov.aprobar_parcial"], f"{Q3}: aprueba Gerencia de Operaciones o Jefatura de Logística") + _d(
        ["compras.autorizar_bajo_observacion"], f"{IF} §10.8") + _p(
        ["compras.aprobar_mayor_volumen"], f"{IF} §7 – participación de GO requiere validación"),
    "GERENTE_COMERCIAL": _p(["costos.ver"], "Respuestas del 13-oct (R4): visibilidad del costo – propuesto") + _p(["precios.ver", "dashboard.ver", "ov.ver", "stock.ver", "distribucion.ver", "alertas.ver", "alertas.gestionar", "export.datos"]),
    "JEFE_VENTAS": _d(["precios.ver", "precios.editar"], f"{R13} Q11: único con autorización para modificar precios") + _p(
        ["costos.ver", "costos.cargar"], "Respuestas del 13-oct (R4, R5): costos y precios de mercado los gestiona Comercial – propuesto") + _d(
        ["ov.modificar"], f"Observaciones al demo v0.5 (13-oct): modificar OV solo Ejecutivo de cuenta, Coordinador y Jefe Comercial") + _d(
        ["ov.aprobar_precio"], f"{R14}: la OV bajo el mínimo queda detenida hasta la confirmación del Coordinador Comercial o Jefe Comercial") + _d(
        ["clientes.canal"], f"{R14}: el Jefe Comercial asigna y traslada clientes de canal") + _p(["dashboard.ver", "ov.ver", "ov.crear", "ov.modificar", "ov.importar", "stock.ver", "distribucion.ver", "alertas.ver", "alertas.gestionar", "export.datos"]) + _d(
        ["ov.cancelar", "ov.autorizar_modificacion"], f"{IF} §5") + _d(
        ["ov.renegociar"], f"{IF} §4.5, §5 (Comercial participa)"),
    "COORD_VENTAS": _d(["ov.aprobar_precio"], f"{R14}: confirma OV detenida por precio (Coordinador Comercial)") + _p(
        ["costos.ver"], "Respuestas del 13-oct (R4): confirma OV bajo costo – propuesto") + _d(
        ["ov.modificar"], f"Observaciones al demo v0.5 (13-oct): modificar OV solo Ejecutivo de cuenta, Coordinador y Jefe Comercial") + _p(["precios.ver", "dashboard.ver", "ov.ver", "ov.crear", "ov.modificar", "ov.importar", "stock.ver", "distribucion.ver", "alertas.ver", "alertas.gestionar", "export.datos"]) + _d(
        ["ov.cancelar", "ov.autorizar_modificacion"], f"{IF} §5") + _d(
        ["ov.renegociar"], f"{IF} §4.5, §5 (Comercial participa)"),
    "ASIST_VENTAS": _d(["ov.crear"], "Diagrama de proceso actual L5 (Asistente comercial ingresa la OV)") + _d(
        ["ov.solicitar_modificacion"], f"{IF} §5 (modifica con autorización)") + _d(
        ["ov.importar"], f"{TOBE}: el asistente carga el consolidado de OV emitidas y cambios") + _p(["ov.ver", "stock.ver", "alertas.ver"]),
    "EJECUTIVO_VENTAS": _d(["ov.modificar"], f"Observaciones al demo v0.5 (13-oct): modificar OV solo Ejecutivo de cuenta, Coordinador y Jefe Comercial") + _p(["ov.ver", "ov.crear", "stock.ver", "distribucion.ver", "alertas.ver", "alertas.gestionar"]) + _d(
        ["ov.autorizar_modificacion"], f"{IF} §5 (vendedor responsable autoriza; solo sus OV)") + _d(
        ["ov.renegociar"], f"{IF} §5 (Comercial puede renegociar)"),
    "COORD_ALMACEN": _p(_VIEW_OPS + ["stock.cargar", "stock.autorizar_carga", "stock.cambiar_estado", "stock.conteo",
                                     "preparacion.registrar", "traslado.salida", "importaciones.recibir"]) + _d(
        ["traslado.recibir"], f"{IF} §6.2, §13") + _d(["reempaque.solicitar"], f"{IF} §9.1; {R12} Q12: aprueba la pre-solicitud") + _d(
        ["produccion.solicitud"], f"{IF} §8.2 (Almacén revisa y envía)") + _d(
        ["compras.solicitar"], f"{IF} §7, §10.1") + _d(["compras.recibir", "produccion.recibir_pt"], f"{IF} §8.3, §10.6-10.7"),
    "SUPERV_ALMACEN": _p(["dashboard.ver", "ov.ver", "stock.ver", "traslados.ver", "reempaque.ver", "produccion.ver",
                          "compras.ver", "importaciones.ver", "distribucion.ver", "alertas.ver", "alertas.gestionar",
                          "stock.cargar", "stock.cambiar_estado", "stock.conteo", "preparacion.registrar",
                          "traslado.salida", "traslado.recibir", "reempaque.solicitar", "produccion.solicitud",
                          "compras.solicitar", "compras.recibir", "produccion.recibir_pt", "importaciones.recibir", "export.datos"]),
    "LIDER_ALMACEN": _p(["ov.ver", "stock.ver", "alertas.ver", "alertas.gestionar", "stock.conteo", "traslados.ver",
                         "distribucion.ver"]) + _d(
        ["preparacion.registrar"], "Diagrama de proceso actual L5 (Líder operativo designa y verifica picking)") + _d(
        ["distribucion.confirmar_salida"], f"{R12} Q16: el Líder Operativo autoriza la salida"),
    "AUX_ALMACEN": _p(["ov.ver", "stock.ver", "alertas.ver", "stock.conteo", "preparacion.registrar", "traslados.ver"]) + _d(
        ["traslado.recibir"], f"{IF} §6.2 (Coordinador de Almacén o asistente confirma recepción)"),
    "MONTACARGUISTA": _p(["stock.ver", "alertas.ver", "alertas.gestionar"], f"{IF} §8.3 (recibe alerta de liquidación) – propuesto"),
    "COORD_DISTRIBUCION": _p(["dashboard.ver", "ov.ver", "stock.ver", "distribucion.ver", "alertas.ver", "alertas.gestionar",
                              "distribucion.programar", "distribucion.flota", "distribucion.entrega", "distribucion.incidencia", "export.datos"]) + _d(
        ["distribucion.documentos"], f"{TOBE}: Distribución genera/carga guía e imprime folio") + _d(
        ["distribucion.validar_externo"], "Observaciones al demo v0.5 (13-oct): el sistema puede asignar transporte externo pero lo valida el coordinador de distribución"),
    "ASIST_DISTRIBUCION": _p(["ov.ver", "distribucion.ver", "alertas.ver", "alertas.gestionar", "distribucion.programar",
                              "distribucion.flota", "distribucion.entrega", "distribucion.incidencia", "distribucion.documentos"]),
    "CONDUCTOR": _p(["distribucion.ver", "alertas.ver", "distribucion.entrega", "distribucion.incidencia"]) + _d(
        ["distribucion.carga"], f"{TOBE}: validación de carga y foto (auxiliar y chofer)"),
    "AUX_DESPACHO": _p(["distribucion.ver", "alertas.ver", "alertas.gestionar"]) + _d(
        ["distribucion.visto_bueno_salida"], f"{R13} Q16: visto bueno de Seguridad, Líder Operativo y Auxiliar de Despacho") + _d(
        ["distribucion.incidencia"], f"{IF} §12.3") + _d(
        ["distribucion.carga", "distribucion.entrega"], f"{TOBE}: fotos, validación de carga, entrega con foto y guía firmada"),
    "JEFE_LOGISTICA": _d(["traslado.salida", "traslado.recibir", "stock.cambiar_estado", "stock.conteo"],
                         f"{R13} Q5: maneja los almacenes virtuales (solo esos)") + _p(_VIEW_OPS + ["traslado.solicitar"]) + _d(
        ["traslado.autorizar", "ov.decidir_alternativa"], f"{IF} §4.5, §6.2, §13; {R12} Q13") + _d(
        ["ov.aprobar_parcial"], f"{Q3}: aprueba Gerencia de Operaciones o Jefatura de Logística") + _d(
        ["compras.aprobar_solicitud"], f"{R12} Q14: el Jefe de Logística aprueba la solicitud de compra") + _d(
        ["distribucion.aprobar_salida_discrepancia"], f"{R12} Q8"),
    "COORD_LOGISTICA": _d(["traslado.salida", "traslado.recibir", "stock.cambiar_estado", "stock.conteo"],
                          f"{R13} Q5: maneja los almacenes virtuales (solo esos)") + _p(_VIEW_OPS + ["traslado.solicitar"]) + _d(
        ["ov.decidir_alternativa"], f"{IF} §4.5, §6.2 (Logística decide)") + _d(
        ["traslado.autorizar"], f"{R12} Q13: aprueba el Jefe o el Coordinador de Logística") + _d(
        ["distribucion.aprobar_salida_discrepancia"], f"{R12} Q8"),
    "JEFE_PRODUCCION": _p(["dashboard.ver", "ov.ver", "stock.ver", "produccion.ver", "reempaque.ver", "calidad.ver",
                           "alertas.ver", "alertas.gestionar", "produccion.bom_cargar", "produccion.programar",
                           "produccion.registrar", "produccion.liquidar", "export.datos"]) + _d(
        ["produccion.validar"], f"{IF} §8.2") + _d(["reempaque.ejecutar"], f"{IF} §9.1"),
    "ASIST_PRODUCCION": _p(["produccion.ver", "reempaque.ver", "stock.ver", "alertas.ver", "produccion.registrar",
                            "produccion.liquidar", "reempaque.ejecutar"]),
    "JEFE_CALIDAD": _p(["dashboard.ver", "ov.ver", "stock.ver", "calidad.ver", "reempaque.ver", "produccion.ver",
                        "compras.ver", "importaciones.ver", "distribucion.ver", "alertas.ver", "alertas.gestionar",
                        "calidad.registrar", "export.datos"]) + _d(
        ["reempaque.evaluar", "calidad.liberar", "calidad.evaluar_muestra"], f"{IF} §9.1, §9.3, §10.3") + _d(
        ["calidad.certificado_revisar"], f"{IF} §9.3, §9.4"),
    "SUPERV_CALIDAD": _p(["ov.ver", "stock.ver", "calidad.ver", "reempaque.ver", "produccion.ver", "compras.ver",
                          "importaciones.ver", "distribucion.ver", "alertas.ver", "alertas.gestionar", "calidad.registrar",
                          "reempaque.evaluar", "calidad.liberar", "calidad.evaluar_muestra"]) + _d(
        ["calidad.certificado_revisar"], f"{IF} §9.3, §9.4"),
    "ASIST_CALIDAD": _p(["stock.ver", "calidad.ver", "reempaque.ver", "produccion.ver", "alertas.ver"]) + _d(
        ["calidad.registrar"], f"{IF} §9.3 (registro de datos de proceso por el asistente)"),
    "COMPRAS": _p(["dashboard.ver", "stock.ver", "compras.ver", "importaciones.ver", "alertas.ver", "alertas.gestionar", "export.datos"]) + _d(
        ["compras.gestionar"], f"{IF} §10"),
    "IMPORTACIONES": _p(["stock.ver", "compras.ver", "importaciones.ver", "alertas.ver", "alertas.gestionar"]) + _d(
        ["importaciones.gestionar"], f"{IF} §11"),
    "SEGURIDAD": _p(["distribucion.ver", "traslados.ver", "alertas.ver", "alertas.gestionar"]) + _d(
        ["distribucion.seguridad"], f"{IF} §12.2, §13; {TOBE}: revisa documentos completos (la salida la autoriza el Líder Operativo, Q16)"),
    "FACTURACION": _p(["ov.ver", "distribucion.ver", "alertas.ver", "alertas.gestionar"], TOBE) + _d(
        ["facturacion.cargar"], f"{TOBE}: evaluar pedido validado, generar factura en SAP y cargarla al sistema"),
}

ROLE_PERMISSIONS["COORD_ALMACEN_MP"] = [(p, o, f"{R12} Q17: mismas funciones que el coordinador 1560, sobre el almacén 1524")
                                       for p, o, _ in ROLE_PERMISSIONS["COORD_ALMACEN"]]

# Observaciones al demo v0.6 (14-oct): visibilidad por área.
_COMERCIAL_ROLES = ["JEFE_VENTAS", "COORD_VENTAS", "ASIST_VENTAS", "EJECUTIVO_VENTAS", "GERENTE_COMERCIAL"]
_O6 = {
    "dashboard.precios": (["JEFE_VENTAS", "COORD_VENTAS", "GERENTE_COMERCIAL"], "DEFINIDO", ["GERENCIA_OPERACIONES"]),
    "dashboard.operaciones": (["COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN", "JEFE_LOGISTICA", "COORD_LOGISTICA",
                               "JEFE_PRODUCCION", "GERENCIA_OPERACIONES"], "DEFINIDO", ["COMPRAS", "COORD_DISTRIBUCION"]),
    "dashboard.merma": (["JEFE_PRODUCCION", "JEFE_LOGISTICA", "COORD_LOGISTICA", "GERENCIA_OPERACIONES"], "DEFINIDO",
                        ["ASIST_PRODUCCION"]),
    "informes.comercial": (_COMERCIAL_ROLES, "DEFINIDO", []),
    "informes.reempaque": (["COORD_ALMACEN", "COORD_ALMACEN_MP", "JEFE_PRODUCCION", "ASIST_PRODUCCION"], "DEFINIDO",
                           ["JEFE_CALIDAD", "SUPERV_CALIDAD", "JEFE_LOGISTICA", "COORD_LOGISTICA", "SUPERV_ALMACEN"]),
    "informes.produccion": (["JEFE_PRODUCCION", "ASIST_PRODUCCION"], "DEFINIDO", ["JEFE_LOGISTICA"]),
    "informes.distribucion": (["COORD_DISTRIBUCION", "ASIST_DISTRIBUCION"], "DEFINIDO", ["JEFE_LOGISTICA", "COORD_LOGISTICA"]),
    "informes.almacen": (["COORD_ALMACEN", "COORD_ALMACEN_MP"], "DEFINIDO",
                         ["LIDER_ALMACEN", "SUPERV_ALMACEN", "JEFE_LOGISTICA", "COORD_LOGISTICA"]),
    "ov.opciones": (["COORD_ALMACEN", "COORD_ALMACEN_MP", "JEFE_LOGISTICA", "COORD_LOGISTICA", "GERENCIA_OPERACIONES"],
                    "DEFINIDO", []),
    "clientes.ver": (_COMERCIAL_ROLES + ["COORD_ALMACEN", "COORD_ALMACEN_MP", "COORD_DISTRIBUCION", "ASIST_DISTRIBUCION",
                                         "GERENCIA_OPERACIONES"], "DEFINIDO", []),
    "clientes.editar": (_COMERCIAL_ROLES, "DEFINIDO", []),
    "produccion.bom_aprobar": (["JEFE_PRODUCCION", "ASIST_PRODUCCION"], "DEFINIDO", []),
    "produccion.bom_cargar": (["ASIST_PRODUCCION"], "DEFINIDO", []),
    "flota.ver": (["COORD_DISTRIBUCION", "ASIST_DISTRIBUCION"], "DEFINIDO", ["JEFE_LOGISTICA", "GERENCIA_OPERACIONES"]),
    "tareas.ejecutar": (["MONTACARGUISTA", "AUX_ALMACEN"], "DEFINIDO", ["LIDER_ALMACEN"]),
    "picking.asignar": (["LIDER_ALMACEN", "COORD_ALMACEN", "COORD_ALMACEN_MP"], "DEFINIDO", []),
    "auditoria.ver": (["SISTEMAS"], "DEFINIDO", []),
}
for _perm, (_def, _o, _prop) in _O6.items():
    for _r in _def:
        ROLE_PERMISSIONS.setdefault(_r, []).append((_perm, _o, f"{O6}"))
    for _r in _prop:
        ROLE_PERMISSIONS.setdefault(_r, []).append((_perm, "PROPUESTO", f"{O6} – propuesto, por validar"))
# Retiros (observaciones al demo v0.6): Almacén no accede a los registros de Calidad (formatos); la BOM la aprueba
# Producción y no Almacén.
_RETIROS = {"COORD_ALMACEN": {"calidad.ver"}, "COORD_ALMACEN_MP": {"calidad.ver"},
            "MONTACARGUISTA": {"alertas.gestionar"}}  # el montacarguista no asigna tareas; inicia y termina con foto
for _r, _quitar in _RETIROS.items():
    ROLE_PERMISSIONS[_r] = [x for x in ROLE_PERMISSIONS[_r] if x[0] not in _quitar]

# ---------------------------------------------------------------------------
# Tipos de alerta (IF §14 y secciones de proceso)
# ---------------------------------------------------------------------------
_ALM = ["COORD_ALMACEN", "COORD_ALMACEN_MP"]  # el sistema filtra por el almacén involucrado (Q17)
_LOG = ["JEFE_LOGISTICA", "COORD_LOGISTICA"]
_GO = ["GERENCIA_OPERACIONES"]
_COM = ["JEFE_VENTAS", "COORD_VENTAS"]
_DIST = ["COORD_DISTRIBUCION", "ASIST_DISTRIBUCION"]
_CAL = ["JEFE_CALIDAD", "SUPERV_CALIDAD"]
_PROD = ["JEFE_PRODUCCION", "ASIST_PRODUCCION"]  # no existe Coordinación de Producción ({R14})

ALERT_TYPES = [
    # code, nombre, area, grupo, prioridad, roles, origen, fuente, condicion, correo
    ("OV_FALTANTE", "Faltante de stock en OV", "Almacén", "Faltantes y cobertura", "ALTA", _ALM + _LOG + _GO, "DEFINIDO",
     f"{IF} §6.3", "Al evaluar una OV nueva o modificada con cobertura < 100 %.", True),
    ("OV_DECISION_PARCIAL", "Decisión de despacho parcial requerida", "Logística", "Faltantes y cobertura", "ALTA",
     ["JEFE_LOGISTICA"] + _GO + _COM, "DEFINIDO", f"{IF} §6.3; aprueba GO o Jefatura de Logística (Q3)",
     "OV con faltante y stock reservado parcial. Comercial es informado; aprueba GO o Jefatura de Logística.", True),
    ("OV_COMPLETA", "OV completa con stock reservado", "Almacén", "Estados de pedidos", "MEDIA",
     ["JEFE_LOGISTICA", "JEFE_VENTAS"] + _ALM, "DEFINIDO", "Diagrama de procesos COPROD-ONE: 'Avisar (Jefe de logística, Jefe comercial, coordinador almacén)'",
     "La evaluación reserva el 100 % de la OV.", False),
    ("OV_SALDO_REPROGRAMADO", "Saldo de despacho parcial reprogramado", "Comercial", "Faltantes y cobertura", "ALTA",
     _COM + _ALM + ["JEFE_LOGISTICA"] + _GO, "PROPUESTO", "Decisión Q3 (11-oct-2026): lo que falta despachar se reprograma",
     "Al salir un despacho parcial se crea la OV de saldo con la fecha reprogramada.", True),
    ("OV_PARCIAL_APROBADO", "Despacho parcial aprobado", "Distribución", "Rutas", "ALTA", _DIST, "DEFINIDO",
     f"{IF} §6.3", "Se aprueba entrega parcial; se genera propuesta de ruta.", True),
    ("OV_CAMBIO", "Cambio de OV con reserva existente", "Comercial", "Cambios de OV", "MEDIA", _LOG + _ALM + _GO + _DIST, "DEFINIDO",
     f"{IF} §6.3, §14; {O6}: Distribución recibe los cambios que afectan su plan (p. ej. fecha de entrega)", "Modificación de una OV que ya tenía reservas.", True),
    ("OV_MODIF_SOLICITUD", "Solicitud de modificación de OV (Asistente)", "Comercial", "Cambios de OV", "MEDIA", _COM, "DEFINIDO",
     f"{IF} §5", "El Asistente de Ventas solicita modificar una OV; autorizan Coord./Jefe de Ventas o vendedor responsable.", True),
    ("OV_CANCELADA", "OV cancelada (reserva y ruta liberadas)", "Comercial", "Cambios de OV", "MEDIA", _ALM + _DIST + ["JEFE_LOGISTICA"],
     "PROPUESTO", f"{IF} §5, §14", "Cancelación por Coordinador o Jefe de Ventas.", True),
    ("OV_ESTADO", "Cambio de estado de pedido", "Comercial", "Estados de pedidos", "BAJA", ["COORD_VENTAS"], "PROPUESTO",
     f"{IF} §14", "Cambio de estado relevante de la OV (preparada, despachada, entregada).", False),
    ("OV_80_PREPARACION", "Pedido al 80 % de preparación", "Almacén", "Estados de pedidos", "MEDIA", _DIST + ["COORD_VENTAS"],
     "PROPUESTO", f"{IF} §14 (condición definida; destinatarios propuestos)", "Avance de preparación ≥ umbral configurado (80 %).", False),
    ("OV_PREPARADA", "Término del picking: pedido listo para despacho", "Almacén", "Estados de pedidos", "MEDIA",
     _COM + _GO + ["JEFE_LOGISTICA"] + _DIST + _CAL, "DEFINIDO",
     "Diagrama de procesos COPROD-ONE: 'Generar alerta (comercial, GO, jefe de logística) y documentos para calidad, distribución'",
     "Preparación al 100 %.", True),
    ("OV_RETRASO", "OV no despachada en la fecha comprometida", "Distribución", "Retrasos", "ALTA", _GO + ["JEFE_LOGISTICA", "COORD_VENTAS"],
     "PROPUESTO", f"{IF} §14 ('retrasos')", "Fecha comprometida vencida sin salida registrada.", True),
    ("RESERVA_AFECTADA", "Reserva afectada por actualización de stock", "Almacén", "Faltantes y cobertura", "ALTA", _ALM + ["JEFE_LOGISTICA"],
     "PROPUESTO", f"{IF} §14 ('reservas')", "La nueva carga reduce un lote por debajo de lo reservado.", True),
    ("STOCK_CARGA_DIFERENCIAS", "Diferencias/errores en carga de stock", "Sistemas", "Diferencias de inventario", "MEDIA",
     ["SISTEMAS"] + _ALM, "DEFINIDO", f"{IF} §6.4 (alertar a Sistemas)", "Carga confirmada con filas corregidas/excluidas o diferencias.", True),
    ("INVENTARIO_DIFERENCIA", "Diferencia de inventario en conteo físico", "Almacén", "Diferencias de inventario", "MEDIA",
     ["SISTEMAS"] + _ALM + _GO, "PROPUESTO", f"{IF} §6.4, §14", "Conteo cerrado con faltantes o sobrantes.", True),
    ("STOCK_PENDIENTE_REVISION", "Carga recibida pendiente de revisión de Calidad", "Calidad", "Calidad", "MEDIA", _CAL, "PROPUESTO",
     f"{IF} §6.1, §9.4", "Nuevo lote en estado Pendiente de revisión.", False),
    ("STOCK_NO_UTILIZABLE", "Producto no utilizable / requiere fumigación", "Calidad", "Fumigación y no utilizables", "ALTA",
     _CAL + _ALM + ["JEFE_LOGISTICA"], "PROPUESTO", f"{IF} §6.1, §14", "Lote pasa a No utilizable o supera tiempo máximo de almacenamiento configurado.", True),
    ("FUMIGACION", "Fumigación iniciada/finalizada", "Calidad", "Fumigación y no utilizables", "MEDIA", _CAL + _ALM + _LOG + _GO, "DEFINIDO",
     f"{IF} §14; REG-BPM-CAL-005; {O6}: la reciben Almacén, Calidad, Logística y GO", "Registro de inicio/fin de fumigación.", False),
    ("VENCIMIENTO_PROXIMO", "Lote próximo a vencer", "Almacén", "Faltantes y cobertura", "MEDIA", _ALM + ["COORD_VENTAS"], "PENDIENTE",
     f"{IF} §21 (caso 'vencimiento'); umbral no definido", "Solo si se configura 'dias_vencimiento_proximo'.", False),
    ("TRASLADO_SOLICITADO", "Traslado pendiente de autorización", "Logística", "Traslados", "MEDIA", _LOG, "DEFINIDO",
     f"{IF} §6.2, §13; {R12} Q13", "Se solicita (o el sistema pre-solicita) un traslado desde almacén alternativo.", True),
    ("TRASLADO_AUTORIZADO", "Traslado autorizado", "Almacén", "Traslados", "MEDIA", _ALM + ["AUX_ALMACEN", "MONTACARGUISTA"], "DEFINIDO",
     f"{IF} §13; {O6}: la planeación del traslado le llega al montacarguista", "Logística autoriza el traslado.", False),
    ("COTIZACION_IMPACTO", "Cotización con impacto en precios", "Comercial", "Indicadores", "ALTA",
     ["JEFE_VENTAS", "GERENTE_COMERCIAL", "COMPRAS", "IMPORTACIONES"] + _GO, "DEFINIDO",
     "Decisión del usuario (14-oct-2026): comparar cotizaciones de importación y compras nacionales y reportes de importación (internet y Estado) con los precios para ver el posible impacto",
     "Una cotización deja el margen sobre el precio mínimo bajo el umbral o supera el precio de referencia de mercado/importación.", False),
    ("RESERVA_VENCIDA", "Reserva que supera el plazo máximo", "Almacén", "Estados de pedidos", "MEDIA",
     _ALM + _LOG + ["COORD_VENTAS"], "DEFINIDO", "Decisión del usuario (14-oct-2026): plazo máximo de reserva 7 días por el espacio físico del almacén",
     "Stock reservado para una OV hace más días que el plazo máximo (ocupa espacio). Se avisa también al vendedor.", False),
    ("TRASLADO_LLEGADA", "Llegada programada de traslado", "Almacén", "Traslados", "MEDIA", _ALM + ["AUX_ALMACEN", "MONTACARGUISTA"] + _CAL + ["ASIST_CALIDAD"],
     "DEFINIDO", "Observaciones al demo v0.5 (13-oct): al autorizar se ingresa fecha y hora de llegada para alertar a Calidad (revisión) y Almacén (almacenamiento)",
     "Se registra o cambia la fecha y hora de llegada de un traslado autorizado; se repite el día de la llegada si no se recibió.", False),
    ("COMPRA_SOBRE_COSTO_MAXIMO", "Cotización sobre el costo máximo de compra", "Compras", "Compras", "ALTA",
     ["COMPRAS"] + _LOG, "DEFINIDO",
     "Observaciones al demo v0.5 (13-oct): costo máximo a que se debe comprar para no caer en pérdida (configurable)",
     "El precio cotizado supera el costo máximo de compra configurado para el artículo.", False),
    ("FUMIGACION_PROXIMA", "Fumigación próxima (7 días, 3 días y el mismo día)", "Calidad", "Calidad", "ALTA",
     _CAL + ["ASIST_CALIDAD"] + _ALM + _LOG + _GO, "DEFINIDO",
     "Observaciones al demo v0.5 (13-oct): alerta a Calidad 7 días antes, 3 días antes y el mismo día para planear la fumigación",
     "Lote con fumigación programada o con fin del tiempo máximo de almacenamiento a 7, 3 o 0 días.", False),
    ("RUTA_EXTERNO_VALIDAR", "Ruta con transporte externo por validar", "Distribución", "Programación", "ALTA",
     ["COORD_DISTRIBUCION"], "DEFINIDO", "Observaciones al demo v0.5 (13-oct): el transporte externo lo valida el coordinador de distribución",
     "La programación asigna transporte externo (sin unidad propia con capacidad o unidad de tercero).", False),
    ("RUTA_TRAFICO", "Tráfico que puede comprometer la entrega", "Distribución", "Programación", "ALTA",
     ["COORD_DISTRIBUCION", "ASIST_DISTRIBUCION"] + _LOG, "DEFINIDO",
     "Observaciones al demo v0.5 (13-oct): alertas de tráfico que podrían comprometer la entrega",
     "Con el servicio de mapas configurado: el tráfico agrega más del umbral o una cita ya no se alcanza. Se avisa también al vendedor.", False),
    ("BOM_OBSERVADA", "Lista de materiales observada por Producción", "Producción", "Solicitudes", "MEDIA",
     ["JEFE_PRODUCCION", "SISTEMAS"], "DEFINIDO",
     "Observaciones al demo v0.5 (13-oct): Producción visualiza si la lista de materiales asignada es la correcta",
     "Producción indica que la lista de materiales de una solicitud no es la correcta.", False),
    ("TRASLADO_DIFERENCIA", "Diferencia en recepción de traslado", "Logística", "Traslados", "ALTA", ["JEFE_LOGISTICA"] + _ALM + _GO,
     "PROPUESTO", f"{IF} §13", "Cantidad recibida distinta a la enviada.", True),
    ("OV_PRECIO_BAJO_MINIMO", "OV detenida: precio en el límite o por debajo de la lista", "Comercial", "Cambios de OV", "ALTA",
     ["JEFE_VENTAS", "COORD_VENTAS", "GERENTE_COMERCIAL"], "DEFINIDO",
     f"{R13} Q11; {R14}: se alerta y queda detenida hasta la confirmación del Coordinador o Jefe Comercial",
     "Línea de OV (incluidas las muestras comerciales) con precio igual o menor al mínimo de lista del canal. También se "
     "avisa al vendedor de la OV.", True),
    ("OV_PRECIO_BAJO_COSTO", "OV detenida: precio de venta por debajo del costo", "Comercial", "Cambios de OV", "ALTA",
     ["JEFE_VENTAS", "COORD_VENTAS", "GERENTE_COMERCIAL"], "DEFINIDO",
     "Respuestas del 13-oct (R4): 'validar que ninguna venta se realice por debajo' del costo",
     "Línea de OV con precio menor al costo vigente del artículo en la unidad de venta. La OV queda detenida hasta la "
     "confirmación del Coordinador o Jefe Comercial. El mensaje no muestra el costo a quien no tiene 'costos.ver'.", True),
    ("COSTO_SOBRE_MERCADO", "Costo de la empresa sobre o cerca del precio de mercado", "Comercial", "Indicadores", "MEDIA",
     ["JEFE_VENTAS", "GERENTE_COMERCIAL"], "DEFINIDO",
     "Respuestas del 13-oct (R4): comparar automáticamente contra costos de mercado y tendencias",
     "Comparación automática diaria: costo por kg del artículo vs último precio mayorista del producto base, con "
     "tendencia y recomendación.", True),
    ("PRECIO_FALTANTE", "Producto o cliente sin precio mínimo", "Comercial", "Cambios de OV", "MEDIA", ["JEFE_VENTAS"], "DEFINIDO",
     f"{R14}: 'el sistema debe botar una alerta y en base a eso ir completando'",
     "Una OV trae un producto sin precio mínimo para el canal del cliente, o un cliente sin canal de precios asignado.", True),
    ("LISTA_PRECIOS_VENCIDA", "Lista de precios vencida o por vencer", "Comercial", "Cambios de fechas", "MEDIA", ["JEFE_VENTAS"],
     "DEFINIDO", f"{R14}: 'se avisa pero no se bloquea'", "Fecha de vencimiento de la lista alcanzada (o dentro del aviso).", True),
    ("CARGA_SAP_DESACTUALIZADA", "Carga de SAP sin actualizar", "Sistemas", "Diferencias de inventario", "ALTA", ["SISTEMAS"],
     "DEFINIDO", f"{R14}: cada área exporta a diario, con cortes de 2 veces al día como mínimo",
     "La última carga autorizada de un tipo supera las horas configuradas; se avisa al área responsable y a Sistemas.", False),
    ("PRESOLICITUD_AUTOMATICA", "Pre-solicitudes generadas por faltante", "Almacén", "Solicitudes", "ALTA", _ALM + _LOG,
     "DEFINIDO", f"{TOBE}; {R12} Q15 (orden: producir, reempaque, traslado, compra)",
     "La OV queda con faltante y el sistema genera la pre-solicitud de la primera opción viable.", True),
    ("PRODUCCION_SOLICITUD", "Solicitud de producción enviada", "Producción", "Solicitudes", "ALTA", _PROD, "DEFINIDO",
     f"{IF} §8.2, §14", "Almacén envía solicitud preliminar.", True),
    ("PRODUCCION_RESPUESTA", "Solicitud de producción validada/rechazada", "Producción", "Solicitudes", "MEDIA", _ALM + ["COORD_VENTAS"],
     "PROPUESTO", f"{IF} §8.2", "Producción valida o rechaza.", True),
    ("LIQUIDACION_MONTACARGUISTA", "Liquidación registrada: mover producto terminado", "Almacén", "Solicitudes", "ALTA",
     ["MONTACARGUISTA"] + _ALM, "DEFINIDO", f"{IF} §8.3", "Al registrar una liquidación.", False),
    ("LIQUIDACION_DIFERENCIA", "Diferencia entre liquidación y recepción de PT", "Almacén", "Diferencias de inventario", "ALTA",
     _PROD + _ALM, "PROPUESTO", f"{IF} §8.3; hoja 'Cruce' de Recep. pt.xlsx", "Recepción física ≠ cantidad completada.", True),
    ("MERMA_FUERA_PARAMETRO", "Merma fuera de parámetros", "Producción", "Merma", "ALTA", _PROD + _GO, "PENDIENTE",
     f"{IF} §14 ('cuando se defina el umbral')", "Solo si se configura 'umbral_merma_pct'.", True),
    ("REEMPAQUE_PRESOLICITUD", "Pre-solicitud de reempaque por aprobar", "Almacén", "Solicitudes", "ALTA", _ALM, "DEFINIDO",
     f"{TOBE}; {R12} Q12", "El sistema genera la pre-solicitud; el Coordinador de Almacén la aprueba y envía a Calidad.", True),
    ("REEMPAQUE_SOLICITUD", "Solicitud de reempaque para evaluación", "Calidad", "Solicitudes", "ALTA", _CAL, "DEFINIDO",
     f"{IF} §9.1; {R12} Q12", "El Coordinador de Almacén aprueba y envía la solicitud.", True),
    ("REEMPAQUE_APROBADO", "Reempaque aprobado: ejecutar", "Producción", "Solicitudes", "ALTA", _ALM + _PROD, "DEFINIDO",
     f"{IF} §9.1 (notifica a Almacén y envía a Producción)", "Calidad aprueba.", True),
    ("REEMPAQUE_DESAPROBADO", "Reempaque desaprobado", "Almacén", "Solicitudes", "MEDIA", _ALM, "PROPUESTO", f"{IF} §9.1",
     "Calidad desaprueba.", True),
    ("COMPRA_APROBACION_LOGISTICA", "Presolicitud de compra por autorizar (Logística o Coordinador de Almacén)", "Logística",
     "Solicitudes", "ALTA", ["JEFE_LOGISTICA", "COORD_LOGISTICA"] + _ALM, "DEFINIDO",
     f"{TOBE}; {R12} Q14; obs. demo v0.7: la autorizan Jefe o Coordinador de Logística o el Coordinador de Almacén",
     "Almacén envía la solicitud o el sistema genera la pre-solicitud.", True),
    ("COMPRA_SOLICITUD", "Solicitud de compra aprobada por Logística", "Compras", "Solicitudes", "MEDIA", ["COMPRAS"], "DEFINIDO",
     f"{IF} §10.1, §14; {R12} Q14", "El Jefe de Logística aprueba la solicitud.", True),
    ("COMPRA_MUESTRA", "Muestra de compra para evaluación", "Calidad", "Solicitudes", "MEDIA", _CAL, "DEFINIDO", f"{IF} §10.2-10.3",
     "Compras lleva muestra a Calidad.", True),
    ("COMPRA_APROBACION_GERENCIA", "Compra que requiere aprobación de Gerencia de Operaciones", "Gerencia", "Solicitudes", "ALTA", _GO,
     "DEFINIDO", f"{IF} §7; decisión del usuario (14-oct-2026): materia prima siempre requiere a Gerencia de Operaciones",
     "Compra de materia prima (siempre) o de mayor volumen (cantidad ≥ umbral configurado).", True),
    ("COMPRA_RECEPCION_PROGRAMAR", "Programar recepción de compra", "Almacén", "Cambios de fechas", "MEDIA", _ALM, "DEFINIDO",
     f"{IF} §10.6", "Compras registra fecha prevista de recepción.", True),
    ("COMPRA_FECHA_CAMBIO", "Cambio de fecha de compra nacional", "Compras", "Cambios de fechas", "MEDIA", _ALM + _GO, "DEFINIDO",
     f"{IF} §10 (cambios generan alerta a Almacén y GO)", "Compras modifica la fecha prevista.", True),
    ("COMPRA_DIFERENCIA", "Diferencias en recepción de compra", "Compras", "Diferencias de inventario", "ALTA", ["COMPRAS"] + _CAL,
     "DEFINIDO", f"{IF} §10.7", "Almacén/Calidad detectan diferencias.", True),
    ("REPOSICION_SUGERIDA", "Reposición sugerida", "Almacén", "Solicitudes", "MEDIA", _ALM + ["COMPRAS"], "PROPUESTO",
     f"{IF} §7 (alerta, cantidad sugerida, fecha estimada)", "Análisis de reposición detecta necesidad.", True),
    ("IMPORT_LLEGADA", "Llegada estimada de importación", "Importaciones", "Cambios de fechas", "MEDIA", _ALM + _LOG, "DEFINIDO",
     f"{IF} §11", "Registro o actualización de la llegada estimada.", True),
    ("IMPORT_MODIFICACION", "Modificación de fechas de importación", "Importaciones", "Cambios de fechas", "ALTA", _GO + _ALM + _LOG,
     "DEFINIDO", f"{IF} §11", "Cambio de fecha de llegada o fase.", True),
    ("IMPORT_FASE_VENCIDA", "Fase de importación fuera de fecha", "Importaciones", "Retrasos", "ALTA", ["IMPORTACIONES"], "DEFINIDO",
     f"{IF} §11", "Fecha prevista de fase vencida sin fecha real.", True),
    ("IMPORT_RECORDATORIO", "Recordatorio de fase de importación", "Importaciones", "Cambios de fechas", "BAJA", ["IMPORTACIONES"],
     "DEFINIDO", f"{IF} §11 (recordatorios configurables)", "Faltan N días para la fecha prevista de una fase.", False),
    ("IMPORT_DIFERENCIA", "Diferencias en recepción de importación", "Importaciones", "Diferencias de inventario", "ALTA",
     ["IMPORTACIONES"] + _CAL, "DEFINIDO", f"{IF} §11", "Recepción con diferencias.", True),
    ("DIST_PROGRAMACION", "Programación de distribución generada", "Distribución", "Rutas", "MEDIA", _DIST + _LOG + _GO + _COM + _CAL,
     "DEFINIDO", f"{IF} §12.1; diagrama de procesos: notificar a todas las áreas (calidad, comercial, GO, jefe de logística)",
     "Se genera/confirma la programación de rutas.", True),
    ("RUTA_ASIGNADA", "Ruta asignada (chofer y auxiliar)", "Distribución", "Rutas", "MEDIA", ["AUX_DESPACHO", "CONDUCTOR"], "DEFINIDO",
     "Diagrama de procesos COPROD-ONE: 'Generar alerta para chofer y auxiliar de las rutas que le fueron asignadas'", "Distribución aprueba la ruta.", False),
    ("MONTACARGUISTA_DESPACHO", "Trasladar mercadería a la zona de despacho", "Almacén", "Rutas", "MEDIA", ["MONTACARGUISTA"], "DEFINIDO",
     "Diagrama de procesos COPROD-ONE: 'Generar alerta para el traslado del montacarguista'", "Ruta aprobada con pedidos preparados.", False),
    ("CARGA_INCONGRUENCIA", "Incongruencia en la carga: validación cruzada", "Almacén", "Guías", "ALTA", ["LIDER_ALMACEN", "COORD_ALMACEN"],
     "DEFINIDO", "Diagrama de procesos COPROD-ONE: 'Avisar a almacenero asignado para la validación cruzada'",
     "El auxiliar detecta productos incorrectos o incompletos frente a la pre-guía.", True),
    ("CAMION_CARGADO", "Camión cargado y validado", "Distribución", "Rutas", "MEDIA",
     _COM + _GO + ["JEFE_LOGISTICA", "COORD_DISTRIBUCION", "FACTURACION"], "DEFINIDO",
     "Diagrama de procesos COPROD-ONE: 'Generar alerta de camión cargado (comercial, GO, jefe de logística, distribución, facturación)'",
     "Carga validada completa y correcta con foto.", True),
    ("INC_CARGA", "Incidencia durante la carga (Seguridad)", "Seguridad", "Incidencias", "ALTA",
     ["COORD_DISTRIBUCION", "JEFE_LOGISTICA"] + _GO, "PROPUESTO", "Diagrama de procesos COPROD-ONE: 'Subir foto de la incidencia ocurrida mientras se despachaba'",
     "Seguridad registra una incidencia con foto, motivo y hora.", True),
    ("DOCUMENTOS_FALTANTES", "Documentos faltantes para la salida", "Seguridad", "Guías", "ALTA",
     ["COORD_DISTRIBUCION", "FACTURACION", "JEFE_LOGISTICA"] + _CAL + _GO, "DEFINIDO",
     "Diagrama de procesos COPROD-ONE: 'Reportar documentos faltantes (distribución, facturación, calidad, jefe logística, GO)'",
     "Seguridad revisa y faltan guía, factura o certificado aprobado.", True),
    ("DIST_LLEGADA", "Llegada al punto de entrega", "Distribución", "Rutas", "BAJA", ["COORD_DISTRIBUCION", "JEFE_LOGISTICA"] + _GO,
     "DEFINIDO", "Diagrama de procesos COPROD-ONE: 'Notificar a coordinador de distribución, jefe de logística, GO que se llegó'", "Llegada registrada.", False),
    ("DIST_ENTREGADO", "Pedido entregado con conformidad", "Distribución", "Rutas", "BAJA",
     ["COORD_DISTRIBUCION", "JEFE_LOGISTICA"] + _GO + _COM, "DEFINIDO",
     "Diagrama de procesos COPROD-ONE: 'Notificar a coordinador de distribución, jefe de logística, GO, comercial que se entregó'", "Entrega con foto y guía firmada.", False),
    ("DIST_AVANCE_RUTA", "Avance de ruta", "Distribución", "Rutas", "BAJA", _COM + _LOG + ["COORD_DISTRIBUCION"], "DEFINIDO",
     f"{IF} §12.3", "Salida, llegada, entrega.", False),
    ("GUIA_DISCREPANCIA", "Discrepancia entre carga y guía: salida bloqueada", "Seguridad", "Guías", "ALTA",
     ["COORD_DISTRIBUCION", "SEGURIDAD"] + _LOG, "DEFINIDO", f"{IF} §12.2, §14; {R12} Q8",
     "Cantidad cargada ≠ guía o presentación no coincide. Bloquea la salida salvo aprobación de Logística.", True),
    ("SALIDA_CON_DISCREPANCIA", "Salida aprobada con guía por resolver", "Logística", "Guías", "ALTA",
     ["COORD_DISTRIBUCION", "SEGURIDAD", "LIDER_ALMACEN"] + _LOG + _GO, "DEFINIDO", f"{R12} Q8",
     "Jefe o Coordinador de Logística aprueba la salida mientras se resuelve la guía.", True),
    ("INC_RECHAZO_CALIDAD", "Incidencia de calidad (rechazo, infestación, fuera de características)", "Distribución", "Incidencias", "ALTA",
     ["GERENCIA_GENERAL"] + _GO + _LOG + _ALM + _COM + ["COORD_DISTRIBUCION"] + _CAL, "DEFINIDO",
     f"{IF} §12.3 (tabla de destinatarios); diagrama de procesos (coord. distribución); observaciones al demo v0.5 (tipo Calidad: también a Calidad)",
     "Incidencia de tipo Calidad.", True),
    ("INC_GENERAL", "Incidencia de distribución (llegada tarde u otra condición)", "Distribución", "Incidencias", "ALTA",
     _GO + _LOG + _ALM + _COM + ["COORD_DISTRIBUCION"], "DEFINIDO", f"{IF} §12.3 (tabla de destinatarios); diagrama de procesos (coord. distribución)",
     "Retraso, rechazo por cita, devolución, parcial, vehículo esperando, etc.", True),
    ("CERTIFICADO_REVISION", "Certificado pre-elaborado pendiente de revisión", "Calidad", "Certificados", "MEDIA", _CAL, "DEFINIDO",
     f"{IF} §9.3, §9.4; diagrama de procesos: 'Informar a Calidad para la validación del certificado pre-elaborado'",
     "Se genera el certificado cuando la OV queda completa (diagrama de procesos) o al terminar la preparación.", False),
    ("CERTIFICADO_LISTO", "Certificado aprobado y cargado", "Calidad", "Certificados", "MEDIA",
     ["COORD_DISTRIBUCION"] + _GO + ["JEFE_LOGISTICA"], "DEFINIDO",
     "Diagrama de procesos COPROD-ONE: 'Notifica a distribución, GO, jefe de logística que el certificado fue cargado'", "Calidad aprueba el certificado.", False),
    ("CALIDAD_NO_CONFORME", "Producto/registro no conforme", "Calidad", "Calidad", "ALTA", _CAL + _GO, "PROPUESTO",
     "REG-BPM-CAL-013, REG-HACCP-CAL-002", "Registro de Calidad con resultado No conforme.", True),
]

ALERT_TYPES += [
    ("OV_CONDICION_CLIENTE", "Stock que no cumple la condición del cliente", "Almacén", "Faltantes y cobertura", "ALTA",
     _ALM + _LOG, "DEFINIDO", f"{O6}: solo se toman productos que cumplan la condición del cliente; si no, se alerta el motivo",
     "Hay lotes del producto pero no cumplen la vida útil u otra condición del cliente.", True),
    ("CLIENTE_VARIACION_COMPRA", "Cliente pide más o menos de lo habitual", "Comercial", "Comportamiento de clientes", "MEDIA",
     _COM + ["GERENTE_COMERCIAL"], "DEFINIDO", f"{O6}: alertas si el cliente pide menos o más y de qué productos o presentaciones",
     "Variación de la cantidad pedida por producto o presentación sobre el umbral configurado.", False),
    ("PICKING_PROGRAMADO", "Picking preprogramado por el sistema", "Almacén", "Preparación", "MEDIA",
     ["LIDER_ALMACEN"] + _ALM + _LOG + _GO, "DEFINIDO",
     f"{O6}: al líder y al coordinador de almacén les llega la preprogramación del picking; "
     "obs. demo v0.7 (15-oct): también al personal del almacén, Coordinador y Jefe de Logística y Gerencia de Operaciones "
     "(informativo para quien no acciona)",
     "OV lista para preparar: picking programado con auxiliar propuesto para revisar y asignar.", True),
    ("PICKING_ASIGNADO", "Picking asignado", "Almacén", "Preparación", "MEDIA", [], "DEFINIDO",
     f"{O6}: al auxiliar le llega su programación de picking", "Se le asignó un picking (persona o grupo).", True),
    ("FLOTA_DOCUMENTO", "Documento del vehículo por vencer o vencido (SOAT, revisión, impuestos)", "Distribución", "Flota",
     "ALTA", _DIST, "DEFINIDO", f"{O6}: alerta cuando el SOAT, impuestos u otros estén por vencer",
     "Vencimiento dentro de los días de aviso configurados.", True),
    ("FLOTA_MANTENIMIENTO", "Mantenimiento de vehículo por kilometraje o fecha", "Distribución", "Flota", "MEDIA", _DIST,
     "DEFINIDO", f"{O6}: alertas respecto a los kilometrajes y estado de mantenimiento",
     "El vehículo se acerca al kilometraje o fecha del próximo mantenimiento.", True),
    ("TAREA_ASIGNADA", "Tarea designada a usted o a su cargo", "General", "Tareas", "MEDIA", [], "DEFINIDO",
     f"{O6}: el designado recibe la tarea en su inicio y una alerta", "Una persona de su área le designó una tarea.", True),
]

# Naturaleza de cada tipo (observaciones al demo v0.6): solo se vuelven tareas las que requieren aprobación o atención;
# las informativas se reconocen. Clasificación PROPUESTA, editable en Configuración de alertas.
ALERT_INFORMATIVAS = {"CLIENTE_VARIACION_COMPRA", "OV_COMPLETA", "OV_SALDO_REPROGRAMADO", "OV_CANCELADA", "OV_ESTADO", "OV_80_PREPARACION", "OV_PREPARADA",
                      "VENCIMIENTO_PROXIMO", "FUMIGACION", "COTIZACION_IMPACTO", "COSTO_SOBRE_MERCADO", "PRODUCCION_RESPUESTA",
                      "REEMPAQUE_DESAPROBADO", "COMPRA_FECHA_CAMBIO", "IMPORT_LLEGADA", "IMPORT_MODIFICACION",
                      "IMPORT_RECORDATORIO", "DIST_PROGRAMACION", "CAMION_CARGADO", "DIST_LLEGADA", "DIST_ENTREGADO",
                      "DIST_AVANCE_RUTA", "CERTIFICADO_LISTO"}

# Incidencias (IF §12.3) organizadas por tipo y subtipo (observaciones al demo v0.5, 13-oct).
# "Llegada tarde" y "rechazo por cita fuera de hora" son la misma incidencia.
INCIDENT_GROUPS = [("CALIDAD", "Calidad"), ("LOGISTICA", "Logística"), ("CLIENTE", "Cliente / Comercial")]
INCIDENT_SUBTYPES = [
    # código, nombre, tipo
    ("INFESTACION_INTERNA", "Infestación interna", "CALIDAD"),
    ("INFESTACION_EXTERNA", "Infestación externa", "CALIDAD"),
    ("FUERA_CARACTERISTICAS", "Producto fuera de características", "CALIDAD"),
    ("RECHAZO_CALIDAD", "Rechazo por calidad", "CALIDAD"),
    ("PARTICULARIDAD_DESCARGA", "Particularidad detectada en la mercadería en la misma descarga", "CALIDAD"),
    ("LLEGADA_TARDE", "Llegada tarde / rechazo por cita fuera de hora", "LOGISTICA"),
    ("ENTREGA_PARCIAL", "Entrega parcial", "LOGISTICA"),
    ("PRODUCTO_ROTO", "Producto roto", "LOGISTICA"),
    ("RETRASO", "Retraso en ruta", "LOGISTICA"),
    ("VEHICULO_ESPERANDO", "Vehículo esperando", "LOGISTICA"),
    ("CAMBIO_RUTA", "Cambio de ruta", "LOGISTICA"),
    ("CONDUCTOR_NO_DISPONIBLE", "Falta de disponibilidad del conductor", "LOGISTICA"),
    ("INCIDENCIA_CARGA", "Incidencia durante la carga, registrada por Seguridad", "LOGISTICA"),
    ("CLIENTE_AUSENTE", "Cliente ausente", "CLIENTE"),
    ("CLIENTE_NO_RETIRA", "Cliente que no retira pedido", "CLIENTE"),
    ("RECHAZO_OTRO", "Rechazo (otro motivo)", "CLIENTE"),
    ("DEVOLUCION", "Devolución", "CLIENTE"),
    ("CANCELACION", "Cancelación", "CLIENTE"),
]
INCIDENT_TYPES = [(c, n) for c, n, _ in INCIDENT_SUBTYPES]
INCIDENT_GROUP = {c: g for c, _, g in INCIDENT_SUBTYPES}
INCIDENT_ALIASES = {"RECHAZO_CITA": "LLEGADA_TARDE"}  # registros anteriores

# Gerencia General: tipos que recibe directamente por correo por defecto (el resto en panel). IF §14.
GG_DIRECT_DEFAULT = ["INC_RECHAZO_CALIDAD"]

# ---------------------------------------------------------------------------
# Parámetros (IF §16)
# ---------------------------------------------------------------------------
PARAMS = [
    # key, valor, tipo, grupo, descripcion, estado, fuente
    ("margen_reposicion_dias", None, "int", "Reposición",
     "Margen adicional (días naturales) por posibles atrasos; aplicable por producto/material (campo en catálogo) o global.",
     "PENDIENTE", f"{IF} §7, §16, §20"),
    ("periodo_analisis_dias", 15, "int", "Reposición",
     "Período de análisis por defecto para consumo promedio (cada producto puede tener el suyo).",
     "ACTUAL", "Macro VBA 'TraerLotesStock' (PROM_15D) en PCP 2026 - J.xlsm"),
    ("factor_stock_seguridad", 0.30, "float", "Reposición",
     "Stock de seguridad como % del consumo mensual promedio observado en el Excel actual. Solo se aplica si 'usar_stock_seguridad' = sí.",
     "ACTUAL", "Rotacion de inventario - Almacenes.xlsx, hoja Reporte ('30% stk seg')"),
    ("usar_stock_seguridad", False, "bool", "Reposición",
     "Aplicar el factor de stock de seguridad proceso actual en el análisis de reposición.", "PENDIENTE", f"{IF} §16 (stock mínimo configurable)"),
    ("umbral_mayor_volumen", None, "float", "Compras",
     "Valor a partir del cual una compra se considera de mayor volumen (en la unidad elegida abajo).", "PENDIENTE", f"{IF} §7, §20; {R14}"),
    ("umbral_mayor_volumen_unidad", "KG", "str", "Compras",
     "Unidad del umbral: KG (cantidad × peso del artículo), UNIDADES o SOLES (cantidad × precio cotizado).",
     "DEFINIDO", f"{R14}: se configura en el panel"),
    ("tiempo_traslado_dias", 2, "int", "Almacén", "Plazo estimado de un traslado desde almacén externo (para comparar opciones de la OV).",
     "PROPUESTO", "Especificación funcional maestra (14-oct) §5.2: referencia inicial ~2 días"),
    ("tiempo_produccion_dias", 2, "int", "Producción", "Plazo estimado de producción (para comparar opciones de la OV).",
     "PROPUESTO", "Especificación funcional maestra (14-oct) §5.2: referencia inicial 1–2 días"),
    ("tiempo_reempaque_dias", 3, "int", "Almacén", "Plazo estimado de reempaque (para comparar opciones de la OV).",
     "PROPUESTO", "Especificación funcional maestra (14-oct) §5.2: referencia inicial 2–3 días"),
    ("variacion_compra_alerta_pct", 30, "float", "Comercial",
     "Variación (%) de la cantidad pedida por producto o presentación de un cliente que genera alerta (segunda mitad del periodo vs primera).",
     "PROPUESTO", "Observaciones al demo v0.6: alertas si el cliente pide menos o más; umbral por validar"),
    ("variacion_compra_dias", 90, "int", "Comercial", "Periodo (días) para comparar el comportamiento de compra del cliente.",
     "PROPUESTO", "Observaciones al demo v0.6; periodo por validar"),
    ("dias_picking_antes_despacho", 1, "int", "Almacén",
     "Días antes de la fecha comprometida en que el sistema preprograma el picking (nunca antes de hoy).",
     "DEFINIDO", "Observaciones al demo v0.6; confirmado por el usuario (15-oct-2026): 1 día"),
    ("dias_aviso_documentos_vehiculo", 15, "int", "Distribución",
     "Días de anticipación con que se avisa el vencimiento de SOAT, revisión técnica y demás documentos del vehículo.",
     "DEFINIDO", "Observaciones al demo v0.6; confirmado por el usuario (15-oct-2026): 15 días"),
    ("margen_km_mantenimiento", 500, "float", "Distribución",
     "Kilómetros antes del mantenimiento programado en que se avisa a Distribución.",
     "DEFINIDO", "Observaciones al demo v0.6; confirmado por el usuario (15-oct-2026): 500 km"),
    ("capacidad_lineas", [
        {"grupo": "IQ+CIMB", "proceso": "SELECCION", "lineas": ["CIMBRIA"], "kg_dia": 25500},
        {"grupo": "TRUER", "proceso": "SELECCION", "lineas": ["TRUER"], "kg_dia": 12750},
        {"grupo": "SEL. MANUAL", "proceso": "SELECCION", "lineas": ["SEL_MANUAL"], "kg_dia": 4250},
        {"grupo": "RAUMAK 1 Y 2", "proceso": "ENVASADO", "lineas": ["R1", "R2"], "kg_dia": 18700},
        {"grupo": "RAUMAK 3", "proceso": "ENVASADO", "lineas": ["R3"], "kg_dia": 29750},
        {"grupo": "ENV. MANUAL", "proceso": "ENVASADO", "lineas": ["ENV_MANUAL"], "kg_dia": 2550}], "list", "Producción",
     "Capacidad por línea (kg/día) por proceso. RAUMAK 1 y 2 comparten la capacidad del grupo. La programación de "
     "producción verifica la carga del grupo contra esta capacidad ajustada a la jornada del día.",
     "DEFINIDO", "Tabla de capacidades enviada por el usuario (14-oct y reenviada el 15-oct-2026 para configurarla; "
     "correspondencia IQ+CIMB = Cimbria, RAUMAK 1 y 2 = R1 y R2, RAUMAK 3 = R3)"),
    ("dias_operacion", {"0": 1, "1": 1, "2": 1, "3": 1, "4": 1, "5": 0.5, "6": 0}, "dict", "Producción",
     "Fracción de jornada operativa por día de la semana (0 = lunes … 6 = domingo) para calcular la capacidad del periodo.",
     "DEFINIDO", "Decisión del usuario (15-oct-2026): sábados hasta mediodía; domingos no se opera"),
    ("feriados", [], "list", "Producción",
     "Feriados del año: [{fecha, nombre, se_trabaja}]. Se cargan cada año (Excel o PDF) en Configuración → Feriados; un "
     "feriado marcado «se trabaja» cuenta como día normal.",
     "DEFINIDO", "Decisiones del usuario (15 y 16-oct-2026): feriados no se opera; la lista se sube anualmente y hay "
     "feriados que sí se trabajan según la necesidad"),
    ("plazo_max_reserva_dias", 7, "int", "Almacén",
     "Plazo máximo de reserva por el espacio físico del almacén: el stock de una OV se reserva recién desde esta cantidad de "
     "días antes de la fecha comprometida (antes solo se calcula la cobertura proyectada) y se alerta si una reserva supera el plazo.",
     "DEFINIDO", "Decisión del usuario (14-oct-2026): 'Plazo máximo de reserva 7 días por el espacio físico de almacén'"),
    ("tipos_compra_requieren_go", ["MP", "GR"], "list", "Compras",
     "Tipos de artículo cuya compra requiere SIEMPRE la aprobación de Gerencia de Operaciones, sin importar el volumen.",
     "DEFINIDO", "Decisión del usuario (14-oct-2026): 'compras materia prima requiere autorización de Gerencia de Operaciones sí o sí'; "
     "observaciones al demo v0.6: también las de granel (GR)"),
    ("mayor_volumen_requiere_go", True, "bool", "Compras",
     "La compra de mayor volumen requiere aprobación de Gerencia de Operaciones (además del Jefe de Logística).",
     "DEFINIDO", f"{IF} §7; {R14}: configuración automática Gerencia de Operaciones"),
    ("merma_pct_global", None, "float", "Producción",
     "Porcentaje de merma por defecto (el catálogo de producto/material puede tener uno propio).", "PENDIENTE", f"{IF} §8.1, §16, §20"),
    ("prefijos_no_material_bom", ["RE-"], "list", "Producción",
     "Prefijos de componentes BOM que no son materiales inventariables (mano de obra, costo CIF). No se verifican contra stock.",
     "PROPUESTO", "LISTA DE MATERIALES 2026.xlsx (RE-xxx = 'MANO DE OBRA' / 'COSTO CIF')"),
    ("umbral_merma_pct", None, "float", "Producción",
     "Merma real (%) a partir de la cual se alerta 'merma fuera de parámetros'.", "PENDIENTE", f"{IF} §14"),
    ("cortes_preparacion", [], "list", "Almacén",
     "Horarios de corte (HH:MM) que organizan la preparación.", "PENDIENTE", f"{IF} §4.9, §16"),
    ("tiempos_preparacion", {"PEQUENO": "20-30 min", "MEDIANO": "1 h - 1 h 30", "GRANDE": "4 h (requiere 2 días de anticipación)"},
     "dict", "Almacén", "Tiempos de preparación iniciales por tamaño de pedido (provisionales; medir y ajustar).",
     "ACTUAL", "Diagrama de proceso actual L5 (Revisar el stock físico vs. lo solicitado); IF §20"),
    ("umbrales_tamano_pedido_kg", None, "dict", "Almacén",
     "Límites en kg para clasificar pedido pequeño/mediano/grande.", "PENDIENTE", "No definido en la documentación"),
    ("umbral_alerta_preparacion_pct", 80, "int", "Almacén", "Avance de preparación que dispara la alerta.", "DEFINIDO", f"{IF} §14"),
    ("orden_prioridad", ["fecha_compromiso", "penalidad", "completitud", "urgencia"], "list", "Almacén",
     "Criterios de prioridad en el orden aplicado. 'penalidad': a igual fecha, primero el cliente con penalidades más "
     "severas (lista de clientes con penalidades). Validado el 13-oct (R3).",
     "DEFINIDO", f"{IF} §1, §5, §12.1; {R14} (lista de clientes con penalidades para priorizar)"),
    ("peso_penalidad", {"RETIRO_PROVEEDOR": 5, "FECHA_ENTREGA": 4, "FILL_RATE": 4, "ENTREGA_PARCIAL": 3,
                        "RUPTURA_STOCK": 3, "VENTANA_HORARIA": 2, "PESO": 2, "PALETIZADO": 2, "DOCUMENTOS": 1,
                        "NO_CONFORMIDADES": 1}, "dict", "Almacén",
     "Peso de cada tipo de penalidad del cliente para la prioridad (suma). Validados el 13-oct (R3).",
     "DEFINIDO", f"{R14}; respuesta del 13-oct (R3)"),
    ("aplicar_vida_util_cliente", True, "bool", "Almacén",
     "V170: la «vida útil» de la lista de clientes es el plazo MÁXIMO desde la producción (PT 6 meses, MP 12-14; admite excepciones "
     "como '6 MESES HARINAS'): la reserva y el picking excluyen lotes que lo pasan.", "DEFINIDO",
     f"{R14}; respuesta del 13-oct (R1)"),
    ("almacen_transito_produccion", "ALM-003", "str", "Producción",
     "Almacén virtual de tránsito donde Producción deja el producto terminado hasta la validación de Almacén.",
     "DEFINIDO", f"{R12} Q5"),
    ("uso_almacen_por_tipo", {"PT": "PT", "GR": "MP_INSUMOS", "MP": "MP_INSUMOS", "INSUMO": "MP_INSUMOS"}, "dict", "Almacén",
     "Almacén principal según tipo de artículo (TIPO de la tabla DATA: PT/GR/MP; insumos EN-/SU- = INSUMO).",
     "DEFINIDO", f"{IF} §6.2 (1560 = PT; 1524 = materia prima, granel e insumos)"),
    ("politica_lotes", "FEFO", "str", "Almacén",
     "Orden de consumo de lotes al reservar (FEFO = primero en vencer, primero en salir).", "PROPUESTO", f"{IF} §22 (respetar lote y vencimiento)"),
    ("dias_vencimiento_proximo", None, "int", "Almacén", "Días previos al vencimiento para alertar.", "PENDIENTE", "No definido"),
    ("estado_lote_nuevo_carga", "PENDIENTE_REVISION", "str", "Almacén",
     "Estado de los lotes nuevos que trae una carga SAP posterior a la base inicial: quedan pendientes de revisión de "
     "Calidad (no se reservan hasta liberarse).", "DEFINIDO", f"{IF} §6.1; {R13} Q6"),
    ("carga_autorizada_verifica", True, "bool", "Almacén",
     "Una carga revisada y autorizada marca los lotes como verificados (hasta que un conteo registre diferencias).",
     "PROPUESTO", f"{IF} §6.3-6.4"),
    ("reevaluar_tras_carga", True, "bool", "Almacén",
     "Reevaluar automáticamente OV con faltantes (por prioridad) al ingresar stock.", "PROPUESTO", f"{IF} §1, §6.3"),
    ("bloquear_salida_con_discrepancia", True, "bool", "Distribución",
     "Una discrepancia carga vs guía bloquea la salida; el Jefe o el Coordinador de Logística puede aprobar la salida "
     "mientras se resuelve la guía.", "DEFINIDO", f"{IF} §12.2; {R12} Q8"),
    ("margen_por_proveedor", {}, "dict", "Reposición",
     "Días de margen adicional por proveedor habitual del artículo ({proveedor: días}); prevalece sobre el margen global.",
     "DEFINIDO", f"{IF} §16; {R14}: configurable en el panel"),
    ("excepciones_bom", {}, "dict", "Producción",
     "Excepciones a la proporcionalidad lineal: {producto: {componente: cantidad fija por orden}}; esa cantidad no se "
     "escala con el tamaño de la orden.", "DEFINIDO", f"{IF} §20; {R14}: configurable en el panel"),
    ("conversiones_calidad_permitidas", [], "list", "Calidad",
     "Conversiones de calidad permitidas en reempaque, como 'EXTRA>SUPERIOR'. Vacío = todas se proponen para evaluación de Calidad.",
     "DEFINIDO", f"{IF} §9.2; {R14}: configurable en el panel"),
    ("clasificacion_abc_pct", {"A": 80, "B": 95}, "dict", "Reposición",
     "Clasificación ABC por consumo acumulado del período de análisis: A hasta el % indicado, B hasta su %, C el resto.",
     "PROPUESTO", f"Excel de rotación (A/B/C); {R14}: configurable en el panel"),
    ("orden_asignacion_flota", ["PROPIO", "TERCERO", "EXTERNO"], "list", "Distribución",
     "Orden en que la propuesta de rutas asigna unidades (propias, de terceros, transporte externo).",
     "DEFINIDO", f"{IF} §12.1; {R14}: configurable en el panel"),
    ("vehiculos_por_zona", {}, "dict", "Distribución",
     "Restricción opcional de unidades por zona: {zona o distrito: [placas]}. Vacío = cualquier unidad.",
     "DEFINIDO", f"{IF} §12.1; {R14}: configurable en el panel"),
    ("horas_max_sin_carga", {"STOCK": 12, "OV": 12, "LIQUIDACION": 12, "SALIDAS": 24}, "dict", "Sistemas",
     "Horas máximas desde la última carga autorizada de cada tipo antes de alertar (2 cortes al día = 12 h).",
     "DEFINIDO", f"{R14}: diario, 2 cortes al día como mínimo"),
    ("responsable_carga", {"STOCK": ["COORD_ALMACEN", "COORD_ALMACEN_MP"], "OV": ["ASIST_VENTAS"],
                           "LIQUIDACION": ["ASIST_PRODUCCION"], "SALIDAS": ["COORD_ALMACEN"]}, "dict", "Sistemas",
     "Área (roles) que genera y sube cada exportación de SAP; recibe la alerta de carga desactualizada.",
     "PROPUESTO", f"{R14}: 'cada área'"),
    ("correo_habilitado", False, "bool", "Sistemas",
     "Enviar alertas por correo. Hoy no hay servidor de correo: las alertas quedan en el sistema.", "DEFINIDO", f"{R14}"),
    ("retencion_datos_personales_dias", None, "int", "Sistemas",
     "Días que se conservan fotos de entrega y datos personales de conductores antes de depurarlos. Vacío = no se depura. "
     "Debe fijarse según lo que permita la Ley 29733 y las normas aplicables (validación legal).", "PENDIENTE", f"{R14}"),
    ("tolerancia_discrepancia_guia", 0, "float", "Distribución",
     "Diferencia (unidades) entre guía y carga que se tolera sin considerarla discrepancia.", "PENDIENTE", f"{R12} Q8 (tolerancia no indicada)"),
    ("zonas_distrito", {}, "dict", "Distribución",
     "Agrupación de distritos en zonas de reparto (si está vacío se agrupa por distrito).", "PENDIENTE", f"{IF} §12.1"),
    ("capacidad_externo_kg", [2000, 25000], "list", "Distribución",
     "Rango de capacidad de transportes externos (kg).", "ACTUAL", "Imagen tabla de transportes (2 TN a 25 TN)"),
    ("otif_definicion", "SALIDA", "str", "Indicadores",
     "OTIF = pedido que sale del almacén completo y a tiempo (la variante ENTREGA queda como referencia).", "DEFINIDO", f"{IF} §17; {R12} Q2"),
    ("etapa_por_incidencia", {"SALIDA_INCOMPLETA": "Abastecimiento (stock, producción, compras)",
                              "SALIDA_TARDIA": "Preparación y despacho", "RECHAZO_CALIDAD": "Calidad", "PARTICULARIDAD_DESCARGA": "Almacén (preparación/carga)",
                              "INCIDENCIA_CARGA": "Almacén (preparación/carga)", "INFESTACION_INTERNA": "Calidad",
                              "INFESTACION_EXTERNA": "Calidad", "FUERA_CARACTERISTICAS": "Calidad", "PRODUCTO_ROTO": "Distribución",
                              "LLEGADA_TARDE": "Distribución", "RETRASO": "Distribución", "VEHICULO_ESPERANDO": "Distribución",
                              "CAMBIO_RUTA": "Distribución", "CONDUCTOR_NO_DISPONIBLE": "Distribución",
                              "CLIENTE_AUSENTE": "Cliente / Comercial", "CLIENTE_NO_RETIRA": "Cliente / Comercial",
                              "CANCELACION": "Cliente / Comercial", "ENTREGA_PARCIAL": "Distribución",
                              "DEVOLUCION": "Sin clasificar", "RECHAZO_OTRO": "Sin clasificar"},
     "dict", "Indicadores",
     "Etapa del proceso a la que se atribuye cada motivo de rechazo/incidencia en el análisis del fill rate.",
     "PROPUESTO", f"{R12} Q2 ('identificar en qué parte del proceso están los mayores errores')"),
    ("ambito_gerencia_operaciones", ["Almacén", "Distribución", "Logística", "Producción", "Calidad", "Compras",
                                    "Importaciones", "Seguridad", "Comercial", "Gerencia"], "list", "Alertas",
     "Áreas cuyas alertas ve Gerencia de Operaciones.", "PENDIENTE", f"{IF} §14 ('alertas de su ámbito')"),
    ("acceso_completo_omite_aprobaciones", False, "bool", "Seguridad",
     "Gerencia General tiene acceso completo y puede aprobar en nombre de otros roles (queda auditado como tal); Sistemas tiene "
     "acceso completo pero no aprueba. Ningún paso se omite.", "DEFINIDO", f"{IF} §15; {Q4}"),
    ("parcial_aprobadores", ["GERENCIA_OPERACIONES", "JEFE_LOGISTICA"], "list", "Logística",
     "Roles que pueden aprobar el despacho parcial. Gerencia General puede aprobar en nombre de ellos.", "DEFINIDO", Q3),
    ("parcial_modo", "CUALQUIERA", "str", "Logística",
     "CUALQUIERA: basta la aprobación de uno de los roles; TODOS: deben aprobar todos.", "DEFINIDO",
     f"{Q3}: 'Gerencia de Operaciones o Jefe de Logística' (12-oct)"),
    ("presolicitudes_automaticas", True, "bool", "Almacén",
     "Ante un faltante el sistema genera la pre-solicitud de la primera opción viable (las personas aprueban).",
     "DEFINIDO", f"{TOBE}; {R12} Q15"),
    ("orden_presolicitudes", ["PRODUCCION", "REEMPAQUE", "TRASLADO", "COMPRA"], "list", "Almacén",
     "Orden de preferencia de la pre-solicitud automática; si la primera opción no cubre todo, el saldo pasa a la siguiente.",
     "DEFINIDO", f"{R12} Q15: producir, reempaque, traslado desde almacén externo, compra"),
    ("alcance_almacen_por_rol", {"COORD_ALMACEN": ["ALM-001", "ALM-003"] + VIRTUALES, "COORD_ALMACEN_MP": ["EXT-002"],
                                 "COORD_LOGISTICA": VIRTUALES, "JEFE_LOGISTICA": VIRTUALES}, "dict", "Almacén",
     "Almacenes que maneja cada rol: solo actúa sobre los suyos (los no asignados, como los alternativos, los opera "
     "cualquier coordinador). 'PRO-*' abarca todos los códigos que empiezan con PRO-. Las alertas de almacén se dirigen "
     "al coordinador del almacén involucrado.", "DEFINIDO",
     f"{R12} Q17 (1560 y 1524); {R13} Q5 (virtuales: Coord. 1560, Coord. y Jefe de Logística) y Q17 (alternativos: cualquiera)"),
    ("vistos_buenos_salida", ["SEGURIDAD", "AUX_DESPACHO", "LIDER_ALMACEN"], "list", "Distribución",
     "Roles cuya autorización y visto bueno requiere la salida del camión (el Líder Operativo da el último).",
     "DEFINIDO", f"{R13} Q16"),
    ("canal_precio_por_grupo", {"MAYORISTA": "MAYORISTA", "INSTITUCIONAL": "INSTITUCIONAL", "CUENTAS CLAVE": "CUENTAS CLAVE",
                                "MARCA BLANCA": "MARCA BLANCA", "CATERING": "CATERING",
                                "HOTELES - RESTAURANTES": "HOTELES - RESTAURANTES", "AUTOSERVICIOS": "AUTOSERVICIOS",
                                "ENTRETENIMIENTO": "ENTRETENIMIENTO", "E-COMMERCE": "E-COMMERCE",
                                "DISTRIBUIDORES": "DISTRIBUIDORES"}, "dict", "Comercial",
     "Columna de la lista de precios mínimos que corresponde a cada grupo de cliente. OFICINA, CANASTERIA y MINORISTA (presentes en "
     "las OV) no tienen columna en la lista: sus OV quedan sin precio hasta definirlo.", "PROPUESTO",
     f"{R13} Q11; columnas de PRICE_LIST_OCT-NOV_26 y 'Grupo de cliente' de la exportación OVS"),
    ("margen_alerta_precio_pct", 0, "float", "Comercial",
     "La alerta salta si el precio de venta está por debajo del mínimo de lista o a menos de este % por encima "
     "('en el límite'). Con 0 se alerta solo si es igual o menor al mínimo.", "PENDIENTE",
     f"{R13} Q11 ('alertar si está en el límite o por debajo')"),
    ("lista_granel_canales", [CANAL_GRANEL], "list", "Comercial",
     "Canales de precio que usan la lista 'Mayorista granel' (mínimo por kg y por saco). La lista se elige por el canal del "
     "cliente: granel (sin proceso de empaque) o presentaciones (lista por canal).", "DEFINIDO",
     f"{R14}: 'son por el tipo de canal'"),
    ("aviso_vencimiento_lista_dias", 7, "int", "Comercial",
     "Días antes del vencimiento de una lista de precios en que se avisa al Jefe Comercial (no se bloquea su uso).",
     "PROPUESTO", f"{R14}"),
    ("retener_ov_bajo_minimo", True, "bool", "Comercial",
     "La OV con precio en el límite o bajo el mínimo queda detenida (no se prepara ni despacha) hasta su confirmación.",
     "DEFINIDO", f"{R14}"),
    ("programar_ruta_automatica", True, "bool", "Distribución",
     "Al quedar una OV completa (o con parcial aprobado) el sistema la programa automáticamente en la mejor ruta propuesta.",
     "DEFINIDO", "Diagrama de procesos COPROD-ONE: 'Programar automáticamente la mejor ruta para el despacho'"),
    ("certificado_previo_al_picking", False, "bool", "Calidad",
     "Pre-elaborar los certificados al quedar la OV completa (antes del picking). Desactivado: el precertificado se emite "
     "después del picking, con los lotes realmente picados.",
     "DEFINIDO", "Diagrama de procesos COPROD-ONE; obs. demo v0.7 (15-oct-2026): 'el precertificado solo se emite después del picking'"),
    ("documentos_salida", ["GUIA", "FACTURA", "CERTIFICADO"], "list", "Distribución",
     "Documentos que Seguridad verifica por pedido antes de autorizar la salida (certificado = aprobado por Calidad).",
     "DEFINIDO", "Diagrama de procesos COPROD-ONE: Seguridad 'Documentos completos?' / reportar faltantes a distribución, facturación y calidad"),
    ("empresa_razon_social", "CORPORACION PRODUCTIVA S.A.C.", "str", "Certificados", "Procesado por (certificados).", "DEFINIDO",
     "Certificados N°CP2026-PT3756 / MP276 / CA0764"),
    ("empresa_ruc", "20517540341", "str", "Certificados", "RUC del emisor (certificados).", "DEFINIDO", "Certificados N°CP2026-*"),
    ("autorizacion_sanitaria", "Nº000502- MIDAGRI-SENASA-LIMA CALLAO", "str", "Certificados",
     "Autorización sanitaria (los modelos muestran 'MIDAGRI' y 'MINAGRI'; confirmar).", "PENDIENTE", "Certificados N°CP2026-MP276 y PT3756"),
    ("conceptos_costo_importacion", ["Flete internacional", "Seguro", "Derechos y aranceles", "Agente de aduanas",
                                     "Almacenaje / depósito temporal", "Transporte local", "Otros"], "list", "Compras",
     "Conceptos sugeridos para los costos asociados a la importación (lista editable).", "PROPUESTO",
     "Observaciones al demo v0.5 (13-oct): en importaciones tener en cuenta el contenedor, el lugar de almacenamiento y los costos asociados"),
    ("pct_externo_alerta", 30, "float", "Distribución",
     "En el informe de distribución se recomienda revisar la flota cuando el % de rutas con transporte externo supera este valor.",
     "PROPUESTO", "Observaciones al demo v0.5 (13-oct): cuántos fueron con transporte propio y cuántos con externo"),
    ("tiempo_por_parada_min", 30, "int", "Distribución", "Minutos de descarga por parada para el tiempo estimado de la ruta.",
     "PROPUESTO", "Observaciones al demo v0.5 (13-oct): tiempo estimado de la ruta"),
    ("tiempo_traslado_base_min", 45, "int", "Distribución",
     "Minutos por tramo cuando no hay servicio de mapas configurado (estimación sin tráfico).", "PROPUESTO",
     "Observaciones al demo v0.5 (13-oct): tiempo estimado de la ruta"),
    ("umbral_trafico_pct", 25, "float", "Distribución", "% de tiempo adicional por tráfico a partir del cual se alerta.",
     "PROPUESTO", "Observaciones al demo v0.5 (13-oct): alertas de tráfico"),
    ("dias_aviso_fumigacion", [7, 3, 0], "list", "Calidad",
     "Días de anticipación de los avisos de fumigación a Calidad.", "DEFINIDO", "Observaciones al demo v0.5 (13-oct)"),
    ("prefijos_desmedro_bom", ["ME-"], "list", "Producción",
     "Prefijos de los artículos de desmedro (= merma) en la lista de materiales; no se tratan como material a consumir.",
     "DEFINIDO", "LISTA DE MATERIALES 2026 (componentes 'X - DESMEDRO'); observaciones al demo v0.5 (13-oct)"),
    ("tolerancia_merma_pp", 1, "float", "Producción",
     "Diferencia (puntos porcentuales) entre merma ejecutada y proyectada a partir de la cual se marca la desviación.",
     "PROPUESTO", "Observaciones al demo v0.5 (13-oct): contrastar merma proyectada vs ejecutada"),
    ("margen_minimo_reporte_pct", 10, "float", "Comercial",
     "En el informe comercial se recomienda revisar los productos con margen menor a este %.", "PROPUESTO",
     "Observaciones al demo v0.5 (13-oct): margen promedio y por producto"),
    ("margen_alerta_costo_mercado_pct", 0, "float", "Comercial",
     "Alerta cuando el precio de mercado supera al costo por kg en menos de este % (0 = solo si el costo supera al mercado).",
     "PROPUESTO", "Respuestas del 13-oct (R4)"),
    ("tendencia_mercado_umbral_pct", 5, "float", "Comercial",
     "Variación del precio de mercado (último vs promedio de 90 días) a partir de la cual se considera alza o baja.",
     "PROPUESTO", "Respuestas del 13-oct (R4: tendencias)"),
    ("antiguedad_max_precio_mercado_dias", 45, "int", "Comercial",
     "Antigüedad máxima del precio de mercado antes de recomendar su actualización.", "PROPUESTO", "Respuestas del 13-oct (R5)"),
    ("retener_ov_bajo_costo", True, "bool", "Comercial",
     "La OV con precio menor al costo queda detenida hasta la confirmación del Coordinador o Jefe Comercial.", "DEFINIDO",
     "Respuestas del 13-oct (R4): ninguna venta por debajo del costo"),
    ("series_certificado", {"PT": "PT", "MQ": "PT", "AB": "PT", "MP": "MP", "GR": "MP"}, "dict", "Certificados",
     "Tipo/serie de certificado por tipo de artículo (CP{año}-{serie}{correlativo}). Tipos con formato propio: PT, MP y CA.",
     "DEFINIDO", "Certificados N°CP2026-PT3756 / MP276 / CA0764; respuesta 13-oct (diversos tipos de certificado)"),
    ("tipo_certificado_por_marca", {"COSECHA ANDINA": "CA"}, "dict", "Certificados",
     "Marca que usa un tipo de certificado propio (prevalece sobre el tipo de artículo). Calidad puede regenerar un borrador con otro tipo.",
     "PROPUESTO", "Certificado N°CP2026-CA0764 (marca COSECHA ANDINA); criterio de la serie CA no documentado"),
    ("humedad_maxima_por_tipo", {"PT": 15, "CA": 21}, "dict", "Certificados",
     "Especificación de humedad máxima (%) que se propone en el certificado según su tipo; editable en el borrador.",
     "PROPUESTO", "Certificados PT3756 (MAX. 15%) y CA0764 (MÁX. 21 %); MP276 no muestra especificación"),
    ("referencias_ntp", {"FRIJOL": "NTP-205.015.2015 LEGUMINOSAS DE GRANO SECO. Frijol",
                         "LENTEJA": "NTP-205.022.2014 LEGUMINOSA. Lenteja"}, "dict", "Certificados",
     "Norma técnica de referencia por producto base (se busca la palabra en el producto declarado). Productos sin norma: Calidad la completa.",
     "PROPUESTO", "Certificados PT3756 (frijol) y MP276 (lenteja)"),
    ("certificado_firmante", {"nombre": "", "cargo": "Jefe de Aseguramiento de Calidad"}, "dict",
     "Certificados", "Firmante del certificado. La imagen de la firma no se guarda en el repositorio: la carga Sistemas en el servidor "
     "y se imprime solo en certificados aprobados.", "DEFINIDO", "Certificados N°CP2026-PT3756 / MP276 / CA0764"),
    ("documentos_pie", ["Av. Aviación Nº1560 - La Victoria - Lima / Telf: 303-6446 / Cel.: 998 256 589 / 984 173 183",
                        "E-mail: ventas1@corporacionproductiva.com / ventas2@corporacionproductiva.com",
                        "ventas3@corporacionproductiva.com / gvila@corporacionproductiva.com",
                        "www.corporacionproductiva.com / www.cosechaandina.com"], "list", "Documentos",
     "Pie de página de los documentos impresos (certificado).", "DEFINIDO", "Certificados N°CP2026-* (membrete)"),
    ("empresa_razon_social_completa", "CORPORACION PRODUCTIVA SOCIEDAD ANONIMA CERRADA", "str", "Documentos",
     "Razón social en la cabecera de la OV.", "DEFINIDO", "Formato de OV N° 1635389 (foto, 13-oct)"),
    ("empresa_direccion", ["AV. AVIACION NRO. 1560 (FRENTE AL GRIFO PRIMAX)", "LIMA - LIMA - LA VICTORIA"], "list", "Documentos",
     "Dirección del emisor en la cabecera de la OV y guía.", "DEFINIDO", "Formato de OV N° 1635389 (foto, 13-oct)"),
    ("ov_cuentas_bancarias", [
        {"banco": "BBVA", "soles": "0011-0163-37-0100043731 CÓDIGO DE RECAUDO (6721)", "dolares": "0011-0163-0100043758"},
        {"banco": "BCP", "soles": "194-2211886-0-81", "dolares": "194-2190284-1-89"},
        {"banco": "Banco de la Nación", "soles": "00-098-054618 (CUENTA DE DETRACCIONES)", "dolares": "-"},
        {"banco": "Scotiabank", "soles": "000-2171108", "dolares": "000-5130001"},
        {"banco": "BanBif", "soles": "7000729570", "dolares": "7000729589"},
        {"banco": "Interbank", "soles": "200-3004622764", "dolares": "200-3004622771"}], "list", "Documentos",
     "Cuentas bancarias impresas en la OV.", "DEFINIDO", "Formato de OV N° 1635389 (foto, 13-oct)"),
    ("ov_instrucciones_pago", ["Instrucciones de pago para clientes de provincia:",
                               "Realizar el depósito a nuestra cuenta con el código de recaudo \"6721\".",
                               "Si paga por aplicativo, seleccionar \"Pago de servicios\" y colocar como nombre de empresa Corporación Productiva.",
                               "Detracciones: Realizar el abono únicamente a nuestra cuenta del Banco de la Nación."], "list", "Documentos",
     "Instrucciones de pago impresas en la OV.", "DEFINIDO", "Formato de OV N° 1635389 (foto, 13-oct)"),
    ("ov_servicios_asistencia", [{"telefono": "+51 959 393 886", "area": "Asistencia Logistica"},
                                 {"telefono": "+51 971 442 700", "area": "Asistencia Calidad"}], "list", "Documentos",
     "Servicios de asistencia impresos en la OV.", "DEFINIDO", "Formato de OV N° 1635389 (foto, 13-oct)"),
    ("muestreo_tiempo_min_por_lote", 30, "int", "Calidad", "Tiempo orientativo de muestreo por lote en reempaque.", "ACTUAL",
     f"{IF} §9.2 (orientativo)"),
]

# Plazos de reposición (IF §7) – días naturales.
LEAD_TIMES = [
    ("Bobinas", 25, 30, None, None, "Bobinas"),
    ("Bobinas", 30, 40, 11, 12, "Bobinas en campaña de canastería (noviembre–diciembre)"),
    ("GR y MP", 5, 7, None, None, "Granel y materia prima"),
    ("Harinas", 7, 10, None, None, "Harinas"),
    ("Film", 2, 5, None, None, "Film"),
    ("Sacos sin estampado", 1, 2, None, None, "Sacos sin estampado"),
    ("Sacos con estampado", 5, 7, None, None, "Sacos con estampado"),
    ("Ribbons", 2, 5, None, None, "Ribbons"),
    ("Etiquetas adhesivas", 2, 5, None, None, "Etiquetas adhesivas"),
]

# Almacenes (IF §6.2; correspondencia código SAP ↔ nombre operativo: hoja 'stock almacenes' de Rotación de inventario)
WAREHOUSES = [
    # code, nombre, uso, prioridad, reservable, fuente, observacion
    ("ALM-001", "1560", "PT", 1, True, f"{IF} §6.2; Rotacion de inventario (1560 = ALM-001)", "Prioridad para stock actual de producto terminado."),
    ("EXT-002", "1524", "MP_INSUMOS", 1, True, f"{IF} §6.2; Rotacion de inventario (1524 = EXT-002)", "Materia prima, granel e insumos."),
    ("EXT-001", "767", "ALTERNATIVO", 2, True, f"{IF} §6.2 (Ext-001 = almacén 767)", "Alternativo: Logística decide; no hay traslado automático."),
    ("EXT-005", "Trujillo 1", "ALTERNATIVO", 3, True, f"{IF} §6.2", "En el Excel de rotación figura como 'Atsac 1' (nombre a confirmar)."),
    ("EXT-010", "Trujillo 2", "ALTERNATIVO", 4, True, f"{IF} §6.2", "En el Excel de rotación figura como 'Atsac 2' (nombre a confirmar)."),
    ("EXT-014", "Isabelita", "ALTERNATIVO", 5, True, f"{IF} §6.2", ""),
    ("ALM-003", "Tránsito de Producción", "TRANSITO_PRODUCCION", 90, False, f"{R12} Q5",
     "Almacén virtual: producto terminado por Producción hasta que Almacén lo valida y pasa a ALM-001."),
    ("ALM-010", "No se utiliza", "NO_UTILIZADO", 99, False, f"{R12} Q5", "Almacén virtual no utilizado."),
] + [(c, f"Virtual {c}", "VIRTUAL", 95, False, f"{R13} Q5", "Almacén virtual (no reservable); lo manejan Coord. 1560, Coord. y Jefe de Logística.")
     for c in VIRTUALES if not c.endswith("*")] + [
]

# Líneas de producción (PDF de formatos de producción). Capacidad no documentada.
PRODUCTION_LINES = [
    ("R1", "RAUMAK 1 (envasado automático R1)", "ENVASADOS R1 R2 Y R3.pdf; tabla de capacidades (15-oct-2026)"),
    ("R2", "RAUMAK 2 (envasado automático R2)", "ENVASADOS R1 R2 Y R3.pdf; tabla de capacidades (15-oct-2026)"),
    ("R3", "RAUMAK 3 (envasado automático R3)", "ENVASADOS R1 R2 Y R3.pdf; tabla de capacidades (15-oct-2026)"),
    ("TRUER", "TRUER (selección)", "LINEA TRUER.pdf; tabla de capacidades (15-oct-2026)"),
    ("CIMBRIA", "IQ+CIMB (selección Cimbria)", "Linea cimbria.pdf; tabla de capacidades (15-oct-2026)"),
    ("SEL_MANUAL", "SEL. MANUAL (selección manual)", "SEL-MANUAL.pdf; tabla de capacidades (15-oct-2026)"),
    ("ENV_MANUAL", "ENV. MANUAL (envasado manual)", "Tabla de capacidades (14 y 15-oct-2026)"),
]
# V88 (01-dic-2026): tipo de proceso de cada línea y tipos de producto que genera ([] = sin restricción). Indicación de
# Producción: «raumak 1 y 2; raumak 3 y env manual SOLO generan PT y MQ». Las líneas nuevas se agregan desde el módulo.
LINEAS_TIPOS = {"R1": ("ENVASADO", ["PT", "MQ"]), "R2": ("ENVASADO", ["PT", "MQ"]), "R3": ("ENVASADO", ["PT", "MQ"]),
                "TRUER": ("SELECCION", []), "CIMBRIA": ("SELECCION", []), "SEL_MANUAL": ("SELECCION", []),
                "ENV_MANUAL": ("ENVASADO", ["PT", "MQ"])}

# Límites críticos de humedad PCC1 (REG-HACCP-CAL-002)
PCC1_HUMEDAD = [
    ("QUINUA_CANIHUA_MOTE", "Quinua y cañihua, maíz mote", 12.5),
    ("PAPA_SECA_CEBADA_TOSTADA", "Papa seca y cebada tostada", 10.0),
    ("TRIGO_CEBADA_CRUDA", "Trigo, cebada cruda", 14.5),
    ("MAIZ_AMILACEO", "Maíz amiláceo", 14.0),
    ("OTROS", "Otros productos", 15.0),
]

# Especificación de defectos 'Calidad superior' (REG-CAL-005, ref. NTP 205.015:2015). Máximos en %.
SPEC_CALIDAD_SUPERIOR = {
    "humedad": 15.0, "grano_enfermo": 0.0, "grano_picado": 2.0, "grano_partido": 2.0, "grano_arrugado": 2.0,
    "materias_extranas": 0.08, "variedad_contrastante": 2.0, "total_defectos": 8.08,
}

# Criterios de peso (REG-CAL-003). nominal_kg -> (objetivo, min, max). 50 kg queda pendiente (texto inconsistente en el formato).
CRITERIOS_PESO = {
    0.25: (0.255, 0.250, 0.260),
    0.5: (0.505, 0.500, 0.510),
    5.0: (5.025, 5.000, 5.050),
}
CRITERIO_PESO_PENDIENTE = "50 kg: el formato indica '50.08 kg < 5.0 Kg >5.010 kg' (inconsistente); requiere confirmación de Calidad."

# Fases de importación para demostración (las fases reales están pendientes – IF §20)
DEMO_IMPORT_PHASES = [
    (1, "Embarque en origen", 0, 2, "IMPORTACIONES"),
    (2, "Arribo a puerto", 20, 3, "IMPORTACIONES"),
    (3, "Nacionalización / despacho aduanero", 25, 2, "IMPORTACIONES"),
    (4, "Llegada a almacén", 28, 2, "IMPORTACIONES"),
]

REPACK_TYPES = [
    ("ACTUALIZACION_FECHA", "Actualización de fecha de producción",
     "No hay materia prima, pero sí producto apto del mes anterior. Calidad muestrea bolsa y aprueba/desaprueba. Aprox. 1 h; muestreo ~30 min por lote."),
    ("CAMBIO_PRESENTACION", "Cambio de presentación",
     "No hay materia prima; se conserva la información y se cambia la presentación (p.ej. 10 kg a 5 kg). Tiempo similar; medir."),
    ("CONVERSION_CALIDAD", "Conversión de calidad",
     "No hay material de la misma calidad; se revisan conversión, SKU, lote, fecha de producción y disposición. Criterios pendientes de Calidad."),
]

# ---------------------------------------------------------------------------
# Observaciones al demo v0.7 (15-oct-2026)
# ---------------------------------------------------------------------------
O7 = "Observaciones al demo v0.7 (15-oct-2026)"
PARAMS += [
    ("canales_adicionales", [], "list", "Comercial", "Canales de precios agregados por Comercial cuando es necesario.",
     "DEFINIDO", f"{O7}: añadir canales (Coordinador de Ventas, Jefe de Ventas y Sistemas)"),
    ("grupos_cliente_adicionales", [], "list", "Comercial", "Grupos de cliente agregados (lista desplegable al registrar clientes).",
     "DEFINIDO", f"{O7}: el grupo del cliente nuevo es una lista desplegable"),
    ("empresa_correo_documentos", "facturacion2@corporacionproductiva.com", "str", "Documentos",
     "Correo que figura en la guía de remisión (formato impreso).", "DEFINIDO",
     "Formato de guía de remisión (foto del 15-oct-2026); decisión del 16-oct: usar el del modelo, modificable en Configuración"),
    ("empresa_web", "www.corporacionproductiva.com", "str", "Documentos", "Sitio web que figura en la guía de remisión.", "DEFINIDO",
     "Formato de guía de remisión (foto del 15-oct-2026); modificable en Configuración"),
    ("direccion_partida_por_almacen", {"EXT-002": "AV. AVIACION NRO. 1524 LA VICTORIA LIMA LIMA LIMA"}, "dict", "Documentos",
     "Dirección del punto de partida de la guía por almacén ({código: dirección}); si falta se usa la dirección de la empresa.",
     "DEFINIDO", "Formato de guía de remisión (foto del 15-oct-2026: despacho desde el almacén 1524); modificable en Configuración"),
    ("agrupar_presolicitudes_compra", True, "bool", "Compras",
     "Agrupar en una sola presolicitud las del mismo producto y la misma fecha de entrega (con todas sus OV de origen).",
     "DEFINIDO", f"{O7}: el sistema agrupa las solicitudes del mismo producto, misma fecha de entrega"),
    ("compra_ejecucion_requiere_go", True, "bool", "Compras",
     "La ejecución de toda compra (generar la orden) requiere la aprobación de Gerencia de Operaciones, con las cotizaciones.",
     "DEFINIDO", f"{O7}: la ejecución de la compra requiere la aprobación netamente de Gerencia de Operaciones"),
    ("cotizaciones_minimas_compra", 3, "int", "Compras",
     "Cotizaciones mínimas registradas para pedir a Gerencia de Operaciones la aprobación de la ejecución.",
     "DEFINIDO", "Decisión del usuario (16-oct-2026): 3 cotizaciones"),
    ("alerta_sonido_consulta_seg", 60, "int", "Sistemas",
     "Cada cuántos segundos la pantalla consulta si hay alertas nuevas. Suena solo para quien debe actuar, derivar o "
     "decidir; a los demás les llega como aviso sin sonido.", "PROPUESTO",
     f"{O7}; decisión del 16-oct: las frecuencias se brindan a quien debe actuar, derivar o tomar una decisión"),
    ("alerta_actualizacion_seg", 10, "int", "Sistemas",
     "Cada cuántos segundos se actualizan las pantallas de alertas y tareas abiertas con lo que hicieron los demás.",
     "PROPUESTO", f"{O7}: actualizar inmediatamente para el resto que recibió la misma alerta; frecuencia propuesta"),
    ("alerta_sonido_repetir_seg", 120, "int", "Sistemas",
     "Cada cuántos segundos se repite el sonido mientras haya alertas importantes (urgencia ALTA) sin resolver, solo para "
     "quien debe actuar, derivar o decidir.",
     "PROPUESTO", f"{O7}; decisión del 16-oct: solo a quien debe actuar, derivar o tomar una decisión"),
]

# Permisos nuevos (obs. demo v0.7). GG y Sistemas los reciben según la regla general (GG todo salvo exclusivos;
# Sistemas todo salvo aprobaciones y exclusivos), porque esa regla se calculó antes de agregarlos.
_O7_PERMS = [
    # code, nombre, módulo, tipo, roles DEFINIDOS
    ("ov.regularizar", "Regularización de OV con fecha pasada u hora transcurrida (sin reserva de stock)", "Comercial", "edicion",
     ["ASIST_VENTAS", "EJECUTIVO_VENTAS", "COORD_VENTAS", "JEFE_VENTAS"]),
    ("ov.reservas_ver", "Ver líneas, reservas y lotes de la OV", "Comercial", "consulta", None),  # None: quienes ven OV salvo Distribución
    ("canales.gestionar", "Agregar canales de precios cuando sea necesario", "Comercial", "exclusivo",
     ["COORD_VENTAS", "JEFE_VENTAS", "SISTEMAS"]),
    ("vista.total", "Visualizar todas las funciones, informes y movimientos de todas las áreas (solo consulta)", "Gerencial",
     "exclusivo", ["GERENCIA_GENERAL", "GERENCIA_OPERACIONES"]),
    ("seguridad.llegadas", "Cuadro de llegadas de compras e importaciones: validar lo que ingresa y notificar incidentes",
     "Seguridad", "edicion", ["SEGURIDAD"]),
    ("distribucion.conformidad_producto", "Dar conformidad del estado del producto en la carga (no el chofer)", "Distribución",
     "edicion", ["AUX_DESPACHO", "COORD_DISTRIBUCION", "ASIST_DISTRIBUCION", "LIDER_ALMACEN", "COORD_ALMACEN",
                 "COORD_ALMACEN_MP", "JEFE_CALIDAD", "SUPERV_CALIDAD"]),
    ("distribucion.aprobar_guia", "Aprobar la guía de remisión (pre-guía revisada)", "Distribución", "aprobacion",
     ["COORD_DISTRIBUCION", "ASIST_DISTRIBUCION"]),
]
_SIN_RESERVAS = {"COORD_DISTRIBUCION", "ASIST_DISTRIBUCION"}  # obs. demo v0.7: no ven líneas, reservas ni lotes


def _aplicar_o7():
    for code, nombre, modulo, tipo, roles in _O7_PERMS:
        if not any(p[0] == code for p in PERMISSIONS):
            PERMISSIONS.append((code, nombre, modulo, tipo))
        if roles is None:
            roles = [r for r, ps in ROLE_PERMISSIONS.items() if any(p[0] == "ov.ver" for p in ps) and r not in _SIN_RESERVAS]
        for r in roles:
            ROLE_PERMISSIONS.setdefault(r, []).append((code, "DEFINIDO", O7))
        if tipo != "exclusivo" and "GERENCIA_GENERAL" not in roles:
            ROLE_PERMISSIONS["GERENCIA_GENERAL"].append((code, "DEFINIDO", f"{O7}; regla general de Gerencia General"))
        if tipo not in ("aprobacion", "exclusivo") and "SISTEMAS" not in roles:
            ROLE_PERMISSIONS["SISTEMAS"].append((code, "DEFINIDO", f"{O7}; regla general de Sistemas"))


_aplicar_o7()
# Permisos existentes que se extienden a otros roles (obs. demo v0.7)
_O7_EXTENSIONES = {
    # la presolicitud de compra la autorizan el Jefe o el Coordinador de Logística o el Coordinador de Almacén
    "compras.aprobar_solicitud": ["COORD_LOGISTICA", "COORD_ALMACEN", "COORD_ALMACEN_MP"],
    # el prepicking considera al auxiliar de despacho o de almacén del almacén donde está el pedido
    "preparacion.registrar": ["AUX_DESPACHO"],
}
for _perm, _roles in _O7_EXTENSIONES.items():
    for _r in _roles:
        if not any(p[0] == _perm for p in ROLE_PERMISSIONS.get(_r, [])):
            ROLE_PERMISSIONS.setdefault(_r, []).append((_perm, "DEFINIDO", O7))
# Obs. demo v0.7: Gerencia de Operaciones y Gerencia General visualizan todas las funciones, reportes y movimientos de
# todas las áreas: reciben todos los permisos de consulta (incluidos los informes y la auditoría de movimientos).
for _r in ("GERENCIA_GENERAL", "GERENCIA_OPERACIONES"):
    _tiene = {p[0] for p in ROLE_PERMISSIONS[_r]}
    for _code, _n, _m, _t in PERMISSIONS:
        if (_t == "consulta" or _code.startswith("informes.") or _code.startswith("dashboard.") or _code == "auditoria.ver") \
                and _code not in _tiene:
            ROLE_PERMISSIONS[_r].append((_code, "DEFINIDO", f"{O7}: Gerencias visualizan todas las áreas"))

ALERT_TYPES += [
    ("OV_REGULARIZACION", "OV registrada como regularización", "Comercial", "Órdenes de venta", "MEDIA",
     _COM, "DEFINIDO", f"{O7}: apartado de regularización visible para Comercial",
     "Se registra una OV con fecha pasada u hora transcurrida (no reserva stock).", False),
]
ALERT_TYPES += [
    ("PICKING_LOTE_OBSERVADO", "Producto observado en el picking (rotura, infestación o contaminación)", "Calidad", "Calidad",
     "ALTA", _CAL + _ALM + ["LIDER_ALMACEN"], "DEFINIDO",
     f"{O7}: al cambiar de lote por rotura, infestación o contaminación el stock queda como producto observado",
     "El auxiliar cambia de lote en el picking por rotura o daño, infestación o contaminación.", True),
]
ALERT_TYPES += [
    ("QUIEBRE_STOCK", "Quiebre de stock: presolicitud de compra generada", "Logística", "Abastecimiento", "ALTA",
     _LOG + _ALM + ["COMPRAS"] + _GO + _PROD, "DEFINIDO",
     f"{O7}: alertar del quiebre de stock y de los tiempos de reposición al generar la presolicitud de compra",
     "Falta stock (OV o materiales para producir): se generó la presolicitud de compra con el plazo de reposición.", True),
]
ALERT_TYPES += [
    ("CALIDAD_VS_LIQUIDACION", "Lote registrado por Calidad distinto a la liquidación", "Producción", "Liquidaciones", "ALTA",
     _PROD + _CAL + _ALM, "DEFINIDO", f"{O7}: el nuevo lote registrado por Calidad se contrasta con la liquidación",
     "La cantidad del lote registrada por Calidad durante la producción no coincide con la liquidada.", True),
    ("VEHICULO_SUBSANAR", "Vehículo no está en orden: subsanar", "Distribución", "Flota", "ALTA", _DIST + ["JEFE_LOGISTICA"],
     "DEFINIDO", f"{O7}: Seguridad valida placa, chofer y que el vehículo esté en orden; si no, levanta una alerta para subsanar",
     "Seguridad registra que el vehículo no está en orden.", True),
]
ALERT_TYPES += [
    ("LLEGADA_INCIDENTE", "Incidente en la llegada de una compra o importación (Seguridad)", "Almacén", "Recepción", "ALTA",
     _ALM + ["COMPRAS", "IMPORTACIONES"] + _LOG, "DEFINIDO",
     f"{O7}: Seguridad valida lo que va ingresando y notifica ante cualquier incidente",
     "Seguridad registra una llegada no conforme (cantidad, estado, documentos, vehículo).", True),
]
ALERT_INFORMATIVAS = set(ALERT_INFORMATIVAS) | {"OV_REGULARIZACION", "QUIEBRE_STOCK"}

# ---------------------------------------------------------------------------
# Marcha blanca (respuestas del 22-oct-2026)
# ---------------------------------------------------------------------------
MB = "Marcha blanca (respuestas del 22-oct-2026)"
_AVISO_BORRADOR = (
    "AVISO DE TRATAMIENTO DE DATOS PERSONALES Y RESPONSABILIDAD DE USO (BORRADOR PARA REVISIÓN)\n\n"
    "Responsable: Corporación Productiva.\n\n"
    "1. Datos que se registran. Para operar el Módulo de Operaciones se registran su nombre, usuario, correo, cargo y "
    "área; las acciones que realiza en el sistema con su fecha y hora; y las fotografías y documentos que se cargan como "
    "evidencia (por ejemplo, de mercadería, vehículos, carga y entregas), que podrían mostrar a personas. En el caso de "
    "conductores, también su nombre, licencia y la placa del vehículo.\n\n"
    "2. Finalidad. Gestionar y dar trazabilidad a las operaciones (ventas, almacén, producción, calidad, distribución y "
    "seguridad), controlar y auditar lo registrado, y analizar el cumplimiento de las funciones asignadas dentro del "
    "módulo. No se usa para fines distintos de los indicados.\n\n"
    "3. Conservación y seguridad. Los datos se guardan en los servidores que administra Corporación Productiva, con "
    "acceso restringido según el perfil de cada usuario, durante el tiempo que exijan las políticas internas y la "
    "normativa aplicable.\n\n"
    "4. Sus derechos. De acuerdo con la Ley N.° 29733, Ley de Protección de Datos Personales, y su Reglamento, puede "
    "ejercer sus derechos de acceso, rectificación, cancelación y oposición dirigiéndose a Corporación Productiva.\n\n"
    "5. Responsabilidad por su usuario y contraseña. Su usuario y contraseña son personales e intransferibles. Usted es "
    "responsable de las acciones que se registren con ellos: no los comparta, no los anote a la vista, cierre la sesión "
    "al terminar y avise de inmediato a Sistemas si sospecha que alguien más los conoce o los usó.\n\n"
    "Al aceptar, declara haber leído este aviso, autoriza el tratamiento de sus datos para las finalidades indicadas y "
    "asume la responsabilidad por el uso de su usuario y contraseña.")
PARAMS += [
    ("clave_longitud_minima", 8, "int", "Seguridad", "Longitud mínima de la contraseña.", "DEFINIDO", f"{MB}: mínimo 8 caracteres"),
    ("clave_dias_vigencia", 90, "int", "Seguridad",
     "Días de vigencia de la contraseña; al vencer, el sistema pide cambiarla al ingresar (0 = no vence).", "DEFINIDO",
     f"{MB}: vencimiento cada 90 días (propuesta aceptada)"),
    ("clave_intentos_bloqueo", 5, "int", "Seguridad", "Intentos fallidos seguidos que bloquean el usuario.", "DEFINIDO",
     f"{MB}: bloqueo tras 5 intentos fallidos (propuesta aceptada)"),
    ("clave_minutos_bloqueo", 15, "int", "Seguridad",
     "Minutos que dura el bloqueo por intentos fallidos (0 = hasta que Sistemas lo desbloquee).", "PROPUESTO",
     f"{MB}: el sistema opera 24/7; un bloqueo temporal evita depender de Sistemas de madrugada"),
    ("aviso_datos_version", "1.0-borrador", "str", "Seguridad",
     "Versión del aviso de datos personales; al cambiarla, todos deben aceptarlo de nuevo al ingresar.", "PROPUESTO",
     f"{MB}: aviso al primer ingreso (Ley 29733)"),
    ("aviso_datos_texto", _AVISO_BORRADOR, "text", "Seguridad",
     "Texto del aviso de datos personales y de responsabilidad por el usuario y la contraseña.", "PROPUESTO",
     f"{MB}: borrador redactado para revisión; responsable «Corporación Productiva»"),
    ("asignar_solo_personal_en_turno", True, "bool", "Turnos",
     "Las tareas (picking) se proponen y asignan solo a personal en turno ese día (incluye refuerzos de emergencia). "
     "Mientras nadie del almacén tenga turno configurado, se usa todo el personal.", "DEFINIDO", f"{MB}: solo personas en turno"),
    ("horas_plazo_tarea", {"ALTA": 4, "MEDIA": 24, "BAJA": 72}, "dict", "Turnos",
     "Horas para atender una tarea según su urgencia; vencido el plazo se alerta al jefe del responsable.", "PROPUESTO",
     f"{MB}: alertar a su jefe si no cumplió con algo (plazos propuestos, a confirmar)"),
    ("minutos_plazo_tarea_por_area", {"Producción": {"ALTA": 10, "MEDIA": 10, "BAJA": 10}}, "dict", "Turnos",
     "Plazo de atención en minutos por área (del tipo de alerta) y urgencia; reemplaza al plazo general en esa área. "
     "Se edita en Configuración de alertas.", "PROPUESTO",
     f"{MB}: plazo según el área, configurable en el panel de alertas (23-oct); Producción: aviso al jefe a los 10 min como máximo"),
    ("jefe_por_rol", {
        "AUX_ALMACEN": ["LIDER_ALMACEN", "SUPERV_ALMACEN"], "MONTACARGUISTA": ["LIDER_ALMACEN", "SUPERV_ALMACEN"],
        "LIDER_ALMACEN": ["SUPERV_ALMACEN", "COORD_ALMACEN", "COORD_ALMACEN_MP"],
        "SUPERV_ALMACEN": ["COORD_ALMACEN", "COORD_ALMACEN_MP"], "COORD_ALMACEN": ["JEFE_LOGISTICA"],
        "COORD_ALMACEN_MP": ["JEFE_LOGISTICA"], "COORD_LOGISTICA": ["JEFE_LOGISTICA"], "JEFE_LOGISTICA": ["GERENCIA_OPERACIONES"],
        "AUX_DESPACHO": ["COORD_DISTRIBUCION"], "CONDUCTOR": ["COORD_DISTRIBUCION"], "ASIST_DISTRIBUCION": ["COORD_DISTRIBUCION"],
        "COORD_DISTRIBUCION": ["JEFE_LOGISTICA"], "ASIST_PRODUCCION": ["JEFE_PRODUCCION"], "JEFE_PRODUCCION": ["GERENCIA_OPERACIONES"],
        "ASIST_CALIDAD": ["JEFE_CALIDAD"], "SUPERV_CALIDAD": ["JEFE_CALIDAD"], "JEFE_CALIDAD": ["GERENCIA_OPERACIONES"],
        "ASIST_VENTAS": ["COORD_VENTAS", "JEFE_VENTAS"], "EJECUTIVO_VENTAS": ["COORD_VENTAS", "JEFE_VENTAS"],
        "COORD_VENTAS": ["JEFE_VENTAS"], "JEFE_VENTAS": ["GERENTE_COMERCIAL"], "GERENTE_COMERCIAL": ["GERENCIA_GENERAL"],
        "COMPRAS": ["JEFE_LOGISTICA"], "IMPORTACIONES": ["JEFE_LOGISTICA"], "SEGURIDAD": ["GERENCIA_OPERACIONES"],
        "FACTURACION": ["GERENCIA_GENERAL"], "GERENCIA_OPERACIONES": ["GERENCIA_GENERAL"]}, "dict", "Turnos",
     "Jefe (rol) a quien se alerta cuando una persona de ese rol no cumple una tarea en su plazo.", "PROPUESTO",
     f"{MB}: alertar a su jefe; organigrama propuesto, a confirmar en la matriz"),
    ("conciliacion_ov_modo", "ALERTAR", "str", "Conciliación SAP",
     "Si una OV de la carga de SAP difiere de la del módulo: ALERTAR (se registra la diferencia y no se cambia la OV) o "
     "APLICAR (se actualiza la OV con los datos de SAP, como antes).", "DEFINIDO",
     f"{MB}: cualquier diferencia alerta para regularizar o levantar la observación"),
    ("cortes_carga_sap", ["inicio de jornada", "mediodía", "fin de jornada"], "list", "Conciliación SAP",
     "Cortes del día en que se cargan las exportaciones de SAP (stock, OV, liquidaciones, despachos y facturas).",
     "DEFINIDO", f"{MB}: tres cortes al día; el objetivo es la sincronización automática con SAP (Service Layer)"),
    ("modo_contingencia", {"activa": False}, "dict", "Sistemas",
     "Registro en contingencia: mientras está activo, todo lo que se registra queda marcado como «registrado en "
     "contingencia» (se activa y desactiva desde Contingencia).", "DEFINIDO", f"{MB}: se puede registrar en contingencia"),
]
for _k, _v in (("horas_max_sin_carga", {"STOCK": 8, "OV": 8, "LIQUIDACION": 8, "DESPACHOS": 8, "SALIDAS": 24}),):
    for _i, _p in enumerate(PARAMS):
        if _p[0] == _k:
            PARAMS[_i] = (_p[0], _v) + tuple(_p[2:5]) + ("DEFINIDO", f"{MB}: tres cortes al día (inicio, mediodía, fin de jornada)")

_JEFES = ["JEFE_LOGISTICA", "COORD_ALMACEN", "COORD_ALMACEN_MP", "LIDER_ALMACEN", "SUPERV_ALMACEN", "JEFE_PRODUCCION",
          "COORD_DISTRIBUCION", "JEFE_CALIDAD", "JEFE_VENTAS", "COORD_VENTAS", "GERENTE_COMERCIAL"]
_MB_PERMS = [
    ("observaciones.gestionar", "Clasificar y atender las observaciones reportadas por los usuarios", "Sistemas", "exclusivo",
     ["GERENCIA_GENERAL", "SISTEMAS"], "DEFINIDO"),
    ("turnos.gestionar", "Configurar turnos, asignarlos al personal y agregar refuerzos de emergencia", "Configuración", "edicion",
     ["SISTEMAS"] + _JEFES, "PROPUESTO"),
    ("informes.cumplimiento", "Informe de interacciones y cumplimiento de funciones por persona", "Informes", "consulta",
     ["SISTEMAS"] + _JEFES, "PROPUESTO"),
    ("conciliacion.ver", "Ver las diferencias entre SAP y el módulo", "Conciliación SAP", "consulta",
     ["SISTEMAS"] + _JEFES + ["ASIST_VENTAS", "ASIST_PRODUCCION", "ASIST_DISTRIBUCION", "FACTURACION", "COORD_LOGISTICA"],
     "PROPUESTO"),
    ("conciliacion.resolver", "Regularizar o levantar las diferencias con SAP de su área", "Conciliación SAP", "edicion",
     ["COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN", "JEFE_LOGISTICA", "COORD_VENTAS", "JEFE_VENTAS", "ASIST_VENTAS",
      "JEFE_PRODUCCION", "ASIST_PRODUCCION", "COORD_DISTRIBUCION", "ASIST_DISTRIBUCION", "FACTURACION"], "PROPUESTO"),
    ("contingencia.gestionar", "Activar y desactivar el registro en contingencia", "Sistemas", "exclusivo",
     ["SISTEMAS", "GERENCIA_GENERAL", "GERENCIA_OPERACIONES"], "PROPUESTO"),
]
for _code, _n, _m, _t, _roles, _o in _MB_PERMS:
    if not any(p[0] == _code for p in PERMISSIONS):
        PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles:
        ROLE_PERMISSIONS.setdefault(_r, []).append((_code, _o, MB))
    if _t != "exclusivo" and "GERENCIA_GENERAL" not in _roles:
        ROLE_PERMISSIONS["GERENCIA_GENERAL"].append((_code, "DEFINIDO", f"{MB}; regla general de Gerencia General"))
    if _t == "consulta" and "GERENCIA_OPERACIONES" not in _roles:
        ROLE_PERMISSIONS["GERENCIA_OPERACIONES"].append((_code, "DEFINIDO", f"{MB}; Gerencias visualizan todas las áreas"))

_TODOS = [r[0] for r in ROLES]
ALERT_TYPES += [
    ("CONCILIACION_STOCK", "Diferencias de stock entre SAP y el módulo", "Almacén", "Conciliación SAP", "ALTA",
     _ALM + ["SUPERV_ALMACEN"] + _LOG, "DEFINIDO", f"{MB}: cualquier diferencia alerta",
     "Al cargar el stock de SAP, un lote tiene distinta cantidad en SAP y en el módulo.", True),
    ("CONCILIACION_OV", "Diferencias de OV entre SAP y el módulo", "Comercial", "Conciliación SAP", "ALTA",
     _COM + ["ASIST_VENTAS"], "DEFINIDO", f"{MB}: cualquier diferencia alerta",
     "Al cargar las OV de SAP, una OV difiere (cantidad, precio, fecha o estado) o no figura en uno de los dos.", True),
    ("CONCILIACION_PRODUCCION", "Diferencias de liquidación entre SAP y el módulo", "Producción", "Conciliación SAP", "ALTA",
     _PROD, "DEFINIDO", f"{MB}: cualquier diferencia alerta",
     "Al cargar las liquidaciones de SAP, una ya registrada en el módulo tiene otros datos.", True),
    ("CONCILIACION_DESPACHO", "Diferencias de despacho (guías) entre SAP y el módulo", "Distribución", "Conciliación SAP", "ALTA",
     _DIST, "DEFINIDO", f"{MB}: cualquier diferencia alerta",
     "Al cargar los despachos de SAP, la guía o la cantidad despachada difiere de la del módulo.", True),
    ("CONCILIACION_FACTURA", "Diferencias de facturas entre SAP y el módulo", "Facturación", "Conciliación SAP", "ALTA",
     ["FACTURACION"], "DEFINIDO", f"{MB}: cualquier diferencia alerta",
     "Al cargar los despachos de SAP, la factura difiere de la registrada en el módulo o no se cargó.", True),
    ("TAREA_INCUMPLIDA", "Tarea no cumplida en su plazo (aviso al jefe)", "Gerencia", "Cumplimiento", "ALTA",
     [], "DEFINIDO", f"{MB}: alertar a su jefe si no cumplió con algo",
     "Una tarea o un picking asignado no se completó dentro de su plazo; se avisa al jefe del responsable.", True),
    ("OBSERVACION_REPORTADA", "Observación reportada por un usuario", "Sistemas", "Marcha blanca", "MEDIA",
     ["SISTEMAS", "GERENCIA_GENERAL"], "DEFINIDO", f"{MB}: botón «Reportar observación» en cada pantalla",
     "Un usuario reporta una observación desde una pantalla.", False),
    ("CONTINGENCIA", "Registro en contingencia activado o desactivado", "Sistemas", "Marcha blanca", "ALTA",
     _TODOS, "DEFINIDO", f"{MB}: volver al manual más SAP y registrar en contingencia",
     "Se activa o desactiva el registro en contingencia.", False),
]
ALERT_INFORMATIVAS = set(ALERT_INFORMATIVAS) | {"OBSERVACION_REPORTADA", "CONTINGENCIA"}

# ---------------------------------------------------------------------------
# Ronda del 23-oct-2026: reuniones con Producción y Comercial, modelo OEE y archivo de ventas y margen 2026.
# Todo entra antes de la marcha blanca (sin fases). Los factores y valores se editan en Configuración.
# ---------------------------------------------------------------------------
R23 = "Reuniones con Producción y Comercial y respuestas del 23-oct-2026"
ROLES.append(("COORD_FINANZAS", "Coordinación de Finanzas", "Finanzas", R23,
              "Aprueba condiciones de pago, carga facturas y confirma pagos de clientes."))

_CAUSAS_ENVASADO = ["CAMBIO DE BOBINA", "CAMBIO DE RIBBON", "ROTURA DE TORNILLO", "AJUSTE DE EMPAQUE", "AJUSTE DE POLINES",
                    "AJUSTE DE DOSIFICACIÓN", "AVERÍA DE MOTOR", "DEMORA EN ABASTECIMIENTO", "AJUSTE DE CODIFICADOR",
                    "LIMPIEZA DE DOSIFICADOR", "VALIDACIÓN DE CALIDAD", "BOBINA DEFECTUOSA", "CARGA DE DATOS (LT, FV Y FP)"]
_CAUSAS_SELECCION = ["CALIBRACION", "CAMBIO DE MALLA", "CAPACITACION", "FALLA MECANICA", "FALTA DE GRANEL Y/O MP",
                     "FALTA PERSONAL", "FUMIGACION", "INSPECCION", "LIMPIEZA", "MANTENIMIENTO", "OBSTRUCCION DE GR", "OTROS",
                     "CAMBIO DE RECETA", "REAJUSTE DE RECETA POR MAL FUNCIONAMIENTO DE SELECTOR", "LIMPIEZA DE OPTICA",
                     "FALLO DE MOTORES", "FALLO DE ELEVADORES", "VALIDACION DE CALIDAD"]
_DOCS_CREDITO = {"FICHA_RUC": "Ficha RUC", "REPORTE_TRIBUTARIO": "Reporte tributario (no mayor de 30 días)",
                 "RESUMEN_EJECUTIVO": "Resumen ejecutivo", "DJ_ANUAL": "DJ anual de los dos años anteriores",
                 "REFERENCIAS": "Dos referencias comerciales", "EEFF": "Últimos estados financieros"}

PARAMS += [
    # ---- Comercial: OV
    ("um_por_prefijo", {"MP": "KG", "GR": "KG", "SER": "KG", "PT": "UND", "AB": "UND", "MQ": "UND"}, "dict", "Comercial",
     "Unidad de venta según el prefijo del código: KG (cantidad y precio por kilo) o UND (por unidad). No se edita en la OV; "
     "los kg de las líneas en unidades se calculan con el peso del artículo.", "DEFINIDO",
     f"{R23}: «todo lo que es granel o MP es en kilos… producto terminado en unidades»"),
    ("hora_corte_ov_dia_siguiente", "12:00", "str", "Comercial",
     "Hora de corte: después de esta hora no se registra una OV de producto terminado para despachar al día siguiente "
     "(materia prima y granel no tienen corte; las demás fechas, sin problema). Fuera del corte queda en borrador.",
     "DEFINIDO", f"{R23}: regla acordada con Comercial (corte al mediodía); precisada el 28-oct-2026"),
    ("exigir_oc_ov_modulo", True, "bool", "Comercial",
     "Las OV registradas en el módulo necesitan la orden de compra del cliente (o la plantilla del pedido por WhatsApp/correo). "
     "Sin ella se guardan como BORRADOR y no se evalúan. Las OV cargadas desde SAP no la piden.", "DEFINIDO",
     f"{R23}: decisión 2"),
    ("roles_autoaprobacion", ["JEFE_VENTAS", "JEFE_PRODUCCION", "JEFE_LOGISTICA"], "list", "Comercial",
     "Roles que pueden aprobar sus propias solicitudes (el resto: quien solicita no aprueba).", "DEFINIDO", f"{R23}: decisión 4"),
    ("plazo_respuesta_cumplimiento_horas", 24, "float", "Comercial",
     "Horas que tiene Operaciones para responder CUMPLE / NO CUMPLE a una OV registrada; vencido el plazo se alerta a Comercial.",
     "DEFINIDO", f"{R23}: Comercial debe saber en 24 h (máximo 72 h) si la OV se despacha"),
    # ---- Comercial: condición de pago y Finanzas
    ("condicion_pago_requerida", True, "bool", "Finanzas",
     "Un cliente sin condición de pago aprobada por Finanzas solo puede tener OV de muestra.", "DEFINIDO", R23),
    ("credito_tramos", {"documentos": _DOCS_CREDITO,
                        "tramos": [{"hasta": 30000, "dias_max": 30, "docs": ["FICHA_RUC", "REPORTE_TRIBUTARIO", "RESUMEN_EJECUTIVO"]},
                                   {"hasta": 100000, "dias_max": 60, "docs": ["FICHA_RUC", "REPORTE_TRIBUTARIO", "RESUMEN_EJECUTIVO",
                                                                             "DJ_ANUAL", "REFERENCIAS"]},
                                   {"hasta": None, "dias_max": 60, "docs": list(_DOCS_CREDITO)}],
                        "plazos_todos_los_documentos": [90, 120]}, "dict", "Finanzas",
     "Documentos para una condición de crédito según el monto (S/) y plazo máximo de cada tramo; los plazos de 90 o 120 días "
     "piden todos los documentos sin importar el monto. La condición al contado no pide documentos.", "DEFINIDO",
     f"{R23}: reunión con Comercial"),
    ("dias_aviso_vencimiento_factura", 3, "int", "Finanzas",
     "Días antes del vencimiento en que la factura aparece como «por vencer» en el cuadro de cobranza.", "PROPUESTO", R23),
    # ---- Comercial: margen, oportunidades
    ("margen_config", {"ir_pct": 29.5,
                       "defecto": {"rebate_comercial_pct": 0, "logistica_pct": 0, "b2b_pct": 0, "no_devolucion_pct": 0,
                                   "gasto_adm_pct": 1.5, "gasto_venta_pct": 3.0, "gasto_fin_pct": 1.42},
                       "canales": {}, "clientes": {}}, "dict", "Comercial",
     "Cascada de margen: tasas por defecto, por canal y por cliente (el cliente prevalece sobre el canal). Se edita en "
     "Comercial → Configuración comercial.", "DEFINIDO", f"{R23}: archivo de ventas y margen 2026; decisión 6"),
    ("tipos_accion_cliente", ["VISITA", "LLAMADA", "REUNIÓN VIRTUAL", "MENSAJERÍA", "CARTA / OFICIO"], "list", "Comercial",
     "Tipos de acción con el cliente del módulo de oportunidades.", "DEFINIDO", f"{R23}: reunión con Comercial"),
    ("exigir_accion_cliente_nuevo", True, "bool", "Comercial",
     "Un prospecto pasa a cliente con al menos una acción registrada y su orden de compra; mientras tanto solo tiene OV de muestra.",
     "DEFINIDO", f"{R23}: reunión con Comercial"),
    # ---- Producción
    ("velocidad_nominal", {"R1": 45, "R2": 45, "R3": 14, "ENFARDADO_500": 3, "ENFARDADO_400": 6}, "dict", "Producción",
     "Velocidad nominal por máquina (envasado en und/min; selección en kg/h). Para una presentación específica use la clave "
     "«MÁQUINA|kg», por ejemplo «R2|0.25». Sin velocidad no se calcula el OEE.", "DEFINIDO", f"{R23}: modelo OEE (listas de datos)"),
    ("oee_calificacion", [{"min": 85, "nombre": "Excelente", "plan": "Kaizen avanzado; cruzar OEE con el retorno financiero."},
                          {"min": 80, "nombre": "Bueno", "plan": "Mantenimiento predictivo, poka-yokes, análisis de velocidad teórica."},
                          {"min": 70, "nombre": "Aceptable", "plan": "SMED (cambios rápidos) y equilibrio de líneas."},
                          {"min": 60, "nombre": "Regular", "plan": "TPM, análisis de microparadas, estandarización de turnos."},
                          {"min": 0, "nombre": "Inaceptable", "plan": "Digitalizar el conteo, Pareto de causas, auditoría de procesos."}],
     "list", "Producción", "Rangos de calificación del OEE (%) y plan de acción.", "DEFINIDO", f"{R23}: modelo OEE (calificación)"),
    ("causas_parada", {"ENVASADO": _CAUSAS_ENVASADO, "SELECCION": _CAUSAS_SELECCION}, "dict", "Producción",
     "Causas de tiempo muerto por tipo de línea (lista cerrada para pausar la producción).", "DEFINIDO",
     f"{R23}: modelo OEE y lista de paradas de selección"),
    ("causas_paro_planificado", ["REFRIGERIO", "MANTENIMIENTO PREVENTIVO", "REUNIÓN"], "list", "Producción",
     "Paros planificados: se descuentan del tiempo disponible (no son tiempo muerto).", "DEFINIDO", f"{R23}: modelo OEE"),
    ("causas_defecto", ["MAL SELLADO", "MAL CODIFICADO", "BAJO PESO", "PRODUCTO ROTO"], "list", "Producción",
     "Causas de unidades defectuosas (calidad del OEE).", "DEFINIDO", f"{R23}: modelo OEE"),
    ("turnos_produccion", ["1.Mañana", "2.Tarde", "3.Noche"], "list", "Producción", "Turnos del parte de producción.",
     "DEFINIDO", f"{R23}: modelo OEE"),
    ("tolerancia_rendimiento", [
        {"linea": "R*", "presentacion_kg": 5, "min_pct": 97.8, "max_pct": 100.5},
        {"linea": "R*", "presentacion_kg": 0.5, "min_pct": 96.3, "max_pct": 100.5},
        {"linea": "R*", "presentacion_kg": 0.4, "min_pct": 96.0, "max_pct": 100.5},
        {"linea": "R*", "presentacion_kg": 0.25, "min_pct": 93.9, "max_pct": 100.5},
        {"linea": "ENV_MANUAL", "presentacion_kg": 5, "min_pct": 99.6, "max_pct": 100.5},
        {"linea": "ENV_MANUAL", "presentacion_kg": 0.5, "min_pct": 98.7, "max_pct": 100.5},
        {"linea": "CIMBRIA", "presentacion_kg": None, "min_pct": 82.4, "max_pct": 100.0},
        {"linea": "TRUER", "presentacion_kg": None, "min_pct": 91.8, "max_pct": 100.0},
        {"linea": "*", "presentacion_kg": None, "min_pct": None, "max_pct": 100.5}],
     "list", "Producción",
     "Rango de rendimiento aceptado al liquidar (balance de masa) por línea y presentación; la regla más específica prevalece "
     "(«R*» = R1, R2 y R3). Fuera del rango la liquidación queda BLOQUEADA y se alerta al Jefe de Producción.", "DEFINIDO",
     f"{R23}: valores por defecto aprobados por el usuario, editables por el Jefe de Producción; mínimos = rendimiento que solo el 10 % de los partes ene–oct no alcanza; máximo: no se produce más de lo que entra"),
    ("tope_horas_of", 150, "float", "Producción", "Horas máximas por OF que acepta SAP; por encima la liquidación se bloquea.",
     "DEFINIDO", f"{R23}: reunión con Producción"),
    ("dias_produccion_por_tipo", {"PT": 2, "MP_IMPORTADA": 2, "SEL_MANUAL": 5}, "dict", "Producción",
     "Días para producir según el tipo (se usan al proponer la fecha de entrega cuando hay que producir).", "DEFINIDO",
     f"{R23}: reunión con Producción"),
    ("produccion_alcance_usuarios", {"asist.produccion": {"lineas": ["R1", "R2", "R3", "ENV_MANUAL"], "permisos_de": "JEFE_PRODUCCION",
                                                          "asistencia": True},
                                     "asist.produccion2": {"lineas": ["CIMBRIA", "TRUER", "SEL_MANUAL"]}}, "dict", "Producción",
     "Por usuario: líneas que ve (los partes de las demás no se listan), perfil adicional («permisos_de»: ve y aprueba como ese "
     "rol) y si registra asistencia. Reemplazar los usuarios demo por los reales.", "DEFINIDO",
     f"{R23}: asistente 1 envasado y además aprueba todo lo del Jefe y registra asistencia; asistente 2 selección"),
    ("almacenes_produccion", [], "list", "Producción",
     "Almacenes propios de Producción (selección manual, producción, suministros). Si se configuran, la validación de materiales "
     "mira solo esos almacenes y propone el traslado de lo que falte.", "PENDIENTE", f"{R23}: códigos SAP por confirmar"),
    ("ean_validacion", "ALERTAR", "str", "Producción",
     "Al iniciar un parte se compara el EAN escaneado con la tabla GS1 ↔ SAP: ALERTAR (avisa y registra) o BLOQUEAR.",
     "DEFINIDO", f"{R23}: alerta al inicio de la producción"),
    ("asistencia_estados", ["ASISTENCIA", "FALTA", "VACACIONES", "DESCANSO MÉDICO", "TARDANZA"], "list", "Producción",
     "Estados de asistencia del personal de Producción.", "DEFINIDO", f"{R23}: reunión con Producción"),
    # ---- Plazos, horarios y escalamiento
    ("minutos_antes_fin_turno_por_area", {"*": 60}, "dict", "Turnos",
     "Minutos antes del fin del turno en que se revisan las tareas pendientes de cada persona; si quedan abiertas se avisa a su "
     "jefe y al día siguiente la persona las ve primero con su tiempo de atención. Clave «*» = todas las áreas.", "DEFINIDO",
     f"{R23}: decisión 7 (una hora antes del fin del turno)"),
]

_R23_PERMS = [
    # code, nombre, módulo, tipo, roles
    ("finanzas.gestionar", "Aprobar condiciones de pago, cargar facturas y confirmar pagos", "Finanzas", "aprobacion",
     ["COORD_FINANZAS"]),
    ("finanzas.ver", "Ver cuentas por cobrar, deuda y estado de pago de los clientes", "Finanzas", "consulta",
     ["COORD_FINANZAS", "JEFE_VENTAS", "COORD_VENTAS", "EJECUTIVO_VENTAS", "ASIST_VENTAS", "GERENTE_COMERCIAL", "FACTURACION"]),
    ("pagos.reportar", "Subir comprobantes de pago de sus clientes", "Finanzas", "edicion",
     ["EJECUTIVO_VENTAS", "COORD_VENTAS", "JEFE_VENTAS", "COORD_FINANZAS"]),
    ("facturas.cargar", "Cargar facturas y notas de crédito (Excel, PDF o SAP)", "Finanzas", "edicion",
     ["COORD_FINANZAS", "FACTURACION"]),
    ("condicion.solicitar", "Solicitar la condición de pago del cliente a Finanzas", "Comercial", "edicion",
     ["EJECUTIVO_VENTAS", "COORD_VENTAS", "JEFE_VENTAS", "ASIST_VENTAS"]),
    ("nc.solicitar", "Solicitar nota de crédito", "Comercial", "edicion", ["EJECUTIVO_VENTAS", "COORD_VENTAS", "JEFE_VENTAS"]),
    ("comercial.configurar", "Configuración comercial: gastos y rebates por canal y cliente, objetivos, incentivos, tabla GS1 ↔ SAP"
     " (solo Jefe y Gerente Comercial)", "Comercial", "exclusivo", ["JEFE_VENTAS", "GERENTE_COMERCIAL"]),
    ("margen.ver", "Ver margen por canal, cliente y vendedor", "Comercial", "consulta", ["JEFE_VENTAS", "GERENTE_COMERCIAL"]),
    ("objetivos.ver", "Ver avance contra objetivos de venta", "Comercial", "consulta",
     ["JEFE_VENTAS", "COORD_VENTAS", "EJECUTIVO_VENTAS", "GERENTE_COMERCIAL"]),
    ("incentivos.ver", "Ver el cálculo de incentivos de vendedores", "Comercial", "consulta", ["JEFE_VENTAS", "GERENTE_COMERCIAL"]),
    ("oportunidades.registrar", "Registrar oportunidades, acciones con el cliente y cotizaciones", "Comercial", "edicion",
     ["EJECUTIVO_VENTAS", "COORD_VENTAS", "JEFE_VENTAS"]),
    ("oportunidades.ver_todas", "Ver las oportunidades de todos los vendedores", "Comercial", "consulta",
     ["COORD_VENTAS", "JEFE_VENTAS", "GERENTE_COMERCIAL"]),
    ("mercado.registrar", "Registrar precios de mercado (quedan pendientes de aprobación)", "Comercial", "edicion",
     ["EJECUTIVO_VENTAS", "COORD_VENTAS", "JEFE_VENTAS"]),
    ("mercado.aprobar", "Aprobar precios de mercado registrados por los vendedores", "Comercial", "exclusivo", ["JEFE_VENTAS"]),
    ("catalogo.ver", "Ver el catálogo de productos con fotos", "Comercial", "consulta",
     ["EJECUTIVO_VENTAS", "COORD_VENTAS", "JEFE_VENTAS", "ASIST_VENTAS", "GERENTE_COMERCIAL"]),
    ("catalogo.fotos", "Subir fotos del catálogo de productos (solo Jefe y Gerente Comercial)", "Comercial", "exclusivo",
     ["JEFE_VENTAS", "GERENTE_COMERCIAL"]),
    ("ov.compromiso", "Responder CUMPLE / NO CUMPLE a una OV", "Logística", "edicion",
     ["COORD_ALMACEN", "COORD_ALMACEN_MP", "JEFE_LOGISTICA", "COORD_LOGISTICA", "JEFE_PRODUCCION", "ASIST_PRODUCCION"]),
    ("ov.solicitar_cambio_fecha", "Solicitar a Comercial el cambio de la fecha de despacho de una OV", "Logística", "edicion",
     ["JEFE_LOGISTICA", "COORD_LOGISTICA", "COORD_DISTRIBUCION"]),
    ("produccion.configurar", "Configuración de Producción: velocidades nominales, causas, tolerancias, alcance de asistentes",
     "Producción", "exclusivo", ["JEFE_PRODUCCION", "SISTEMAS"]),
    ("produccion.asistencia", "Registrar la asistencia del personal de Producción", "Producción", "edicion",
     ["JEFE_PRODUCCION", "ASIST_PRODUCCION"]),
    ("produccion.plan_validar", "Validar los cambios al programa propuestos por los asistentes", "Producción", "aprobacion",
     ["JEFE_PRODUCCION"]),
    ("calidad.bloquear_parte", "Bloquear / liberar un parte de producción por Calidad", "Calidad", "aprobacion",
     ["JEFE_CALIDAD", "SUPERV_CALIDAD", "ASIST_CALIDAD"]),
]
for _code, _n, _m, _t, _roles in _R23_PERMS:
    if not any(p[0] == _code for p in PERMISSIONS):
        PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles:
        ROLE_PERMISSIONS.setdefault(_r, []).append((_code, "DEFINIDO", R23))
    if _t != "exclusivo" and "GERENCIA_GENERAL" not in _roles:
        ROLE_PERMISSIONS["GERENCIA_GENERAL"].append((_code, "DEFINIDO", f"{R23}; regla general de Gerencia General"))
    if _t == "consulta" and "GERENCIA_OPERACIONES" not in _roles and _m not in ("Comercial", "Finanzas"):
        ROLE_PERMISSIONS["GERENCIA_OPERACIONES"].append((_code, "DEFINIDO", f"{R23}; Gerencias visualizan todas las áreas"))
# la Coordinación de Finanzas también consulta OV, clientes y el expediente; el Jefe de Logística ya registra el compromiso
for _code in ("ov.ver", "clientes.ver", "dashboard.ver", "alertas.ver", "alertas.gestionar", "export.datos"):
    ROLE_PERMISSIONS["COORD_FINANZAS"].append((_code, "DEFINIDO", f"{R23}: Finanzas trabaja sobre el archivo del cliente"))

_FIN = ["COORD_FINANZAS"]
ALERT_TYPES += [
    ("CONDICION_PAGO_SOLICITADA", "Condición de pago por aprobar", "Finanzas", "Condición de pago", "ALTA", _FIN, "DEFINIDO",
     R23, "Comercial envía la condición de pago de un cliente (contado o crédito con sus documentos).", True),
    ("CONDICION_PAGO_RESUELTA", "Condición de pago aprobada, observada o rechazada", "Comercial", "Condición de pago", "MEDIA",
     _COM, "DEFINIDO", R23, "Finanzas resuelve la condición de pago del cliente.", False),
    ("PAGO_REPORTADO", "Comprobante de pago por confirmar", "Finanzas", "Cobranza", "MEDIA", _FIN, "DEFINIDO", R23,
     "Comercial sube un comprobante de pago de su cliente.", False),
    ("FACTURA_VENCIDA", "Factura vencida sin pagar", "Finanzas", "Cobranza", "ALTA", _FIN, "DEFINIDO", R23,
     "Una factura pasa su fecha de vencimiento con saldo pendiente (se avisa también al vendedor).", False),
    ("NOTA_CREDITO_SOLICITADA", "Nota de crédito solicitada por Comercial", "Facturación", "Notas de crédito", "MEDIA",
     ["FACTURACION"] + _FIN, "DEFINIDO", R23, "Comercial solicita una nota de crédito para una OV.", True),
    ("OV_NO_CUMPLE", "Operaciones no cumplirá la OV", "Comercial", "Compromiso de entrega", "ALTA", _COM, "DEFINIDO", R23,
     "Operaciones responde NO CUMPLE (o Producción avisa que no llegará) para que Comercial negocie con el cliente.", True),
    ("OV_SIN_COMPROMISO", "OV sin respuesta de Operaciones en el plazo", "Logística", "Compromiso de entrega", "ALTA",
     _LOG + _ALM, "DEFINIDO", R23, "Pasó el plazo sin que Operaciones responda CUMPLE / NO CUMPLE (también se avisa a Comercial).",
     True),
    ("OV_CAMBIO_FECHA_SOLICITUD", "Solicitud de cambio de fecha de despacho", "Comercial", "Cambios de OV", "ALTA", _COM,
     "DEFINIDO", R23, "Logística o Distribución solicita cambiar la fecha de despacho; Comercial aprueba o desaprueba.", True),
    ("PRECIO_MERCADO_PENDIENTE", "Precio de mercado por aprobar", "Comercial", "Precios de mercado", "BAJA", ["JEFE_VENTAS"],
     "DEFINIDO", R23, "Un vendedor registra un precio de mercado; solo el Jefe Comercial lo aprueba.", False),
    ("LIQUIDACION_BLOQUEADA", "Liquidación bloqueada (balance de masa u horas)", "Producción", "Liquidación", "ALTA",
     ["JEFE_PRODUCCION"], "DEFINIDO", f"{R23}: decisión 3",
     "El rendimiento declarado está fuera del rango aceptado o las horas superan el tope de SAP.", True),
    ("EAN_NO_COINCIDE", "EAN no coincide con el producto en producción", "Producción", "Parte de producción", "ALTA", _PROD,
     "DEFINIDO", R23, "Al iniciar el parte, el EAN no corresponde al producto según la tabla GS1 ↔ SAP.", False),
    ("PARTE_BLOQUEADO", "Parte de producción bloqueado por Calidad", "Producción", "Parte de producción", "ALTA", _PROD,
     "DEFINIDO", R23, "Calidad bloquea un parte (se libera tras fumigación o reproceso).", False),
    ("PROGRAMA_CAMBIO_POR_VALIDAR", "Cambio al programa de producción por validar", "Producción", "Programa", "MEDIA",
     ["JEFE_PRODUCCION"], "DEFINIDO", R23, "Un asistente propone cambiar el programa; lo valida el Jefe de Producción.", False),
    ("BOM_CAMBIO_ASISTENTE", "Receta modificada por un asistente", "Producción", "Lista de materiales", "BAJA",
     ["JEFE_PRODUCCION"], "DEFINIDO", R23, "Un asistente modifica la receta (aviso informativo al Jefe).", False),
    ("TAREAS_PENDIENTES_FIN_TURNO", "Tareas pendientes al cierre del turno", "Gerencia", "Cumplimiento", "ALTA", [], "DEFINIDO",
     f"{R23}: decisión 7", "Una hora antes del fin del turno la persona aún tiene tareas abiertas (aviso a su jefe).", True),
]
ALERT_INFORMATIVAS = set(ALERT_INFORMATIVAS) | {"CONDICION_PAGO_RESUELTA", "PARTE_BLOQUEADO", "BOM_CAMBIO_ASISTENTE",
                                                "EAN_NO_COINCIDE"}


# Ronda 23-oct-2026 (2): la tabla GS1 ↔ SAP, las fotos del catálogo, objetivos, incentivos y tasas se configuran en el panel
# comercial y solo los modifican el Jefe Comercial y el Gerente Comercial. En bases existentes se retiran una sola vez las
# asignaciones anteriores (queda en la auditoría; si Sistemas vuelve a asignarlas no se retiran de nuevo).
R23B = "Respuestas del usuario del 23-oct-2026 (2)"
PERMISOS_RETIRADOS = [
    ("SISTEMAS", "catalogo.fotos", R23B),
    ("GERENCIA_GENERAL", "catalogo.fotos", R23B),
]
PERMISOS_TIPO = {"catalogo.fotos": "exclusivo"}

# Ronda UX (24-oct-2026)
RUX = "Requerimientos UX/UI del usuario del 24-oct-2026"
PARAMS += [
    ("formato_hora", "24H", "str", "Producción",
     "Formato de las horas en los partes: 24H (15:30) o 12H (3:30 p. m.). Se aceptan ambos al escribir.", "DEFINIDO",
     f"{RUX}: soportar formato de 12 h y 24 h"),
]
PARAMS += [
    ("exigir_soat_vigente", True, "bool", "Distribución",
     "No se asigna a rutas una unidad sin SOAT vigente (se alerta a Distribución).", "DEFINIDO", f"{RUX}: validación de flota y SOAT"),
    ("geosatelital_url_panel", "https://allpa.panel.geosatelital.com/monitoring/dashboard", "str", "Distribución",
     "Dirección del panel web de GEOSATELITAL para verlo dentro del sistema (si el proveedor lo permite). El servicio de "
     "posiciones se configura en el servidor (GEOSAT_API_URL y GEOSAT_TOKEN).", "PENDIENTE", f"{RUX}: integración GEOSATELITAL"),
]
PARAMS += [
    ("dias_aviso_mantenimiento", 7, "int", "Mantenimiento",
     "Días de anticipación con que se avisa un mantenimiento preventivo por fecha (por kilometraje se usa margen_km_mantenimiento).",
     "PROPUESTO", f"{RUX}: plan de mantenimiento preventivo con alertas por tiempo o kilometraje"),
    ("dias_aviso_saneamiento", 3, "int", "Mantenimiento",
     "Días de anticipación con que se avisa la limpieza o fumigación de una zona o unidad.", "PROPUESTO",
     f"{RUX}: saneamiento y bioseguridad"),
    ("vigencia_fumigacion_unidad_dias", None, "int", "Mantenimiento",
     "Vigencia (días) de la fumigación de una unidad vehicular para el control fitosanitario (gorgojo). Sin valor, se indica la "
     "vigencia en cada registro.", "PENDIENTE", f"{RUX}: control fitosanitario de unidades"),
]
_MANT = ["COORD_DISTRIBUCION", "ASIST_DISTRIBUCION", "JEFE_LOGISTICA", "COORD_LOGISTICA"]
ALERT_TYPES += [
    ("MANT_PREVENTIVO", "Mantenimiento preventivo próximo o vencido", "Distribución", "Mantenimiento", "MEDIA", _MANT, "DEFINIDO",
     RUX, "Una tarea del plan preventivo llega a su kilometraje o fecha.", True),
    ("MANT_CORRECTIVO", "Avería reportada en una unidad", "Distribución", "Mantenimiento", "ALTA", _MANT, "DEFINIDO", RUX,
     "Se reportó una avería (mantenimiento correctivo).", True),
    ("SANEAMIENTO_VENCIDO", "Limpieza o fumigación de zona próxima o vencida", "Calidad", "Saneamiento", "MEDIA",
     _CAL + ["ASIST_CALIDAD"], "DEFINIDO", RUX, "La zona no tiene su limpieza o fumigación al día.", True),
    ("FUMIGACION_UNIDAD", "Fumigación de unidad vehicular por vencer o vencida", "Calidad", "Saneamiento", "ALTA",
     _CAL + ["ASIST_CALIDAD"] + _DIST, "DEFINIDO", RUX, "Control fitosanitario de la unidad (prevención de gorgojo).", True),
]
PARAMS += [
    ("horas_aviso_riesgo_ov", [48, 24], "list", "Comercial",
     "Horas antes de la fecha comprometida en que se avisa a Comercial si la OV corre riesgo de no completarse.", "DEFINIDO",
     f"{RUX}: notificación con 48 h o 24 h de anticipación"),
    ("dias_sin_rotacion", 90, "int", "Almacén",
     "Días sin salidas a partir de los cuales un producto con stock se considera sin rotación (aviso mensual).", "PROPUESTO",
     f"{RUX}: gestión de stock sin rotación"),
    ("dia_aviso_sin_rotacion", 1, "int", "Almacén", "Día del mes en que se envía el aviso de stock sin rotación.", "PROPUESTO",
     f"{RUX}: alerta mensual automática"),
]
ALERT_TYPES += [
    ("OV_RIESGO_DESPACHO", "OV en riesgo de no completarse (48 h / 24 h)", "Comercial", "OV", "ALTA", _COM + ["GERENTE_COMERCIAL"],
     "DEFINIDO", RUX, "La fecha comprometida está a 48 o 24 horas y la OV no tiene stock completo o Operaciones no cumple.", True),
    ("OV_ATRASO_LOGISTICA", "Logística avisa que la OV no llegará a tiempo", "Comercial", "OV", "ALTA", _COM + ["GERENTE_COMERCIAL"],
     "DEFINIDO", RUX, "El Jefe de Logística registró el aviso de atraso con su motivo.", True),
    ("STOCK_SIN_ROTACION", "Productos sin rotación (aviso mensual)", "Almacén", "Inventario", "MEDIA",
     _COM + ["GERENTE_COMERCIAL"] + _ALM + _LOG + ["GERENCIA_OPERACIONES", "GERENCIA_GENERAL"], "DEFINIDO", RUX,
     "Productos con stock y sin salidas en el periodo configurado.", True),
    ("MOVIMIENTO_SOLICITADO", "Movimiento punto a punto solicitado al montacarguista", "Almacén", "Movimientos", "MEDIA",
     ["MONTACARGUISTA"], "DEFINIDO", RUX, "Un área solicitó mover carga de un punto a otro.", False),
    ("MOVIMIENTO_COMPLETADO", "Movimiento punto a punto completado", "Almacén", "Movimientos", "BAJA", [], "DEFINIDO", RUX,
     "El montacarguista completó el movimiento con foto de validación.", False),
]
ALERT_INFORMATIVAS = set(ALERT_INFORMATIVAS) | {"MOVIMIENTO_COMPLETADO", "STOCK_SIN_ROTACION"}
_SOLICITAN_MOV = ["JEFE_PRODUCCION", "ASIST_PRODUCCION", "COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN", "LIDER_ALMACEN",
                  "AUX_ALMACEN", "AUX_DESPACHO", "JEFE_CALIDAD", "SUPERV_CALIDAD", "ASIST_CALIDAD", "COORD_DISTRIBUCION",
                  "ASIST_DISTRIBUCION", "JEFE_LOGISTICA", "COORD_LOGISTICA", "MONTACARGUISTA"]
_RUX_PERMS = [
    ("ov.reportar_atraso", "Avisar a Comercial que la OV no llegará a tiempo (día de creación o siguiente, con motivo)",
     "Logística", "edicion", ["JEFE_LOGISTICA"]),
    ("demanda.cargar", "Cargar la proyección de demanda", "Comercial", "edicion", ["JEFE_VENTAS", "COORD_VENTAS", "GERENTE_COMERCIAL"]),
    ("demanda.ver", "Consultar la proyección de demanda", "Logística", "consulta",
     _COMERCIAL_ROLES + _LOG + _ALM + ["COMPRAS", "JEFE_PRODUCCION", "GERENCIA_OPERACIONES"]),
    ("rotacion.ver", "Consultar el stock sin rotación", "Almacén", "consulta",
     _COMERCIAL_ROLES + _LOG + _ALM + ["SUPERV_ALMACEN", "AUX_ALMACEN", "GERENCIA_OPERACIONES"]),
    ("movimiento.solicitar", "Solicitar un movimiento punto a punto al montacarguista", "Almacén", "edicion", _SOLICITAN_MOV),
    ("movimiento.ejecutar", "Ejecutar movimientos punto a punto con foto de validación", "Almacén", "edicion", ["MONTACARGUISTA"]),
    ("movimiento.ver_todos", "Ver las solicitudes de movimiento de todas las áreas", "Almacén", "consulta",
     _ALM + _LOG + ["SUPERV_ALMACEN", "LIDER_ALMACEN"]),
    ("mantenimiento.ver", "Ver mantenimiento de flota y saneamiento", "Mantenimiento", "consulta",
     _MANT + ["GERENCIA_OPERACIONES", "JEFE_CALIDAD", "SUPERV_CALIDAD", "ASIST_CALIDAD", "COORD_ALMACEN", "COORD_ALMACEN_MP"]),
    ("mantenimiento.flota", "Registrar el plan preventivo y las averías (correctivo) de la flota", "Mantenimiento", "edicion",
     _MANT),
    ("saneamiento.registrar", "Registrar limpieza, desinfección y fumigación de zonas y unidades", "Mantenimiento", "edicion",
     ["JEFE_CALIDAD", "SUPERV_CALIDAD", "ASIST_CALIDAD"]),
    ("distribucion.conformidad", "Registrar la conformidad de entrega (nombre, DNI, firma, foto y guía firmada)", "Distribución",
     "edicion", ["CONDUCTOR"]),
    ("distribucion.rastreo", "Ver el rastreo de unidades (GEOSATELITAL)", "Distribución", "consulta",
     ["COORD_DISTRIBUCION", "ASIST_DISTRIBUCION", "JEFE_LOGISTICA", "COORD_LOGISTICA", "GERENCIA_OPERACIONES"]),
]
# --- matriz de accesos por área (ronda UX 24-oct-2026, sección 5) ---
_AREA_ROL = {r[0]: r[2] for r in ROLES}
_LOGISTICA_AREAS = ("Logística", "Almacén", "Distribución")
# Partes, control de producción y tablero OEE: quien ve Producción, salvo Logística (almacenes y distribución)
_PARTES_ROLES = sorted({r for r, ps in ROLE_PERMISSIONS.items() if any(p[0] == "produccion.ver" for p in ps)
                        and _AREA_ROL.get(r) not in _LOGISTICA_AREAS} | {"JEFE_PRODUCCION", "ASIST_PRODUCCION"})
_RUX_PERMS += [
    ("produccion.partes_ver", "Ver partes de producción, control de producción, monitoreo y tablero OEE", "Producción", "consulta",
     _PARTES_ROLES),
    ("ingresos.ver", "Ver los ingresos de producto a almacén con su estado y motivo de observación", "Almacén", "consulta",
     ["JEFE_LOGISTICA", "COORD_LOGISTICA", "COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN", "GERENCIA_OPERACIONES"]),
    ("asistencia.area", "Ver y registrar la asistencia del personal de su propia área", "General", "edicion", ["JEFE_LOGISTICA"]),
    ("guias.estado", "Consultar y reportar el estado de las guías de remisión", "Distribución", "edicion",
     ["AUX_DESPACHO", "COORD_DISTRIBUCION", "ASIST_DISTRIBUCION"]),
]
# Producción no recibe las alertas de quiebre de stock (sección 5)
ALERT_TYPES = [(c, n, a, g, pr, [r for r in rs if r not in _PROD] if c == "QUIEBRE_STOCK" else rs, *rest)
               for c, n, a, g, pr, rs, *rest in ALERT_TYPES]
# Auxiliar de Almacén: alertas operativas de OV, rotación de inventario y estados de lote
ALERT_TYPES = [(c, n, a, g, pr, (rs + ["AUX_ALMACEN"]) if ((c.startswith("OV_") and a == "Almacén") or c == "STOCK_SIN_ROTACION")
                and "AUX_ALMACEN" not in rs else rs, *rest) for c, n, a, g, pr, rs, *rest in ALERT_TYPES]
ROLE_PERMISSIONS["AUX_ALMACEN"] += [(p, "DEFINIDO", f"{RUX}: Auxiliar de Almacén") for p in
                                    ("alertas.gestionar", "stock.cambiar_estado")]
# Logística: sin el módulo de Producción (solo asistencia de su personal, ingresos a almacén y estado de las OV)
_LOG_SIN_PROD = ("JEFE_LOGISTICA", "COORD_LOGISTICA")
for _r in _LOG_SIN_PROD:
    ROLE_PERMISSIONS[_r] = [x for x in ROLE_PERMISSIONS[_r] if x[0] != "produccion.ver"]
# Auxiliar de Despacho: acceso limitado a consultar y reportar el estado de las guías de remisión (conserva el visto bueno
# de salida y la validación de carga de la decisión Q16, que se hacen sobre la guía)
_AUX_DESP_QUITA = ("distribucion.ver", "distribucion.entrega", "distribucion.incidencia", "alertas.gestionar")
ROLE_PERMISSIONS["AUX_DESPACHO"] = [x for x in ROLE_PERMISSIONS["AUX_DESPACHO"] if x[0] not in _AUX_DESP_QUITA]
# el montacarguista vuelve a ver las solicitudes de traslado de las demás áreas
ROLE_PERMISSIONS["MONTACARGUISTA"].append(("traslados.ver", "DEFINIDO", f"{RUX}: vista de solicitudes de las demás áreas"))
PERMISOS_RETIRADOS += [(r, "produccion.ver", RUX) for r in _LOG_SIN_PROD] + [
    ("AUX_DESPACHO", p, RUX) for p in _AUX_DESP_QUITA]
# cambios de destinatarios en bases existentes (una sola vez): (tipo, quitar, agregar)
ALERTAS_ROLES_CAMBIO = [("QUIEBRE_STOCK", list(_PROD), [])] + [
    (c, [], ["AUX_ALMACEN"]) for c, n, a, *_ in ALERT_TYPES if (c.startswith("OV_") and a == "Almacén") or c == "STOCK_SIN_ROTACION"]
# nomenclatura de puestos (sección 5): «Coordinador» de almacenes → «Supervisor de 1524 y 1560»
ROLES = [(c, "Supervisor de 1524 y 1560" if c == "COORD_ALMACEN" else n, *rest) for c, n, *rest in ROLES]
ROLES_RENOMBRE = {"COORD_ALMACEN": "Supervisor de 1524 y 1560"}

# --- registro de los permisos de la ronda UX (al final: GG y Sistemas según la regla general) ---
for _code, _n, _m, _t, _roles in _RUX_PERMS:
    if not any(p[0] == _code for p in PERMISSIONS):
        PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles:
        ROLE_PERMISSIONS.setdefault(_r, []).append((_code, "DEFINIDO", RUX))
    if _t != "exclusivo" and "GERENCIA_GENERAL" not in _roles:
        ROLE_PERMISSIONS["GERENCIA_GENERAL"].append((_code, "DEFINIDO", f"{RUX}; regla general de Gerencia General"))

# Ronda del 26-oct-2026: OV sin opción que cumpla la fecha → decisión de Gerencia General; límite de emisión de la OV
R26 = "Respuestas del usuario del 26-oct-2026"
PARAMS += [
    ("bloquear_ov_sin_opcion", True, "bool", "Comercial",
     "Si el análisis de opciones no encuentra ninguna que cumpla la fecha, la OV se bloquea (no compromete stock) hasta "
     "renegociar la fecha o hasta la decisión de Gerencia General.", "DEFINIDO", f"{R26}: OV sin opción viable"),
    ("dias_minimos_emision_ov", 1, "int", "Comercial",
     "Anticipación mínima (días) entre la emisión de la OV y la fecha de entrega; si no se cumple, la OV se bloquea y se "
     "alerta a Comercial para renegociar la fecha.", "DEFINIDO", f"{R26}: límite para emitir una OV"),
]
_COMV = ["JEFE_VENTAS", "COORD_VENTAS", "GERENTE_COMERCIAL"]
ALERT_TYPES += [
    ("OV_SIN_OPCION", "OV bloqueada: ninguna opción cumple la fecha", "Comercial", "OV", "ALTA", _COMV, "DEFINIDO", R26,
     "El análisis de opciones no encuentra cómo cumplir la fecha: renegociar o pedir la decisión de Gerencia General.", True),
    ("OV_RENEGOCIAR_FECHA", "OV emitida fuera del plazo mínimo: renegociar la fecha", "Comercial", "OV", "ALTA", _COMV,
     "DEFINIDO", R26, "La OV se emitió con menos anticipación que la mínima respecto de la fecha de entrega.", True),
    ("OV_DECISION_GG", "Decidir si va una OV que no cumple la fecha", "Gerencia", "OV", "ALTA", ["GERENCIA_GENERAL"],
     "DEFINIDO", R26, "Comercial mantiene la fecha pese a que ninguna opción la cumple.", True),
    ("OV_DECISION_GG_RESUELTA", "Decisión de Gerencia General sobre una OV", "Comercial", "OV", "ALTA", _COMV, "DEFINIDO", R26,
     "Gerencia General aprobó (con su prioridad) o no la fecha de la OV.", True),
]
for _code, _n, _m, _t, _roles in [
        ("ov.decision_gg", "Decidir si va una OV que no cumple la fecha y su prioridad (Gerencia General)", "Comercial", "exclusivo",
         ["GERENCIA_GENERAL"])]:
    PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles:
        ROLE_PERMISSIONS.setdefault(_r, []).append((_code, "DEFINIDO", R26))
PARAMS += [
    ("sap_consultas", {"STOCK": "", "LIQUIDACION": ""}, "dict", "Integración SAP",
     "Códigos de las consultas SQL guardadas en el Service Layer para los datos sin entidad estándar (stock por lote y "
     "liquidaciones), con columnas nombradas como en la exportación de SAP.", "PENDIENTE", f"{R26}: conexión SAP Service Layer"),
    ("sap_sync_tipos", [], "list", "Integración SAP",
     "Datos que se traen de SAP automáticamente cada SAP_SYNC_MIN minutos (OV, CLIENTES, PRODUCTOS, DESPACHOS, STOCK, "
     "LIQUIDACION). Vacío: solo a pedido.", "PENDIENTE", f"{R26}: conexión SAP Service Layer"),
    ("sap_autoconfirmar", [], "list", "Integración SAP",
     "Datos de SAP que se autorizan solos si no tienen errores (los demás quedan para revisión y autorización, como las "
     "cargas de Excel).", "PENDIENTE", f"{R26}: conexión SAP Service Layer"),
]

# Observaciones del módulo V7 (26-oct-2026)
V7 = "Observaciones del módulo V7 (26-oct-2026)"
ALERT_TYPES += [
    ("OV_REGULARIZACION_FECHA", "Regularización con fecha no pasada: corregir", "Comercial", "Órdenes de venta", "ALTA",
     [], "DEFINIDO", f"{V7}: la regularización exige fecha anterior a hoy; se guarda el borrador y se alerta para corregir",
     "Se registra una regularización con fecha de hoy o posterior (va solo a quien la registró).", True),
]
_COMP = ["EJECUTIVO_VENTAS", "COORD_VENTAS", "JEFE_VENTAS", "GERENTE_COMERCIAL"]
ALERT_TYPES += [
    ("CLIENTE_PENALIDAD", "Penalidad de cliente: registrar si se pagó o se desestimó", "Comercial", "Clientes", "ALTA",
     ["COORD_VENTAS", "JEFE_VENTAS"], "DEFINIDO",
     f"{V7}: al detectar una penalidad se alerta al vendedor o ejecutivo, al Coordinador y al Jefe Comercial",
     "El sistema detecta una penalidad al registrar la entrega o Comercial la registra.", True),
]
PARAMS += [
    ("prefijo_codigo_cliente", "C", "str", "Comercial",
     "Prefijo del código correlativo para clientes nuevos cuando aún no hay códigos de SAP cargados (si los hay, se usa "
     "el mismo prefijo y ancho que SAP).", "PROPUESTO", f"{V7}: respetar los códigos de clientes de SAP"),
]
for _code, _n, _m, _t, _roles in [
        ("clientes.penalidad", "Registrar penalidades de clientes y si se pagaron o desestimaron", "Comercial", "edicion",
         _COMP)]:
    PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles + ["GERENCIA_GENERAL"]:
        ROLE_PERMISSIONS.setdefault(_r, []).append((_code, "DEFINIDO", V7))
PARAMS += [
    ("cerrar_ov_cerrada_en_sap", True, "bool", "Integración SAP",
     "Al cargar las OV de SAP, una OV abierta en el módulo que SAP ya cerró (atendida) y que aún no entró a preparación se "
     "cierra como «Atendida en SAP»: libera sus reservas y no descuenta stock (lo refleja la próxima carga de stock de "
     "SAP). Si ya está en preparación o en ruta, manda el módulo y queda como diferencia para revisar.", "PROPUESTO",
     f"{V7}: la carga de SAP no analiza las OV cerradas y no duplica las abiertas"),
]
PARAMS += [
    ("meta_otif_pct", 95, "float", "Comercial", "Meta de OTIF del informe de gestión comercial (bajo la meta se recomienda revisar).",
     "PROPUESTO", f"{V7}: informe comercial con OTIF, fill rate y on time"),
    ("tolerancia_meta_pct", 10, "float", "Comercial",
     "Puntos porcentuales bajo el avance esperado a la fecha a partir de los cuales una meta se marca como atrasada.",
     "PROPUESTO", f"{V7}: alerta cuando el avance de la meta está por debajo"),
]
for _r in ("GERENTE_COMERCIAL",):
    if not any(p[0] == "informes.comercial" for p in ROLE_PERMISSIONS[_r]):
        ROLE_PERMISSIONS[_r].append(("informes.comercial", "DEFINIDO", f"{V7}: informe de gestión comercial"))
ALERT_TYPES += [
    ("META_ATRASADA", "Meta de venta atrasada", "Comercial", "Objetivos", "MEDIA", ["COORD_VENTAS", "JEFE_VENTAS", "GERENTE_COMERCIAL"],
     "DEFINIDO", f"{V7}: alertar si el avance de la meta (vendedor, canal o total) está debajo de lo esperado",
     "Una vez por semana mientras el avance esté por debajo del esperado menos la tolerancia.", False),
]
PARAMS += [
    ("sap_escritura_cotizaciones", False, "bool", "Integración SAP",
     "Permite registrar en SAP (Service Layer, POST Quotations) las cotizaciones emitidas en el módulo. Es escritura en "
     "SAP: habilitarlo solo con la autorización de la empresa y un usuario de SAP con ese permiso.", "PENDIENTE",
     f"{V7}: cotizaciones del módulo visibles en SAP"),
]
for _code, _n, _m, _t, _roles in [
        ("objetivos.registrar", "Registrar objetivos de venta (general, por canal y por vendedor)", "Comercial", "edicion",
         ["COORD_VENTAS", "JEFE_VENTAS", "GERENTE_COMERCIAL"])]:
    PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles + ["GERENCIA_GENERAL"]:
        ROLE_PERMISSIONS.setdefault(_r, []).append((_code, "DEFINIDO", f"{V7}: objetivos registrables por Coordinador, Jefe y Gerente Comercial"))
    for _r in _roles:
        if not any(p[0] == "objetivos.ver" for p in ROLE_PERMISSIONS[_r]):
            ROLE_PERMISSIONS[_r].append(("objetivos.ver", "DEFINIDO", V7))
PARAMS += [
    ("demanda_cambio_requiere_gg", True, "bool", "Comercial",
     "Modificar una proyección de demanda ya registrada requiere la justificación y la autorización de Gerencia General.",
     "DEFINIDO", f"{V7}: proyección de demanda"),
]
ALERT_TYPES += [
    ("DEMANDA_CAMBIO", "Autorizar cambio de proyección de demanda", "Gerencia", "Proyección de demanda", "MEDIA",
     ["GERENCIA_GENERAL"], "DEFINIDO", f"{V7}: la modificación de la proyección la autoriza Gerencia General",
     "Comercial solicita modificar una proyección ya registrada.", True),
]
for _code, _n, _m, _t, _roles in [
        ("demanda.aprobar_cambio", "Autorizar cambios de la proyección de demanda (Gerencia General)", "Comercial", "exclusivo",
         ["GERENCIA_GENERAL"])]:
    PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles:
        ROLE_PERMISSIONS.setdefault(_r, []).append((_code, "DEFINIDO", V7))
for _code, _n, _m, _t, _roles in [
        ("mercado.sustitutos", "Registrar productos sustitutos (relación con nuestros productos)", "Comercial", "edicion",
         ["COORD_VENTAS", "JEFE_VENTAS", "GERENTE_COMERCIAL"])]:
    PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles + ["GERENCIA_GENERAL"]:
        ROLE_PERMISSIONS.setdefault(_r, []).append((_code, "DEFINIDO", f"{V7}: sustitutos y competencia por Coordinador, Jefe y Gerente Comercial"))
if not any(p[0] == "mercado.registrar" for p in ROLE_PERMISSIONS["GERENTE_COMERCIAL"]):
    ROLE_PERMISSIONS["GERENTE_COMERCIAL"].append(("mercado.registrar", "DEFINIDO", f"{V7}: competencia directa registrada también por el Gerente Comercial"))
PARAMS += [
    ("precio_limite_informativo", True, "bool", "Comercial",
     "Una OV con precio EN EL LÍMITE del mínimo (dentro del margen de alerta) solo genera un aviso informativo y no se "
     "detiene; por debajo del mínimo sí se detiene hasta la confirmación comercial.", "DEFINIDO",
     f"{V7}: OV en el límite del precio = informativa"),
]
ALERT_TYPES += [
    ("OV_PRECIO_LIMITE", "OV con precio en el límite de la lista (informativa)", "Comercial", "Cambios de OV", "BAJA",
     ["COORD_VENTAS", "JEFE_VENTAS"], "DEFINIDO", f"{V7}: OV en el límite del precio solo informa", 
     "El precio de una línea está dentro del margen de alerta sobre el mínimo.", False),
]
ALERT_INFORMATIVAS = set(ALERT_INFORMATIVAS) | {"OV_PRECIO_LIMITE", "META_ATRASADA"}
PARAMS += [
    ("turnos_areas_a_cargo", {"Logística": ["Almacén", "Distribución"]}, "dict", "Configuración",
     "Áreas adicionales cuyos turnos gestiona cada área (cada responsable gestiona su propia área).", "PROPUESTO",
     f"{V7}: turnos y personal solo de su área"),
]
# V7: turnos y personal: los coordinadores en adelante de cada área; en Producción también los asistentes y en Almacén
# también el Líder Operativo (cada uno solo su área)
for _r in ("COORD_VENTAS", "COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN", "COORD_DISTRIBUCION", "COORD_LOGISTICA",
           "SUPERV_CALIDAD", "GERENTE_COMERCIAL", "ASIST_PRODUCCION", "LIDER_ALMACEN"):
    if not any(p[0] == "turnos.gestionar" for p in ROLE_PERMISSIONS.get(_r, [])):
        ROLE_PERMISSIONS.setdefault(_r, []).append(("turnos.gestionar", "DEFINIDO", f"{V7}: turnos de su propia área"))
# V7: solicitan movimientos jefes, supervisores, coordinadores, líderes operativos (producción, logística, calidad) y el
# montacarguista; ejecutan el montacarguista, el auxiliar de almacén o el auxiliar de distribución
_MOV_QUITA = ["ASIST_PRODUCCION", "AUX_ALMACEN", "AUX_DESPACHO", "ASIST_CALIDAD", "ASIST_DISTRIBUCION"]
for _r in _MOV_QUITA:
    ROLE_PERMISSIONS[_r] = [x for x in ROLE_PERMISSIONS.get(_r, []) if x[0] != "movimiento.solicitar"]
PERMISOS_RETIRADOS += [(r, "movimiento.solicitar", V7) for r in _MOV_QUITA]
for _r in ("AUX_ALMACEN", "AUX_DESPACHO"):
    if not any(p[0] == "movimiento.ejecutar" for p in ROLE_PERMISSIONS.get(_r, [])):
        ROLE_PERMISSIONS[_r].append(("movimiento.ejecutar", "DEFINIDO", f"{V7}: también mueven el auxiliar de almacén y de distribución"))
PARAMS += [
    ("carga_chofer_primero", True, "bool", "Distribución",
     "El chofer valida primero la carga (cantidad, lote, presentación y producto); después la valida el auxiliar de "
     "distribución asignado a la ruta (si lo hay).", "DEFINIDO", f"{V7}: secuencia de validación de la carga"),
]
ALERT_TYPES += [
    ("CARGA_CHOFER_OK", "El chofer validó la carga: sigue el auxiliar", "Distribución", "Carga", "MEDIA",
     ["COORD_DISTRIBUCION", "ASIST_DISTRIBUCION"], "DEFINIDO", f"{V7}: el chofer valida primero, luego el auxiliar",
     "El chofer validó cantidad, lote, presentación y producto de la carga.", True),
]

V8 = "Respuestas del cuestionario operativo (27-oct-2026)"
PARAMS += [
    ("geosatelital_link_horas", 24, "int", "Distribución",
     "Vigencia por defecto (horas) del enlace de seguimiento de una unidad generado en GEOSATELITAL (dura de 15 min a 24 h).",
     "DEFINIDO", f"{V8}: D03"),
]
PARAMS += [
    ("puntos_movimiento", {"*": ["Zona de recepción", "Zona de despacho", "Zona de cuarentena", "Zona de fumigación",
                                "Línea de producción", "Rack", "Área de reempaque"]}, "dict", "Almacén",
     "Puntos para los movimientos punto a punto por almacén ({código de almacén: [puntos]}; «*» = todos). Siempre se "
     "puede escribir otro punto. Los puntos reales de cada almacén los configura Almacén.", "PROPUESTO", f"{V8}: A03"),
    ("aviso_movimiento_min", 30, "int", "Almacén",
     "Anticipación por defecto del aviso de un movimiento programado; quien solicita puede elegir otra.", "DEFINIDO",
     f"{V8}: A04 (el tiempo puede variar)"),
]
PARAMS += [
    ("conteo_tolerancia_pct", 1, "float", "Almacén", "Diferencia (%) entre el conteo y SAP a partir de la cual se pide recuento.",
     "DEFINIDO", f"{V8}: A06"),
    ("conteo_tolerancia_kg", 5, "float", "Almacén", "Diferencia (kg) entre el conteo y SAP a partir de la cual se pide recuento.",
     "DEFINIDO", f"{V8}: A06"),
    ("conteo_ciclico_dias", 15, "int", "Almacén", "Cada cuántos días toca el conteo cíclico de cada almacén (0 = sin aviso).",
     "DEFINIDO", f"{V8}: A06 (conteo cíclico quincenal por zona)"),
]
ALERT_TYPES += [
    ("CONTEO_CICLICO", "Toca el conteo cíclico del almacén", "Almacén", "Inventario", "MEDIA",
     ["COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN", "LIDER_ALMACEN"], "DEFINIDO", f"{V8}: A06",
     "Pasaron los días configurados desde el último conteo cerrado del almacén.", True),
]
ALERT_TYPES += [
    ("FUMIGACION_REPETIDA", "Lote fumigado por segunda vez o más", "Calidad", "Calidad", "ALTA",
     ["JEFE_CALIDAD", "SUPERV_CALIDAD", "ASIST_CALIDAD"], "DEFINIDO", f"{V8}: A09 (alerta desde la 2.ª fumigación del lote)",
     "El mismo lote vuelve a pasar a «En fumigación».", True),
]
# Cambios de valor de parámetros ya existentes (se aplican una vez en bases existentes si aún tienen el valor anterior)
PARAMS_CAMBIO = [
    ("vistos_buenos_salida", ["SEGURIDAD", "AUX_DESPACHO", "LIDER_ALMACEN"], ["SEGURIDAD", "CHOFER", "LIDER_ALMACEN"],
     f"{V8}: D02 (visto bueno de salida: Seguridad, Chofer y Líder Operativo)"),
    ("geosatelital_url_panel", "", "https://allpa.panel.geosatelital.com/monitoring/dashboard", f"{V8}: D03"),
]
_NUEVOS = {k: n for k, _a, n, _f in PARAMS_CAMBIO}
PARAMS = [(k, _NUEVOS.get(k, v), *rest) for k, v, *rest in PARAMS]
PARAMS += [
    ("auxiliar_si_paradas_mayor_a", 3, "int", "Distribución",
     "La ruta lleva auxiliar de distribución acompañante si tiene más de este número de paradas (0 = no aplica).",
     "DEFINIDO", f"{V8}: D01"),
    ("auxiliar_si_kg_mayor_a", 2000, "float", "Distribución",
     "La ruta lleva auxiliar acompañante si su peso supera estos kg (0 = no aplica). También si el cliente lo pide en su ficha.",
     "DEFINIDO", f"{V8}: D01"),
]
PARAMS += [
    ("sap_sync_horario", "06:00-21:00", "str", "Integración SAP",
     "Horario de la sincronización automática con SAP (HH:MM-HH:MM). La frecuencia se fija en el servidor (SAP_SYNC_MIN=1: "
     "cada minuto). Si SAP no cambió, no se crea una carga nueva.", "DEFINIDO", f"{V8}: S07 (cada 1 minuto de 6:00 a 21:00)"),
    ("sap_escritura_empresas", ["ZZZ_CORPRODUC_TEST260826"], "list", "Integración SAP",
     "Bases de SAP (CompanyDB) en las que el módulo puede escribir (cotizaciones y OV). Solo la base de pruebas.", "DEFINIDO",
     f"{V8}: S06 (escritura autorizada para conectarlo con la base de pruebas de SAP)"),
]
PARAMS_CAMBIO += [
    ("sap_escritura_cotizaciones", False, True, f"{V8}: S06 (autorizado escribir en la base de pruebas de SAP)"),
]
_NUEVOS = {k: n for k, _a, n, _f in PARAMS_CAMBIO}
PARAMS = [(k, _NUEVOS.get(k, v), *rest) for k, v, *rest in PARAMS]
PARAMS_CAMBIO += [
    ("sap_sync_tipos", [], ["OV", "CLIENTES", "PRODUCTOS", "DESPACHOS"],
     f"{V8}: S07 (sincronizar con SAP; stock y liquidaciones cuando se definan sus consultas en el Service Layer)"),
]
_NUEVOS = {k: n for k, _a, n, _f in PARAMS_CAMBIO}
PARAMS = [(k, _NUEVOS.get(k, v), *rest) for k, v, *rest in PARAMS]

V9 = "Respuestas del cuestionario operativo (28-oct-2026)"
for _code, _n, _m, _t, _roles in [
        ("ov.regularizar_cerrar", "Cerrar una regularización de OV (descuenta el inventario con la guía)", "Comercial", "aprobacion",
         ["COORD_VENTAS", "JEFE_VENTAS", "GERENTE_COMERCIAL", "GERENCIA_GENERAL"]),
        ("clientes.penalidad_desestimar", "Desestimar una penalidad de cliente (con motivo)", "Comercial", "aprobacion",
         ["JEFE_VENTAS", "GERENCIA_GENERAL"])]:
    PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles:
        ROLE_PERMISSIONS.setdefault(_r, []).append((_code, "DEFINIDO", V9))
# C02: también registra regularizaciones el Gerente Comercial
if not any(p[0] == "ov.regularizar" for p in ROLE_PERMISSIONS["GERENTE_COMERCIAL"]):
    ROLE_PERMISSIONS["GERENTE_COMERCIAL"].append(("ov.regularizar", "DEFINIDO", f"{V9}: C02"))
PARAMS += [
    ("regularizacion_exige_guia", True, "bool", "Comercial",
     "Para cerrar una regularización (descontar lo que salió) es obligatoria la guía de remisión; sin guía queda en borrador.",
     "DEFINIDO", f"{V9}: C01"),
    ("penalidad_dias_resolver", 7, "int", "Comercial",
     "Días para registrar si una penalidad se pagó o se desestimó; vencido el plazo se alerta al Jefe Comercial.",
     "DEFINIDO", f"{V9}: C05"),
    ("correo_dominio_corporativo", "corporacionproductiva.com", "str", "Sistemas",
     "Dominio aceptado al cargar usuarios por Excel (vacío = cualquier dominio).",
     "PROPUESTO", f"{V9}: dominio de los correos corporativos recibidos"),
]
ALERT_TYPES += [
    ("REGULARIZACION_GUIA", "Adjuntar la guía de una regularización de OV", "Distribución", "Documentos", "MEDIA",
     ["COORD_DISTRIBUCION", "ASIST_DISTRIBUCION"], "DEFINIDO", f"{V9}: C01",
     "Comercial pide la guía de lo que salió para cerrar la regularización.", True),
    ("PENALIDAD_VENCIDA", "Penalidad sin resolver en el plazo", "Comercial", "Clientes", "ALTA", ["JEFE_VENTAS"], "DEFINIDO",
     f"{V9}: C05", "Pasaron los días configurados sin registrar si la penalidad se pagó o se desestimó.", True),
]


# ----------------------------------------------------------------------------------------------------------------------
# V10: indicaciones del 28-oct-2026 (OV del módulo reflejadas en SAP; corte de las 12:00 por tipo de producto)
V10 = "Indicaciones de la empresa (28-oct-2026)"
PARAMS += [
    ("sap_escritura_ov", True, "bool", "Integración SAP",
     "La OV registrada en el módulo se crea en SAP (y se envían sus cambios y su cancelación), solo en las bases de "
     "«sap_escritura_empresas».", "DEFINIDO",
     f"{V10}: «todo lo que se haga en el sistema debe verse reflejado en el SAP (subir OV…)»"),
    ("tipos_ov_despues_corte", ["MP", "GR"], "list", "Comercial",
     "Tipos de producto sin hora de corte para el despacho del día siguiente (MP = materia prima, GR = granel).",
     "DEFINIDO", f"{V10}: «el corte de las 12 es siempre y cuando el despacho se realice al día siguiente y no aplica "
                 "para materia prima ni granel, solo para producto terminado»"),
]
ALERT_TYPES += [
    ("SAP_OV_ERROR", "OV no registrada en SAP", "Sistemas", "Integración SAP", "ALTA", ["SISTEMAS", "COORD_VENTAS"],
     "DEFINIDO", f"{V10}", "SAP rechazó crear, actualizar o cancelar una OV del módulo; se reintenta solo.", True),
]

# ----------------------------------------------------------------------------------------------------------------------
# V11: rediseño de informes y tableros (28-oct-2026): pertinencia de indicadores por área, informe predeterminado y
# personalizado con plantillas
V11 = "Rediseño de informes y tableros (28-oct-2026)"
PARAMS += [
    ("indicadores_ocultos", {}, "dict", "Informes",
     "Indicadores retirados de un área o perfil: {«Producción» o código de rol: [códigos]}. Prevalece sobre la matriz de "
     "indicadores (docs/26) en el inicio, los informes, el informe personalizado, sus exportaciones y las plantillas.",
     "DEFINIDO", f"{V11}: «si el usuario indica que un indicador no debe mostrarse a un área, se elimina de su vista»"),
]
for _code, _n, _m, _t, _roles in [
        ("informes.plantillas_compartidas", "Publicar plantillas de informe para su área", "Informes", "administracion",
         ["GERENCIA_GENERAL", "GERENCIA_OPERACIONES", "SISTEMAS", "GERENTE_COMERCIAL", "JEFE_VENTAS", "JEFE_LOGISTICA",
          "COORD_ALMACEN", "COORD_ALMACEN_MP", "COORD_DISTRIBUCION", "JEFE_PRODUCCION", "JEFE_CALIDAD", "COMPRAS",
          "COORD_FINANZAS"])]:
    PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles:
        ROLE_PERMISSIONS.setdefault(_r, []).append((_code, "PROPUESTO", f"{V11}: jefaturas y coordinaciones de área"))

# ----------------------------------------------------------------------------------------------------------------------
# V12: indicaciones del 29-oct-2026 (Producción y Distribución)
V12 = "Indicaciones de la empresa (29-oct-2026)"
PARAMS += [
    ("hora_inicio_produccion", "08:00", "str", "Producción",
     "Inicio de la jornada de producción: base para lo esperado a cada hora (planificado vs ejecutado del día).",
     "PROPUESTO", f"{V12}: inicio de Producción (por confirmar el horario real)"),
    ("hora_fin_produccion", "17:00", "str", "Producción",
     "Cierre de la jornada: base para estimar cuánto se producirá y si las líneas terminan lo programado.",
     "PROPUESTO", f"{V12}: inicio de Producción (por confirmar el horario real)"),
    ("horas_jornada_produccion", 8, "int", "Producción",
     "Horas productivas por día: convierte la capacidad kg/día de la tabla en kg/hora cuando aún no hay ritmo real.",
     "PROPUESTO", f"{V12}: tiempo estimado por línea"),
    ("parada_prolongada_min", 30, "int", "Producción",
     "Minutos de parada continua de una línea para alertar como parada prolongada.",
     "PROPUESTO", f"{V12}: «alertar paradas prolongadas»"),
    ("desviacion_plan_alerta_pct", 10, "int", "Producción",
     "Desviación (%) de lo producido frente a lo esperado a la hora para alertar en el inicio de Producción.",
     "PROPUESTO", f"{V12}: «indicar si hay desviación entre lo planificado y lo que se está produciendo»"),
]
ALERT_TYPES += [
    ("PARADA_PROLONGADA", "Parada prolongada de línea", "Producción", "Producción", "ALTA",
     ["JEFE_PRODUCCION", "ASIST_PRODUCCION", "GERENCIA_OPERACIONES"], "DEFINIDO", f"{V12}",
     "Una línea lleva parada más del tiempo configurado; se indica el motivo registrado.", True),
]
PARAMS += [
    ("reglas_recomendacion_produccion", {"bajo_promedio_pct": 15, "merma_sobre_promedio_pct": 30, "ausencia_alta_pct": 10,
                                         "mejor_linea_pct": 20, "capacidad_baja_pct": 60, "min_partes": 3}, "dict", "Producción",
     "Umbrales de las recomendaciones del informe de Producción: persona por debajo del promedio de su línea, merma "
     "sobre el promedio, tasa de faltas alta, línea donde rinde más, capacidad poco aprovechada y mínimo de partes.",
     "PROPUESTO", f"{V12}: recomendaciones en base a los análisis"),
]
ALERT_TYPES += [
    ("MERMA_REMANENTE_DESTINO", "Definir destino de merma y remanente de MP", "Producción", "Producción", "MEDIA",
     ["JEFE_CALIDAD", "SUPERV_CALIDAD", "GERENCIA_OPERACIONES", "JEFE_LOGISTICA"], "DEFINIDO", f"{V12}",
     "Al cerrar un parte con merma o remanente de materia prima, Calidad, Operaciones y Logística deciden qué hacer.", True),
]
PARAMS += [
    ("hora_movimiento_programado", "08:00", "str", "Almacén",
     "Hora sugerida al programar un movimiento por día (se puede cambiar al solicitar o reprogramar).",
     "PROPUESTO", f"{V12}: «cuando es programado se puede indicar por día pero también modificar la hora»"),
]
PARAMS += [
    ("stock_reserva_dias", 7, "int", "Producción",
     "Días de demanda que se mantienen como stock de reserva en almacén (nuevos pedidos o variaciones) al preprogramar "
     "la producción desde la proyección de demanda.", "PROPUESTO", f"{V12}: «manteniendo siempre un stock de reserva»"),
    ("marcas_propias", [], "list", "Comercial",
     "Marcas propias: un producto terminado de otra marca se muestra como «marca blanca» en la proyección.",
     "PROPUESTO", f"{V12}: «se diferencia producto terminado, marca blanca, granel y demás»"),
    ("demanda_presolicitud_roles", ["COMPRAS", "GERENCIA_OPERACIONES", "GERENCIA_GENERAL"], "list", "Compras",
     "Perfiles que ven las presolicitudes de compra de la proyección de demanda (no se muestran a Producción).",
     "DEFINIDO", f"{V12}: «a compras nacionales, jefatura de operaciones y gerente general adjunto»"),
    ("demanda_aviso_compra_dias", 7, "int", "Compras",
     "Días antes de la fecha máxima para pedir una MP faltante de la proyección en que se avisa.",
     "PROPUESTO", f"{V12}: presolicitud con fecha máxima"),
]
ALERT_TYPES += [
    ("PROYECCION_COMPRA", "Fecha máxima para pedir MP de la proyección", "Compras", "Compras", "MEDIA",
     ["COMPRAS", "GERENCIA_OPERACIONES", "GERENCIA_GENERAL"], "DEFINIDO", f"{V12}",
     "Se acerca o pasó la fecha máxima para pedir una materia prima que falta para cubrir la proyección de demanda.", True),
]

# ---- V12 Distribución -------------------------------------------------------------------------------------------------
# Checklist de inspección vehicular CP-OPE-004 (formato de la empresa, versión 15/06/2026): (código, zona, ítem, NN)
CHECKLIST_VEHICULAR = [
    ("LUZ_ALTAS", "Sistema de luces", "Luces delanteras altas", True),
    ("LUZ_BAJAS", "Sistema de luces", "Luces delanteras bajas", True),
    ("LUZ_EMERGENCIA", "Sistema de luces", "Luces de emergencia", False),
    ("LUZ_NEBLINERAS", "Sistema de luces", "Luces neblineras", False),
    ("LUZ_DIRECCIONALES", "Sistema de luces", "Luces direccionales", False),
    ("LUZ_FRENO", "Sistema de luces", "Luz de freno", False),
    ("LUZ_CABINA", "Sistema de luces", "Luz de cabina", False),
    ("LUZ_FURGON", "Sistema de luces", "Luz de furgón", False),
    ("EXT_PARABRISAS_DEL", "Parte externa", "Parabrisas delantera", False),
    ("EXT_PARABRISAS_POS", "Parte externa", "Parabrisas posterior", False),
    ("EXT_LIMPIAPARABRISAS", "Parte externa", "Limpia parabrisas", False),
    ("EXT_VIDRIO", "Parte externa", "Vidrio de parabrisas", False),
    ("EXT_RETROVISOR", "Parte externa", "Espejo retrovisor exterior", False),
    ("EXT_LATERALES", "Parte externa", "Espejos laterales", False),
    ("INT_TABLERO", "Parte interna", "Estado de tablero / indicadores", False),
    ("INT_ASIENTOS", "Parte interna", "Asientos", False),
    ("INT_PALANCA", "Parte interna", "Palanca de velocidades", False),
    ("INT_FRENO_MANO", "Parte interna", "Freno de mano", True),
    ("INT_ACELERADOR", "Parte interna", "Acelerador", False),
    ("INT_TIMON", "Parte interna", "Timón de dirección", False),
    ("INT_CLAXON", "Parte interna", "Claxon", False),
    ("INT_ELEVALUNAS", "Parte interna", "Elevalunas", False),
    ("INT_FRENO_SERVICIO", "Parte interna", "Freno de servicio", True),
    ("INT_CINTURON_CHOFER", "Parte interna", "Cinturón de seguridad chofer", False),
    ("INT_CINTURON_COPILOTO", "Parte interna", "Cinturón de seguridad copiloto", False),
    ("INT_CINTURON_POST", "Parte interna", "Cinturón de seguridad asiento posterior", False),
    ("INT_RETROVISOR", "Parte interna", "Espejo retrovisor interior", False),
    ("INT_ORDEN", "Parte interna", "Orden y limpieza", False),
    ("INT_DIRECCION", "Parte interna", "Dirección", False),
    ("LLANTA_DEL_DER", "Estado de llantas", "Llanta(s) delantera(s) derecha(s)", False),
    ("LLANTA_DEL_IZQ", "Estado de llantas", "Llanta(s) delantera(s) izquierda(s)", False),
    ("LLANTA_POS_DER", "Estado de llantas", "Llanta(s) posterior(es) derecha(s)", False),
    ("LLANTA_POS_IZQ", "Estado de llantas", "Llanta(s) posterior(es) izquierda(s)", False),
    ("SEG_CONOS", "Accesorios de seguridad", "Conos de seguridad (2)", False),
    ("SEG_EXTINTOR", "Accesorios de seguridad", "Extintor", False),
    ("SEG_ALARMA_RETRO", "Accesorios de seguridad", "Alarma de retroceso", False),
    ("SEG_CUNAS", "Accesorios de seguridad", "Cuñas de seguridad", False),
]
_GO_FIN = ["GERENCIA_OPERACIONES", "COORD_FINANZAS"]
_DIST = ["COORD_DISTRIBUCION", "ASIST_DISTRIBUCION"]
for _code, _n, _m, _t, _roles in [
        ("distribucion.guia_modificar", "Modificar guías y pre-guías (validar, cambiar fecha)", "Distribución", "edicion", _DIST),
        ("distribucion.checklist", "Registrar el checklist vehicular de salida y retorno", "Distribución", "edicion",
         ["CONDUCTOR"] + _DIST),
        ("distribucion.checklist_validar", "Validar el checklist vehicular y registrar el kilometraje", "Distribución",
         "aprobacion", ["SEGURIDAD"]),
        ("distribucion.incidencia_editar", "Modificar incidencias (queda registro y motivo)", "Distribución", "edicion",
         _DIST + ["JEFE_LOGISTICA", "GERENCIA_OPERACIONES"]),
        ("terceros.registrar", "Registrar servicios de transporte tercero, facturas y tarifario", "Distribución", "edicion", _DIST),
        ("terceros.tarifario", "Modificar el tarifario de transporte tercero", "Distribución", "edicion", ["COORD_DISTRIBUCION"]),
        ("terceros.aprobar", "Aprobar la contratación de transporte tercero", "Gerencia", "aprobacion", ["GERENCIA_OPERACIONES"]),
        ("terceros.oc", "Registrar la orden de compra del transporte tercero", "Compras", "edicion", ["COMPRAS"]),
        ("terceros.finanzas", "Validar expedientes de terceros, programar y registrar pagos", "Finanzas", "aprobacion",
         ["COORD_FINANZAS"]),
        ("terceros.ver", "Consultar transporte tercero, expedientes e indicadores de proveedores", "Distribución", "consulta",
         _DIST + ["GERENCIA_OPERACIONES", "GERENCIA_GENERAL", "JEFE_LOGISTICA", "COMPRAS", "COORD_FINANZAS"]),
        ("presupuesto.registrar", "Registrar el presupuesto del área y su gasto real", "Distribución", "edicion",
         ["COORD_DISTRIBUCION"]),
        ("presupuesto.aprobar", "Aprobar u observar el presupuesto del área", "Finanzas", "aprobacion", ["COORD_FINANZAS"]),
        ("presupuesto.ver", "Consultar el presupuesto y su consumo", "Distribución", "consulta",
         _DIST + ["COORD_FINANZAS", "GERENCIA_OPERACIONES", "GERENCIA_GENERAL", "JEFE_LOGISTICA"]),
        ("mantenimiento.factura", "Registrar la factura de un mantenimiento", "Compras", "edicion", ["COMPRAS"] + _DIST)]:
    PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles:
        ROLE_PERMISSIONS.setdefault(_r, []).append((_code, "DEFINIDO", V12))
PARAMS += [
    ("aviso_documentos_vehiculo_dias", {"SOAT": 14, "TARJETA_CIRCULACION": 30, "REVISION_TECNICA": 30, "*": 15}, "dict",
     "Distribución", "Días de anticipación del aviso por tipo de documento; además se recuerda un día antes y el mismo día.",
     "DEFINIDO", f"{V12}: SOAT 2 semanas, tarjeta de circulación y revisión técnica 1 mes, recordatorio 1 día antes y el mismo día"),
    ("km_mantenimiento_preventivo", 5000, "float", "Distribución",
     "Cada cuántos km corresponde el mantenimiento preventivo (se avisa con «margen_km_mantenimiento» de anticipación).",
     "DEFINIDO", f"{V12}: «cada 5 mil km se debe hacer mantenimiento», aviso 500 km antes"),
    ("hora_corte_rutas", "15:00", "str", "Distribución",
     "Hasta esta hora del día anterior se planifican las rutas del día siguiente; después, lo que se prepare o pida para "
     "mañana se registra y se alerta a Distribución para que confirme si entra en la ruta.",
     "DEFINIDO", f"{V12}: «hora de corte para organizar despachos 3:00 p. m.»"),
    ("presupuesto_alerta_pct", 75, "int", "Distribución",
     "Porcentaje consumido del presupuesto (del periodo) a partir del cual se alerta.", "DEFINIDO",
     f"{V12}: «alertar cuando esté al 75 % de consumido el presupuesto»"),
    ("terceros_tipos_servicio", {"Fletes": ["Despacho de venta", "Recojo de compras", "Traslado", "Devolución"],
                                 "Estibas": ["Carga", "Descarga", "Carga y descarga"]}, "dict", "Distribución",
     "Tipos de servicio y subcategorías del transporte tercero. Se reemplazan por los de SAP cuando se conecte el Service Layer.",
     "PROPUESTO", f"{V12}: «jalar del SAP fletes y estibas y sus subcategorías»"),
    ("terceros_centros_costo", [], "list", "Distribución",
     "Centros de costo para la factura de transporte tercero (se cargan desde SAP o los registra Sistemas).",
     "PROPUESTO", f"{V12}: centro de costo de la factura"),
    ("igv_pct", 18, "float", "Finanzas", "IGV vigente para mostrar montos sin y con IGV.", "DEFINIDO", f"{V12}"),
]
ALERT_TYPES += [
    ("CHECKLIST_OBSERVADO", "Checklist vehicular con observaciones", "Distribución", "Flota", "ALTA",
     _DIST + ["SEGURIDAD"], "DEFINIDO", f"{V12}", "El chofer marcó un ítem en mal estado u observaciones de choques o raspaduras.", True),
    ("TARIFARIO_MODIFICADO", "Tarifario de transporte tercero modificado", "Distribución", "Terceros", "MEDIA", _GO_FIN,
     "DEFINIDO", f"{V12}", "El Coordinador de Distribución actualizó el tarifario.", True),
    ("TERCERO_SOBRE_TARIFA", "Transporte tercero por encima del tarifario", "Distribución", "Terceros", "ALTA", _GO_FIN,
     "DEFINIDO", f"{V12}", "Se registró un servicio con precio mayor al del tarifario (con motivo).", True),
    ("TERCERO_POR_APROBAR", "Transporte tercero por aprobar", "Gerencia", "Terceros", "ALTA", ["GERENCIA_OPERACIONES"],
     "DEFINIDO", f"{V12}", "Antes de contratar un transporte tercero lo aprueba Gerencia de Operaciones; Finanzas es informada.", True),
    ("TERCERO_OC", "Elaborar OC de transporte tercero", "Compras", "Terceros", "MEDIA", ["COMPRAS"], "DEFINIDO", f"{V12}",
     "Distribución registró la factura del proveedor: Compras elabora la orden de compra.", True),
    ("TERCERO_EXPEDIENTE", "Expediente de transporte tercero por validar", "Finanzas", "Terceros", "MEDIA", ["COORD_FINANZAS"],
     "DEFINIDO", f"{V12}", "Expediente completo (factura, guía y OC): Finanzas valida y programa el pago.", True),
    ("TERCERO_PAGO_VENCIDO", "Pago a transporte tercero fuera de lo programado", "Finanzas", "Terceros", "ALTA",
     ["COORD_FINANZAS", "COORD_DISTRIBUCION"], "DEFINIDO", f"{V12}", "Pasó la fecha programada sin registrar el pago.", True),
    ("PRESUPUESTO_POR_APROBAR", "Presupuesto del área por aprobar", "Finanzas", "Presupuesto", "MEDIA", ["COORD_FINANZAS"],
     "DEFINIDO", f"{V12}", "El Coordinador de Distribución envió el presupuesto.", True),
    ("PRESUPUESTO_CONSUMO", "Presupuesto con consumo alto", "Distribución", "Presupuesto", "ALTA",
     ["COORD_DISTRIBUCION", "GERENCIA_OPERACIONES", "COORD_FINANZAS"], "DEFINIDO", f"{V12}",
     "Se consumió el porcentaje configurado del presupuesto del periodo.", True),
    ("RUTA_FUERA_CORTE", "Despacho para mañana después del corte de rutas", "Distribución", "Rutas", "MEDIA", _DIST,
     "DEFINIDO", f"{V12}", "Se preparó o pidió un despacho para mañana después de la hora de corte: confirme si entra en la ruta.", True),
    ("GUIA_POR_VALIDAR", "Pre-guía por validar", "Distribución", "Guías", "MEDIA", _DIST, "DEFINIDO", f"{V12}",
     "Terminó el picking: revise la pre-guía contra la OV para registrar la guía en SAP.", True),
    ("INCIDENCIA_ALMACEN", "Confirmar lo devuelto de una incidencia", "Almacén", "Devoluciones", "ALTA",
     ["COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN", "LIDER_ALMACEN"], "DEFINIDO", f"{V12}",
     "Retornó mercadería por devolución, entrega parcial o cancelación: Almacén confirma lo recibido.", True),
    ("INCIDENCIA_NC", "Validar nota de crédito por devolución", "Finanzas", "Devoluciones", "ALTA", ["COORD_FINANZAS"],
     "DEFINIDO", f"{V12}", "La OV ya está facturada en SAP: Finanzas valida si corresponde nota de crédito.", True),
    ("INCIDENCIA_DEVOLUCION", "Solicitar devolución / NC de la incidencia", "Distribución", "Devoluciones", "ALTA",
     ["COORD_DISTRIBUCION"], "DEFINIDO", f"{V12}",
     "Almacén confirmó lo devuelto: el Coordinador de Distribución solicita la devolución o la nota de crédito.", True),
]
PARAMS += [
    ("exigir_checklist_vehicular", True, "bool", "Distribución",
     "La flota propia solo sale con el checklist de salida del chofer validado por Seguridad (sin puntos NN en mal estado) "
     "y el retorno se cierra con el checklist de retorno validado.", "DEFINIDO", f"{V12}: checklist al salir y volver"),
]

# ----------------------------------------------------------------------------------------------------------------------
# V13: indicaciones de Calidad del 30-oct-2026
V13 = "Indicaciones de Calidad (30-oct-2026)"
# PCC1 (REG-HACCP-CAL-002): se agregan el trigo mote (12.5 %) y el trigo en grano / entero pelado con la cebada cruda (14.5 %)
PCC1_HUMEDAD[:] = [(c, {"QUINUA_CANIHUA_MOTE": "Quinua y cañihua, maíz mote, trigo mote",
                        "TRIGO_CEBADA_CRUDA": "Trigo en grano, trigo entero pelado, cebada cruda"}.get(c, n), v)
                   for c, n, v in PCC1_HUMEDAD]
# Lote observado: categoría que registra Calidad (durante el proceso de producción o en almacén)
OBS_CATEGORIAS = [("PLAGA", "Presencia de plaga (para fumigar)"), ("PIEDRA", "Piedra"),
                  ("VENCIMIENTO", "Fecha de vencimiento"), ("HONGUEADO", "Hongueados"),
                  ("GRANOS_INFESTADOS", "Presencia de granos infestados")]
# Formatos de verificación por puntos (L-M-Mi-J-V-S-D, C / N/C y observación o acción correctiva), transcritos de los
# formatos enviados (PHS-001 y los de almacén de producto terminado y línea automática). Los de higiene personal y BPM
# quedan sin puntos hasta recibir sus formatos: Calidad puede registrarlos en la pantalla del formato.
CHECKLIST_CALIDAD = {
    "LIMPIEZA_EXTERNAS": ("PHS-001", "Control de limpieza y desinfección de áreas externas, programa 5S y SST", [
        ("", ["Zona de selección manual", "Patio de maniobras", "Contenedor de fumigación", "Zona de compresores",
              "Zona de mantenimiento", "Zona de almacenamiento Calidad", "Zona de mermas", "Zona de pallets",
              "Lavatorio - saneamiento", "Zona de insumos químicos", "Casilleros externos: hombres",
              "Vestuario mujeres: lavamanos, baño, ducha, casilleros", "Vestuario hombres: lavamanos, baño, ducha, casilleros",
              "Zona de lavamanos", "SS.HH. hombres", "Zona de comedor", "Parihuelas", "Zona de residuos",
              "Mat. de limpieza (tacho, recogedor, escoba)", "Orden - identificación"])]),
    "LIMPIEZA_ALMACEN_PT": ("PHS-002", "Control de limpieza del área de almacén de producto terminado, "
                                       "programa 5S y SST", [
        ("", ["Pisos", "Paredes", "Techo - iluminación", "Puerta", "Racks productos importados", "Racks materia prima",
              "Miniracks x 5 kg", "Miniracks - suministros", "Parihuelas", "Mat. de limpieza (tacho, recogedor, escoba)",
              "Balanza", "Montacarga / stoka", "Escalera", "Estiba de producto", "Orden - identificación"]),
        ("Área de oficina", ["Escritorio", "Cuadernos y archivos rotulados y en su sitio", "Computadora (limpia y ordenada)"]),
        ("Programa de 5S", ["Toda el área se encuentra debidamente rotulada", "Existen algún elemento innecesario en el área",
                            "Se mantiene cada cosa en su lugar", "Zona de producto no conforme ordenada"]),
        ("Programa de seguridad y salud", ["Pasadizos libres", "Equipo de protección personal en buen estado",
                                           "Apilamiento de sacos y producto terminado según lo establecido",
                                           "Escalera en buen estado para ser usada"])]),
    "LIMPIEZA_LINEA": ("PHS-002", "Control de limpieza y desinfección del área de óptica y envasado automático, "
                                  "programa 5S y SST", [
        ("", ["Pisos", "Paredes", "Techo - iluminación", "Cortina sanitaria", "Tolva 1 (para procesamiento óptico)", "Zaranda",
              "Gravimétrica", "Selector óptico", "Tolva 2 (envasado óptico)", "Elevadores 1, 2, 3", "Tanque de recepción de granos",
              "Tubos transportadores de granos", "Tolva máq. envasadora 01", "Tolva máq. envasadora 02", "Tolva máq. envasadora 03",
              "Dosificadores máq. envasadora 01", "Dosificadores máq. envasadora 02", "Dosificadores máq. envasadora 03",
              "Faja transportadora de máq. envasadora 1", "Faja transportadora de máq. envasadora 2", "Enfardadora",
              "Mesa de envasado / balanza", "Parihuelas", "Mesa de selección (muestreo)", "Equipo insectocutor 2",
              "Mat. de limpieza (tacho, recogedor, escoba)", "Orden - identificación"]),
        ("Programa de 5S", ["Área identificada y delimitada", "Ausencia de elementos innecesarios", "Se mantiene cada cosa en su lugar"]),
        ("Programa de seguridad y salud", ["Área libre de residuos en el piso", "Equipo de protección personal en buen estado",
                                           "Equipos y máquinas operativos y en buen estado", "Ausencia de cables sueltos"])]),
}
# V14 (31-oct-2026): «higiene del personal» es el PHS-003 (grilla por persona y día: HP, ES, U/T, UÑ, H), que llegó en
# el archivo «BPM.pdf»; por eso ya no hay un formato «BPM» separado sin puntos. Tiene su propia pantalla.
HIGIENE_PERSONAL = ("PHS-003", "Control de higiene de personal")
HIGIENE_CRITERIOS = [("HP", "Higiene personal"), ("ES", "Estado de salud"), ("UT", "Uso de uniforme / tapaboca"),
                     ("UN", "Uñas"), ("H", "Heridas")]
HIGIENE_AREAS = [("SM", "Selección manual"), ("P", "Producción manual"), ("L", "Logística"), ("M", "Mantenimiento"),
                 ("S", "Saneamiento")]
# encabezado de los formatos de higiene y saneamiento (código, versión, fecha)
ENCABEZADOS_PHS = {"LIMPIEZA_EXTERNAS": ("PHS-001", "02", "13/12/21"), "LIMPIEZA_ALMACEN_PT": ("PHS-002", "02", "13/12/21"),
                   "LIMPIEZA_LINEA": ("PHS-002", "02", "13/12/21"), "HIGIENE_PERSONAL": ("PHS-003", "3", "22/05/23")}
_LOG13 = ["JEFE_LOGISTICA"]
_OPS13 = ["GERENCIA_OPERACIONES"]
ALERT_TYPES += [
    ("LOTE_OBSERVADO", "Lote observado por Calidad", "Calidad", "Stock", "ALTA",
     _CAL + ["COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN", "JEFE_PRODUCCION", "ASIST_PRODUCCION"], "DEFINIDO",
     f"{V13}", "Calidad observó un lote (plaga, piedra, vencimiento, hongos o granos infestados). Se recuerda cada semana "
               "mientras siga en stock.", True),
    ("REVISION_LOTE", "Solicitud de revisión de lote a Calidad", "Calidad", "Solicitudes", "MEDIA", _CAL + ["ASIST_CALIDAD"],
     "DEFINIDO", f"{V13}", "Revisar si el lote está apto para proceso, si va a fumigación o si se libera.", True),
    ("FUMIGACION_LIBERAR", "Lote en fumigación por liberar", "Calidad", "Stock", "MEDIA", _CAL, "DEFINIDO", f"{V13}",
     "Llegó la fecha prevista de liberación del lote en fumigación.", True),
    ("OBS_LINEA", "Observación de Calidad en la línea", "Producción", "Producción", "ALTA",
     ["JEFE_PRODUCCION", "ASIST_PRODUCCION"] + _CAL, "DEFINIDO", f"{V13}", "Calidad registró una observación en la línea.", True),
    ("MERMA_VALIDAR", "Validar la merma del proceso", "Calidad", "Producción", "MEDIA", _CAL + ["ASIST_CALIDAD"], "DEFINIDO",
     f"{V13}", "Terminó un proceso: Calidad valida que la merma cumpla el porcentaje y registra grano bueno y dañado.", True),
    ("REPROCESO_SOLICITADO", "Reproceso solicitado por Calidad", "Producción", "Producción", "ALTA",
     ["JEFE_PRODUCCION", "ASIST_PRODUCCION"], "DEFINIDO", f"{V13}", "Calidad pidió reprocesar la merma de un proceso.", True),
    ("REPROCESO_VENCIDO", "Reproceso no atendido en 48 h", "Calidad", "Producción", "ALTA", _CAL + ["JEFE_PRODUCCION"],
     "DEFINIDO", f"{V13}", "Producción no atendió el reproceso en el plazo.", True),
    ("INSPECCION", "Inspección programada / resultado", "Calidad", "Inspecciones", "ALTA",
     _CAL + ["JEFE_PRODUCCION", "COORD_ALMACEN", "COORD_ALMACEN_MP", "JEFE_LOGISTICA", "GERENCIA_OPERACIONES",
             "GERENTE_COMERCIAL", "JEFE_VENTAS", "COORD_FINANZAS"], "DEFINIDO", f"{V13}",
     "Inspección externa programada o con resultado: avisar a Producción, Almacén, Logística, Operaciones, Comercial y Finanzas.", True),
    ("HALLAZGO_TAREA", "Hallazgo por levantar", "Calidad", "Inspecciones", "ALTA", _CAL, "DEFINIDO", f"{V13}",
     "Hallazgo de inspección o visita asignado a un área para su levantamiento.", True),
    ("VISITA_ALMACEN_EXTERNO", "Visita de Calidad a almacén externo", "Almacén", "Inspecciones", "MEDIA",
     ["COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN"] + _CAL, "DEFINIDO", f"{V13}",
     "Calidad propone fecha y hora; Almacén confirma o reprograma.", True),
    ("DEVOLUCION_CALIDAD", "Devolución por causa de calidad", "Calidad", "Devoluciones", "ALTA", _CAL, "DEFINIDO", f"{V13}",
     "Una devolución o rechazo con causa de calidad requiere que Calidad actúe.", True),
]
_ARRIBOS = ["COMPRA_RECEPCION_PROGRAMAR", "IMPORT_LLEGADA", "LLEGADA_INCIDENTE", "COMPRA_DIFERENCIA", "IMPORT_DIFERENCIA"]
ALERT_TYPES[:] = [(c, n, a, g, p, (r + [x for x in _CAL if x not in r]) if c in _ARRIBOS else r, *rest)
                  for c, n, a, g, p, r, *rest in ALERT_TYPES]
ALERTAS_ROLES_CAMBIO += [(c, [], list(_CAL)) for c in _ARRIBOS]
for _code, _n, _m, _t, _roles in [
        ("calidad.gestion", "Quejas, no conformidades, inspecciones y visitas a almacenes externos", "Calidad", "edicion",
         _CAL + ["ASIST_CALIDAD"]),
        ("calidad.revision_solicitar", "Solicitar a Calidad la revisión o liberación de un lote", "Almacén", "edicion",
         ["COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN", "JEFE_PRODUCCION", "ASIST_PRODUCCION", "JEFE_LOGISTICA"]),
        ("calidad.formatos_configurar", "Configurar los puntos de los formatos de verificación", "Calidad", "administracion",
         ["JEFE_CALIDAD"]),
        ("produccion.lote_nuevo", "Registrar el ingreso de nuevo lote (formato de Producción)", "Producción", "edicion",
         ["JEFE_PRODUCCION", "ASIST_PRODUCCION"])]:
    PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles:
        ROLE_PERMISSIONS.setdefault(_r, []).append((_code, "DEFINIDO", V13))
for _r in _CAL + ["ASIST_CALIDAD"]:  # «Calidad recibe todas las compras nacionales e importaciones»: cuadro de llegadas
    ROLE_PERMISSIONS.setdefault(_r, []).append(("seguridad.llegadas", "DEFINIDO", V13))
PARAMS += [
    ("dias_recordatorio_lote_observado", 7, "int", "Calidad",
     "Cada cuántos días se recuerda un lote observado mientras no se use.", "DEFINIDO", f"{V13}: «alerta semanal hasta que lo utilicen»"),
    ("horas_reproceso", 48, "int", "Calidad",
     "Horas que tiene Producción para atender el reproceso pedido por Calidad antes de alertar a Calidad.", "DEFINIDO",
     f"{V13}: «si no se atienden en las próximas 48 horas le devuelve alerta a Calidad»"),
    ("merma_limite_gerencia_pct", {"*": 5}, "dict", "Calidad",
     "Porcentaje de merma aceptado por Gerencia, por línea («*» = todas). Calidad valida contra este límite.",
     "PROPUESTO", f"{V13}: «porcentaje requerido por gerencia» (por confirmar el valor por línea)"),
    ("checklist_calidad_puntos", {}, "dict", "Calidad",
     "Puntos de verificación registrados por Calidad para los formatos sin puntos (higiene personal, BPM).", "DEFINIDO", f"{V13}"),
]

# ---------------------------------------------------------------------------------------------------------------------
# V13b – Liquidación de proceso CP-OPE-004 (archivo «LIQUIDACIONES 2026», 30-oct-2026): solo Producción.
V13B = "Liquidación de proceso CP-OPE-004 (30-oct-2026)"
PERMISSIONS.append(("produccion.liquidacion_proceso", "Liquidación de proceso CP-OPE-004: registrar, editar y ver (solo Producción)",
                    "Producción", "edicion"))
for _r in ("JEFE_PRODUCCION", "ASIST_PRODUCCION"):
    ROLE_PERMISSIONS.setdefault(_r, []).append(("produccion.liquidacion_proceso", "DEFINIDO", V13B))
PARAMS += [
    ("liquidacion_proceso_pie", ["CORPORACIÓN PRODUCTIVA SAC", "RUC: 20517540341", "AV. AVIACIÓN 1560 - LA VICTORIA"], "list",
     "Documentos", "Pie del formato de liquidación de proceso CP-OPE-004.", "DEFINIDO", f"{V13B}: pie del formato"),
]

# ---------------------------------------------------------------------------------------------------------------------
# V14 (31-oct-2026): «ya no se cuenta con Gerencia de Operaciones, solo con jefatura; las aprobaciones de compras nacionales
# e importaciones las aprueba el Gerente General Adjunto, que tiene el mismo poder que el Gerente General».
V14 = "Indicaciones del 31-oct-2026 (V14)"
GGA = "GERENTE_GENERAL_ADJUNTO"
ROLES.append((GGA, "Gerente General Adjunto", "Gerencia", V14,
              "Mismo poder que Gerencia General; aprueba compras nacionales e importaciones."))
ROLE_PERMISSIONS[GGA] = [(p, o, f"{V14}: mismo poder que Gerencia General") for p, o, _ in ROLE_PERMISSIONS["GERENCIA_GENERAL"]]
for _perm in ("compras.aprobar_mayor_volumen", "compras.autorizar_bajo_observacion"):
    if not any(p == _perm for p, _, _ in ROLE_PERMISSIONS[GGA]):
        ROLE_PERMISSIONS[GGA].append((_perm, "DEFINIDO", V14))
    PERMISOS_RETIRADOS.append(("GERENCIA_OPERACIONES", _perm, V14))
    ROLE_PERMISSIONS["GERENCIA_OPERACIONES"] = [x for x in ROLE_PERMISSIONS["GERENCIA_OPERACIONES"] if x[0] != _perm]
# alertas: el GGA recibe lo mismo que Gerencia General; las de compras e importaciones dejan de ir a Gerencia de Operaciones
_COMPRAS_IMPORT = {c for c, *_ in ALERT_TYPES if c.startswith(("COMPRA_", "IMPORT_"))}
_ajuste = []
for _c, _n, _a, _g, _p, _r, *_rest in ALERT_TYPES:
    _nr = list(_r)
    _quita = ["GERENCIA_OPERACIONES"] if _c in _COMPRAS_IMPORT and "GERENCIA_OPERACIONES" in _nr else []
    _agrega = [GGA] if (("GERENCIA_GENERAL" in _nr) or _quita) and GGA not in _nr else []
    _nr = [x for x in _nr if x not in _quita] + _agrega
    if _quita or _agrega:
        ALERTAS_ROLES_CAMBIO.append((_c, _quita, _agrega))
    _ajuste.append((_c, _n, _a, _g, _p, _nr, *_rest))
ALERT_TYPES[:] = _ajuste

# ---------------------------------------------------------------------------------------------------------------------
# V15 (31-oct-2026): integración con SAP tolerante a cortes del túnel
V15 = "Indicaciones del 31-oct-2026 (V15): conexión con SAP"
ALERT_TYPES += [
    ("SAP_SIN_CONEXION", "SAP sin conexión (túnel o red)", "Sistemas", "Integración SAP", "ALTA",
     ["SISTEMAS", "JEFE_VENTAS", "COORD_VENTAS", GGA], "DEFINIDO", V15,
     "La sincronización no llega a SAP: lo registrado queda en cola y se envía solo al volver la conexión.", True),
]

# ---------------------------------------------------------------------------------------------------------------------
# V16 (02-nov-2026): «retira el perfil de gerente de operaciones, todas sus funcionalidades pasan al gerente general
# adjunto; no existe coordinador de almacén 1560 y 1524, se tiene un supervisor de almacén 1560 y un supervisor de
# almacén 1524; añade un perfil de jefe de administración y finanzas con el mismo poder y autoridad que coordinador de
# finanzas, y si coordinador de finanzas no atiende que se le alerte; en vez de vendedor 1…n, ejecutivo comercial 1…n».
V16 = "Indicaciones del 02-nov-2026 (V16)"
JAF = "JEFE_ADMIN_FINANZAS"
# perfiles retirados y a quién pasan sus funciones, usuarios, alertas y parámetros (también en bases existentes)
ROLES_FUSIONADOS = {"GERENCIA_OPERACIONES": GGA}


def _fusiona(v, viejo, nuevo):
    """Reemplaza un código de perfil por otro en listas, diccionarios (claves y valores) y textos exactos."""
    if isinstance(v, str):
        return nuevo if v == viejo else v
    if isinstance(v, list):
        out = []
        for x in v:
            x = _fusiona(x, viejo, nuevo)
            if x not in out or not isinstance(x, str):
                out.append(x)
        return out
    if isinstance(v, tuple):
        return tuple(_fusiona(x, viejo, nuevo) for x in v)
    if isinstance(v, dict):
        out = {}
        for k, x in v.items():
            k2, x2 = _fusiona(k, viejo, nuevo), _fusiona(x, viejo, nuevo)
            if k2 in out and isinstance(out[k2], list) and isinstance(x2, list):
                out[k2] = out[k2] + [y for y in x2 if y not in out[k2]]
            elif k2 not in out:
                out[k2] = x2
        return out
    return v


for _viejo, _nuevo in ROLES_FUSIONADOS.items():
    ROLES[:] = [r for r in ROLES if r[0] != _viejo]
    _ya = {p for p, _, _ in ROLE_PERMISSIONS[_nuevo]}
    ROLE_PERMISSIONS[_nuevo] += [(p, o, f"{V16}: funciones de Gerencia de Operaciones") for p, o, _ in
                                 ROLE_PERMISSIONS.pop(_viejo, []) if p not in _ya and not _ya.add(p)]
    ALERT_TYPES[:] = [(c, n, a, g, p, _fusiona(list(r), _viejo, _nuevo), *rest) for c, n, a, g, p, r, *rest in ALERT_TYPES]
    PARAMS[:] = [(k, _fusiona(v, _viejo, _nuevo), *rest) for k, v, *rest in PARAMS]
    # jefe del Gerente General Adjunto: la Gerencia General (no él mismo)
    for _i, (_k, _v, *_rest) in enumerate(PARAMS):
        if _k == "jefe_por_rol":
            _v[_nuevo] = [x for x in _v.get(_nuevo, []) if x != _nuevo] or ["GERENCIA_GENERAL"]

# almacenes: dos supervisores (1560 y 1524); el perfil de apoyo «por almacén» conserva su nombre
ROLES_RENOMBRE.update({"COORD_ALMACEN": "Supervisor de Almacén 1560", "COORD_ALMACEN_MP": "Supervisor de Almacén 1524",
                       "EJECUTIVO_VENTAS": "Ejecutivo Comercial"})
ROLES[:] = [(c, ROLES_RENOMBRE.get(c, n), a, f, ("Ejecutivo comercial responsable de la OV." if c == "EJECUTIVO_VENTAS" else o))
            for c, n, a, f, o in ROLES]

# Jefe de Administración y Finanzas: el mismo poder y autoridad que la Coordinación de Finanzas, y recibe las tareas de
# Finanzas que la Coordinación no atiende en su plazo (aviso al jefe, «jefe_por_rol»)
ROLES.append((JAF, "Jefe de Administración y Finanzas", "Finanzas", V16,
              "Mismo poder y autoridad que la Coordinación de Finanzas; se le alerta si la Coordinación no atiende."))
ROLE_PERMISSIONS[JAF] = [(p, o, f"{V16}: mismo poder que Coordinación de Finanzas") for p, o, _ in ROLE_PERMISSIONS["COORD_FINANZAS"]]
for _i, (_k, _v, *_rest) in enumerate(PARAMS):
    if _k == "jefe_por_rol":
        _v.setdefault("COORD_FINANZAS", [JAF])
# parámetros con listas de perfiles que incluyen a la Coordinación de Finanzas: el Jefe tiene la misma autoridad
for _i, (_k, _v, *_rest) in enumerate(PARAMS):
    if isinstance(_v, list) and "COORD_FINANZAS" in _v and JAF not in _v:
        PARAMS[_i] = (_k, _v + [JAF], *_rest)
PARAMS += [
    ("roles_equivalentes", {JAF: ["COORD_FINANZAS"]}, "dict", "Seguridad",
     "Perfiles con el mismo poder y autoridad que otro: ven, aprueban y atienden como ese perfil. Sus tareas no les "
     "suenan; se les alerta si el perfil original no las atiende en su plazo («jefe_por_rol»).", "DEFINIDO",
     f"{V16}: Jefe de Administración y Finanzas con el mismo poder que Coordinación de Finanzas"),
]
# nombres de las cuentas de ejemplo (solo si conservan el nombre anterior)
DEMO_RENOMBRE = {
    "coord.almacen": ("Supervisor de 1524 y 1560", "Supervisor de Almacén 1560"),
    "coord.almacen.mp": ("Coordinación de Almacén 1524", "Supervisor de Almacén 1524"),
    "superv.almacen": ("Supervisor de Almacén 1560", "Supervisión de Almacén (por almacén) 1560"),
    "superv.almacen.mp": ("Supervisor de Almacenes 1524 / Externos", "Supervisión de Almacén (por almacén) 1524 / Externos"),
    "vendedor1": ("Ejecutivo de Ventas 1", "Ejecutivo Comercial 1"),
    "vendedor2": ("Ejecutivo de Ventas 2", "Ejecutivo Comercial 2"),
}

# ---------------------------------------------------------------------------------------------------------------------
# V17 (02-nov-2026): observaciones al módulo (numeración automática, seguimiento comercial, Jefatura de Operaciones,
# Coordinación de Logística con el alcance de los supervisores, conteo validado por el Jefe de Logística, indicadores).
V17 = "Observaciones al módulo del 02-nov-2026 (V17)"
JOP = "JEFE_OPERACIONES"
ROLES.append((JOP, "Jefatura de Operaciones", "Operaciones", V17,
              "Aprueba el despacho parcial (con la Jefatura de Logística); ve la asistencia de todo el personal, el nivel de "
              "servicio (OTIF, fill rate, a tiempo), los tiempos de respuesta y el desempeño de los equipos."))
_V17_PERMS = [
    ("asistencia.todas", "Ver la asistencia de todo el personal (todas las áreas)", "Gerencial", "consulta",
     [JOP, "GERENCIA_GENERAL", GGA]),
    ("asistencia.ver_area", "Ver la asistencia del personal de su propia área", "Almacén", "consulta",
     ["COORD_LOGISTICA", "COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN"]),
    ("calidad.formatos_revisar", "Revisión de formatos de Calidad, reportes y consolidado (exclusivo de Calidad)", "Calidad",
     "exclusivo", ["JEFE_CALIDAD", "SUPERV_CALIDAD", "ASIST_CALIDAD"]),
    ("conteo.validar", "Validar el conteo físico antes de actualizar el sistema (Jefe de Logística)", "Almacén", "aprobacion",
     ["JEFE_LOGISTICA", "GERENCIA_GENERAL", GGA]),
    ("indicadores.servicio", "Nivel de servicio del mes (OTIF, fill rate, a tiempo) con su detalle por OV", "Gerencial", "consulta",
     ["COORD_LOGISTICA", "JEFE_LOGISTICA", JOP, "GERENCIA_GENERAL", GGA]),
    ("desempeno.equipo", "Tiempos de respuesta por tipo de solicitud y desempeño del equipo operativo", "Gerencial", "consulta",
     [JOP, "JEFE_LOGISTICA", "COORD_LOGISTICA", "COORD_ALMACEN", "COORD_ALMACEN_MP", "GERENCIA_GENERAL", GGA]),
    ("expedientes.ver", "Expedientes agrupados por cliente y fecha de despacho", "Comercial", "consulta",
     ["JEFE_VENTAS", "COORD_VENTAS", "ASIST_VENTAS", "EJECUTIVO_VENTAS", "GERENTE_COMERCIAL", "COORD_ALMACEN",
      "COORD_ALMACEN_MP", "SUPERV_ALMACEN", "LIDER_ALMACEN", "COORD_LOGISTICA", "JEFE_LOGISTICA", JOP, "JEFE_CALIDAD",
      "SUPERV_CALIDAD", "ASIST_CALIDAD", "COORD_DISTRIBUCION", "ASIST_DISTRIBUCION", "GERENCIA_GENERAL", GGA, "SISTEMAS"]),
]
for _code, _n, _m, _t, _roles in _V17_PERMS:
    PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles:
        ROLE_PERMISSIONS.setdefault(_r, []).append((_code, "DEFINIDO", V17))
# la revisión de formatos de Calidad es exclusiva de Calidad: se retira de los demás perfiles el acceso al consolidado
# (sigue con «calidad.ver» lo que no es revisión de formatos)
# Coordinación de Logística: puede hacer todo lo que hacen el Supervisor de Almacén 1560 y el 1524; maneja todos los
# almacenes salvo los de Producción
_ya = {p for p, _, _ in ROLE_PERMISSIONS["COORD_LOGISTICA"]}
for _r in ("COORD_ALMACEN", "COORD_ALMACEN_MP"):
    for _p, _o, _f in ROLE_PERMISSIONS.get(_r, []):
        if _p not in _ya:
            ROLE_PERMISSIONS["COORD_LOGISTICA"].append((_p, _o, f"{V17}: lo que hacen los Supervisores de Almacén 1560 y 1524"))
            _ya.add(_p)
# los supervisores asignan el picking a su personal y al montacarguista
for _r in ("SUPERV_ALMACEN",):
    if not any(p == "picking.asignar" for p, _, _ in ROLE_PERMISSIONS[_r]):
        ROLE_PERMISSIONS[_r].append(("picking.asignar", "DEFINIDO", f"{V17}: los supervisores asignan el picking"))
# Jefatura de Operaciones: las facultades de la Jefatura de Logística, consulta de Almacén, Producción, Calidad y
# Distribución y la aprobación del despacho parcial
_jop = {p: (o, f"{V17}: Jefatura de Operaciones") for p, o, _ in ROLE_PERMISSIONS["JEFE_LOGISTICA"]}
_modulos = {"Almacén", "Logística", "Producción", "Distribución", "Calidad", "Gerencial"}
for _code, _n, _m, _t in PERMISSIONS:
    if _t == "consulta" and _m in _modulos:
        _jop.setdefault(_code, ("DEFINIDO", f"{V17}: consulta de las áreas de Operaciones"))
for _p in ("ov.aprobar_parcial",):
    _jop[_p] = ("DEFINIDO", f"{V17}: aprueba el despacho parcial (Jefatura de Logística o de Operaciones)")
_jop.pop("conteo.validar", None)  # el conteo lo valida el Jefe de Logística
ROLE_PERMISSIONS[JOP] = [(p, o, f) for p, (o, f) in _jop.items()]
ALERT_TYPES += [
    ("OV_RETRASO_EJECUTIVO", "OV atrasada o detenida (aviso al ejecutivo comercial)", "Comercial", "Estados de pedidos", "ALTA",
     [], "DEFINIDO", V17, "Al ejecutivo comercial a cargo, en cuanto su OV se atrasa, se detiene o sale hoy sin estar preparada.", True),
    ("CONTEO_POR_VALIDAR", "Conteo físico por validar", "Logística", "Inventario", "ALTA", ["JEFE_LOGISTICA"], "DEFINIDO", V17,
     "El conteo terminado no actualiza el sistema ni SAP hasta que lo valida el Jefe de Logística.", True),
]
_V17_ALERTAS = [("TRASLADO_AUTORIZADO", [], ["COORD_DISTRIBUCION"]), ("OV_PARCIAL_APROBADO", [], ["COORD_VENTAS", "JEFE_VENTAS"]),
                ("OV_DECISION_PARCIAL", [], [JOP])]
ALERTAS_ROLES_CAMBIO += _V17_ALERTAS
_cambios = {c: a for c, _q, a in _V17_ALERTAS}
ALERT_TYPES[:] = [(c, n, a, g, p, list(r) + [x for x in _cambios.get(c, []) if x not in r], *rest)
                  for c, n, a, g, p, r, *rest in ALERT_TYPES]
_PUNTOS_ANTES = next(v for k, v, *_ in PARAMS if k == "puntos_movimiento")
_PUNTOS_V17 = {**_PUNTOS_ANTES, "*": list(_PUNTOS_ANTES.get("*", [])) + ["Zona manual", "Almacén 1524", "Almacén 1560"]}
_EQ_ANTES = next(v for k, v, *_ in PARAMS if k == "roles_equivalentes")
_V17_CAMBIOS = [
    ("parcial_aprobadores", [GGA, "JEFE_LOGISTICA"], ["JEFE_LOGISTICA", JOP],
     f"{V17}: el despacho parcial lo aprueba la Jefatura de Logística o la de Operaciones"),
    ("puntos_movimiento", _PUNTOS_ANTES, _PUNTOS_V17, f"{V17}: zonas manual, almacén 1524 y 1560"),
    ("roles_equivalentes", _EQ_ANTES, {**_EQ_ANTES, JOP: ["JEFE_LOGISTICA"]},
     f"{V17}: la Jefatura de Operaciones ve y atiende lo de la Jefatura de Logística"),
]
PARAMS_CAMBIO += _V17_CAMBIOS
_NUEVOS = {k: n for k, _a, n, _f in _V17_CAMBIOS}
PARAMS = [(k, _NUEVOS.get(k, v), *rest) for k, v, *rest in PARAMS]
PARAMS += [
    ("numeracion_prefijos", {"OV": "OV-", "OC": "OC-", "GUIA": "GS-"}, "dict", "Comercial",
     "Prefijos de la numeración automática (OV del módulo, orden de compra y guía de contingencia). Los números no se "
     "escriben a mano; al enviarse a SAP, la OV guarda también el número que asigna SAP.", "DEFINIDO", V17),
    ("asistencia_areas_por_rol", {"JEFE_LOGISTICA": ["Logística", "Almacén", "Distribución"], "COORD_LOGISTICA": ["Logística", "Almacén"]},
     "dict", "Turnos", "Áreas cuyo personal ve cada perfil en Asistencia (por defecto, la de su perfil). La Jefatura de "
     "Operaciones y las Gerencias ven todas.", "PROPUESTO", f"{V17}: Almacén y Logística ven a su personal, no al de Producción"),
    ("alcance_almacen_excepto", {"COORD_LOGISTICA": ["ALM-003", "PRO-*"]}, "dict", "Almacén",
     "Perfiles que manejan todos los almacenes salvo los indicados (la Coordinación de Logística: todos menos los de "
     "Producción).", "DEFINIDO", V17),
    ("direccion_recojo", "", "str", "Comercial",
     "Dirección del almacén donde el cliente recoge su pedido (OV con «recojo en almacén»). Si está vacío se muestra "
     "«Almacén de Corporación Productiva».", "PENDIENTE", V17),
]
DEMO_USERS_V17 = [("jefe.operaciones", "Jefatura de Operaciones", JOP)]

# ---------------------------------------------------------------------------------------------------------------------
# V18 (02-nov-2026): observaciones (diseño, asistencia, choferes, checklist, despachos en el inicio, picking, producción,
# liquidación de proceso y pre-guía)
V18 = "Observaciones del 02-nov-2026, segunda parte (V18)"
_V18_PERMS = [
    ("checklist.ver", "Ver los checklists vehiculares de todas las rutas", "Distribución", "consulta",
     ["COORD_DISTRIBUCION", "ASIST_DISTRIBUCION", "JEFE_LOGISTICA", JOP, "SEGURIDAD", "GERENCIA_GENERAL", GGA]),
]
for _code, _n, _m, _t, _roles in _V18_PERMS:
    PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles:
        ROLE_PERMISSIONS.setdefault(_r, []).append((_code, "DEFINIDO", V18))
# el Jefe de Logística (y la Jefatura de Operaciones) maneja todos los almacenes
_EXC_ANTES = next(v for k, v, *_ in PARAMS if k == "alcance_almacen_excepto")
_V18_CAMBIOS = [("alcance_almacen_excepto", _EXC_ANTES, {**_EXC_ANTES, "JEFE_LOGISTICA": [], JOP: []},
                 f"{V18}: el Jefe de Logística maneja todos los almacenes")]
PARAMS_CAMBIO += _V18_CAMBIOS
_NUEVOS = {k: n for k, _a, n, _f in _V18_CAMBIOS}
PARAMS = [(k, _NUEVOS.get(k, v), *rest) for k, v, *rest in PARAMS]
PARAMS += [
    ("puestos_por_area", {}, "dict", "Turnos",
     "Puestos adicionales por área para la lista de Asistencia ({área: [puestos]}); además se listan los perfiles del área "
     "y siempre se puede escribir «Otro».", "PROPUESTO", V18),
]
ALERT_TYPES += [
    ("PRODUCCION_PLAZO_RIESGO", "Producción no confirma el plazo: entrega a menos de un día del despacho", "Producción",
     "Solicitudes a producción", "ALTA", ["JEFE_LOGISTICA", JOP, "COORD_VENTAS", "JEFE_VENTAS"], "PROPUESTO", V18,
     "Al validar una solicitud con el plazo NO confirmado, Producción indica la fecha de entrega; debe ser al menos un día "
     "antes del despacho. Si es posterior, se alerta a Logística, Operaciones y Comercial, y al ejecutivo de la OV.", True),
]

# ---------------------------------------------------------------------------------------------------------------------
# V20 (04-nov-2026): rendimiento, notificaciones en el celular, lotes con variantes, tablas que se acomodan
V20 = "Observaciones del 04-nov-2026 (V20)"
PARAMS += [
    ("push_prioridades", ["ALTA", "MEDIA"], "list", "Alertas",
     "Urgencias de alerta que llegan como notificación al celular o la computadora (en los dispositivos donde el usuario "
     "activó las notificaciones). BAJA queda solo en la bandeja.", "PROPUESTO", V20),
]
# V21 (05-nov-2026)
V21 = "Observaciones del 05-nov-2026 (V21)"
ALERT_TYPES += [
    ("CARGA_POR_AUTORIZAR", "Carga de archivo o de SAP por autorizar", "Almacén", "Cargas", "MEDIA", [], "DEFINIDO", V21,
     "Cuando quien sube una carga (p. ej. Sistemas al traer el stock de SAP) no puede autorizarla, se avisa a los perfiles "
     "que sí pueden (permiso de confirmación del tipo de carga).", True),
]
PARAMS += [
    ("sap_despachos_dias", 30, "int", "Integración SAP",
     "Días hacia atrás de las entregas (guías) que se traen de SAP con «Traer de SAP → Despachos».", "PROPUESTO", V21),
    ("sap_liquidacion_dias", 30, "int", "Integración SAP",
     "Días hacia atrás de las entradas por producción que se traen de SAP como liquidaciones (sin consulta SQL).",
     "PROPUESTO", V21),
]

# ---------------------------------------------------------------------------------------------------------------------
# V22 (06-nov-2026): distribución manual, disponibilidad del personal, devoluciones, Mantenimiento y Limpieza, tickets,
# Jefe de Administración y Finanzas, Gestión Humana, sugerencias
V22 = "Observaciones del 06-nov-2026 (V22)"
JMA = "JEFE_MANTENIMIENTO"
TMA = "TECNICO_MANTENIMIENTO"
PLI = "PERSONAL_LIMPIEZA"
GHU = "GESTION_HUMANA"
ROLES += [
    (JMA, "Jefe de Mantenimiento", "Mantenimiento", V22,
     "Mantenimiento y limpieza de todas las zonas, tickets de las áreas, máquinas de producción (configuración, calibración, "
     "piezas) y acceso a Producción."),
    (TMA, "Técnico de Mantenimiento", "Mantenimiento", V22, "Ve y ejecuta los trabajos que le asigna el Jefe de Mantenimiento."),
    (PLI, "Personal de Limpieza", "Mantenimiento", V22, "Ve las zonas que limpia en su jornada y marca cada limpieza."),
    (GHU, "Gestión Humana", "Gestión Humana", V22, "Solo el reporte de asistencia y disponibilidad del personal por área."),
]
_V22_PERMS = [
    ("personal.ausencias", "Registrar la disponibilidad del personal: vacaciones, descanso médico, faltas justificadas o "
     "injustificadas", "General", "edicion",
     ["COORD_DISTRIBUCION", "ASIST_DISTRIBUCION", "JEFE_LOGISTICA", "COORD_LOGISTICA", "JEFE_PRODUCCION", JMA, GHU, JOP]),
    ("devoluciones.recibir", "Recibir devoluciones y contrastarlas con la guía (cantidad, presentación y daños)", "Almacén",
     "edicion", ["COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN", "LIDER_ALMACEN", "AUX_ALMACEN"]),
    ("devoluciones.ver", "Ver las recepciones de devoluciones", "Almacén", "consulta",
     ["COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN", "LIDER_ALMACEN", "AUX_ALMACEN", "JEFE_LOGISTICA",
      "COORD_LOGISTICA", "COORD_DISTRIBUCION", "ASIST_DISTRIBUCION", "JEFE_CALIDAD", JOP]),
    ("tickets.mantenimiento", "Atender los tickets de averías de todas las áreas (Mantenimiento)", "Mantenimiento", "edicion", [JMA]),
    ("tickets.sistemas", "Atender las solicitudes y fallas de equipos y red (Sistemas)", "Sistemas", "edicion", ["SISTEMAS"]),
    ("tickets.ver_todos", "Ver los tickets de todas las áreas", "Mantenimiento", "consulta", ["SISTEMAS", JOP]),
    ("mantenimiento.gestionar", "Programar y asignar trabajos preventivos y correctivos, cronograma, alertas e informes de "
     "mantenimiento", "Mantenimiento", "edicion", [JMA]),
    ("mantenimiento.ejecutar", "Ejecutar los trabajos asignados con foto antes y después", "Mantenimiento", "edicion", [TMA, JMA]),
    ("limpieza.gestionar", "Programar la limpieza por persona y zona y ver el desempeño", "Mantenimiento", "edicion", [JMA]),
    ("limpieza.marcar", "Marcar las limpiezas realizadas en las zonas asignadas", "Mantenimiento", "edicion", [PLI]),
    ("maquinas.ver", "Ver la configuración, calibraciones y cambios de piezas de las máquinas de producción", "Producción",
     "consulta", [JMA, TMA, "JEFE_PRODUCCION", "ASIST_PRODUCCION", JOP]),
    ("maquinas.registrar", "Registrar configuración, calibración y cambio de piezas de máquinas", "Producción", "edicion",
     [JMA, "JEFE_PRODUCCION"]),
    ("finanzas.gastos_areas", "Ver los gastos y el presupuesto de cada área, desempeño e informes generales", "Finanzas",
     "consulta", [JAF, JOP]),
    ("sugerencias.ver", "Ver las sugerencias automáticas de eficiencia", "Gerencial", "consulta",
     [JOP, "JEFE_LOGISTICA", "COORD_DISTRIBUCION", "JEFE_PRODUCCION", JMA, JAF, "GERENTE_COMERCIAL", "JEFE_VENTAS",
      "COORD_LOGISTICA"]),
]
for _code, _n, _m, _t, _roles in _V22_PERMS:
    if not any(p[0] == _code for p in PERMISSIONS):
        PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles + ["GERENCIA_GENERAL", GGA]:
        ROLE_PERMISSIONS.setdefault(_r, [])
        if not any(p[0] == _code for p in ROLE_PERMISSIONS[_r]):
            ROLE_PERMISSIONS[_r].append((_code, "DEFINIDO" if _r not in ("GERENCIA_GENERAL", GGA) else "DEFINIDO",
                                         f"{V22}" if _r in _roles else f"{V22}; regla general de Gerencia General"))
# Jefe de Mantenimiento: todo Producción (consulta), mantenimiento de flota y zonas, fumigación con Calidad, su asistencia
_PERMS_PROD_VER = sorted({p for r in ("JEFE_PRODUCCION",) for p, _o, _f in ROLE_PERMISSIONS[r]
                          if p.startswith(("produccion.ver", "produccion.partes_ver", "informes.produccion", "dashboard."))})
for _p in _PERMS_PROD_VER + ["mantenimiento.ver", "mantenimiento.flota", "saneamiento.registrar", "asistencia.area",
                             "alertas.ver", "alertas.gestionar", "dashboard.ver", "export.datos"]:
    if not any(p[0] == _p for p in ROLE_PERMISSIONS[JMA]):
        ROLE_PERMISSIONS[JMA].append((_p, "DEFINIDO", f"{V22}: el Jefe de Mantenimiento accede a Producción y a mantenimiento"))
ROLE_PERMISSIONS[TMA] += [(p, "DEFINIDO", V22) for p in ("alertas.ver", "maquinas.ver") if not any(x[0] == p for x in ROLE_PERMISSIONS[TMA])]
ROLE_PERMISSIONS[PLI] += [("alertas.ver", "DEFINIDO", V22)]
# Gestión Humana: únicamente el reporte de asistencia y disponibilidad (todas las áreas)
ROLE_PERMISSIONS[GHU] = [x for x in ROLE_PERMISSIONS.get(GHU, [])] + [("asistencia.todas", "DEFINIDO", f"{V22}: reporte de asistencia por área")]
# Jefe de Administración y Finanzas: además, presupuesto y gastos de todas las áreas, desempeño e informes generales
for _p in ("dashboard.ver", "presupuesto.ver", "informes.comercial", "informes.distribucion", "informes.almacen",
           "informes.produccion", "export.datos", "sugerencias.ver"):
    if any(x[0] == _p for x in PERMISSIONS) and not any(x[0] == _p for x in ROLE_PERMISSIONS[JAF]):
        ROLE_PERMISSIONS[JAF].append((_p, "DEFINIDO", f"{V22}: gastos por área, desempeño e informes generales"))
ALERT_TYPES += [
    ("RUTA_SOBRECARGA", "Ruta con más peso del permitido para el vehículo", "Distribución", "Rutas", "ALTA",
     ["COORD_DISTRIBUCION", "ASIST_DISTRIBUCION", "JEFE_LOGISTICA"], "PROPUESTO", V22,
     "El peso de la ruta supera el peso permitido del vehículo (o su capacidad real): riesgo de multa y desgaste.", True),
    ("PERSONAL_NO_DISPONIBLE", "Persona asignada que no está disponible (vacaciones, descanso médico o falta)", "Distribución",
     "Rutas", "ALTA", ["COORD_DISTRIBUCION", "ASIST_DISTRIBUCION"], "PROPUESTO", V22,
     "Al registrar una ausencia se avisa de las rutas ya asignadas a esa persona para reasignarlas.", True),
    ("DEVOLUCION_POR_RECIBIR", "Devolución por recibir y contrastar con la guía", "Almacén", "Devoluciones", "MEDIA",
     ["COORD_ALMACEN", "SUPERV_ALMACEN", "LIDER_ALMACEN"], "DEFINIDO", V22,
     "Almacén la recibe el mismo día o, si llegó fuera de horario, al día siguiente.", True),
    ("DEVOLUCION_VENCIDA", "Devolución no recibida en su plazo", "Almacén", "Devoluciones", "ALTA",
     ["COORD_ALMACEN", "JEFE_LOGISTICA"], "PROPUESTO", V22, "Pasó el plazo de recepción de la devolución.", True),
    ("DEVOLUCION_OBSERVADA", "Devolución recibida con diferencias o daños", "Almacén", "Devoluciones", "ALTA",
     ["COORD_ALMACEN", "JEFE_LOGISTICA", "COORD_DISTRIBUCION", "JEFE_CALIDAD"], "PROPUESTO", V22,
     "La cantidad, la presentación o el estado no coinciden con la guía; tiene foto o video de evidencia.", True),
    ("TICKET_MANTENIMIENTO", "Avería reportada (ticket para Mantenimiento)", "Mantenimiento", "Tickets", "MEDIA", [JMA],
     "DEFINIDO", V22, "Cualquier área reporta una avería con motivo, lugar, foto e indicación de urgencia.", True),
    ("TICKET_SISTEMAS", "Solicitud o falla de equipos para Sistemas", "Sistemas", "Tickets", "MEDIA", ["SISTEMAS"],
     "DEFINIDO", V22, "Tintas, laptops, celulares, impresoras o red.", True),
    ("MANT_PREVENTIVO_PROXIMO", "Mantenimiento preventivo próximo", "Mantenimiento", "Trabajos", "MEDIA", [JMA], "DEFINIDO",
     V22, "Avisos antes del inicio de un preventivo (7, 3 y 0 días, configurable) para coordinar.", True),
    ("TRABAJO_ASIGNADO", "Trabajo de mantenimiento asignado", "Mantenimiento", "Trabajos", "MEDIA", [], "DEFINIDO", V22,
     "Le llega al técnico asignado.", True),
    ("LIMPIEZA_INCUMPLIDA", "Limpiezas programadas no realizadas", "Mantenimiento", "Limpieza", "BAJA", [JMA], "PROPUESTO",
     V22, "Al cierre del día quedaron limpiezas sin marcar.", False),
    ("PRESUPUESTO_SUPERADO", "Presupuesto de un área superado", "Finanzas", "Presupuesto", "ALTA", [JAF], "DEFINIDO", V22,
     "El gasto acumulado del periodo supera el presupuesto asignado al área.", True),
]
PARAMS += [
    ("mant_alerta_dias", [7, 3, 0], "list", "Mantenimiento",
     "Días antes del inicio de un mantenimiento preventivo en que se avisa al Jefe de Mantenimiento.", "DEFINIDO", V22),
    ("devolucion_hora_corte", "17:00", "str", "Almacén",
     "Hora hasta la que una devolución se recibe el mismo día; después, al día siguiente.", "PROPUESTO", V22),
    ("perfiles_solo_alertas_propias", [JAF], "list", "Alertas",
     "Perfiles que solo ven y reciben las alertas dirigidas a ellos (no las del perfil equivalente ni avisos de "
     "escalamiento).", "DEFINIDO", f"{V22}: el Jefe de Administración y Finanzas solo recibe alertas si se supera el presupuesto"),
    ("ticket_categorias", {"MANTENIMIENTO": ["Luz / eléctrico", "Gasfitería / agua", "Infraestructura (puertas, techos, pisos)",
                                             "Máquina de producción", "Montacargas / equipo de almacén", "Aire / ventilación",
                                             "Otro"],
                           "SISTEMAS": ["Tintas / tóner", "Laptop / PC", "Celular", "Impresora", "Red / internet",
                                        "Accesos / sistema", "Otro"]},
     "dict", "Tickets", "Categorías del botón «Reportar avería» y de las solicitudes a Sistemas.", "PROPUESTO", V22),
    ("sobrecarga_tolerancia_pct", 0, "int", "Distribución",
     "Porcentaje sobre el peso permitido del vehículo a partir del cual se alerta la sobrecarga.", "PROPUESTO", V22),
    ("costo_mensual_unidad_ref", {}, "dict", "Distribución",
     "Costo mensual de referencia por tipo de unidad para comparar con el transporte tercero ({tipo: S/}); p. ej. cuota de "
     "compra o alquiler por periodo. Vacío: la sugerencia muestra solo el gasto en terceros.", "PROPUESTO", V22),
]
_ASIS_ANT = next(v for k, v, *_ in PARAMS if k == "asistencia_estados")
_ASIS_NUEVO = ["ASISTENCIA", "TARDANZA", "VACACIONES", "DESCANSO MÉDICO", "FALTA JUSTIFICADA", "FALTA INJUSTIFICADA"]
PARAMS_CAMBIO += [("asistencia_estados", _ASIS_ANT, _ASIS_NUEVO, f"{V22}: falta justificada (con motivo) o injustificada")]
PARAMS = [(k, _ASIS_NUEVO if k == "asistencia_estados" else v, *rest) for k, v, *rest in PARAMS]
# perfiles nuevos ven su área en la asistencia
for _i, (_k, _v, *_rest) in enumerate(PARAMS):
    if _k == "asistencia_areas_por_rol" and isinstance(_v, dict):
        _v.setdefault(JMA, ["Mantenimiento"])

AUSENCIA_TIPOS = {"VACACIONES": "Vacaciones", "DESCANSO_MEDICO": "Descanso médico", "FALTA_JUSTIFICADA": "Falta justificada",
                  "FALTA_INJUSTIFICADA": "Falta injustificada", "LICENCIA": "Licencia"}
AUSENCIA_A_ASISTENCIA = {"VACACIONES": "VACACIONES", "DESCANSO_MEDICO": "DESCANSO MÉDICO",
                         "FALTA_JUSTIFICADA": "FALTA JUSTIFICADA", "FALTA_INJUSTIFICADA": "FALTA INJUSTIFICADA",
                         "LICENCIA": "FALTA JUSTIFICADA"}
# Zonas de la planta (mantenimiento, limpieza y fumigación) indicadas por la empresa
ZONAS_PLANTA = [
    ("Selección Manual", "Selección", "Producción"),
    ("Contenedor de fumigación 1", "Fumigación", "Calidad"),
    ("Contenedor de fumigación 2", "Fumigación", "Calidad"),
    ("Línea de Selección Automática – Cimbria", "Selección automática", "Producción"),
    ("Línea de Selección Automática – Truer", "Selección automática", "Producción"),
    ("Almacén Producto Terminado – Zona A", "Almacén Producto Terminado", "Almacén"),
    ("Almacén Producto Terminado – Zona B", "Almacén Producto Terminado", "Almacén"),
    ("Almacén Producto Terminado – Miniracks", "Almacén Producto Terminado", "Almacén"),
    ("Almacén Producto Terminado – Zona C", "Almacén Producto Terminado", "Almacén"),
]
# Imágenes del checklist vehicular por tipo de unidad (tomadas del Excel del checklist que compartió la empresa)
IMAGENES_CHECKLIST = {
    "CAMION": ("Camión furgón (4 vistas)", ["veh_camion.jpg"]),
    "FURGON": ("Furgón liviano (4 vistas)", ["veh_furgon.jpg"]),
    "CAMION_CABINA": ("Camión de cabina corta (4 vistas)", ["veh_camion2.jpg"]),
    "TRACTO": ("Tracto con furgón", ["veh_tracto_lado.png", "veh_tracto_frente.png", "veh_tracto_atras.png",
                                     "veh_tracto_abierto.png"]),
    "CAMIONETA": ("Camioneta", ["veh_camioneta_lado.png", "veh_camioneta_frente.png", "veh_camioneta_atras.png"]),
}
PARTES_VEHICULO = ["Parachoques delantero", "Faros delanteros", "Parabrisas", "Espejo izquierdo", "Espejo derecho",
                   "Puerta del conductor", "Puerta del copiloto", "Cabina", "Llanta delantera izquierda",
                   "Llanta delantera derecha", "Llantas posteriores izquierdas", "Llantas posteriores derechas",
                   "Lateral izquierdo del furgón", "Lateral derecho del furgón", "Puertas posteriores", "Luces posteriores",
                   "Parachoques posterior", "Techo", "Placa", "Otro"]
TIPOS_TRANSPORTISTA = {"CHOFER": "Chofer de la empresa", "TRABAJADOR": "Otro trabajador (vendedor, etc.)",
                       "TERCERO": "Transporte tercero"}
DEMO_USERS_V22 = [("jefe.mantenimiento", "Jefe de Mantenimiento", JMA), ("tecnico.mant1", "Técnico de Mantenimiento 1", TMA),
                  ("tecnico.mant2", "Técnico de Mantenimiento 2", TMA), ("limpieza1", "Personal de Limpieza 1", PLI),
                  ("limpieza2", "Personal de Limpieza 2", PLI), ("gestion.humana", "Gestión Humana", GHU)]

# ----------------------------------------------------------------------------------------------------------------------
# V23 (06-nov-2026): OTIF del mes, indicadores comerciales, bandeja de gerencia, devoluciones sin hora de corte,
# análisis de la demanda proyectada
V23 = "Requerimiento V23 (06-nov-2026)"
_V23_PERMS = [
    ("demanda.analisis", "Análisis de la demanda proyectada: cumplimiento, requerimiento de materiales, carga de producción "
     "y distribución e informe para el Directorio", "Gerencial", "consulta",
     [JOP, "JEFE_VENTAS", "GERENTE_COMERCIAL", JAF]),
    ("devoluciones.dejar_en_vehiculo", "Reportar que no hay personal para recibir una devolución y que la mercadería queda "
     "en el vehículo", "Almacén", "edicion",
     ["CONDUCTOR", "COORD_DISTRIBUCION", "ASIST_DISTRIBUCION", "COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN",
      "LIDER_ALMACEN", "AUX_ALMACEN"]),
    ("demo.credenciales", "Ver los usuarios de demostración y su contraseña (solo en modo demo)", "Sistemas", "consulta",
     ["SISTEMAS"]),
]
for _code, _n, _m, _t, _roles in _V23_PERMS:
    if not any(p[0] == _code for p in PERMISSIONS):
        PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles + ["GERENCIA_GENERAL", GGA]:
        ROLE_PERMISSIONS.setdefault(_r, [])
        if not any(p[0] == _code for p in ROLE_PERMISSIONS[_r]):
            ROLE_PERMISSIONS[_r].append((_code, "DEFINIDO", V23 if _r in _roles else f"{V23}; regla general de Gerencia General"))
ALERT_TYPES += [
    ("DEVOLUCION_EN_VEHICULO", "Devolución sin personal para recibir: queda en el vehículo", "Almacén", "Devoluciones", "ALTA",
     ["COORD_ALMACEN", "SUPERV_ALMACEN", "JEFE_LOGISTICA", "COORD_DISTRIBUCION"], "DEFINIDO", V23,
     "El chofer o Distribución reporta que no hay personal de almacén para recibir la devolución; la mercadería queda en "
     "el vehículo hasta que Almacén la reciba.", True),
]
PARAMS += [
    ("alertas_prioritarias_gerencia", {"GERENCIA_GENERAL": ["Calidad"], GGA: ["Compras", "Importaciones"]}, "dict",
     "Alertas", "Áreas cuyas alertas le llegan a cada gerencia de forma prioritaria (aviso directo y primeras en su "
     "bandeja).", "DEFINIDO", f"{V23}: GG recibe Calidad; GGA, Compras e Importaciones"),
    ("perfiles_alertas_consolidadas", ["GERENCIA_GENERAL", GGA], "list", "Alertas",
     "Perfiles que ven sus alertas agrupadas: prioritarias, las que deben accionar y las informativas consolidadas por "
     "área (solo suenan las prioritarias y las que deben accionar).", "DEFINIDO", V23),
    ("recompra_ventana_dias", 365, "int", "Comercial",
     "Días hacia atrás para considerar a un cliente activo y calcular su frecuencia habitual de compra.", "PROPUESTO", V23),
    ("recompra_frecuencia_defecto_dias", 30, "int", "Comercial",
     "Frecuencia de compra que se asume para un cliente con una sola OV en la ventana.", "PROPUESTO", V23),
    ("recompra_tolerancia_pct", 20, "int", "Comercial",
     "Holgura sobre la frecuencia habitual antes de considerar que el cliente no recompró a tiempo.", "PROPUESTO", V23),
    ("dso_ventana_dias", 90, "int", "Comercial",
     "Días de venta usados para la venta diaria promedio del DSO comercial.", "PROPUESTO", V23),
    ("demanda_jornada_horas", 8, "float", "Producción",
     "Horas de una jornada normal por línea (para estimar horas extra frente a la demanda proyectada).", "PROPUESTO", V23),
    ("demanda_horas_extra_max_dia", 2, "float", "Producción",
     "Horas extra por día y línea que se pueden programar antes de recomendar un tercero.", "PROPUESTO", V23),
    ("distribucion_kg_viaje_tercero", 2000, "float", "Distribución",
     "Kg por viaje de transporte tercero de referencia para estimar cuántos viajes hacen falta.", "PROPUESTO", V23),
    ("distribucion_kg_viaje_ref", {}, "dict", "Distribución",
     "Kg por viaje de referencia por vehículo propio (si no se registra, se usa su capacidad real o el peso permitido).",
     "PROPUESTO", V23),
]

# ----------------------------------------------------------------------------------------------------------------------
# V24 (06-nov-2026): alta de personal por área, compras nacionales (OV/cliente/motivo, consolidado y cotizaciones),
# seguimiento de importaciones, perfil de Costos y Presupuestos, tipo de cambio SUNAT y tablero de la empresa
V24 = "Requerimiento V24 (06-nov-2026)"
CYP = "COSTOS_PRESUPUESTOS"
AIM = "ASIST_IMPORTACIONES"
ROLES += [
    (CYP, "Costos y Presupuestos", "Finanzas", V24, "Carga el costo de cada SKU y analiza reposición vs costo vs precio de venta."),
    (AIM, "Asistente de Importaciones", "Importaciones", V24, "Registra el seguimiento, gastos y contratos de las importaciones."),
]
_V24_PERMS = [
    ("compras.cotizar", "Registrar cotizaciones de proveedores (manual o con archivo) para las solicitudes de compra nacional",
     "Compras", "edicion", ["COMPRAS"]),
    ("compras.consolidado", "Ver el consolidado de compras nacionales por producto, OV, cliente y stock de seguridad", "Compras",
     "consulta", ["COMPRAS", "JEFE_LOGISTICA", JOP]),
    ("importaciones.seguimiento", "Registrar el seguimiento de importaciones (llegada, SENASA, BL, retiro, almacén), gastos "
     "extra, contratos e incidencias", "Importaciones", "edicion", ["IMPORTACIONES", AIM]),
    ("importaciones.ver", "Ver el cuadro de seguimiento de importaciones", "Importaciones", "consulta",
     ["IMPORTACIONES", AIM, "COMPRAS", JOP, JAF, CYP, "JEFE_LOGISTICA"]),
    ("costos.gestionar", "Cargar el costo de cada SKU y analizar reposición vs costo vs precio de venta", "Finanzas",
     "edicion", [CYP]),
    ("costos.analisis", "Ver el análisis de costos, reposición y precios", "Finanzas", "consulta",
     [CYP, JAF, "GERENTE_COMERCIAL", JOP]),
    ("tipo_cambio.registrar", "Registrar a mano el tipo de cambio del día si no se pudo obtener de SUNAT", "Finanzas", "edicion",
     [CYP, JAF, "COORD_FINANZAS", "SISTEMAS"]),
    ("tablero.empresa", "Ver el tablero «Cómo va la empresa» y el informe consolidado de reposición", "Gerencial", "consulta",
     [JOP, "JEFE_VENTAS", "GERENTE_COMERCIAL", JAF, CYP]),
    ("personal.comercial", "Registrar al personal comercial (vendedores) con su canal", "Comercial", "edicion",
     ["JEFE_VENTAS", "GERENTE_COMERCIAL"]),
    ("compras.rendiciones", "Registrar rendiciones de facturas y planillas de movilidad (con centro de costo opcional)",
     "Compras", "edicion", ["COMPRAS"]),
    ("centros_costo.cargar", "Cargar el catálogo de centros de costo (Excel)", "Finanzas", "edicion",
     ["COMPRAS", CYP, JAF]),
]
for _code, _n, _m, _t, _roles in _V24_PERMS:
    if not any(p[0] == _code for p in PERMISSIONS):
        PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles + ["GERENCIA_GENERAL", GGA]:
        ROLE_PERMISSIONS.setdefault(_r, [])
        if not any(p[0] == _code for p in ROLE_PERMISSIONS[_r]):
            ROLE_PERMISSIONS[_r].append((_code, "DEFINIDO", V24 if _r in _roles else f"{V24}; regla general de Gerencia General"))
# los perfiles nuevos ven su inicio, sus alertas y exportan
for _r in (CYP, AIM):
    for _p in ("dashboard.ver", "alertas.ver", "export.datos"):
        if any(x[0] == _p for x in PERMISSIONS) and not any(x[0] == _p for x in ROLE_PERMISSIONS[_r]):
            ROLE_PERMISSIONS[_r].append((_p, "DEFINIDO", V24))
for _p in ("costos.ver", "costos.cargar", "presupuesto.ver", "compras.ver", "informes.comercial"):
    if any(x[0] == _p for x in PERMISSIONS) and not any(x[0] == _p for x in ROLE_PERMISSIONS[CYP]):
        ROLE_PERMISSIONS[CYP].append((_p, "DEFINIDO", f"{V24}: Costos y Presupuestos"))
for _p in [x[0] for x in ROLE_PERMISSIONS.get("IMPORTACIONES", [])]:
    if not any(x[0] == _p for x in ROLE_PERMISSIONS[AIM]):
        ROLE_PERMISSIONS[AIM].append((_p, "DEFINIDO", f"{V24}: el asistente registra lo mismo que el coordinador"))
_IMP = ["IMPORTACIONES", AIM, GGA]
ALERT_TYPES += [
    ("IMPORT_RETIRO_PROXIMO", "Importación: se acerca la fecha máxima de retiro", "Importaciones", "Seguimiento", "ALTA", _IMP,
     "DEFINIDO", V24, "Faltan pocos días para que venzan los días libres y aún no se retira el contenedor.", True),
    ("IMPORT_SOBREESTADIA", "Importación: días libres vencidos (sobreestadía)", "Importaciones", "Seguimiento", "ALTA", _IMP,
     "DEFINIDO", V24, "Pasó la fecha máxima de retiro: corre sobreestadía; se estima el costo por contenedor y día.", True),
    ("IMPORT_RETRASO", "Importación retrasada o con trámite pendiente", "Importaciones", "Seguimiento", "MEDIA", _IMP,
     "DEFINIDO", V24, "La carga llegó y SENASA o el BL siguen pendientes, o la llegada se movió después de lo pactado.", True),
    ("IMPORT_PENALIDAD", "Importación: posible penalidad a favor o en contra", "Importaciones", "Contratos", "ALTA", _IMP,
     "DEFINIDO", V24, "Atraso del proveedor frente a la fecha del contrato (a favor) o sobreestadía / devolución tardía de "
     "contenedor (en contra).", True),
    ("IMPORT_INCIDENCIA", "Importación: inconveniente reportado", "Importaciones", "Seguimiento", "ALTA", _IMP, "DEFINIDO", V24,
     "Coordinación o asistencia de Importaciones reporta un inconveniente.", True),
    ("COMPRA_PRECIO_VARIACION", "Compra nacional: precio fuera de lo habitual", "Compras", "Precios", "MEDIA",
     ["COMPRAS", GGA], "DEFINIDO", V24,
     "La cotización está por encima o por debajo del promedio del último periodo, trimestre o mismo mes del año anterior.", True),
    ("COSTO_REPOSICION_ALTO", "Costo de reposición por encima del costo registrado", "Finanzas", "Costos", "ALTA",
     [CYP, JAF], "DEFINIDO", V24, "Reponer el SKU cuesta más que su costo registrado: revisar costo o precio de venta.", True),
    ("TIPO_CAMBIO_PENDIENTE", "No se obtuvo el tipo de cambio SUNAT del día", "Finanzas", "Costos", "MEDIA",
     [CYP, "COORD_FINANZAS", "SISTEMAS"], "DEFINIDO", V24, "Registrarlo a mano.", False),
]
PARAMS += [
    ("alta_personal_por_area", {
        "Producción": {"campos": ["linea", "sublinea"], "puestos": ["Operario", "Maquinista", "Ayudante", "Supervisor de línea"]},
        "Mantenimiento": {"campos": [], "puestos": ["Técnico de mantenimiento", "Personal de limpieza"]},
        "Comercial": {"campos": ["canal"], "puestos": ["Ejecutivo comercial", "Asistente comercial"]},
        "Logística": {"campos": [], "puestos": ["Auxiliar de almacén", "Auxiliar de despacho", "Montacarguista"]},
        "Almacén": {"campos": [], "puestos": ["Auxiliar de almacén", "Montacarguista"]},
        "Distribución": {"campos": [], "puestos": ["Auxiliar de despacho", "Chofer"]},
    }, "dict", "Personal",
     "Qué se pide al registrar a un colaborador según el área: línea (Producción), canal (Comercial) o solo el puesto.",
     "DEFINIDO", f"{V24}: limpieza y mantenimiento sin línea; vendedor con canal; logística auxiliar de almacén o despacho; "
     "producción línea y maquinista"),
    ("compras_motivos", ["STOCK_SEGURIDAD", "REPOSICION", "OTRO"], "list", "Compras",
     "Motivos de una compra nacional sin OV ni cliente.", "DEFINIDO", V24),
    ("compras_alerta_variacion_pct", 10, "int", "Compras",
     "Variación del precio cotizado frente al histórico a partir de la cual se alerta.", "PROPUESTO", V24),
    ("import_alerta_retiro_dias", [5, 2, 0], "list", "Importaciones",
     "Días antes de la fecha máxima de retiro en que se avisa.", "PROPUESTO", V24),
    ("import_sobreestadia_usd_dia", 0, "float", "Importaciones",
     "Costo de referencia por contenedor y día de sobreestadía si el contrato no lo indica (USD).", "PROPUESTO", V24),
    ("costo_reposicion_tolerancia_pct", 5, "int", "Finanzas",
     "Diferencia entre costo de reposición y costo registrado a partir de la cual se recomienda revisar costo o precio.",
     "PROPUESTO", V24),
    ("tipo_cambio_url", "https://www.sunat.gob.pe/a/txt/tipoCambio.txt", "str", "Finanzas",
     "Dirección pública de SUNAT de la que se lee el tipo de cambio del día (solo lectura).", "PROPUESTO", V24),    ("mb_objetivo_por_canal", {}, "dict", "Finanzas",
     "% de margen bruto objetivo por canal (p. ej. {\"MODERNO\": 25}) para la proyección del informe de margen bruto; "
     "sin valor, el informe no calcula el precio por kg necesario.", "PROPUESTO", f"{V24}: metodología de los cierres MB"),
]
DEMO_USERS_V24 = [("costos.presupuestos", "Costos y Presupuestos", CYP),
                  ("asist.importaciones", "Asistente de Importaciones", AIM)]

# ----------------------------------------------------------------------------------------------------------------------
# Simulación integral de operaciones (07-nov-2026): solo ENTORNO DE PRUEBAS
SIMV = "Simulación integral de operaciones (07-nov-2026)"
for _code, _n, _t, _roles in [
    ("simulacion.gestionar", "Generar, validar y limpiar la simulación de 14 días (solo entorno de pruebas)", "administracion",
     ["SISTEMAS"]),
    ("simulacion.ver", "Ver el escenario simulado, su validación y el informe (solo entorno de pruebas)", "consulta",
     ["SISTEMAS", "JEFE_OPERACIONES", "JEFE_LOGISTICA"]),
]:
    if not any(p[0] == _code for p in PERMISSIONS):
        PERMISSIONS.append((_code, _n, "Sistemas", _t))
    for _r in _roles + ["GERENCIA_GENERAL", GGA]:
        ROLE_PERMISSIONS.setdefault(_r, [])
        if not any(p[0] == _code for p in ROLE_PERMISSIONS[_r]):
            ROLE_PERMISSIONS[_r].append((_code, "DEFINIDO", SIMV))

# ----------------------------------------------------------------------------------------------------------------------
# V25 (08-nov-2026): informe de recepción de importaciones por Calidad, documentos de importación, necesidad semanal de
# ingresos, chat entre usuarios y preprogramación de rutas con recomendaciones
V25 = "Requerimiento V25 (08-nov-2026)"
ALERT_TYPES += [
    ("IMPORT_INFORME_CALIDAD", "Importación: informe de recepción de Calidad", "Importaciones", "Seguimiento", "MEDIA",
     _IMP + [GGA], "DEFINIDO", V25, "Calidad sube o genera (REG-CAL-005) el informe de recepción de la importación.", False),
    ("CHAT_MENSAJE", "Mensaje de chat", "Sistemas", "Chat", "MEDIA", [], "DEFINIDO", V25,
     "Un usuario le escribió por el chat interno (llega solo a quien se le escribió).", False),
    ("INGRESO_SEMANAL_VARIACION", "Ingresos de la semana por debajo de lo que necesita la empresa", "Comercial", "Indicadores",
     "ALTA", ["JEFE_VENTAS", "GERENTE_COMERCIAL", JAF], "DEFINIDO", V25,
     "La venta de la semana no alcanza la necesidad de ingresos registrada por Administración y Finanzas.", False),
]
for _code, _n, _m, _t, _roles in [
    ("importaciones.calidad", "Ver el seguimiento de importaciones y registrar el informe de recepción (Calidad)", "Calidad",
     "edicion", _CAL + ["ASIST_CALIDAD"]),
    ("finanzas.necesidad_semanal", "Registrar cuánto necesita ingresar la empresa cada semana y sus variaciones", "Finanzas",
     "edicion", [JAF]),
    ("chat.usar", "Usar el chat interno con otros usuarios", "General", "edicion", []),
]:
    if not any(p[0] == _code for p in PERMISSIONS):
        PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles + ["GERENCIA_GENERAL", GGA]:
        ROLE_PERMISSIONS.setdefault(_r, [])
        if not any(p[0] == _code for p in ROLE_PERMISSIONS[_r]):
            ROLE_PERMISSIONS[_r].append((_code, "DEFINIDO", V25 if _r in _roles else f"{V25}; regla general de Gerencia General"))
# el chat lo usan todos los perfiles
for _r in list(ROLE_PERMISSIONS):
    if not any(p[0] == "chat.usar" for p in ROLE_PERMISSIONS[_r]):
        ROLE_PERMISSIONS[_r].append(("chat.usar", "DEFINIDO", V25))
PARAMS += [
    ("ingreso_semanal_tolerancia_pct", 5, "float", "Finanzas",
     "Diferencia (%) entre lo que necesita ingresar la empresa en la semana y la meta comercial a partir de la cual se exige "
     "registrar el motivo de la variación.", "PROPUESTO", V25),
    ("ruta_ocupacion_minima_pct", 60, "float", "Distribución",
     "Ocupación (% de la capacidad de la unidad) bajo la cual la preprogramación recomienda consolidar la ruta con otra.",
     "PROPUESTO", V25),
    ("minutos_minimos_entre_citas", 45, "float", "Distribución",
     "Minutos mínimos entre dos citas de una misma ruta; si hay menos, la preprogramación recomienda modificar la cita.",
     "PROPUESTO", V25),
    ("consolidar_entre_zonas", False, "bool", "Distribución",
     "La preprogramación también recomienda juntar rutas de zonas distintas (por defecto solo de la misma zona).",
     "PROPUESTO", V25),
]


# ----------------------------------------------------------------------------------------------------------------------
# V26 (11-nov-2026): facturas desde SAP, conciliación de despachos, canales, fumigados y picking
V26 = "Observaciones V26 (11-nov-2026)"
PARAMS += [
    ("sap_facturas_dias", 60, "int", "Integración SAP",
     "Días hacia atrás de las facturas y notas de crédito que se traen de SAP a Finanzas.", "PROPUESTO", V26),
]
PARAMS += [
    ("fumigado_dias_max", 20, "int", "Calidad",
     "Días máximos que el producto ya fumigado puede seguir almacenado (desde el fin de la fumigación).", "DEFINIDO", V26),
    ("fumigado_dias_aviso", 15, "int", "Calidad",
     "Días desde el fin de la fumigación en que se avisa a Calidad y Almacén que el plazo máximo se acerca.", "PROPUESTO", V26),
]
_CAL_ALM = ["JEFE_CALIDAD", "SUPERV_CALIDAD", "ASIST_CALIDAD", "COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN",
            "JEFE_LOGISTICA"]
ALERT_TYPES += [
    ("FUMIGADO_ESTANCADO", "Producto fumigado almacenado cerca o sobre el plazo máximo", "Calidad", "Fumigación", "ALTA",
     _CAL_ALM, "DEFINIDO", V26, "Lote ya fumigado que sigue almacenado: aviso a los 15 días y alerta a los 20 (parámetros "
     "fumigado_dias_aviso y fumigado_dias_max).", False),
]

# ----------------------------------------------------------------------------------------------------------------------
# V27 (11-nov-2026): Gerencia de Administración y Finanzas, días no laborables, guías SUNAT, fumigación solicitada,
# checklist vehicular diario y validación de la carga
V27 = "Observaciones V27 (11-nov-2026)"
GAF = "GERENTE_ADMIN_FINANZAS"
ROLES.append((GAF, "Gerente de Administración y Finanzas", "Finanzas", V27,
              "Dirige Administración y Finanzas: el poder del Jefe de Administración y Finanzas y de la Coordinación de "
              "Finanzas, y la vista gerencial de compras, costos, margen y nivel de servicio."))
ROLE_PERMISSIONS[GAF] = [(p, o, f"{V27}: poder del Jefe de Administración y Finanzas") for p, o, _ in ROLE_PERMISSIONS[JAF]]
for _p in ("compras.ver", "costos.ver", "margen.ver", "indicadores.servicio", "informes.cumplimiento", "compras.rendiciones"):
    if not any(x[0] == _p for x in ROLE_PERMISSIONS[GAF]):
        ROLE_PERMISSIONS[GAF].append((_p, "DEFINIDO", f"{V27}: vista gerencial"))
for _i, (_k, _v, *_rest) in enumerate(PARAMS):
    if _k == "roles_equivalentes":
        _v.setdefault(GAF, [JAF, "COORD_FINANZAS"])
    if _k == "jefe_por_rol":
        _v.setdefault(JAF, [GAF])
DEMO_USERS_V27 = [("gerente.finanzas", "Gerente de Administración y Finanzas", GAF)]
for _code, _n, _m, _t, _roles in [
        ("dias.no_laborables", "Registrar días no laborables del área y replanificar lo programado", "Operaciones", "edicion",
         ["JEFE_PRODUCCION", "JEFE_LOGISTICA", "COORD_LOGISTICA", "COORD_DISTRIBUCION", "JEFE_MANTENIMIENTO",
          "JEFE_OPERACIONES", "GERENCIA_GENERAL", "GERENTE_GENERAL_ADJUNTO", "SISTEMAS"]),
]:
    PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles:
        if _r in ROLE_PERMISSIONS and not any(p[0] == _code for p in ROLE_PERMISSIONS[_r]):
            ROLE_PERMISSIONS[_r].append((_code, "DEFINIDO", V27))
PARAMS += [
    ("dias_no_laborables_areas_por_rol",
     {"JEFE_PRODUCCION": ["Producción"], "JEFE_LOGISTICA": ["Almacén", "Distribución"], "COORD_LOGISTICA": ["Almacén"],
      "COORD_DISTRIBUCION": ["Distribución"], "JEFE_MANTENIMIENTO": ["Mantenimiento", "Limpieza"],
      "JEFE_OPERACIONES": ["*"], "GERENCIA_GENERAL": ["*"], "GERENTE_GENERAL_ADJUNTO": ["*"], "SISTEMAS": ["*"]},
     "dict", "Operaciones", "Áreas cuyo día no laborable registra cada perfil («*» = todas).", "PROPUESTO", V27),
]
ALERT_TYPES += [
    ("DIA_NO_LABORABLE", "Día no laborable de un área y replanificación", "Operaciones", "Planificación", "MEDIA",
     ["JEFE_OPERACIONES", "JEFE_PRODUCCION", "JEFE_LOGISTICA", "COORD_DISTRIBUCION", "COORD_VENTAS", "JEFE_VENTAS"],
     "DEFINIDO", V27, "Un área no labora un día: lo programado se replanifica; si una OV queda después de su fecha "
     "comprometida, se avisa a Comercial.", False),
]
for _code, _n, _m, _t, _roles in [
        ("guias.sunat_cargar", "Cargar guías emitidas en SUNAT (regularización), unirlas a su OV y enviarlas a SAP",
         "Distribución", "edicion", ["COORD_DISTRIBUCION", "ASIST_DISTRIBUCION", "AUX_DESPACHO"]),
        ("guias.regularizar_inventario", "Indicar si la guía SUNAT ya se descontó del inventario o descontarla",
         "Operaciones", "aprobacion", ["JEFE_OPERACIONES"]),
]:
    PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles:
        if _r in ROLE_PERMISSIONS and not any(p[0] == _code for p in ROLE_PERMISSIONS[_r]):
            ROLE_PERMISSIONS[_r].append((_code, "DEFINIDO", V27))
ALERT_TYPES += [
    ("GUIA_SUNAT_INVENTARIO", "Guía SUNAT regularizada: decidir el descuento del inventario", "Operaciones", "Guías", "ALTA",
     ["JEFE_OPERACIONES"], "DEFINIDO", V27, "Se cargó una guía emitida en SUNAT: el Jefe de Operaciones indica si el "
     "producto ya se descontó del inventario o si hay que descontarlo.", False),
]
PARAMS += [
    ("sap_servicios_ultimo", {}, "dict", "Integración SAP",
     "Última lectura de órdenes de servicio/fabricación ligadas a OV (la escribe el sistema al traerlas de SAP).",
     "DEFINIDO", V27),
    ("sap_servicios_dias", 90, "int", "Integración SAP",
     "Días hacia atrás de las órdenes de servicio/fabricación ligadas a OV que se traen de SAP (maquila).", "PROPUESTO", V27),
]
_CAL_JS = ["JEFE_CALIDAD", "SUPERV_CALIDAD"]
_ALM_ING = ["COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN", "LIDER_ALMACEN", "JEFE_LOGISTICA", "COORD_LOGISTICA"]
for _code, _n, _m, _t, _roles in [
        ("fumigacion.solicitar", "Solicitar fumigación de lotes", "Calidad", "edicion",
         _CAL_JS + ["ASIST_CALIDAD", "JEFE_PRODUCCION", "ASIST_PRODUCCION"] + _ALM_ING),
        ("fumigacion.aprobar", "Aprobar la fumigación: lugar y fecha de liberación", "Calidad", "aprobacion", _CAL_JS),
        ("fumigacion.ingreso", "Confirmar con checklist lo que ingresa a fumigar", "Almacén", "edicion", _ALM_ING),
]:
    PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles:
        if _r in ROLE_PERMISSIONS and not any(p[0] == _code for p in ROLE_PERMISSIONS[_r]):
            ROLE_PERMISSIONS[_r].append((_code, "DEFINIDO", V27))
PARAMS += [
    ("fumigacion_lugares", ["Contenedor 1", "Contenedor 2", "Patio"], "list", "Calidad",
     "Lugares donde se fumiga (los elige Calidad al aprobar la solicitud).", "DEFINIDO", V27),
]
ALERT_TYPES += [
    ("FUMIGACION_SOLICITADA", "Solicitud de fumigación por aprobar", "Calidad", "Fumigación", "ALTA", _CAL_JS, "DEFINIDO", V27,
     "Calidad, Producción o Almacén solicitó fumigar lotes: Calidad aprueba, elige el lugar y la fecha de liberación.", False),
    ("FUMIGACION_INGRESO", "Fumigación aprobada: checklist de ingreso", "Almacén", "Fumigación", "ALTA", _ALM_ING, "DEFINIDO", V27,
     "Almacén confirma lote por lote lo que ingresa a fumigar.", False),
]
PARAMS += [
    ("firma_certificado_roles", ["JEFE_CALIDAD", "SUPERV_CALIDAD"], "list", "Certificados",
     "Perfiles que firman los certificados de calidad (cada persona carga su propia firma y se imprime en los que aprueba).",
     "DEFINIDO", V27),
    ("certificado_cargos", {"JEFE_CALIDAD": "Jefe de Aseguramiento de Calidad", "SUPERV_CALIDAD": "Supervisora de Calidad"},
     "dict", "Certificados", "Cargo que se imprime bajo la firma, según el perfil de quien aprueba el certificado.", "PROPUESTO", V27),
]
for _code, _n, _m, _t, _roles in [
        ("desempeno.personas", "Rendimiento e indicadores de desempeño por persona", "Gestión Humana", "consulta",
         ["GESTION_HUMANA", "JEFE_OPERACIONES", "JEFE_LOGISTICA", "JEFE_PRODUCCION", "GERENCIA_GENERAL", "GERENTE_GENERAL_ADJUNTO"]),
]:
    PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles:
        if _r in ROLE_PERMISSIONS and not any(p[0] == _code for p in ROLE_PERMISSIONS[_r]):
            ROLE_PERMISSIONS[_r].append((_code, "DEFINIDO", V27))
# V27: valida la carga a despachar: conductor, Seguridad, Calidad (día anterior o mismo día), Auxiliar de Despacho y Líder
PARAMS_CAMBIO.append(("vistos_buenos_salida", ["SEGURIDAD", "CHOFER", "LIDER_ALMACEN"],
                      ["SEGURIDAD", "CHOFER", "CALIDAD", "AUX_DESPACHO", "LIDER_ALMACEN"],
                      f"{V27}: validan la carga conductor, Seguridad, Calidad, Auxiliar de Despacho y Líder Operativo"))
PARAMS = [(k, (["SEGURIDAD", "CHOFER", "CALIDAD", "AUX_DESPACHO", "LIDER_ALMACEN"] if k == "vistos_buenos_salida" else v), *rest)
          for k, v, *rest in PARAMS]
for _code, _n, _m, _t, _roles in [
        ("distribucion.visto_bueno_calidad", "Visto bueno de Calidad a la carga a despachar (día anterior o mismo día)",
         "Calidad", "aprobacion", ["JEFE_CALIDAD", "SUPERV_CALIDAD", "ASIST_CALIDAD"]),
]:
    PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles:
        if _r in ROLE_PERMISSIONS and not any(p[0] == _code for p in ROLE_PERMISSIONS[_r]):
            ROLE_PERMISSIONS[_r].append((_code, "DEFINIDO", V27))
# ------------------------------------------------------------------ V29 (11-nov-2026)
V29 = "Observaciones V29 (11-nov-2026)"
PARAMS += [
    ("sap_series_orden_servicio", [], "list", "Integración SAP",
     "Código de la serie de SAP de las ÓRDENES DE SERVICIO (p. ej. [\"23\"]); el resto son ÓRDENES DE VENTA. Las órdenes "
     "de tipo servicio de SAP también cuentan como servicio. Los códigos y nombres se ven con «app.cli sap-series».",
     "PENDIENTE", V29),
    ("sap_ordenes_meses", 3, "int", "Integración SAP",
     "Meses (incluido el actual) de órdenes de venta y de servicio que se leen de SAP, abiertas y cerradas, para la "
     "ejecución y la desviación de la demanda (además, el mes siguiente).", "PROPUESTO", V29),
    ("sap_ordenes_ultimo", {}, "dict", "Integración SAP",
     "Última lectura de las órdenes del periodo (la escribe el sistema).", "DEFINIDO", V29),
    ("liquidacion_items_merma", [], "list", "Producción",
     "Códigos de artículo de la merma o desmedro en las órdenes de fabricación de SAP (además, los componentes con "
     "cantidad negativa y los que dicen MERMA o DESMEDRO en la descripción).", "PENDIENTE", V29),
    ("balance_of_tolerancia_pct", 0.5, "float", "Producción",
     "Diferencia de peso (% de los insumos) que se tolera entre insumos y producto + merma en las órdenes de fabricación "
     "de SAP antes de alertar. 0 = cualquier diferencia alerta.", "PROPUESTO", V29),
    ("balance_of_automatico", True, "bool", "Producción",
     "Revisar solo, con la sincronización con SAP, el balance de peso de las órdenes de fabricación y liquidaciones.",
     "DEFINIDO", V29),
    ("sap_balance_of_ultimo", {}, "dict", "Producción",
     "Último resultado del balance de peso de las órdenes de fabricación (lo escribe el sistema).", "DEFINIDO", V29),
]
ALERT_TYPES += [
    ("OV_NOTA_CREDITO", "Nota de crédito en una OV por despachar", "Comercial", "OV", "MEDIA",
     ["COORD_VENTAS", "JEFE_VENTAS", "COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN", "LIDER_ALMACEN",
      "JEFE_LOGISTICA", "COORD_LOGISTICA", "COORD_DISTRIBUCION", "JEFE_OPERACIONES"], "DEFINIDO", V29,
     "SAP registró una nota de crédito sobre la factura de una OV que aún no se despacha: cambia lo que se pica y "
     "despacha y se liberan las reservas que sobran.", False),
    ("BALANCE_OF", "Orden de fabricación o liquidación de SAP con el peso descuadrado", "Producción", "Liquidación", "ALTA",
     ["JEFE_OPERACIONES", "JEFE_PRODUCCION"], "DEFINIDO", V29,
     "Insumos (granel o materia prima) distintos en peso al producto más la merma o desmedro.", True),
]
# ------------------------------------------------------------------ V30 (12-nov-2026)
V30 = "Observaciones V30 (12-nov-2026)"
for _code, _n, _m, _t, _roles in [
        ("stock.ubicacion", "Editar la ubicación de los lotes en el almacén", "Almacén", "edicion",
         ["SUPERV_ALMACEN", "JEFE_LOGISTICA", "LIDER_ALMACEN", "COORD_LOGISTICA"]),
        ("clientes.inactivos", "Revisar clientes sin movimiento (excluir, incluir o editar)", "Comercial", "edicion",
         ["JEFE_VENTAS", "COORD_VENTAS"]),
        ("facturas_reserva.ver", "Ver las facturas de reserva de SAP sin entrega", "Logística", "consulta",
         ["JEFE_LOGISTICA", "COORD_LOGISTICA", "SUPERV_ALMACEN", "COORD_ALMACEN", "COORD_ALMACEN_MP", "JEFE_VENTAS",
          "JEFE_OPERACIONES", "JEFE_PRODUCCION", "GERENCIA_OPERACIONES"]),
        ("facturas_reserva.aprobar", "Aprobar las facturas de reserva para la preprogramación de producción", "Producción",
         "aprobacion", ["JEFE_PRODUCCION"]),
]:
    PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles:
        if _r in ROLE_PERMISSIONS and not any(p[0] == _code for p in ROLE_PERMISSIONS[_r]):
            ROLE_PERMISSIONS[_r].append((_code, "DEFINIDO", V30))
PARAMS += [
    ("clientes_inactividad_meses", 18, "int", "Comercial",
     "Meses sin ningún movimiento ni pedido para que un cliente pase a la revisión de clientes sin movimiento.",
     "DEFINIDO", V30),
    ("sap_reservas_dias", 180, "int", "Integración SAP",
     "Días hacia atrás de las facturas de reserva abiertas (sin entrega completa) que se leen de SAP.", "PROPUESTO", V30),
    ("sap_reservas_automatico", True, "bool", "Integración SAP",
     "Leer solas, con la sincronización con SAP, las facturas de reserva sin entrega (antes de las OV).", "DEFINIDO", V30),
    ("sap_reservas_ultimo", {}, "dict", "Integración SAP",
     "Última lectura de las facturas de reserva (la escribe el sistema).", "DEFINIDO", V30),
]
ALERT_TYPES += [
    ("FUMIGACION_SALIDA", "Recordatorio: sale producto de fumigación (día anterior y mismo día)", "Almacén", "Fumigación",
     "MEDIA", ["JEFE_LOGISTICA", "LIDER_ALMACEN", "GERENCIA_OPERACIONES", "SUPERV_ALMACEN", "COORD_LOGISTICA",
               "SUPERV_CALIDAD", "JEFE_CALIDAD"], "DEFINIDO", V30,
     "Un día antes y el mismo día de la fecha de liberación de la fumigación, para organizar la salida del contenedor.", False),
]
# ------------------------------------------------------------------ V31 (13-nov-2026)
V31 = "Observaciones V31 (13-nov-2026)"
PARAMS += [
    ("sap_historial_desde", "2026-07-01", "str", "Integración SAP",
     "Desde qué fecha se leen de SAP las órdenes (abiertas y cerradas), guías y consumos de producción para el análisis.",
     "DEFINIDO", V31),
    ("sap_historial_automatico", True, "bool", "Integración SAP",
     "Actualizar solo, con la sincronización, el historial de órdenes, guías y consumos (solo lo que cambió en SAP).",
     "DEFINIDO", V31),
]
PARAMS += [
    ("prefijos_producidos", ["PT", "MQ", "MP"], "list", "Compras",
     "Prefijos de los artículos que fabrica la empresa: su reposición automática es una pre-solicitud de producción (MP y "
     "MQ se pueden comprar eventualmente; ver «compras_no_comprables»).",
     "DEFINIDO", V31),
]
# V31: la empresa pidió que la reposición sume el stock de seguridad (con el 30 % de su Excel actual)
PARAMS_CAMBIO.append(("usar_stock_seguridad", False, True, f"{V31}: la reposición suma el stock de seguridad"))
PARAMS = [(k, (True if k == "usar_stock_seguridad" else v), *rest) for k, v, *rest in PARAMS]
ALERT_TYPES += [
    ("PRODUCCION_REPOSICION", "Pre-solicitud de producción por reposición (antes del quiebre)", "Producción", "Solicitudes",
     "MEDIA", ["JEFE_PRODUCCION", "ASIST_PRODUCCION", "JEFE_OPERACIONES"], "DEFINIDO", V31,
     "PT, MQ o MP con stock que no cubre las OV pendientes, el consumo durante el plazo y el stock de seguridad.", False),
]
# ------------------------------------------------------------------ V32 (13-nov-2026)
V32 = "Observaciones V32 (13-nov-2026)"
PARAMS += [
    ("compras_no_comprables", ["PT"], "list", "Compras",
     "Prefijos de artículos que no se compran (el PT lo fabrica la empresa). Compras adquiere el granel y, eventualmente, "
     "MP o MQ (con su orden de compra); la reposición normal de PT, MQ y MP es una pre-solicitud de producción.",
     "DEFINIDO", V32),
]
# ------------------------------------------------------------------ V33 (14-nov-2026)
V33 = "Observaciones V33 (14-nov-2026)"
_DNL_V27 = {"JEFE_PRODUCCION": ["Producción"], "JEFE_LOGISTICA": ["Almacén", "Distribución"], "COORD_LOGISTICA": ["Almacén"],
            "COORD_DISTRIBUCION": ["Distribución"], "JEFE_MANTENIMIENTO": ["Mantenimiento", "Limpieza"],
            "JEFE_OPERACIONES": ["*"], "GERENCIA_GENERAL": ["*"], "GERENTE_GENERAL_ADJUNTO": ["*"], "SISTEMAS": ["*"]}
_DNL_V33 = dict(_DNL_V27, JEFE_LOGISTICA=["Almacén", "Distribución", "Logística", "Compras"], JEFE_VENTAS=["Comercial"],
                COORD_VENTAS=["Comercial"], GERENTE_COMERCIAL=["Comercial"], JEFE_CALIDAD=["Calidad"],
                COMPRAS=["Compras"], JEFE_ADMIN_FINANZAS=["Administración y Finanzas"],
                GERENTE_ADMIN_FINANZAS=["Administración y Finanzas"])
PARAMS_CAMBIO.append(("dias_no_laborables_areas_por_rol", _DNL_V27, _DNL_V33,
                      f"{V33}: también Comercial, Calidad, Logística, Compras y Administración y Finanzas"))
PARAMS = [(k, (_DNL_V33 if k == "dias_no_laborables_areas_por_rol" else v), *rest) for k, v, *rest in PARAMS]
PARAMS += [
    ("dias_no_laborables_bloquean_ov", ["Almacén", "Distribución"], "list", "Operaciones",
     "Si alguna de estas áreas no labora un día, no se pueden registrar OV (ni mover su fecha) con despacho ese día.",
     "PROPUESTO", V33),
    ("dias_no_laborables_avisar_roles",
     ["JEFE_OPERACIONES", "JEFE_PRODUCCION", "JEFE_LOGISTICA", "COORD_LOGISTICA", "COORD_ALMACEN", "SUPERV_ALMACEN",
      "COORD_DISTRIBUCION", "JEFE_VENTAS", "COORD_VENTAS", "EJECUTIVO_VENTAS", "JEFE_CALIDAD", "JEFE_MANTENIMIENTO",
      "COMPRAS", "GERENCIA_OPERACIONES"], "list", "Operaciones",
     "Perfiles a los que se avisa cuando una o varias áreas no laboran un día.", "PROPUESTO", V33),
]
for _r in ("JEFE_VENTAS", "COORD_VENTAS", "GERENTE_COMERCIAL", "JEFE_CALIDAD", "COMPRAS", "JEFE_ADMIN_FINANZAS",
           "GERENTE_ADMIN_FINANZAS"):  # V33: también registran el día no laborable de su área
    if _r in ROLE_PERMISSIONS and not any(p[0] == "dias.no_laborables" for p in ROLE_PERMISSIONS[_r]):
        ROLE_PERMISSIONS[_r].append(("dias.no_laborables", "DEFINIDO", V33))
# ------------------------------------------------------------------ V35 (14-nov-2026)
V35 = "Observaciones V35 (14-nov-2026)"
for _code, _n, _m, _t, _roles in [
        ("stock.ingreso_sap", "Registrar ingresos de mercadería en SAP (p. ej. préstamo para una guía SUNAT)", "Operaciones",
         "edicion", ["JEFE_OPERACIONES"]),
]:
    PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles:
        if _r in ROLE_PERMISSIONS and not any(p[0] == _code for p in ROLE_PERMISSIONS[_r]):
            ROLE_PERMISSIONS[_r].append((_code, "DEFINIDO", V35))
ALERT_TYPES += [
    ("PRESTAMO_STOCK", "Guía SUNAT sin stock en SAP: préstamo (ingreso de mercadería)", "Operaciones", "Guías", "ALTA",
     ["JEFE_OPERACIONES", "COORD_DISTRIBUCION", "JEFE_LOGISTICA"], "DEFINIDO", V35,
     "SAP rechazó la guía por inventario negativo (el stock ya se descontó, p. ej. por reconteo): registrar el ingreso "
     "de mercadería para que la guía pase a SAP, sin descontar dos veces en el módulo.", False),
]
PARAMS += [
    ("ingreso_mercaderia_cuenta", "", "str", "Integración SAP",
     "Cuenta contable de compensación para los ingresos de mercadería a SAP. Vacío: la cuenta por defecto de SAP.",
     "PENDIENTE", V35),
]
PARAMS += [
    ("ingreso_mercaderia_campos_sap", {}, "dict", "Integración SAP",
     "Campos de usuario de la entrada de mercancías leídos de SAP (tipo de operación, etc.). Lo escribe el sistema.",
     "DEFINIDO", V35),
    ("ingreso_mercaderia_valores", {}, "dict", "Integración SAP",
     "Valores por defecto de esos campos para los ingresos de mercadería (préstamos), p. ej. {\"U_TIPO_OPER\": \"99\"}.",
     "PENDIENTE", V35),
]
# ------------------------------------------------------------------ V42 (14-nov-2026)
V42 = "Observaciones V42 (14-nov-2026)"
for _code, _n, _m, _t, _roles in [
        ("guias.corregir_inventario", "Corregir la decisión de inventario de una guía SUNAT (si hubo una equivocación)",
         "Operaciones", "edicion", ["JEFE_OPERACIONES", "GERENCIA_OPERACIONES"]),
]:
    PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles:
        if _r in ROLE_PERMISSIONS and not any(p[0] == _code for p in ROLE_PERMISSIONS[_r]):
            ROLE_PERMISSIONS[_r].append((_code, "DEFINIDO", V42))
ALERT_TYPES += [
    ("CAPACIDAD_BAJA", "Línea de producción por debajo del 80 % de su capacidad", "Producción", "Capacidad", "MEDIA",
     ["JEFE_OPERACIONES", "JEFE_PRODUCCION"], "DEFINIDO", V42,
     "Lo ejecutado en los últimos días o lo programado para los próximos días en una línea está por debajo del umbral "
     "de su capacidad (kg/día × jornadas).", False),
]
PARAMS += [
    ("otif_fuente", "SAP", "str", "Indicadores",
     "De dónde se calculan OTIF, on time, in full y fill rate: «SAP» (OV de venta de SAP frente a sus guías, si ya se "
     "leyó el historial de SAP) o «MODULO» (salida registrada en el módulo).", "DEFINIDO", V42),
    ("capacidad_alerta_umbral", 80, "float", "Producción",
     "Porcentaje de la capacidad de una línea bajo el cual se avisa a la Jefatura de Operaciones y de Producción.",
     "DEFINIDO", V42),
    ("capacidad_alerta_dias", 7, "int", "Producción",
     "Días que se miran hacia atrás (ejecutado) y hacia adelante (programado) para la alerta de capacidad.",
     "PROPUESTO", V42),
]
# ------------------------------------------------------------------ V43 (14-nov-2026)
V43 = "Observaciones V43 (14-nov-2026)"
# el usuario autorizó leer el historial de SAP que haga falta para comparar con el mismo mes del año anterior
PARAMS_CAMBIO.append(("sap_historial_desde", "2026-07-01", "2025-01-01",
                      f"{V43}: historial de SAP desde enero de 2025 para comparar con el año anterior"))
PARAMS = [(k, ("2025-01-01" if k == "sap_historial_desde" else v), *rest) for k, v, *rest in PARAMS]
# ------------------------------------------------------------------ V44 (16-nov-2026)
V44 = "Observaciones V44 (16-nov-2026)"
# «bloquea solo por precio por ahora»: la OV ya no se bloquea por falta de anticipación ni porque ninguna opción cumpla
# la fecha (siguen las alertas de precio, que detienen la OV); se reactivan desde Parámetros
PARAMS_CAMBIO += [
    ("bloquear_ov_sin_opcion", True, False, f"{V44}: por ahora la OV solo se bloquea por precio"),
    ("dias_minimos_emision_ov", 1, 0, f"{V44}: por ahora la OV solo se bloquea por precio"),
]
PARAMS = [(k, {"bloquear_ov_sin_opcion": False, "dias_minimos_emision_ov": 0}.get(k, v), *rest) for k, v, *rest in PARAMS]
# ------------------------------------------------------------------ V45 (16-nov-2026)
V45 = "Observaciones V45 (16-nov-2026)"
# el módulo trae de SAP solo, sin revisión manual: liquidaciones de producción (entradas por orden de fabricación) y
# listas de materiales (recetas, ProductTrees). Se agregan a lo ya configurado (no se quita nada).
PARAMS_AGREGAR = [
    ("sap_sync_tipos", ["LIQUIDACION", "BOM"], f"{V45}: liquidaciones y recetas desde SAP"),
    ("sap_autoconfirmar", ["LIQUIDACION", "BOM"], f"{V45}: liquidaciones y recetas desde SAP"),
]
# ------------------------------------------------------------------ V51 (17-nov-2026)
V51 = "Observaciones V51 (17-nov-2026)"
PARAMS += [
    ("historico_produccion_desde", "2026-01-01", "str", "Producción",
     "Desde qué fecha se carga el histórico del Excel CONTROL DE PRODUCCION (partes, paradas, asistencia, movimientos).",
     "DEFINIDO", V51),
    ("historico_produccion_ultima_carga", {}, "dict", "Producción",
     "Resumen de la última carga del Excel de control de producción (lo escribe el sistema).", "DEFINIDO", V51),
]
# ------------------------------------------------------------------ V53 (17-nov-2026)
V53 = "Observaciones V53 (17-nov-2026)"
ALERT_TYPES += [
    ("COMPRA_REVISAR_OV_ATENDIDA", "Compra en curso cuya OV ya se atendió", "Compras", "Compras", "MEDIA",
     ["COMPRAS", "JEFE_LOGISTICA"], "DEFINIDO", V53,
     "La OV que originó la compra ya tiene sus guías en SAP o se cerró o anuló: revisar si aún hace falta comprar.", False),
]
# ------------------------------------------------------------------ V55 (17-nov-2026)
V55 = "Observaciones V55 (17-nov-2026)"
PARAMS += [
    ("sap_compras_ultimo", {}, "dict", "Integración SAP",
     "Última lectura de las órdenes de compra de SAP (la escribe el sistema).", "DEFINIDO", V55),
]
# ------------------------------------------------------------------ V56 (17-nov-2026)
V56 = "Observaciones V56 (17-nov-2026)"
ALERT_TYPES += [
    ("PREFACTURA_POR_VALIDAR", "Factura por validar (desde la guía)", "Facturación", "Facturación", "MEDIA",
     ["FACTURACION"], "DEFINIDO", V56,
     "El sistema preparó la factura de una guía abierta de SAP: revisarla, corregirla y validarla para crearla en SAP.", False),
    ("PREFACTURA_OBSERVADA", "Factura observada por Facturación", "Facturación", "Comercial", "MEDIA",
     ["FACTURACION"], "DEFINIDO", V56, "Facturación observó la factura preparada de la OV (p. ej. un precio).", False),
    ("PREFACTURA_ERROR_SAP", "SAP no aceptó la factura validada", "Facturación", "Facturación", "ALTA",
     ["FACTURACION"], "DEFINIDO", V56, "La factura validada no se pudo crear en SAP: revisar el mensaje y corregir.", False),
]
PARAMS += [
    ("prefacturas_ultima", {}, "dict", "Integración SAP",
     "Última preparación de facturas desde las guías abiertas de SAP (la escribe el sistema).", "DEFINIDO", V56),
]
# ------------------------------------------------------------------ V57 (18-nov-2026)
V57 = "Observaciones V57 (18-nov-2026)"
PARAMS += [
    ("sap_condiciones_pago", [], "list", "Integración SAP",
     "Condiciones de pago (formas de pago) leídas de SAP para la factura (las escribe el sistema).", "DEFINIDO", V57),
]
# ------------------------------------------------------------------ V59 (19-nov-2026)
V59 = "Observaciones V59 (19-nov-2026)"
PARAMS += [
    ("pais_empresa", "PE", "str", "Compras",
     "País de la empresa: las compras a proveedores de este país son nacionales; las de otro país, importadas.",
     "DEFINIDO", V59),
    ("abastecimiento_horizonte_dias", 60, "int", "Compras",
     "Días hacia adelante de la proyección de stock (OV por fecha y OC por ingresar) para anticipar el quiebre.",
     "PROPUESTO", V59),
]
# El Coordinador de Importación y el Asistente de Compras e Importaciones también ven la proyección de demanda
ROLES_RENOMBRE[AIM] = "Asistente de Compras e Importaciones"
ROLES[:] = [(c, "Asistente de Compras e Importaciones" if c == AIM else n, *rest) for c, n, *rest in ROLES]
for _r in ("IMPORTACIONES", AIM):
    for _p in ("demanda.ver", "compras.ver", "importaciones.ver"):
        if any(x[0] == _p for x in PERMISSIONS) and not any(x[0] == _p for x in ROLE_PERMISSIONS.setdefault(_r, [])):
            ROLE_PERMISSIONS[_r].append((_p, "DEFINIDO", f"{V59}: ve la proyección de demanda y el abastecimiento"))
# ------------------------------------------------------------------ V60 (19-nov-2026)
V60 = "Observaciones V60 (19-nov-2026): método del Excel Maestro de Abastecimiento (Jefatura de Operaciones)"
_GRANOS_V60 = [(g, o) for g, o in [
    ("LENTEJA CRIMSON", "IMPORTADO"), ("LENTEJA RICHLEA", "IMPORTADO"), ("FRIJOL CANARIO", "IMPORTADO"),
    ("FECULA DE PAPA", "IMPORTADO"), ("ARVEJA VERDE PARTIDA", "IMPORTADO"), ("LENTEJA ESTON", "IMPORTADO"),
    ("GARBANZO", "IMPORTADO"), ("AVENA", "IMPORTADO"), ("MAIZ POP CORN", "IMPORTADO"), ("FRIJOL PANAMITO", "IMPORTADO"),
    ("LINAZA", "IMPORTADO"), ("LENTEJON", "IMPORTADO"), ("FRIJOL CARAOTA NEGRO", "IMPORTADO"),
    ("FRIJOL RED KIDNEY", "IMPORTADO"), ("HABAS", "NACIONAL"), ("TRIGO MOTE", "NACIONAL"), ("PALLAR", "NACIONAL"),
    ("MAIZ CANCHA", "NACIONAL"), ("QUINUA", "NACIONAL"), ("FRIJOL CASTILLA", "NACIONAL"), ("MORON", "NACIONAL"),
    ("HARINAS", "NACIONAL"), ("CEBADA", "NACIONAL"), ("TRIGO ENTERO", "NACIONAL"), ("MAICENA", "NACIONAL"),
    ("MAIZ MOTE PELADO", "NACIONAL"), ("LENTEJA BELUGA", "NACIONAL"), ("FRIJOL ROJO", "NACIONAL")]]
_ALIAS_V60 = {"MAIZ POP CORN": ["POP CORN", "POPCORN"], "FECULA DE PAPA": ["FECULA", "CHUNO"],
              "HARINAS": ["HARINA", "CREMA DE"], "MAIZ MOTE PELADO": ["MOTE PELADO"], "FRIJOL RED KIDNEY": ["RED KIDNEY"],
              "FRIJOL CARAOTA NEGRO": ["CARAOTA"], "FRIJOL CANARIO": ["CANARIO"], "FRIJOL PANAMITO": ["PANAMITO"],
              "LENTEJA RICHLEA": ["RICHLEA"], "LENTEJA ESTON": ["ESTON"]}
PARAMS += [
    ("abastecimiento_granos",
     [{"grano": g, "origen": o, "alias": _ALIAS_V60.get(g, []), **({"kg_fcl": 22680} if g == "FRIJOL CANARIO" else {})}
      for g, o in _GRANOS_V60], "list", "Compras",
     "Granos (familias) del plan de abastecimiento: origen (NACIONAL / IMPORTADO), alias para reconocerlos en la "
     "descripción del artículo y, opcionales, base (Prom. 3m / Prom. 6m / Prom. 12m / Proyección Comercial), "
     "rend_seleccion, kg_fcl y lead_time propios.", "DEFINIDO", V60),
    ("abastecimiento_lt_importacion", 50, "int", "Compras", "Lead time de importación (días a planta).", "DEFINIDO", V60),
    ("abastecimiento_lt_nacional", 7, "int", "Compras", "Lead time nacional de granel y MP (días).", "DEFINIDO", V60),
    ("abastecimiento_lt_harinas", 10, "int", "Compras", "Lead time nacional de harinas y maicena (días).", "DEFINIDO", V60),
    ("abastecimiento_revision_importacion", 30, "int", "Compras", "Periodo de revisión de importaciones (días).", "DEFINIDO", V60),
    ("abastecimiento_revision_nacional", 15, "int", "Compras", "Periodo de revisión de compras nacionales (días).", "DEFINIDO", V60),
    ("abastecimiento_z_a", 1.65, "float", "Compras", "Factor z de la clase A (nivel de servicio 95 %).", "DEFINIDO", V60),
    ("abastecimiento_z_b", 1.28, "float", "Compras", "Factor z de la clase B (90 %).", "DEFINIDO", V60),
    ("abastecimiento_z_c", 1.04, "float", "Compras", "Factor z de la clase C (85 %).", "DEFINIDO", V60),
    ("abastecimiento_rend_envasado", 0.98, "float", "Compras", "Rendimiento de envasado.", "DEFINIDO", V60),
    ("abastecimiento_rend_seleccion", 0.95, "float", "Compras",
     "Rendimiento de selección por defecto (cada grano puede tener el suyo en «abastecimiento_granos»).", "PROPUESTO", V60),
    ("abastecimiento_ov_firme_dias", 60, "int", "Compras",
     "Antigüedad máxima de una OV para considerarla firme; las más antiguas se confirman con Comercial.", "DEFINIDO", V60),
    ("abastecimiento_oc_max_dias", 60, "int", "Compras",
     "OC abiertas de SAP con más días que esto no se cuentan como «en camino» (se muestran por depurar).", "PROPUESTO", V60),
    ("abastecimiento_cambio_tendencia", 0.30, "float", "Compras",
     "Si el promedio de 3 meses difiere más que esto del de 6 meses, la base recomendada es el de 3 meses.", "DEFINIDO", V60),
    ("abastecimiento_kg_fcl", 24000, "float", "Compras", "kg por contenedor (FCL) por defecto.", "DEFINIDO", V60),
    ("abastecimiento_dias_simulacion", 120, "int", "Compras", "Días de la simulación diaria de agotamiento.", "PROPUESTO", V60),
    ("abastecimiento_almacenes_utilizables", [], "list", "Compras",
     "Almacenes cuyo stock cubre necesidades en el plan por grano (p. ej. sin tránsito ni virtuales). Vacío: todos.",
     "PENDIENTE", V60),
    ("compras_mp_excepciones", ["HARINA", "QUINUA"], "list", "Compras",
     "Palabras de la descripción de las MP que Compras nacionales sí compra (excepción); el resto de MP se produce.",
     "DEFINIDO", V60),
]
# Compras nacionales solo compra granel (y abarrotes) y, como excepción, MP de harinas y quinua: nunca PT ni MQ
PARAMS_CAMBIO.append(("compras_no_comprables", ["PT"], ["PT", "MQ", "MP"],
                      f"{V60}: Compras no compra PT ni MQ; MP solo harinas y quinua («compras_mp_excepciones»)"))
PARAMS = [(k, (["PT", "MQ", "MP"] if k == "compras_no_comprables" else v), *rest) for k, v, *rest in PARAMS]
# ------------------------------------------------------------------ V63 (20-nov-2026)
V63 = "Observaciones V63 (20-nov-2026): SAP con «Switch company error -5027»"
PARAMS += [
    ("sap_vigia_pausado", False, "bool", "Integración SAP",
     "Pausa el vigilante de SAP (no consulta SAP; lo registrado queda en cola). Úselo mientras SAP tenga problemas.",
     "DEFINIDO", V63),
    ("sap_stock_sin_lote_min", 60, "int", "Integración SAP",
     "Cada cuántos minutos, como máximo, se lee de SAP el stock de los artículos sin lote (consulta pesada).",
     "DEFINIDO", V63),
    ("sap_stock_sin_lote_cache", {}, "dict", "Integración SAP",
     "Última lectura del stock de artículos sin lote (la escribe el sistema).", "DEFINIDO", V63),
]
# ------------------------------------------------------------------ V64 (20-nov-2026)
V64 = "Marcha blanca del área comercial (20-nov-2026)"
PARAMS += [
    ("igv_tasa", 0.18, "float", "Comercial", "Tasa del IGV para el subtotal, IGV y total de la OV.", "DEFINIDO", V64),
    ("ov_tax_code_afecto", "IGV", "str", "Comercial",
     "Código de impuesto de SAP de una línea afecta al IGV (el que trae la plantilla de OV de SAP).", "DEFINIDO", V64),
    ("ov_tax_code_exonerado", "EXO", "str", "Comercial",
     "Código de impuesto de SAP de una línea exonerada o inafecta al IGV.", "DEFINIDO", V64),
    ("ov_tax_code_por_defecto", "IGV", "str", "Comercial",
     "Impuesto que se propone en una línea si el artículo no tiene uno usado antes (se puede cambiar en cada línea).",
     "PROPUESTO", V64),
    ("ov_tolerancia_total_oc", 1.0, "float", "Comercial",
     "Diferencia máxima (S/) entre el total de la OV y el de la orden de compra del cliente para considerar que cuadran.",
     "PROPUESTO", V64),
    ("precio_margen_minimo_costo_pct", 10, "float", "Comercial",
     "Filtro «margen sobre el costo bajo el mínimo» de la lista de precios: margen mínimo esperado sobre el costo (%).",
     "PROPUESTO", V64),
    ("ov_causales_cancelacion",
     ["El cliente ya no quiere el pedido", "El cliente no concretó la compra (no pagó)", "Solo pidió precio (prospección)",
      "Pedido registrado por error o duplicado", "Otra causa"], "list", "Comercial",
     "Causales para CANCELAR una OV (el cliente no la quiso): obligatoria; no cuenta como pedido ni como venta.",
     "PROPUESTO", V64),
    ("ov_causales_cierre",
     ["Despacho parcial: el saldo no se atenderá", "Sin stock: no se pudo atender", "El cliente no recibió el saldo",
      "Saldo reprogramado en otra OV", "Otra causa"], "list", "Comercial",
     "Causales para CERRAR una OV (no se despachará o no se despachará su saldo): obligatoria; cuenta como pedido.",
     "PROPUESTO", V64),
    ("homologacion_sku_cliente", {}, "dict", "Comercial",
     "Carga de OV con plantilla: códigos de producto de cada cliente → código del módulo ({RUC: {código del cliente: código}}). "
     "Lo entrega Comercial.", "PENDIENTE", V64),
    ("ov_causales_cierre_reprogramacion", ["Saldo reprogramado en otra OV"], "list", "Comercial",
     "Causales de cierre en las que el saldo NO es venta perdida porque se reprograma (se pide de nuevo).", "PROPUESTO", V64),
]
ALERT_TYPES += [
    ("OV_CERRADA", "OV cerrada (con su causal)", "Comercial", "Cambios de OV", "MEDIA",
     ["COORD_VENTAS", "JEFE_VENTAS"] + _ALM, "DEFINIDO", V64,
     "La OV se cerró: el saldo no despachado es venta perdida salvo que se reprogramó. Llega al ejecutivo comercial.", True),
    ("OV_STOCK_DISPONIBLE", "Stock disponible: la OV se puede atender antes", "Comercial", "Faltantes y cobertura", "MEDIA",
     ["COORD_VENTAS"], "DEFINIDO", V64,
     "Operaciones ya tiene todo el stock de una OV que se despacha más adelante: el ejecutivo puede ofrecer la entrega "
     "o el recojo antes, sin esperar la fecha original.", False),
    ("CLIENTE_NOTA_DEUDA", "Nota del ejecutivo sobre la deuda del cliente", "Finanzas", "Cobranza", "MEDIA",
     ["COORD_FINANZAS", "JEFE_ADMIN_FINANZAS", "GERENTE_ADMIN_FINANZAS", "COORD_VENTAS", "JEFE_VENTAS"], "PROPUESTO", V64,
     "El ejecutivo dejó una nota sobre la deuda del cliente (p. ej. ya pagó y sigue figurando la deuda).", True),
]

# ------------------------------------------------------------------ V65 (20-nov-2026)
V65 = "Observaciones V65 (20-nov-2026): el primer ingreso a SAP falla con -5027 y el segundo entra"
PARAMS += [
    ("sap_login_reintentos", 3, "int", "Integración SAP",
     "Intentos de ingreso a SAP cuando responde «Switch company error: -5027» (el segundo intento suele entrar).",
     "DEFINIDO", V65),
    ("sap_login_espera_seg", 2, "float", "Integración SAP", "Segundos entre esos intentos.", "DEFINIDO", V65),
]
# ------------------------------------------------------------------ V66 (23-nov-2026)
V66 = "Marcha blanca del área de almacén (20-nov-2026)"
# El Asistente de Almacén hace lo mismo que el Líder Operativo (y lo pedido en la capacitación)
ROLES += [("ASIST_ALMACEN", "Asistente de Almacén", "Almacén", V66,
           "Hace lo mismo que el Líder Operativo; además ve la recepción e ingreso de mercadería, las liquidaciones y lo que "
           "se produce, hace requerimientos a Producción y saca el consolidado del picking.")]
ROLE_PERMISSIONS["ASIST_ALMACEN"] = [(p[0], "DEFINIDO", V66) for p in ROLE_PERMISSIONS.get("LIDER_ALMACEN", [])]
for _code, _n, _m, _t in [
        ("almacen.consolidado", "Consolidado del picking por sede, fecha, cliente, producto y almacén (PDF y Excel)",
         "Almacén", "consulta"),
        ("almacen.validar_ov_tardia", "Validar los pedidos grandes que entran a última hora antes de prepararlos",
         "Almacén", "aprobacion"),
        ("calidad.etiquetas", "Registrar las etiquetas que se pegan en el despacho (marca de terceros) con su foto",
         "Calidad", "edicion"),
]:
    PERMISSIONS.append((_code, _n, _m, _t))
for _r, _ps in [
        ("LIDER_ALMACEN", ["ingresos.ver", "compras.ver", "compras.recibir", "produccion.ver", "produccion.partes_ver",
                           "produccion.solicitud", "almacen.consolidado", "almacen.validar_ov_tardia"]),
        ("ASIST_ALMACEN", ["ingresos.ver", "compras.ver", "compras.recibir", "produccion.ver", "produccion.partes_ver",
                           "produccion.solicitud", "almacen.consolidado", "almacen.validar_ov_tardia"]),
        ("COORD_ALMACEN", ["almacen.consolidado", "almacen.validar_ov_tardia"]),
        ("COORD_ALMACEN_MP", ["almacen.consolidado", "almacen.validar_ov_tardia"]),
        ("SUPERV_ALMACEN", ["almacen.consolidado"]),
        ("JEFE_LOGISTICA", ["almacen.consolidado", "almacen.validar_ov_tardia"]),
        ("JEFE_CALIDAD", ["calidad.etiquetas"]), ("SUPERV_CALIDAD", ["calidad.etiquetas"]), ("ASIST_CALIDAD", ["calidad.etiquetas"]),
]:
    for _p in _ps:
        if any(x[0] == _p for x in PERMISSIONS) and not any(x[0] == _p for x in ROLE_PERMISSIONS.setdefault(_r, [])):
            ROLE_PERMISSIONS[_r].append((_p, "DEFINIDO", V66))
PARAMS += [
    ("almacen_ov_tardia_unidades", 500, "float", "Almacén",
     "Pedido grande de última hora: si una OV para hoy o mañana se registra (o se le agrega cantidad) después de "
     "«almacen_ov_tardia_hora» con más de estas unidades (o kg en granel), Almacén la valida antes de prepararla.",
     "PROPUESTO", V66),
    ("almacen_ov_tardia_hora", "09:00", "str", "Almacén",
     "Hora desde la que una OV para hoy o mañana se considera «de última hora» para la validación de Almacén.",
     "PROPUESTO", V66),
    ("almacen_ov_tardia_activa", True, "bool", "Almacén",
     "Pedir la validación de Almacén para los pedidos grandes de última hora.", "PROPUESTO", V66),
    ("sap_almacenes_equivalencia", {}, "dict", "Integración SAP",
     "Código de almacén del módulo → código en SAP, si no son iguales (traslados que se registran en SAP). Vacío: los "
     "mismos códigos. Lo completa Almacén con la clasificación que usa Producción.", "PENDIENTE", V66),
    ("sap_traslados_activo", True, "bool", "Integración SAP",
     "Registrar en SAP (transferencia de stock) los traslados recibidos en el módulo, en las bases con escritura permitida.",
     "DEFINIDO", V66),
]
ALERT_TYPES += [
    ("OV_VALIDAR_ALMACEN", "Pedido grande de última hora: validar antes de preparar", "Almacén", "Estados de pedidos", "ALTA",
     ["LIDER_ALMACEN", "ASIST_ALMACEN", "COORD_ALMACEN", "COORD_ALMACEN_MP"], "DEFINIDO", V66,
     "Comercial registró o aumentó a última hora una OV grande para hoy o mañana: el Líder, el Asistente o el Coordinador "
     "de Almacén la valida (o la observa) antes de prepararla.", False),
    ("REQUERIMIENTO_PRODUCCION", "Requerimiento de Almacén a Producción", "Producción", "Solicitudes", "MEDIA",
     ["JEFE_PRODUCCION", "JEFE_OPERACIONES"], "DEFINIDO", V66,
     "Almacén pide producir un producto (antes lo escribía en la pizarra).", False),
]
# ------------------------------------------------------------------ V67 (23-nov-2026)
V67 = "Marcha blanca del montacarguista (20-nov-2026)"
for _p in ("stock.ubicacion", "stock.cambiar_estado"):
    if any(x[0] == _p for x in PERMISSIONS) and not any(x[0] == _p for x in ROLE_PERMISSIONS.setdefault("MONTACARGUISTA", [])):
        ROLE_PERMISSIONS["MONTACARGUISTA"].append((_p, "DEFINIDO", f"{V67}: registra la ubicación del lote y lo observa si llega roto"))
for _r in ("AUX_ALMACEN", "LIDER_ALMACEN", "ASIST_ALMACEN"):
    if not any(x[0] == "stock.ubicacion" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("stock.ubicacion", "DEFINIDO", f"{V67}: registra en qué lugar queda cada lote"))
PARAMS += [
    ("inicio_por_rol", {"MONTACARGUISTA": "sup.moves"}, "dict", "General",
     "Pantalla de inicio por perfil (p. ej. el montacarguista entra directo a sus tareas de movimiento).", "DEFINIDO", V67),
]
# ------------------------------------------------------------------ V70 (24-nov-2026)
V70 = "Observaciones de Operaciones y Almacén (24-nov-2026)"
PARAMS += [
    ("semaforo_z", 1.65, "float", "Almacén",
     "Semáforo de inventarios: factor z del stock de seguridad (1,65 = 95 % de nivel de servicio). Stock de seguridad = "
     "z × desviación de la venta mensual × √(plazo ÷ 30).", "PROPUESTO", V70),
    ("semaforo_plazo_dias", 30, "int", "Almacén",
     "Semáforo de inventarios: plazo de reposición (días) de los productos sin categoría de reposición.", "PROPUESTO", V70),
]
PERMISSIONS += [
    ("almacen.indicadores", "Indicadores de pedidos y operación de Almacén (pedidos de hoy y mañana, atrasos, picking, "
     "movimientos, reempaques, OTIF)", "Almacén", "consulta"),
    ("lote.reglas_clientes", "Definir que un lote solo se despache a ciertos clientes o se bloquee para ciertos clientes",
     "Calidad", "edicion"),
]
for _r, _ps, _why in (
        ("LIDER_ALMACEN", ("almacen.indicadores", "indicadores.servicio", "desempeno.equipo", "dashboard.operaciones",
                           "reempaque.ver", "reempaque.solicitar", "reempaque.ejecutar", "informes.reempaque", "rotacion.ver"),
         "pidió más indicadores de pedidos y operación y todas las opciones de reempaque para el Líder Operativo"),
        ("ASIST_ALMACEN", ("almacen.indicadores", "indicadores.servicio", "desempeno.equipo", "dashboard.operaciones",
                           "reempaque.ver", "reempaque.solicitar", "reempaque.ejecutar", "informes.reempaque", "rotacion.ver"),
         "tiene lo del Líder Operativo"),
        ("SUPERV_ALMACEN", ("almacen.indicadores", "indicadores.servicio", "desempeno.equipo", "produccion.partes_ver",
                            "reempaque.ejecutar"),
         "ve los indicadores de Almacén y el monitoreo de producción en tiempo real"),
        ("COORD_ALMACEN", ("almacen.indicadores", "indicadores.servicio", "produccion.partes_ver"),
         "ve los indicadores de Almacén y el monitoreo de producción en tiempo real")):
    for _p in _ps:
        if any(x[0] == _p for x in PERMISSIONS) and not any(x[0] == _p for x in ROLE_PERMISSIONS.setdefault(_r, [])):
            ROLE_PERMISSIONS[_r].append((_p, "DEFINIDO", f"{V70}: {_why}"))
for _r in [r for r, ps in ROLE_PERMISSIONS.items() if any(x[0] == "calidad.liberar" for x in ps)]:
    if not any(x[0] == "lote.reglas_clientes" for x in ROLE_PERMISSIONS[_r]):
        ROLE_PERMISSIONS[_r].append(("lote.reglas_clientes", "DEFINIDO", f"{V70}: Calidad define a qué clientes va un lote"))
PARAMS += [
    ("carga_almacen_granel", "1524", "str", "Distribución",
     "Almacén al que le llega el aviso de unidad lista cuando la ruta lleva granel (GR) o materia prima (MP). Se reconoce "
     "por el código o el nombre del almacén.", "DEFINIDO", V70),
    ("carga_almacen_pt", "1560", "str", "Distribución",
     "Almacén al que le llega el aviso de unidad lista cuando la ruta lleva producto terminado.", "DEFINIDO", V70),
    ("carga_exigir_fotos", False, "bool", "Distribución",
     "Exigir las fotos del antes y del después de la carga para autorizar la salida.", "PROPUESTO", V70),
    ("vb_auxiliar_si_asignado", True, "bool", "Distribución",
     "El Auxiliar de Despacho firma la salida solo si la ruta lleva uno (si va sin auxiliar, no se le pide).", "DEFINIDO", V70),
    ("vb_calidad_opcional", True, "bool", "Distribución",
     "Calidad puede dar su visto bueno a la carga aunque no sea obligatorio (no bloquea la salida si no está en "
     "«vistos_buenos_salida»).", "DEFINIDO", V70),
]
ALERT_TYPES += [
    ("CARGA_UNIDAD_LISTA", "Unidad lista para cargar", "Almacén", "Distribución", "ALTA", [], "DEFINIDO", V70,
     "El chofer avisa que la unidad está limpia y dentro del almacén: le llega al personal del almacén que corresponde "
     "(granel y MP al 1524, producto terminado al 1560).", False),
    ("CARGA_INICIADA", "Almacén inició el traslado y la carga", "Distribución", "Distribución", "MEDIA",
     ["JEFE_LOGISTICA", "COORD_LOGISTICA"], "DEFINIDO", V70,
     "Almacén responde al aviso del chofer e indica a quién asignó el traslado y la carga.", False),
]
PERMISSIONS += [
    ("ov.aprobar_fuera_horario", "Aprobar o desestimar una OV ingresada fuera del horario (después de la hora de corte)",
     "Operaciones", "aprobacion"),
]
for _r in ("JEFE_OPERACIONES",):
    if not any(x[0] == "ov.aprobar_fuera_horario" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("ov.aprobar_fuera_horario", "DEFINIDO",
                                     f"{V70}: si Comercial ingresa una OV fuera de horario la aprueba el Jefe de Operaciones; "
                                     "si la desestima, se puede elevar a Gerencia General"))
ALERT_TYPES += [
    ("OV_FUERA_HORARIO", "OV fuera de horario por aprobar", "Operaciones", "Estados de pedidos", "ALTA",
     ["JEFE_OPERACIONES"], "DEFINIDO", V70,
     "Comercial ingresó una OV después de la hora de corte y pide su aprobación al Jefe de Operaciones.", False),
    ("OV_FUERA_HORARIO_GG", "OV fuera de horario elevada a Gerencia General", "Gerencia", "Estados de pedidos", "ALTA",
     ["GERENCIA_GENERAL"], "DEFINIDO", V70,
     "El Jefe de Operaciones desestimó una OV fuera de horario y Comercial la elevó a Gerencia General.", False),
    ("OV_FUERA_HORARIO_RESPUESTA", "Respuesta a la OV fuera de horario", "Comercial", "Estados de pedidos", "MEDIA",
     [], "DEFINIDO", V70, "El Jefe de Operaciones o Gerencia General decidió sobre la OV fuera de horario.", False),
]
# V70: Calidad pasa a ser opcional en la salida (puede firmar, no bloquea) y el Auxiliar de Despacho firma solo si la
# ruta lleva uno («vb_auxiliar_si_asignado»).
PARAMS_CAMBIO.append(("vistos_buenos_salida", ["SEGURIDAD", "CHOFER", "CALIDAD", "AUX_DESPACHO", "LIDER_ALMACEN"],
                      ["SEGURIDAD", "CHOFER", "AUX_DESPACHO", "LIDER_ALMACEN"],
                      f"{V70}: antes de salir firman Seguridad, el chofer y el Auxiliar de Despacho (si va uno); Calidad, "
                      "opcional"))
PARAMS = [(k, (["SEGURIDAD", "CHOFER", "AUX_DESPACHO", "LIDER_ALMACEN"] if k == "vistos_buenos_salida" else v), *rest)
          for k, v, *rest in PARAMS]
# V70: novedades de la carga y de la recepción en el cliente, por SKU
for _c, _n, _g in (("CARGA_FALTANTE", "Faltante al validar la carga", "LOGISTICA"),
                   ("CARGA_SOBRANTE", "Sobrante al validar la carga", "LOGISTICA"),
                   ("FALTANTE_ENTREGA", "Faltante en la entrega al cliente", "LOGISTICA"),
                   ("PRODUCTO_OBSERVADO", "Producto observado por el cliente (mal estado)", "CALIDAD")):
    if not any(x[0] == _c for x in INCIDENT_SUBTYPES):
        INCIDENT_SUBTYPES.append((_c, _n, _g))
        INCIDENT_TYPES.append((_c, _n))
        INCIDENT_GROUP[_c] = _g
# ------------------------------------------------------------------ V72 (24-nov-2026)
V72 = "Observaciones de Operaciones (24-nov-2026, reempaque, gerencias y planeamiento)"
# Reempaque: lo solicitan líderes, supervisores, jefes y coordinadores. Calidad no lo solicita: lo evalúa (IF §9.1).
for _r in ("JEFE_LOGISTICA", "JEFE_OPERACIONES", "JEFE_PRODUCCION", "JEFE_VENTAS", "COORD_DISTRIBUCION", "COORD_VENTAS"):
    for _p in ("reempaque.ver", "reempaque.solicitar"):
        if not any(x[0] == _p for x in ROLE_PERMISSIONS.setdefault(_r, [])):
            ROLE_PERMISSIONS[_r].append((_p, "DEFINIDO", f"{V72}: el reempaque lo pueden solicitar líderes, supervisores, jefes "
                                                         "y coordinadores"))
# Gerencias: ven todo (solo consulta) y aprueban solo lo que les corresponde por su perfil
for _r in ("GERENTE_COMERCIAL", "GERENTE_ADMIN_FINANZAS"):
    if not any(x[0] == "vista.total" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("vista.total", "DEFINIDO", f"{V72}: la gerencia ve todas las pantallas (solo consulta) y "
                                                                "aprueba solo lo que le corresponde"))
PARAMS += [
    ("plan_almacen_anticipacion_dias", 1, "int", "Producción",
     "Con cuántos días de anticipación Almacén entrega a Producción los materiales del plan (1 = el día anterior).",
     "PROPUESTO", V72),
    ("plan_almacen_horizonte_dias", 7, "int", "Producción",
     "Días hacia adelante que se revisan del plan (materiales para Almacén y revisión del plan).", "PROPUESTO", V72),
    ("plan_capacidad_minima_pct", 80, "float", "Producción",
     "Se avisa a Producción si programa una línea por debajo de este % de su capacidad.", "DEFINIDO", V72),
]
ALERT_TYPES += [
    ("PLAN_MATERIALES_ALMACEN", "Materiales para Producción según el plan", "Almacén", "Producción", "MEDIA",
     ["COORD_ALMACEN_MP", "SUPERV_ALMACEN", "LIDER_ALMACEN", "ASIST_ALMACEN", "COORD_ALMACEN"], "DEFINIDO", V72,
     "Producción cargó o cambió su planeamiento: qué materiales entregar y cuándo.", False),
    ("PLAN_REVISION", "Revisar el plan de producción", "Producción", "Capacidad", "MEDIA",
     ["JEFE_PRODUCCION", "ASIST_PRODUCCION"], "DEFINIDO", V72,
     "El plan está por debajo de la capacidad, no incluye algo que se debe entregar o necesita horario extendido.", False),
]
PERMISSIONS += [
    ("produccion.materiales_plan", "Ver los materiales que pide el plan de producción (qué entregar y cuándo)", "Almacén",
     "consulta"),
]
for _r in ("COORD_ALMACEN_MP", "COORD_ALMACEN", "SUPERV_ALMACEN", "LIDER_ALMACEN", "ASIST_ALMACEN", "AUX_ALMACEN",
           "JEFE_PRODUCCION", "ASIST_PRODUCCION", "JEFE_OPERACIONES", "JEFE_LOGISTICA", "COORD_LOGISTICA"):
    if not any(x[0] == "produccion.materiales_plan" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("produccion.materiales_plan", "DEFINIDO",
                                     f"{V72}: Almacén ve qué debe entregar a Producción según el plan"))
# V72: aprobar la pre-solicitud automática de reempaque (Q12) queda en quienes la aprobaban, aunque ahora más perfiles
# puedan solicitar
PERMISSIONS += [
    ("reempaque.presolicitud", "Aprobar o desestimar la pre-solicitud automática de reempaque y enviarla a Calidad (Q12)",
     "Almacén", "aprobacion"),
]
for _r in ("COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN", "COORD_LOGISTICA", "GERENCIA_GENERAL", "GERENTE_GENERAL_ADJUNTO"):
    if not any(x[0] == "reempaque.presolicitud" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("reempaque.presolicitud", "DEFINIDO", f"{V72}: Q12, la pre-solicitud la aprueba el "
                                                                           "Supervisor o el Coordinador de Almacén"))
# ------------------------------------------------------------------ V73 (24-nov-2026)
V73 = "Capacitación de choferes (24-nov-2026)"
for _c, _n, _g in (("CARGA_MAL_PALETIZADA", "Mercadería mal paletizada al validar la carga", "LOGISTICA"),
                   ("IMPEDIMENTO_INGRESO", "El cliente no permite el ingreso de la unidad", "CLIENTE")):
    if not any(x[0] == _c for x in INCIDENT_SUBTYPES):
        INCIDENT_SUBTYPES.append((_c, _n, _g))
        INCIDENT_TYPES.append((_c, _n))
        INCIDENT_GROUP[_c] = _g
ALERT_TYPES += [
    ("CHOFER_IMPEDIMENTO_INGRESO", "El cliente no deja ingresar a la unidad", "Comercial", "Distribución", "ALTA",
     ["COORD_VENTAS", "JEFE_VENTAS", "COORD_DISTRIBUCION", "ASIST_DISTRIBUCION"], "DEFINIDO", V73,
     "El chofer avisa que no le permiten el ingreso: Comercial habilita el acceso con el cliente.", False),
    ("FLOTA_PEAJE_COMBUSTIBLE", "Deuda de peaje o tarjeta de combustible sin saldo", "Finanzas", "Distribución", "ALTA",
     ["COORD_FINANZAS", "JEFE_ADMIN_FINANZAS", "COORD_DISTRIBUCION", "JEFE_OPERACIONES"], "DEFINIDO", V73,
     "El chofer reporta deuda de peajes o la tarjeta de combustible sin saldo, para resolverlo rápido.", False),
    ("RUTA_GASTO", "Gasto en la ruta (parqueo y otros)", "Distribución", "Distribución", "BAJA",
     ["COORD_DISTRIBUCION", "COORD_FINANZAS"], "DEFINIDO", V73,
     "El chofer registra un gasto de la ruta (por ejemplo, parqueo sin comprobante) para su reembolso.", False),
    ("OV_CANCELACION_TARDIA", "OV cancelada con menos de 24 h para el despacho", "Operaciones", "Estados de pedidos", "ALTA",
     ["JEFE_OPERACIONES", "COORD_DISTRIBUCION", "JEFE_VENTAS"], "DEFINIDO", V73,
     "Comercial debe avisar con 24 h de anticipación; una cancelación tardía afecta la ruta y la mano de obra.", False),
]
PARAMS += [
    ("ov_cancelacion_anticipacion_horas", 24, "int", "Comercial",
     "Horas mínimas antes del despacho para cancelar una OV sin aviso de cancelación tardía.", "DEFINIDO", V73),
]
# Checklist vehicular: luces diurnas (camionetas) y cantidad de conos
_i = next((i for i, x in enumerate(CHECKLIST_VEHICULAR) if x[0] == "LUZ_FRENO"), len(CHECKLIST_VEHICULAR) - 1)
if not any(x[0] == "LUZ_DIURNAS" for x in CHECKLIST_VEHICULAR):
    CHECKLIST_VEHICULAR.insert(_i + 1, ("LUZ_DIURNAS", "Sistema de luces", "Luces diurnas (camionetas)", False))

# ---------------------------------------------------------------------------------------------------------------
# V74 (25-nov-2026): pedidos de Calidad
# ---------------------------------------------------------------------------------------------------------------
V74 = "Pedidos de Calidad (25-nov-2026)"
_CAL3 = ["JEFE_CALIDAD", "SUPERV_CALIDAD", "ASIST_CALIDAD"]
for _code, _n, _m, _t, _roles in [
        ("calidad.especificaciones", "Subir o actualizar las especificaciones y fichas técnicas por producto (PDF o Excel)",
         "Calidad", "edicion", ["JEFE_CALIDAD", "SUPERV_CALIDAD"]),
        ("saneamiento.validar", "Validar el registro de fumigación de las unidades (conforme / no conforme)", "Calidad",
         "aprobacion", ["JEFE_CALIDAD", "SUPERV_CALIDAD"]),
]:
    PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles:
        if _r in ROLE_PERMISSIONS and not any(p[0] == _code for p in ROLE_PERMISSIONS[_r]):
            ROLE_PERMISSIONS[_r].append((_code, "DEFINIDO", V74))
ALERT_TYPES += [
    ("FUMIGACION_ESPACIO", "Fumigación: confirmar si hay espacio", "Almacén", "Fumigación", "ALTA", _ALM_ING, "DEFINIDO", V74,
     "Calidad decidió fumigar: Almacén confirma el espacio; sin espacio la solicitud queda pendiente.", False),
    ("FUMIGACION_PROGRAMAR", "Fumigación: espacio confirmado, programar", "Calidad", "Fumigación", "ALTA", _CAL_JS, "DEFINIDO",
     V74, "Almacén confirmó el espacio: Calidad programa (de preferencia martes, jueves o sábado).", False),
    ("COMPRA_INFORME_CALIDAD", "Compra nacional: informe de recepción de Calidad", "Compras", "Seguimiento", "MEDIA",
     ["COMPRAS", "JEFE_LOGISTICA", "COORD_LOGISTICA"], "DEFINIDO", V74,
     "Calidad subió el informe de recepción de la compra.", False),
    ("CALIDAD_CONTROL_PROCESO", "Control de Calidad no conforme en el proceso", "Producción", "Calidad", "ALTA",
     ["JEFE_PRODUCCION", "ASIST_PRODUCCION", "JEFE_CALIDAD", "SUPERV_CALIDAD"], "DEFINIDO", V74,
     "Calidad registró un control no conforme en un parte en curso.", False),
    ("CARGA_OBS_CALIDAD", "Carga con observación de calidad del producto", "Calidad", "Distribución", "ALTA",
     _CAL3 + ["COORD_DISTRIBUCION"], "DEFINIDO", V74,
     "Al validar la carga se observó la calidad del producto: la unidad sale solo con la aprobación de Calidad.", False),
]
PARAMS += [
    ("fumigacion_dias_preferidos", [1, 3, 5], "list", "Calidad",
     "Días preferidos para fumigar (0 = lunes … 6 = domingo): martes, jueves y sábado. Otro día pide el motivo.",
     "DEFINIDO", V74),
    ("calidad_parametros_proceso", ["Humedad (%) – PCC1", "Peso (control de pesos REG-CAL-003)", "Rotulado", "Sellado"],
     "list", "Calidad", "Parámetros sugeridos al registrar un control de Calidad en el proceso (se puede escribir otro).",
     "PROPUESTO", f"{V74}; formatos REG-HACCP-CAL-002 (PCC1) y REG-CAL-003"),
]

# V75 (25-nov-2026): Gerencia General — sugerencias de productividad por área
PARAMS += [
    ("sugerencias_productividad_umbral_pct", 70, "int", "Gerencia",
     "Sugerencias de productividad: se señala lo que rinde por debajo de este % de la mediana de su grupo (producto en su "
     "línea, picking en su almacén, espera por cliente).", "PROPUESTO", "Pedido de Gerencia General (25-nov-2026)"),
]

# V76 (26-nov-2026): los Asistentes de Producción solicitan movimientos punto a punto (supervisan a su personal y su
# material); se deja sin efecto, solo para ellos, el retiro de V7.
V76 = "Producción, Calidad y experiencia de uso (26-nov-2026)"
PERMISOS_RETIRADOS[:] = [x for x in PERMISOS_RETIRADOS if not (x[0] == "ASIST_PRODUCCION" and x[1] == "movimiento.solicitar")]
if not any(p[0] == "movimiento.solicitar" for p in ROLE_PERMISSIONS["ASIST_PRODUCCION"]):
    ROLE_PERMISSIONS["ASIST_PRODUCCION"].append(("movimiento.solicitar", "DEFINIDO", V76))
# V76: el aviso de materiales del plan llega a todo Almacén y a la Jefatura de Operaciones
_ag = ["COORD_ALMACEN_MP", "SUPERV_ALMACEN", "LIDER_ALMACEN", "ASIST_ALMACEN", "COORD_ALMACEN", "JEFE_LOGISTICA", "JEFE_OPERACIONES"]
ALERT_TYPES[:] = [(x[0], x[1], x[2], x[3], x[4], _ag if x[0] == "PLAN_MATERIALES_ALMACEN" else x[5], *x[6:]) for x in ALERT_TYPES]
ALERTAS_ROLES_CAMBIO.append(("PLAN_MATERIALES_ALMACEN", [], ["JEFE_LOGISTICA", "JEFE_OPERACIONES"]))
PARAMS += [
    ("sap_escritura_liquidacion", False, "bool", "Integración SAP",
     "Enviar a SAP (recibo de producción contra la OF) las liquidaciones registradas en el módulo. Apagado: se prueba "
     "primero en la base de pruebas; además la base debe estar en «sap_escritura_empresas».", "PROPUESTO", V76),
]
# V76: referencias de los certificados por grano, tal como figuran en el «Formato de control de calidad – granos 2023»
# (pie de referencias). Se agregan solo las que falten: lo que Calidad ya configuró se respeta. Calidad debe verificar
# dos números que en el formato parecen tener erratas: arveja «NTP. 2050.025:2014» y trigo «NTP 205.2009.2014».
_REFS_GRANOS = {
    "LENTEJA": "NTP 205.022:2014. LEGUMINOSAS. Lenteja. Requisitos",
    "PALLAR": "NTP 205.019:2015. LEGUMINOSAS. Pallar. Requisitos",
    "ARVEJA": "NTP 2050.025:2014. LEGUMINOSAS. Arveja verde partida. Requisitos",
    "GARBANZO": "NTP 205.023:2014. LEGUMINOSAS. Garbanzo. Requisitos",
    "FRIJOL": "NTP 205.015:2015 / COR 1:2016. LEGUMINOSAS. Frijol. Requisitos",
    "MAIZ": "NTP 205.051:2009. CEREALES Y LEGUMINOSAS. Maíz. Requisitos",
    "MAIZ MOTE": "NTP 205.084:2020. MAÍZ AMILÁCEO. Maíz mote. Requisitos",
    "TRIGO": "NTP 205.2009.2014. TRIGO. Trigo en grano. Requisitos",
    "TRIGO MOTE": "NTP 205.035:2016. TRIGO. Trigo mote. Requisitos",
    "CEBADA": "NTP 205.052:2016. CEBADA. Cebada perlada o morón de cebada. Requisitos",
    "PAPA SECA": "NTP 011.802:2017. PAPA Y SUS DERIVADOS. Papa seca. Requisitos",
    "QUINUA": "NTP 205.062:2014. GRANOS ANDINOS. Quinua. Requisitos",
    "KIWICHA": "NTP 205.054:2020. GRANOS ANDINOS. Kiwicha. Requisitos",
}
PARAMS[:] = [(k, (dict(v, **{a: b for a, b in _REFS_GRANOS.items() if a not in v}) if k == "referencias_ntp" else v), *r)
             for k, v, *r in PARAMS]
PARAMS_AGREGAR = list(globals().get("PARAMS_AGREGAR", [])) + [("referencias_ntp", _REFS_GRANOS, V76)]
PARAMS += [
    ("tipo_certificado_por_palabra", {"HARINA": "HA"}, "dict", "Certificados",
     "Tipo de certificado según una palabra de la descripción del producto (se evalúa antes que la marca): las harinas "
     "usan el formato de los modelos CA0995 / CA0996.", "DEFINIDO", f"{V76}; certificados N°CP2026-CA0995 y CA0996"),
]
PARAMS[:] = [(k, (dict(v, HA=15) if k == "humedad_maxima_por_tipo" and "HA" not in v else v), *r) for k, v, *r in PARAMS]
PARAMS_AGREGAR.append(("humedad_maxima_por_tipo", {"HA": 15}, V76))

# --- V79 (28-nov-2026): panel diario de Seguridad ---
V79 = "Seguridad, Mi ruta y documentos (28-nov-2026)"
ALERT_TYPES += [
    ("CHECKLIST_CONTRASTE", "Seguridad encontró diferencias con el checklist del chofer", "Distribución", "Vehículos",
     "ALTA", ["COORD_DISTRIBUCION", "ASIST_DISTRIBUCION", "JEFE_LOGISTICA", "SEGURIDAD"], "DEFINIDO",
     f"{V79}: segundo contraste del checklist vehicular",
     "Seguridad marca un ítem distinto de lo que marcó el chofer o un punto no negociable en mal estado.", True),
    ("SEGURIDAD_INCIDENTE", "Incidente de Seguridad en una unidad programada o un traslado", "Distribución", "Rutas",
     "ALTA", ["COORD_DISTRIBUCION", "ASIST_DISTRIBUCION", "COORD_ALMACEN", "COORD_ALMACEN_MP", "JEFE_LOGISTICA",
              "COORD_LOGISTICA"], "DEFINIDO", f"{V79}: Seguridad valida cantidad, estado, vehículo e incidente con foto",
     "Seguridad registra una unidad o un traslado no conforme.", True),
]
# Seguridad recibe con anticipación las llegadas y las salidas que debe validar
_V79_AVISO_SEG = ["COMPRA_RECEPCION_PROGRAMAR", "IMPORT_LLEGADA", "TRASLADO_LLEGADA", "DIST_PROGRAMACION"]
ALERT_TYPES[:] = [(x[0], x[1], x[2], x[3], x[4], (list(x[5]) + ["SEGURIDAD"]) if x[0] in _V79_AVISO_SEG
                   and "SEGURIDAD" not in x[5] else x[5], *x[6:]) for x in ALERT_TYPES]
ALERTAS_ROLES_CAMBIO += [(c, [], ["SEGURIDAD"]) for c in _V79_AVISO_SEG]
# V78 (27-nov-2026): en Asistencia, cada jefatura ve también a su personal que tiene usuario en el sistema (p. ej. el Jefe de
# Mantenimiento: técnicos de mantenimiento y personal de limpieza), sin tener que darlo de alta a mano como colaborador
V78 = "Mensaje del usuario del 27-nov-2026 (V78)"
PARAMS += [
    ("asistencia_roles_por_area", {"Mantenimiento": ["TECNICO_MANTENIMIENTO", "PERSONAL_LIMPIEZA"]}, "dict", "Turnos",
     "Perfiles cuyos usuarios aparecen solos en la Asistencia de esa área (se registran como colaboradores del área, "
     "ligados a su usuario; si el usuario se desactiva, deja de figurar).", "DEFINIDO",
     f"{V78}: el Jefe de Mantenimiento debe ver a los técnicos de mantenimiento y al personal de limpieza"),
]

# --- V81 (29-nov-2026): importaciones (costos), precios de mercado de compras nacionales, conteo/ajuste, ubicaciones ---
V81 = "Mensaje del usuario del 29-nov-2026 (V81)"
for _code, _n, _m, _t, _roles in [
        ("importaciones.costos", "Registrar el control de costos de importación (cotización, contrato, ingreso a SAP)",
         "Importaciones", "edicion", ["IMPORTACIONES", "ASIST_IMPORTACIONES"]),
        ("compras.precios_mercado", "Registrar visitas y precios de mercado de compras nacionales", "Compras", "edicion",
         ["COMPRAS"]),
]:
    if not any(p[0] == _code for p in PERMISSIONS):
        PERMISSIONS.append((_code, _n, _m, _t))
    for _r in _roles:
        if not any(p[0] == _code for p in ROLE_PERMISSIONS.setdefault(_r, [])):
            ROLE_PERMISSIONS[_r].append((_code, "DEFINIDO", f"{V81}: lo registra {_r.replace('_', ' ').lower()}"))
# ubicaciones del lote: todo Almacén, Jefatura y Coordinación de Logística y Jefatura de Operaciones
for _r in ("COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN", "LIDER_ALMACEN", "AUX_ALMACEN", "ASIST_ALMACEN",
           "MONTACARGUISTA", "JEFE_LOGISTICA", "COORD_LOGISTICA", "JEFE_OPERACIONES"):
    if not any(x[0] == "stock.ubicacion" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("stock.ubicacion", "DEFINIDO", f"{V81}: registra las ubicaciones del lote (rack y cantidad)"))
PARAMS += [
    ("importaciones_gastos_pct", 6.0, "float", "Importaciones",
     "Porcentaje que se suma al costo FT para el costo «puesto en planta» (el formato CONTROL DE IMPORTACIONES usa 6 %). "
     "Cada registro puede tener su propio porcentaje.", "DEFINIDO", f"{V81}; formato CONTROL DE IMPORTACIONES (celda de gastos 0,06)"),
    ("precio_mercado_semana", "PROMEDIO", "str", "Compras",
     "Si en una semana hay varias visitas con precio del mismo artículo, el reporte muestra el PROMEDIO o el ÚLTIMO "
     "precio registrado.", "PROPUESTO", f"{V81}: el formato tiene un solo precio por semana"),
]

# --- V82 (29-nov-2026): desembalaje de PT para volver a proceso ---
V82 = "Mensaje del usuario del 29-nov-2026 (V82)"
_DES_REG = ["COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN", "LIDER_ALMACEN", "ASIST_ALMACEN", "JEFE_LOGISTICA",
            "COORD_LOGISTICA", "JEFE_OPERACIONES", "JEFE_PRODUCCION", "JEFE_CALIDAD", "SUPERV_CALIDAD"]
_DES_EJE = ["ASIST_ALMACEN", "ASIST_PRODUCCION", "JEFE_PRODUCCION", "LIDER_ALMACEN", "SUPERV_ALMACEN"]
for _code, _n, _t, _roles in [
        ("desembalaje.registrar", "Registrar desembalajes de producto terminado (lotes que vuelven a proceso)", "edicion", _DES_REG),
        ("desembalaje.ejecutar", "Registrar el desembalaje hecho (kg recuperados, merma y lote resultante)", "edicion", _DES_EJE)]:
    if not any(p[0] == _code for p in PERMISSIONS):
        PERMISSIONS.append((_code, _n, "Almacén", _t))
    for _r in _roles:
        if not any(p[0] == _code for p in ROLE_PERMISSIONS.setdefault(_r, [])):
            ROLE_PERMISSIONS[_r].append((_code, "DEFINIDO", f"{V82}: como en el reempaque (solicita / ejecuta)"))
ALERT_TYPES += [
    ("DESEMBALAJE_CALIDAD", "Desembalaje de PT por decidir (¿vuelve a proceso?)", "Calidad", "Reempaque", "MEDIA",
     ["JEFE_CALIDAD", "SUPERV_CALIDAD"], "DEFINIDO", f"{V82}", "Almacén registra un desembalaje de producto terminado.", True),
    ("DESEMBALAJE_EJECUTAR", "Desembalaje de PT por ejecutar", "Producción", "Reempaque", "MEDIA",
     ["JEFE_PRODUCCION", "ASIST_PRODUCCION", "SUPERV_ALMACEN", "LIDER_ALMACEN"], "DEFINIDO", f"{V82}",
     "Calidad aprueba que el PT desembalado vuelva a proceso.", True),
]
PARAMS += [
    ("desembalaje_requiere_calidad", True, "bool", "Almacén",
     "El desembalaje de PT pasa por Calidad antes de ejecutarse (como el reempaque). Apagado: se ejecuta directo.",
     "PROPUESTO", V82),
]

# --- V83 (30-nov-2026): decisiones del usuario sobre los pendientes del manual ---
V83 = "Decisiones del usuario del 30-nov-2026 (V83)"
ALERT_TYPES += [
    ("COSTO_VARIACION", "Variación de costo que puede impactar el costo de la empresa", "Finanzas", "Costos", "ALTA",
     ["COSTOS_PRESUPUESTOS"], "DEFINIDO", f"{V83}: alertar a Costos y Presupuestos ante variaciones de costo",
     "El precio de mercado de un artículo o el costo de importación de un SKU varía en el umbral o más frente al anterior.",
     True),
]
PARAMS += [
    ("variacion_costo_alerta_pct", 5.0, "float", "Costos",
     "Variación (en %) del precio de mercado o del costo de importación frente al registro anterior desde la que se "
     "avisa a Costos y Presupuestos.", "PROPUESTO", V83),
]
# OTIF a la salida, precio de la semana = promedio, revisión de Calidad antes de desembalar: decisiones confirmadas;
# envío de liquidaciones a SAP: activado (escribe solo en las bases listadas en «sap_escritura_empresas»)
_V83_DEF = {"otif_definicion": "SALIDA", "precio_mercado_semana": "PROMEDIO", "desembalaje_requiere_calidad": True,
            "sap_escritura_liquidacion": True}
PARAMS[:] = [(k, _V83_DEF.get(k, v), t, g, d, ("DEFINIDO" if k in _V83_DEF else e), (f"{f}; {V83}" if k in _V83_DEF else f))
             for k, v, t, g, d, e, f in PARAMS]
PARAMS_CAMBIO.append(("sap_escritura_liquidacion", False, True, f"{V83}: el usuario autoriza activar el envío de liquidaciones"))

# --- V84 (30-nov-2026): entregas de Almacén a Producción según el plan y su traslado en SAP ---
V84 = "Mensaje del usuario del 30-nov-2026 (V84)"
PERMISSIONS += [
    ("produccion.materiales_entregar", "Registrar lo que Almacén entrega a Producción según el plan (y su traslado en SAP)",
     "Almacén", "edicion"),
]
for _r in ("COORD_ALMACEN_MP", "COORD_ALMACEN", "SUPERV_ALMACEN", "LIDER_ALMACEN", "ASIST_ALMACEN", "AUX_ALMACEN",
           "JEFE_LOGISTICA", "COORD_LOGISTICA", "JEFE_OPERACIONES"):
    if not any(x[0] == "produccion.materiales_entregar" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("produccion.materiales_entregar", "DEFINIDO",
                                     f"{V84}: Almacén registra lo que va entregando a Producción"))

# --- V85 (30-nov-2026): observaciones de la capacitación con las gerencias ---
V85 = "Observaciones de la capacitación con gerencias (V85, 30-nov-2026)"
# 1. Confidencialidad de la información en el aviso que se acepta al ingresar
_AVISO_V85 = _AVISO_BORRADOR.replace(
    "Al aceptar, declara haber leído este aviso",
    "6. Confidencialidad de la información. La información que ve y registra en el módulo (clientes, precios, costos, "
    "volúmenes, inventarios, proveedores, documentos, fotografías, indicadores y datos de otras personas) es "
    "confidencial y de propiedad de Corporación Productiva. Solo puede usarla para las funciones de su puesto y según "
    "su perfil. No debe copiarla, descargarla, fotografiarla, reenviarla ni compartirla con terceros, ni con personal "
    "de la empresa que no la necesite para su trabajo, salvo autorización expresa. Esta obligación continúa después "
    "de terminar su relación con la empresa. El uso indebido puede dar lugar a las medidas disciplinarias y legales que "
    "correspondan.\n\n"
    "Al aceptar, declara haber leído este aviso").replace(
    " y asume la responsabilidad por el uso de su usuario y contraseña.",
    ", asume la responsabilidad por el uso de su usuario y contraseña y se compromete a guardar la confidencialidad "
    "de la información.")
PARAMS_CAMBIO += [
    ("aviso_datos_version", "1.0-borrador", "1.1-borrador", f"{V85}: se agrega la confidencialidad de la información"),
    ("aviso_datos_texto", _AVISO_BORRADOR, _AVISO_V85, f"{V85}: se agrega la confidencialidad de la información"),
]
PARAMS[:] = [(k, {"aviso_datos_version": "1.1-borrador", "aviso_datos_texto": _AVISO_V85}.get(k, v), *r) for k, v, *r in PARAMS]

# 2. El chat del módulo es operativo: el personal administrativo se comunica por Teams
CHAT_AREAS_ADMINISTRATIVAS = ["Gerencia", "Comercial", "Compras", "Importaciones", "Finanzas", "Facturación",
                              "Gestión Humana"]
_CHAT_SIN = [r[0] for r in ROLES if r[2] in CHAT_AREAS_ADMINISTRATIVAS] + ["GERENCIA_OPERACIONES"]
for _r in _CHAT_SIN:
    if _r in ROLE_PERMISSIONS:
        ROLE_PERMISSIONS[_r] = [p for p in ROLE_PERMISSIONS[_r] if p[0] != "chat.usar"]
    PERMISOS_RETIRADOS.append((_r, "chat.usar", f"{V85}: lo administrativo se comunica por Teams; el chat es operativo"))

# 3. Gerencia de Administración y Finanzas: misma vista de informes y bandeja que las gerencias
for _p in ("desempeno.personas", "informes.reempaque", "observaciones.gestionar"):
    if not any(x[0] == _p for x in ROLE_PERMISSIONS.setdefault(GAF, [])):
        ROLE_PERMISSIONS[GAF].append((_p, "DEFINIDO", f"{V85}: acceso de la Gerencia de Administración y Finanzas"))
_PAC_ANT = ["GERENCIA_GENERAL", GGA]
PARAMS_CAMBIO.append(("perfiles_alertas_consolidadas", _PAC_ANT, _PAC_ANT + [GAF], f"{V85}: bandeja de gerencia para GAF"))
PARAMS[:] = [(k, (_PAC_ANT + [GAF] if k == "perfiles_alertas_consolidadas" else v), *r) for k, v, *r in PARAMS]
PARAMS += [
    ("ov_estiba_obligatoria", True, "bool", "Comercial",
     "Al registrar la OV se debe indicar si la entrega requiere estiba (Sí o No); no se toma por defecto.", "DEFINIDO",
     f"{V85}: «como estiba o no estiba debe colocarlo como obligatorio»"),
]

# 4. Aprobaciones de la Gerencia de Administración y Finanzas: créditos, OV con precio bajo el costo y notas de crédito
for _code, _n in [("ov.aprobar_bajo_costo", "Aprobar o desaprobar una OV con precio por debajo del costo"),
                  ("credito.aprobar", "Aprobar la condición de pago a crédito de un cliente"),
                  ("nc.aprobar", "Aprobar o desaprobar la nota de crédito que solicita Comercial")]:
    if not any(p[0] == _code for p in PERMISSIONS):
        PERMISSIONS.append((_code, _n, "Finanzas", "aprobacion"))
    if not any(p[0] == _code for p in ROLE_PERMISSIONS.setdefault(GAF, [])):
        ROLE_PERMISSIONS[GAF].append((_code, "DEFINIDO", f"{V85}: «créditos, órdenes debajo de costo y nota de crédito: "
                                                         "esto aprueba la Gerencia de Administración y Finanzas»"))
ALERT_TYPES += [
    ("NOTA_CREDITO_POR_APROBAR", "Nota de crédito por aprobar", "Finanzas", "Notas de crédito", "ALTA", [GAF], "DEFINIDO",
     V85, "Comercial solicita una nota de crédito: la aprueba la Gerencia de Administración y Finanzas antes de que "
     "Facturación la emita.", True),
    ("NOTA_CREDITO_RESUELTA", "Nota de crédito no aprobada", "Comercial", "Notas de crédito", "MEDIA",
     ["JEFE_VENTAS", "COORD_VENTAS"], "DEFINIDO", V85, "La Gerencia de Administración y Finanzas no aprueba la nota de "
     "crédito (con motivo).", False),
]
ALERTAS_ROLES_CAMBIO.append(("OV_PRECIO_BAJO_COSTO", [], [GAF]))
ALERTAS_ROLES_CAMBIO.append(("CONDICION_PAGO_SOLICITADA", [], [GAF]))
ALERT_TYPES[:] = [(x[0], x[1], x[2], x[3], x[4], (list(x[5]) + [GAF] if x[0] in ("OV_PRECIO_BAJO_COSTO", "CONDICION_PAGO_SOLICITADA")
                                                   and GAF not in x[5] else x[5]), *x[6:]) for x in ALERT_TYPES]
PARAMS += [
    ("aprobacion_gerencia_finanzas", ["BAJO_COSTO", "CREDITO", "NOTA_CREDITO"], "list", "Finanzas",
     "Qué aprueba la Gerencia de Administración y Finanzas: BAJO_COSTO (OV con precio bajo el costo), CREDITO "
     "(condición de pago a crédito) y NOTA_CREDITO (antes de que Facturación la emita).", "DEFINIDO", V85),
]
PARAMS += [
    ("ruta_tolerancia_llegada_min", 15, "int", "Distribución",
     "Minutos de tolerancia: llegar al cliente (o salir del almacén) después de la hora de la cita (o la programada) por "
     "más de estos minutos cuenta como llegada tarde en el informe de incidencias de la ruta.", "PROPUESTO", V85),
]

# 5. Auditoría de reportes (código único) y monitoreo de la sincronización con SAP
for _code, _n in [("auditoria.reportes", "Auditoría de reportes: buscar el código único de un informe y verificar el archivo"),
                  ("sap.monitoreo", "Monitoreo de la sincronización con SAP (lo que no se leyó o no se envió)")]:
    if not any(p[0] == _code for p in PERMISSIONS):
        PERMISSIONS.append((_code, _n, "Configuración", "consulta"))
    for _r in ("SISTEMAS", "GERENCIA_GENERAL", GGA, GAF):
        if not any(p[0] == _code for p in ROLE_PERMISSIONS.setdefault(_r, [])):
            ROLE_PERMISSIONS[_r].append((_code, "DEFINIDO", f"{V85}: auditoría de sistemas (Sistemas y gerencias)"))
PARAMS += [
    ("sap_monitor_horas_lectura", 24, "int", "Integración SAP",
     "Horas sin leer un tipo de dato de SAP a partir de las cuales el monitoreo lo marca como atrasado.", "PROPUESTO", V85),
]

# --- V86 (30-nov-2026): capacitaciones de Costos y Presupuestos y de Distribución; observaciones del usuario ---
V86 = "Observaciones del usuario y capacitaciones del 30-nov-2026 (V86)"
PARAMS += [
    ("sap_campos_comentario", [], "list", "Integración SAP",
     "Campos definidos por el usuario en SAP (por ejemplo U_SUSTENTO) que se leen junto al comentario de las facturas, "
     "notas de crédito y órdenes de fabricación. Se escriben con su nombre exacto de SAP; vacío: solo el comentario "
     "estándar (Comments).", "PROPUESTO", f"{V86}: el sustento de la NC y de la OF está en un campo de usuario"),
]
_PROMPT_IA_OC = (
    "Eres el asistente de operaciones de Corporación Productiva (Perú). Te adjunto dos cosas: una orden de compra (OC) y "
    "un Excel con los códigos de ese cliente (RUC, Cliente, SKU interno, Descripción SAP, Último precio, Afectación, "
    "Código cliente, Descripción en la OC). Tu única salida es un archivo Excel para subir al sistema. No inventes nada.\n\n"
    "REGLAS\n1. Identifica el RUC de la OC y usa SOLO las filas del Excel con ese RUC. Si no aparece, dilo y no generes archivo.\n"
    "2. SKU interno de cada línea: a) si el código de la OC es igual a «Código cliente», usa ese SKU (Estado: CONFIRMADO POR "
    "CÓDIGO); b) si no, y la descripción es igual o muy parecida a «Descripción en la OC» o «Descripción SAP», usa ese SKU "
    "(Estado: CONFIRMADO POR DESCRIPCIÓN); c) si no hay coincidencia clara, deja el SKU vacío (Estado: REVISAR). Nunca "
    "inventes SKUs.\n3. TAX: IGV o EXO (exonerado o inafecto), según la afectación del Excel. Si la OC indica otra, usa la de "
    "la OC, marca la celda en amarillo y anótalo en Notas.\n4. Una OV no mezcla IGV con EXO: si la OC trae ambos, separa las "
    "líneas con el mismo N° OC.\n5. Precio, cantidad y total: siempre los de la OC, sin recalcular. Precio sin IGV.\n"
    "6. Marca en ROJO las líneas REVISAR y en AMARILLO el precio distinto al último precio del Excel o la afectación "
    "distinta; en Notas el motivo.\n\nARCHIVO DE SALIDA\nNombre: OV_SUBIR_[CLIENTE]_[DDMMAAAA].xlsx · Hoja: OV · Columnas en "
    "este orden: N° OC | Cliente | RUC | SKU interno | Descripción SAP | Cantidad | Precio | Total | TAX (IGV o EXO) | Estado "
    "| Notas. Una fila por línea; números como número.\nAl final, una línea: «REVISAR: N líneas en rojo, M diferencias en "
    "amarillo» o «Sin inconsistencias».")
PARAMS += [
    ("prompt_ia_oc", _PROMPT_IA_OC, "text", "Comercial",
     "Prompt que se copia en la IA junto con la OC del cliente y su diccionario de códigos para obtener el archivo "
     "OV_SUBIR que se sube en «Carga de OV».", "DEFINIDO", f"{V86}: maestro de SKUs de Comercial (hoja PROMPT_GROK)"),
]
PARAMS += [
    ("picking_kg_por_persona", 3000, "float", "Almacén",
     "Kilos que una persona prepara en un picking: sirve para sugerir cuántas personas asignar según el volumen del "
     "pedido. No es un máximo: se pueden asignar todas las personas que se necesiten.", "PROPUESTO",
     f"{V86}: «picking es por volumen, pueden ser varios picando, no hay un máximo»"),
]
ALERT_TYPES += [
    ("FUMIGACION_PROGRAMADA_SEGURIDAD", "Fumigación programada: registrar ingreso y salida", "Seguridad", "Fumigación",
     "MEDIA", ["SEGURIDAD"], "DEFINIDO", f"{V86}: «los de calidad registran la planificación de fumigación para que "
     "seguridad sepa; seguridad registra a qué hora ingresa»", "Calidad programa una fumigación.", False),
]

# 6. Mantenimiento: limpieza solo en áreas comunes, tickets del área, zonas A y B son racks, equipos por zona y reporte
#    diario del técnico
PERMISOS_RETIRADOS.append((JMA, "tickets.ver_todos", f"{V86}: «la vista de tickets de mantenimiento solo debería estar "
                           "filtrada para su área de mantenimiento»; los de Sistemas los atiende Sistemas"))
# áreas comunes iniciales (el jefe cambia el nombre y agrega las demás) y tipo de las zonas de la planta
ZONAS_PLANTA += [("Oficinas administrativas", "Oficinas", "Áreas comunes"),
                 ("Servicios higiénicos", "Servicios higiénicos", "Áreas comunes")]
TIPO_ZONA_INICIAL = {"Almacén Producto Terminado – Zona A": "RACK", "Almacén Producto Terminado – Zona B": "RACK",
                     "Oficinas administrativas": "AREA_COMUN", "Servicios higiénicos": "AREA_COMUN"}
ALERT_TYPES += [
    ("REPORTE_MANTENIMIENTO_DIARIO", "Reporte diario de mantenimiento del técnico", "Mantenimiento", "Mantenimiento",
     "BAJA", [JMA], "DEFINIDO", f"{V86}: «el sistema genere el informe diario, el técnico lo valida y le carga "
     "automáticamente a su jefe»", "El técnico valida su reporte del día (o el sistema lo envía sin validar al día siguiente).",
     False),
]

# 7. Asistente de distribución: guías (comentario OC → OV, anular, corregir lote, detalle), solicitudes de traslado
PARAMS += [
    ("guia_comentario_formato", "Basado en Pedidos de cliente {ov}.", "str", "Distribución",
     "Comentario de la guía (entrega) que el módulo registra en SAP: {oc} número de la OC del cliente, {producto} el "
     "producto y {ov} el número de la OV. Primero va la OC y al final la OV.", "DEFINIDO",
     f"{V86}: «en comentario ella coloca el número primero de la OC y luego al final la OV»"),
]
PARAMS += [
    ("almacenes_externos", ["EXT-"], "list", "Distribución",
     "Almacenes externos (código exacto o prefijo terminado en guion, p. ej. «EXT-»): una solicitud de traslado de SAP desde "
     "uno de ellos es una recepción y hacia uno de ellos es una salida; de esas se avisa a Distribución.", "PROPUESTO",
     f"{V86}: «alerta de traslados: solicitud de transferencia de externos, recepción y salida»"),
    ("solicitudes_traslado_dias", 60, "int", "Distribución",
     "Días hacia atrás que se leen de SAP las solicitudes de traslado y sus transferencias.", "PROPUESTO", V86),
]
ALERT_TYPES += [
    ("SOLICITUD_TRASLADO_SAP", "Solicitud de traslado de SAP con almacén externo", "Distribución", "Traslados", "MEDIA",
     ["ASIST_DISTRIBUCION", "COORD_DISTRIBUCION"], "DEFINIDO", f"{V86}: «a veces hay tantas y ya es donde me pierdo»",
     "SAP tiene una solicitud de traslado nueva, abierta, desde o hacia un almacén externo.", False),
]
PARAMS += [
    ("devolucion_validacion_chofer", True, "bool", "Distribución",
     "Antes de que Almacén reciba una devolución de una ruta, el chofer confirma cuánto devuelve de cada producto "
     "(pre-solicitud); si Almacén recibe otra cantidad, queda como diferencia.", "DEFINIDO",
     f"{V86}: «devolución: pre-solicitud con una validación de chofer»"),
]

# 8. Respaldo mensual del sistema (se activa o desactiva)
PARAMS += [
    ("respaldo_mensual_activo", False, "bool", "Sistemas",
     "Generar cada mes un respaldo de toda la base de datos (ZIP en el servidor, carpeta RESPALDO_DIR). Lo activa o "
     "desactiva Sistemas.", "PROPUESTO", f"{V86}: «backup mensual del sistema que se pueda habilitar o deshabilitar»"),
    ("respaldo_mensual_dia", 1, "int", "Sistemas", "Día del mes (1 a 28) en que se genera el respaldo mensual.", "PROPUESTO", V86),
    ("respaldo_meses_guardados", 6, "int", "Sistemas", "Cuántos respaldos se conservan en el servidor (los más antiguos se borran).",
     "PROPUESTO", V86),
    ("respaldo_ultimo", {}, "json", "Sistemas", "Último respaldo generado (interno).", "DEFINIDO", V86),
]

# 9. Distribución (capacitación del Coordinador): compensación de horas como tipo de ausencia
AUSENCIA_TIPOS["COMPENSACION_HORAS"] = "Compensación de horas"
AUSENCIA_A_ASISTENCIA["COMPENSACION_HORAS"] = "FALTA JUSTIFICADA"  # en la asistencia cuenta como ausencia justificada

# 10. Costos y Presupuestos (capacitación): costo empresa, precios mínimos por canal, OF
PARAMS += [
    ("costo_empresa_gasto_administrativo_pct", 0, "float", "Costos",
     "Gasto administrativo (% sobre el costo de producción) que se carga para obtener el costo empresa. Lo define "
     "Costos y Presupuestos; en 0 el costo empresa es igual al costo de producción.", "PROPUESTO",
     f"{V86}: «el costo empresa carga gasto administrativo»"),
    ("costo_empresa_gasto_venta_pct", 0, "float", "Costos",
     "Gasto de venta (% sobre el costo de producción) que se carga para obtener el costo empresa.", "PROPUESTO", V86),
    ("margen_minimo_por_canal", {}, "json", "Costos",
     "Margen mínimo (%) sobre el costo empresa por canal de venta, para levantar la lista de precios mínimos por canal "
     "(p. ej. {\"MAYORISTA\": 8, \"MODERNO\": 15}). Vacío: solo se compara la lista con el costo empresa.", "PROPUESTO",
     f"{V86}: «levantar una lista de precios mínimos a los que Comercial quiere vender por canal»"),
    ("of_almacen_produccion", "", "str", "Producción",
     "Almacén de SAP al que debe ingresar la producción (p. ej. el almacén 3). Si una orden de fabricación ingresa a "
     "otro, se avisa a Costos y Producción. Vacío: no se revisa.", "PROPUESTO",
     f"{V86}: «la producción debe ir al almacén 3»"),
    ("of_palabras_reproceso", ["reproceso"], "list", "Producción",
     "Palabras que, en el comentario o sustento de la orden de fabricación, la identifican como reproceso.", "PROPUESTO", V86),
]
ALERT_TYPES += [
    ("OF_OBSERVADA", "Orden de fabricación observada (almacén o cambio de lote)", "Costos", "Producción", "MEDIA",
     [CYP, "JEFE_PRODUCCION"], "DEFINIDO", f"{V86}: «una OF para cambiar el lote está mal: debería ser salida + entrada»",
     "Una OF de SAP ingresa a un almacén distinto al de producción o tiene el mismo artículo como producto y componente.",
     False),
]
PARAMS += [
    ("costos_of_ultimo", {}, "json", "Costos", "Última revisión de las órdenes de fabricación de SAP (interno).", "DEFINIDO", V86),
]

# ----------------------------------------------------------------------------------------------------------------------
# V87 (01-dic-2026): preprogramaciones en preparación y picking; base de importaciones del reporte RE001 (BD-IMPO)
V87 = "Observaciones del usuario del 01-dic-2026 (V87)"
PARAMS += [
    ("importaciones_costo_cp_adicional", 0.06, "float", "Importaciones",
     "US$ por kg que se suman al costo invoice para el «costo aproximado en CP» (fórmula del reporte RE001: costo "
     "invoice + 0,06).", "DEFINIDO", f"{V87}: fórmula de la hoja BD-IMPO del reporte de importación"),
    ("importaciones_pfi_aviso_dias", 30, "int", "Importaciones",
     "Días antes del vencimiento del PFI en que se avisa a Importaciones (si la importación aún no se retira).",
     "PROPUESTO", V87),
]
ALERT_TYPES += [
    ("IMPORTACION_PFI_POR_VENCER", "PFI de importación por vencer", "Importaciones", "Importaciones", "MEDIA",
     ["IMPORTACIONES", AIM], "DEFINIDO", f"{V87}: columnas «EMISIÓN / VENCIMIENTO DE PFI» y «SOLICITUD DE EXTENSIÓN» del RE001",
     "El PFI de una importación que aún no se retira vence dentro de «importaciones_pfi_aviso_dias».", False),
]

# ---------------------------------------------------------------------------------------------------------------- V88
V88 = "Observaciones del usuario del 01-dic-2026 (V88)"
PARAMS += [
    ("sap_leer_datos_internos", True, "bool", "SAP",
     "Leer de SAP (solo lectura) los comentarios y los campos de usuario de las guías y facturas (panel «Guía de "
     "remisión»: transportista, conductor, placa, motivo y modalidad de traslado, fechas, peso) para verlos en la guía, "
     "la factura y la OV.", "DEFINIDO", f"{V88}: «las guías y facturas deberían tener los comentarios internos de la "
                                        "persona que registra» (foto del panel Guía de remisión de SAP)"),
]

# ---------------------------------------------------------------------------------------------------------------- V89
V89 = "Observaciones del usuario del 01-dic-2026 (V89)"
# «no me está saliendo las últimas OV … debe coincidir en las vistas»: las OV abiertas de SAP entran solas a la lista de
# OV del módulo (antes la carga quedaba esperando autorización y una línea con error frenaba todas)
PARAMS_AGREGAR += [
    ("sap_autoconfirmar", ["OV"], f"{V89}: las OV de SAP deben verse en la lista de OV como en OV vs guías"),
]

# ---------------------------------------------------------------------------------------------------------------- V93
V93 = "Observaciones del usuario del 01-dic-2026 (V93)"
PERMISSIONS += [
    ("distribucion.ruta_editar", "Editar una ruta ya cargada en todos sus aspectos (fecha, hora, unidad, chofer, "
                                 "auxiliares, transporte, OV y su orden, traslados, carga sin OV)", "Distribución", "edicion"),
]
for _r in ("COORD_DISTRIBUCION", "ASIST_DISTRIBUCION", "JEFE_OPERACIONES"):
    if not any(x[0] == "distribucion.ruta_editar" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("distribucion.ruta_editar", "DEFINIDO",
                                     f"{V93}: «cuando se cargue una ruta se debe poder editar en todos los aspectos con el "
                                     "lápiz desde coordinador de distribución, asistente de distribución y jefe de operaciones»"))

# ---------------------------------------------------------------------------------------------------------------- V95
V95 = "Observaciones del usuario del 01-dic-2026 (V95)"
ALERT_TYPES += [
    ("ENTREGA_AVANCE_CLIENTE", "Avance de la entrega en el cliente (llegó, descargando, terminó la descarga, guía firmada)",
     "Comercial", "Comercial", "BAJA", ["COORD_VENTAS", "ASIST_VENTAS"], "DEFINIDO",
     f"{V95}: «cuando lleguen al punto deben poder registrar que llegaron, luego que están descargando, terminó la "
     "descarga y eso también le llega a Comercial»",
     "Aviso informativo al vendedor de la OV y a Comercial de cada paso del chofer en el cliente.", False),
]

# ---------------------------------------------------------------------------------------------------------------- V96
V96 = "Observaciones del usuario del 01-dic-2026 (V96)"
ALERT_TYPES += [
    ("RUTA_ASIGNADA_PERSONAL", "Ruta asignada al chofer y a los auxiliares", "Distribución", "Distribución", "MEDIA", [],
     "DEFINIDO", f"{V96}: «del Excel de la programación de distribución eso considera como rutas y que le llegue a los "
                 "choferes; primero es lo que cargan en Excel o imagen, eso es lo que prima»",
     "Aviso al chofer y a los auxiliares cuando se les programa una ruta (Excel o imagen).", False),
]

# ---------------------------------------------------------------------------------------------------------------- V97
V97 = "Observaciones del usuario del 01-dic-2026 (V97)"
PARAMS += [
    ("plan_capacidad_min_pct", 80, "float", "Producción",
     "Rango de referencia del planeamiento por línea: bajo este % de la capacidad se marca en rojo. Lo ajustan el Jefe "
     "y el Asistente de Producción desde el planeamiento.", "DEFINIDO", V97),
    ("plan_capacidad_max_pct", 100, "float", "Producción",
     "Rango de referencia del planeamiento por línea: sobre este % de la capacidad se marca en rojo. Lo ajustan el Jefe "
     "y el Asistente de Producción desde el planeamiento.", "DEFINIDO", V97),
]

# ---------------------------------------------------------------------------------------------------------------- V99
V99 = "Observaciones del usuario del 01-dic-2026 (V99)"
ALERT_TYPES += [
    ("RUTA_CLIENTE_CANCELADO", "Cliente cancelado de una ruta (o ruta eliminada)", "Distribución", "Distribución", "ALTA",
     ["COORD_DISTRIBUCION"], "DEFINIDO",
     f"{V99}: «si algo pasa, cancelar la ruta a algún cliente y que le llegue la alerta y se actualice la ruta del chofer»",
     "Aviso al chofer, a los auxiliares y, si tiene OV, al vendedor, cuando Distribución cancela la visita a un cliente "
     "o elimina la ruta.", False),
]
PERMISSIONS += [
    ("distribucion.ruta_eliminar", "Eliminar una ruta de distribución (p. ej. rutas de prueba), con motivo y auditoría",
     "Distribución", "edicion"),
]
for _r in ("COORD_DISTRIBUCION", "ASIST_DISTRIBUCION", "JEFE_OPERACIONES", "SISTEMAS"):
    if not any(x[0] == "distribucion.ruta_eliminar" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("distribucion.ruta_eliminar", "DEFINIDO",
                                     f"{V99}: «las rutas de distribución solo pueden ser eliminadas por Coordinador de "
                                     "distribución, asistente, jefe de operaciones y sistemas»"))

# ---------------------------------------------------------------------------------------------------------------- V103
V103 = "Observaciones del usuario del 01-dic-2026 (V103)"
PERMISSIONS += [
    ("produccion.parte_eliminar", "Eliminar un parte de producción (p. ej. de prueba), con motivo y auditoría", "Producción",
     "edicion"),
    ("calidad.editar_registros", "Editar lo que registra el Asistente de Calidad (registros, controles del proceso y ficha de "
                                 "granos), con historial", "Calidad", "edicion"),
]
for _r, _code, _txt in (
        ("JEFE_PRODUCCION", "produccion.parte_eliminar", "eliminar lo que se cargó de prueba (marcha blanca)"),
        ("SISTEMAS", "produccion.parte_eliminar", "eliminar lo que se cargó de prueba (marcha blanca)"),
        ("JEFE_CALIDAD", "calidad.editar_registros", "«supervisora de calidad y jefatura de calidad pueden editar lo que registra "
                                                     "el asistente de calidad»"),
        ("SUPERV_CALIDAD", "calidad.editar_registros", "«supervisora de calidad y jefatura de calidad pueden editar lo que "
                                                       "registra el asistente de calidad»")):
    if not any(x[0] == _code for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append((_code, "DEFINIDO", f"{V103}: {_txt}"))
# V103: «asistente de producción y jefe de producción deben poder eliminar personal, agregar personal para la asistencia,
# editar (así con las demás áreas)»: el jefe/coordinador y el asistente de cada área registran a su propio personal
for _r in ("JEFE_CALIDAD", "ASIST_CALIDAD", "COORD_DISTRIBUCION", "ASIST_DISTRIBUCION", "COORD_ALMACEN", "ASIST_ALMACEN",
           "COORD_LOGISTICA"):
    if not any(x[0] == "asistencia.area" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("asistencia.area", "DEFINIDO", f"{V103}: el jefe y el asistente de cada área agregan, "
                                                                   "editan y quitan a su personal y registran su asistencia"))
for _r in ("COORD_VENTAS", "ASIST_VENTAS"):
    if not any(x[0] == "personal.comercial" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("personal.comercial", "DEFINIDO", f"{V103}: Comercial agrega, edita y quita a sus "
                                                                       "vendedores (asistencia)"))
PERMISSIONS += [
    ("traslados.solicitar", "Registrar solicitudes de traslado en el módulo y enviarlas a SAP (InventoryTransferRequests)",
     "Logística", "edicion"),
]
for _r in ("JEFE_PRODUCCION", "ASIST_PRODUCCION", "JEFE_OPERACIONES", "COORD_DISTRIBUCION", "ASIST_DISTRIBUCION"):
    if not any(x[0] == "traslados.solicitar" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("traslados.solicitar", "DEFINIDO",
                                     f"{V103}: «desde el sistema deberíamos poder manejar los traslados (solicitud de traslado "
                                     "de Producción)»"))
PARAMS += [
    ("sap_escritura_traslados", False, "bool", "SAP",
     "Enviar a SAP las solicitudes de traslado registradas en el módulo (además, la base debe estar en "
     "«sap_escritura_empresas»).", "DEFINIDO", V103),
    ("traslado_cardcode", "", "str", "SAP",
     "Código del socio de negocio que va en la solicitud de traslado (el «Código / RUC» que Producción pone en SAP).",
     "DEFINIDO", V103),
    ("traslado_cardname", "", "str", "SAP", "Nombre del socio de negocio de la solicitud de traslado.", "DEFINIDO", V103),
    ("traslado_tipo_operacion", "11", "str", "SAP",
     "Tipo de operación por defecto de la solicitud de traslado (como en SAP: 11).", "DEFINIDO", V103),
    ("traslado_campo_tipo_operacion", "", "str", "SAP",
     "Nombre del campo de usuario de SAP donde va el tipo de operación en la solicitud de traslado (p. ej. U_…); vacío "
     "= no se envía.", "DEFINIDO", V103),
]


# --- V106 (03-dic-2026): Calidad — zonas que no se fumigan y registro de fumigaciones pasadas desde Stock
V106 = "Observaciones de la marcha blanca del 03-dic-2026 (V106)"
PARAMS += [
    ("fumigacion_zonas_excluidas", ["SERVICIOS HIGIENICOS", "SS.HH", "SSHH", "BAÑO"], "list", "Calidad",
     "Zonas que no se fumigan: no aparecen en la lista de lugar de fumigación de Calidad (la zona sigue existiendo para "
     "limpieza). Basta parte del nombre, sin importar tildes ni mayúsculas.", "DEFINIDO",
     f"{V106}: «borra el tema de los baños, no fumigamos los baños»"),
]


# --- V107 (03-dic-2026): el SOAT no bloquea (se pide registrar), programación en Excel sin bloqueos y alertas resueltas
V107 = "Observaciones de la marcha blanca del 03-dic-2026 (V107)"
PARAMS_CAMBIO.append(("exigir_soat_vigente", True, False,
                      f"{V107}: «lo del SOAT no lo bloquees porque todos están al día, pero sí pide registrar la información»"))
_DESC_SOAT = ("Si está en Sí, no se asigna a rutas una unidad sin SOAT vigente. En No (V107), la unidad se asigna y se "
              "pide registrar su SOAT con una alerta a Distribución.")
PARAMS = [((k, False, t, g, _DESC_SOAT, e, f"{fu}; {V107}") if k == "exigir_soat_vigente" else (k, v, t, g, d, e, fu))
          for k, v, t, g, d, e, fu in PARAMS]


# --- V111 (03-dic-2026): respuestas del usuario — candado de salida, viajes como rutas propias y fumigación pasada
V111 = "Respuestas del usuario del 03-dic-2026 (V111)"
PARAMS += [
    ("seguridad_bloquea_salida", False, "bool", "Distribución",
     "Si está en Sí, la salida del vehículo exige además lo de Seguridad (validación de la carga contra la guía, revisión "
     "de documentos, checklist vehicular validado y discrepancias). En No (V111), bloquean solo el chofer y el almacén, "
     "más el auxiliar si va en la ruta: lo que haga o falte de Seguridad queda registrado en la ruta y se le avisa.",
     "DEFINIDO", f"{V111}: candado de salida, opción A"),
]
PARAMS_CAMBIO.append(("vistos_buenos_salida", ["SEGURIDAD", "CHOFER", "AUX_DESPACHO", "LIDER_ALMACEN"],
                      ["CHOFER", "AUX_DESPACHO", "LIDER_ALMACEN"],
                      f"{V111}: «bloquean solo el chofer y el almacén, más el auxiliar si va en la ruta; lo que haga "
                      "Seguridad queda registrado, pero no bloquea»"))
PARAMS = [(k, (["CHOFER", "AUX_DESPACHO", "LIDER_ALMACEN"] if k == "vistos_buenos_salida" else v), *rest)
          for k, v, *rest in PARAMS]
ALERT_TYPES += [
    ("SALIDA_SIN_SEGURIDAD", "Ruta salió sin la revisión completa de Seguridad", "Logística", "Guías", "MEDIA",
     ["SEGURIDAD", "COORD_DISTRIBUCION", "LIDER_ALMACEN"] + _LOG, "DEFINIDO", f"{V111}: candado de salida",
     "La ruta salió con el visto bueno del chofer y del almacén (y del auxiliar si va) sin que Seguridad terminara su "
     "revisión o con discrepancias registradas por Seguridad: queda registrado, no detuvo la salida.", False),
]


# --- V113 (03-dic-2026): respuestas de Producción — velocidad de la máquina, RAUMAK 1 y 2 y liquidación en SAP
V113 = "Respuestas del usuario del 03-dic-2026 (V113)"
PARAMS += [
    ("parte_pide_velocidad", True, "bool", "Producción",
     "Al iniciar un parte se registra la velocidad de la máquina (und/min en envasado, kg/h en selección), porque varía: "
     "el OEE se calcula con ella. Se propone la velocidad configurada; si no hay una configurada para esa máquina y "
     "presentación, es obligatoria.", "DEFINIDO", f"{V113}: OEE de 146 %, opción C"),
    ("lineas_sin_merma", ["R1", "R2"], "list", "Producción",
     "Líneas que no botan merma, solo dejan remanente de MP: su parte no abre la validación de merma de Calidad y el "
     "destino a definir es solo el remanente.", "DEFINIDO", f"{V113}: «RAUMAK 1 y 2 no bota merma, solo deja remanente»"),
]


# --- V119 (03-dic-2026): todo Almacén registra su personal y su asistencia
V119 = "Observaciones del usuario del 03-dic-2026 (V119)"
for _r in ("SUPERV_ALMACEN", "COORD_ALMACEN_MP", "LIDER_ALMACEN"):
    if not any(x[0] == "asistencia.area" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("asistencia.area", "DEFINIDO",
                                     f"{V119}: «todas almacén también debería poder registrar su personal y asistencia»"))


# --- V120 (04-dic-2026): lo que trae SAP se aplica solo, sin validación de un área
V120 = "Observaciones del usuario del 04-dic-2026 (V120)"
PARAMS += [
    ("sap_aplicar_siempre", True, "bool", "Integración SAP",
     "Lo que se trae de SAP (stock por lote, OV, guías, liquidaciones, clientes, artículos, recetas) se aplica en el "
     "módulo automáticamente y TAL CUAL está en SAP, sin que un área lo valide. Una fila con un dato observado (p. ej. "
     "una fecha mal digitada) se carga igual y la observación queda registrada en la carga para auditoría (Sistemas la "
     "revisa). Solo los almacenes no habilitados en Configuración no se cargan. En No, solo se aplican los tipos de "
     "«sap_autoconfirmar» con la validación de siempre.", "DEFINIDO",
     f"{V120}: «debe actualizarse automáticamente sin necesidad de que una persona valide, quedando registrado el error»"),
]
ALERT_TYPES += [
    ("SAP_DATOS_CON_ERRORES", "Datos de SAP con observaciones (cargados tal cual)", "Sistemas", "Integración SAP", "BAJA",
     ["SISTEMAS"], "DEFINIDO", f"{V120}",
     "Registro para auditoría: lo traído de SAP tenía datos observados (p. ej. fechas mal digitadas); se cargó tal cual. "
     "Sistemas lo revisa cuando un usuario avisa.", False),
]

# --- V124 (04-dic-2026): la programación de picking de hoy no arrastra lo de hace semanas
V124 = "Observaciones del usuario del 04-dic-2026 (V124)"
PARAMS += [
    ("picking_arrastre_dias", 1, "int", "Almacén",
     "En «Programación de picking» de hoy salen primero los picking de hoy, luego los de mañana y al final lo que quedó "
     "sin picar de los días hábiles anteriores indicados aquí (1 = el día hábil anterior). Lo más antiguo sin picar queda "
     "aparte, plegado, para revisarlo (reprogramar o cerrar). 0 = no arrastrar.", "DEFINIDO",
     f"{V124}: «me está jalando OV con despachos del 25/11/2026… no creo que vamos a picar algo de hace 1 mes»"),
]

# --- V125 (04-dic-2026): Calidad ve los pickings y se entera si se pica un lote bloqueado; no recibe la programación
V125 = "Observaciones del usuario del 04-dic-2026 (V125)"
PERMISSIONS += [
    ("picking.ver", "Ver la programación de picking, el picking de cada OV y cliente, su formato y el consolidado (solo "
     "consulta)", "Almacén", "consulta"),
]
for _r in _CAL + ["ASIST_CALIDAD"]:
    if not any(x[0] == "picking.ver" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("picking.ver", "DEFINIDO", f"{V125}: «calidad debe poder visualizar los pickings»"))
ALERT_TYPES += [
    ("PICKING_LOTE_BLOQUEADO", "Se está picando un lote bloqueado por Calidad", "Calidad", "Picking", "ALTA",
     _CAL + ["ASIST_CALIDAD", "LIDER_ALMACEN", "SUPERV_ALMACEN", "COORD_ALMACEN", "COORD_ALMACEN_MP", "JEFE_LOGISTICA",
             "JEFE_OPERACIONES"], "DEFINIDO",
     f"{V125}: «llegar alerta si están picando algún lote bloqueado, eso es importante»",
     "Al iniciar un picking con un lote reservado, o al registrar lo picado, el lote no está Disponible (observado, en "
     "fumigación, pendiente de revisión o liberación, no utilizable…) o Calidad lo restringió para ese cliente.", False),
]
# «a calidad no le debe llegar estas alertas, toda vez que no le compete»: la programación de distribución cargada
ALERTAS_ROLES_CAMBIO += [("DIST_PROGRAMACION", list(_CAL), [])]

# --- V126 (04-dic-2026): respuestas del usuario a V125
V126 = "Observaciones del usuario del 04-dic-2026 (V126)"
# «a almacén, líder, supervisor, coordinador, jefe de logística y jefe de operaciones» (además de Calidad)
ALERTAS_ROLES_CAMBIO += [("PICKING_LOTE_BLOQUEADO", [], ["LIDER_ALMACEN", "SUPERV_ALMACEN", "COORD_ALMACEN", "COORD_ALMACEN_MP",
                                                          "JEFE_LOGISTICA", "JEFE_OPERACIONES"])]

# --- V127 (04-dic-2026): GR o MP fumigado que a los 15 días no se procesó: Calidad y Almacén revisan y disponen
V127 = "Observaciones del usuario del 04-dic-2026 (V127)"
ALERTAS_ROLES_CAMBIO += [("FUMIGADO_ESTANCADO", [], ["LIDER_ALMACEN"])]

# --- V128 (04-dic-2026): programación de picking hoy → mañana → pendiente del día anterior (1 día)
V128 = "Observaciones del usuario del 04-dic-2026 (V128)"
PARAMS_CAMBIO.append(("picking_arrastre_dias", 3, 1, f"{V128}: «los días de picking sin terminar puede ser de solo 1 día»"))

# --- V129 (04-dic-2026): el informe de recepción con varias fechas de llegada, contrastado con lo ingresado en SAP
V129 = "Observaciones del usuario del 04-dic-2026 (V129)"
PARAMS += [
    ("recepcion_tolerancia_pct", 1, "float", "Calidad",
     "Diferencia permitida (%) entre la cantidad que Calidad declara en su informe de recepción (por fecha de llegada) y la "
     "que se ingresó en SAP (entrada de mercancía de compra) ese día. Si la supera, alerta a Logística y Operaciones.",
     "PROPUESTO", f"{V129}: «se debe contrastar con lo que el supervisor 1524 ingresa la cantidad real»"),
]
ALERT_TYPES += [
    ("RECEPCION_DIFERENCIA_SAP", "Recepción: lo declarado por Calidad no coincide con lo ingresado en SAP", "Logística",
     "Compras e importaciones", "ALTA", ["COORD_LOGISTICA", "JEFE_LOGISTICA", "JEFE_OPERACIONES"], "DEFINIDO",
     f"{V129}: «la alerta a coordinador, jefe de logística, jefe de operaciones»",
     "Para cada fecha de llegada del informe de recepción, la cantidad de Calidad se compara con las entradas de mercancía "
     "de compra de SAP del mismo producto (y proveedor) ese día.", False),
]

# --- V130 (04-dic-2026): semáforo de inventario por lote (modelo de Gerencia) y búsqueda de productos en todos los campos
V130 = "Observaciones del usuario del 04-dic-2026 (V130)"
PARAMS += [
    ("semaforo_stock_meses", [3, 6], "list", "Almacén",
     "Semáforo por stock (tiempo en almacén o grado de rotación, meses de calendario desde el ingreso del lote): verde hasta "
     "el 1er valor en meses (inclusive), ámbar desde el día siguiente hasta el 2do, rojo más del 2do o vencido (modelo de "
     "Gerencia: hasta 3 meses, de 3 meses y 1 día a 6 meses, más de 6 meses / vencido).", "DEFINIDO",
     f"{V130}: «SEMÁFORO DE PRODUCTOS - ALMACENES EXTERNOS» (leyenda < 3 meses, 3-6 meses, > 6 meses / vencido)"),
    ("semaforo_venc_dias", [30, 90], "list", "Almacén",
     "Semáforo por tiempo de vencimiento: rojo si el lote está vencido o vence en el 1er valor en días o menos, ámbar hasta "
     "el 2do, verde si le queda más.", "DEFINIDO", f"{V130}: «el semáforo por tiempo de vencimiento»; umbrales confirmados en V132"),
    ("almacen_capacidad_ton", {}, "dict", "Almacén",
     "Capacidad instalada de cada almacén en toneladas, si es propio o alquilado y una observación (p. ej. el contrato). "
     "Sin capacidad (0): «variable» (servicio por espacio requerido). Se registra en Semáforo de inventarios › Capacidad.",
     "DEFINIDO", f"{V130}: «CAPACIDAD X ALMACÉN» del modelo de Gerencia"),
]
PERMISSIONS += [
    ("almacen.capacidad", "Registrar la capacidad instalada de los almacenes (semáforo de capacidad)", "Almacén", "edicion"),
]
for _r in ("JEFE_LOGISTICA", "JEFE_OPERACIONES", "COORD_ALMACEN", "COORD_ALMACEN_MP"):
    if not any(x[0] == "almacen.capacidad" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("almacen.capacidad", "DEFINIDO", f"{V130}: capacidad por almacén"))

# --- V132 (05-dic-2026): el usuario confirma los umbrales del semáforo por vencimiento
V132 = "Observaciones del usuario del 05-dic-2026 (V132)"
PARAMS_DEFINIDOS = [("semaforo_venc_dias", f"{V132}: «los umbrales del semáforo por vencimiento está bien» (30 y 90 días)")]

# --- V133 (05-dic-2026): stock sin rotación solo de MP, GR, PT, MQ y AB
V133 = "Observaciones del usuario del 05-dic-2026 (V133)"
PARAMS += [
    ("sin_rotacion_tipos", ["MP", "GR", "PT", "MQ", "AB"], "list", "Abastecimiento",
     "Tipos de artículo (prefijo del código) que cuentan en el stock sin rotación (pantalla, resumen del inicio y aviso "
     "mensual). Láminas, bobinas, sobreempaques y suministros no se consideran aquí; sus alertas de compra siguen igual.",
     "DEFINIDO", f"{V133}: «en stock sin rotación considera solo MP, GR, PT, MQ, AB pero no consideres láminas… pero sí "
     "alertas por ejemplo para compra de bobinas»"),
]
PERMISSIONS += [
    ("contenedores.registrar", "Ver y registrar el informe de recepción de contenedores (CP-LOG-001) y descargar su reporte",
     "Almacén", "edicion"),
]
# «supervisores de almacén 1560, 1524, coordinador de logística, coordinador de almacén, asistente de almacén, jefe de
# logística, jefe de operaciones y gerencias»
for _r in ("SUPERV_ALMACEN", "COORD_ALMACEN", "COORD_ALMACEN_MP", "COORD_LOGISTICA", "ASIST_ALMACEN", "JEFE_LOGISTICA",
           "JEFE_OPERACIONES", "GERENCIA_GENERAL", "GERENTE_GENERAL_ADJUNTO", "GERENTE_COMERCIAL"):
    if not any(x[0] == "contenedores.registrar" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("contenedores.registrar", "DEFINIDO", f"{V133}: informe de recepción de contenedores"))

# --- V134 (05-dic-2026): capacidad instalada de los almacenes externos (dato del usuario, modelo «CAPACIDAD X ALMACÉN»)
V134 = "Observaciones del usuario del 05-dic-2026 (V134)"
CAPACIDAD_ALMACENES_V134 = {
    "EXT-001": {"capacidad": 275, "tipo": "PROPIO", "observacion": ""},
    "EXT-002": {"capacidad": 564, "tipo": "ALQUILADO", "observacion": ""},
    "EXT-005": {"capacidad": 0, "tipo": "ALQUILADO", "observacion": ""},
    "EXT-010": {"capacidad": 0, "tipo": "ALQUILADO", "observacion": ""},
    "EXT-011": {"capacidad": 0, "tipo": "ALQUILADO", "observacion": ""},
    "EXT-013": {"capacidad": 1027, "tipo": "ALQUILADO", "observacion": ""},
    "EXT-014": {"capacidad": 0, "tipo": "ALQUILADO", "observacion": ""},
}
# una sola vez y sin pisar lo que ya se haya registrado en el módulo
PARAMS_AGREGAR = list(globals().get("PARAMS_AGREGAR", [])) + [
    ("almacen_capacidad_ton", CAPACIDAD_ALMACENES_V134,
     f"{V134}: «la capacidad de algunos almacenes figura acá y en el Excel que te mandé, por favor registra los datos»")]
PARAMS = [(k, (dict(CAPACIDAD_ALMACENES_V134) if k == "almacen_capacidad_ton" else v), t, g, d, e, f) for k, v, t, g, d, e, f in PARAMS]

# --- V135 (05-dic-2026): movimientos dentro del mismo almacén (1560: miniracks y acumulativos)
V135 = "Observaciones del usuario del 05-dic-2026 (V135)"
PARAMS += [
    ("ubicaciones_internas", {"1560": ["Miniracks", "Acumulativos"]}, "dict", "Almacén",
     "Ubicaciones dentro de un almacén para los movimientos punto a punto (clave: texto que identifica al almacén en la "
     "zona, p. ej. «1560»). Al elegir ese almacén como origen o destino se elige también la ubicación; así se registran "
     "los movimientos dentro del mismo almacén (p. ej. de miniracks a acumulativos).", "DEFINIDO",
     f"{V135}: «dentro de almacén 1560 ellos manejan 2 ubicaciones: miniracks y los acumulativos»"),
]

# --- V136 (05-dic-2026): plano de la planta para marcar los puntos del movimiento
V136 = "Observaciones del usuario del 05-dic-2026 (V136)"
PARAMS += [
    ("plano_planta", "", "str", "Almacén",
     "Imagen del plano de la planta (se sube en Movimientos punto a punto). Al solicitar un movimiento se marca el punto 1 "
     "(origen) y el punto 2 (destino) en el plano; el montacarguista los ve con «Ver ubicaciones exactas».", "DEFINIDO",
     f"{V136}: «agregar una imagen del mapa de la planta para que marquen punto 1 y luego punto 2»"),
]

# --- V138 (05-dic-2026): mensaje a varios, cuenta recordada, arrastrar archivos y cámara
V138 = "Observaciones del usuario del 05-dic-2026 (V138)"
PERMISSIONS += [
    ("chat.masivo", "Enviar el mismo mensaje a varias personas del chat (p. ej. a todos los choferes)", "General", "edicion"),
]
for _r in [r[0] for r in ROLES if r[0].startswith(("JEFE_", "COORD_"))]:
    if not any(x[0] == "chat.masivo" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("chat.masivo", "DEFINIDO", f"{V138}: «enviar mensaje masivo… solo a los jefes o coordinadores, "
                                                                "p. ej. el coordinador de distribución para comunicarse con los choferes»"))
PARAMS += [
    ("sesion_recordar_dias", 30, "int", "Seguridad",
     "Días que la sesión sigue abierta en el dispositivo cuando se marca «Recordar mi cuenta en este dispositivo» al "
     "ingresar (sin marcarlo, la sesión se cierra al cerrar el navegador). Al salir del sistema se cierra siempre.",
     "DEFINIDO", f"{V138}: «colocar recordar cuenta y contraseña en las cuentas, porque algunos se olvidan»"),
]

# --- V139 (05-dic-2026): direcciones de entrega desde SAP y revisión de las listas de precios de SAP
V139 = "Respuestas del área Comercial del 05-dic-2026 (V139)"
PARAMS += [
    ("sap_listas_precios", {}, "dict", "Integración SAP",
     "Última revisión (solo lectura) de las listas de precios de SAP: nombre, lista base, factor y cuántos artículos de "
     "una muestra tienen precio en cada una (la escribe el sistema al pulsar «Revisar listas de precios en SAP»).",
     "DEFINIDO", f"{V139}: «el precio mínimo… lo manejan en ese excel… no sé si lo suben al SAP, tendrías que fijarte»"),
]

# --- V140 (07-dic-2026): canales comerciales a cargo de cada ejecutivo
V140 = "Respuestas del área Comercial del 07-dic-2026 (V140)"
PERMISSIONS += [
    ("canales.asignar", "Asignar o cambiar los canales comerciales a cargo de cada ejecutivo, coordinador o jefe comercial "
     "(solo Jefe Comercial)", "Comercial", "exclusivo"),
]
ROLE_PERMISSIONS.setdefault("JEFE_VENTAS", []).append(
    ("canales.asignar", "DEFINIDO", f"{V140}: «cada ejecutivo debe tener asignado su canal en el sistema por el jefe comercial, "
                                    "solo el jefe comercial lo puede cambiar»"))

# --- V141 (07-dic-2026): informe de trabajos de externos – estiba (formato CP-LOG-002)
V141 = "Observaciones del usuario del 07-dic-2026 (V141)"
_V141_FUENTE = f"{V141}: «para la parte de almacén y distribución agrega ese formato… la lista de desplegables que debe tener cada cosa»"
PERMISSIONS += [
    ("estibas.registrar", "Ver y registrar el informe de trabajos de externos – estiba (CP-LOG-002) y descargar su reporte",
     "Almacén", "edicion"),
]
# «en almacén (todos los perfiles más jefe de logística y jefe de operaciones), Distribución (asistente de distribución y
# coordinador de distribución)»
for _r in [r[0] for r in ROLES if r[2] == "Almacén"] + ["JEFE_LOGISTICA", "JEFE_OPERACIONES", "ASIST_DISTRIBUCION",
                                                        "COORD_DISTRIBUCION"]:
    if not any(x[0] == "estibas.registrar" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("estibas.registrar", "DEFINIDO", _V141_FUENTE))
PARAMS += [
    ("estibas_costos_tn", [10.0, 12.0, 14.0, 15.0], "list", "Almacén",
     "Costos por tonelada (S/) que se eligen en el informe de estibas; con «Otros» se escribe otro monto.", "DEFINIDO",
     _V141_FUENTE),
    ("estibas_cuadrillas", [], "list", "Almacén",
     "Cuadrillas o proveedores de estiba que se eligen en el informe. La que se escribe en «Otros» se agrega sola a la lista.",
     "DEFINIDO", _V141_FUENTE),
    ("estibas_tipos_operacion", ["ESTIBA - CARGA", "ESTIBA - DESCARGA", "ESTIBA - TRASEGADO", "ESTIBA - REPALETIZADO",
                                 "ESTIBA - INICIO DE FUMIGACIÓN", "ESTIBA - SALIDA DE FUMIGACIÓN",
                                 "ESTIBA - INGRESO Y SALIDA DE FUMIGACIÓN", "ESTIBA - CARGA Y DESCARGA",
                                 "FLETE - CARGA, TRASLADO, DESCARGA", "TRASBORDO", "MONTACARGAS - DESCARGA",
                                 "MONTACARGAS - CARGA"], "list", "Almacén",
     "Tipos de operación del informe de estibas.", "DEFINIDO", _V141_FUENTE),
    ("estibas_motivos", ["IMPORTACIONES", "COMPRA NACIONAL", "TRASLADO ENTRE ALMACENES", "VENTA", "DEVOLUCIÓN",
                         "INGRESO O SALIDA DE FUMIGACIÓN", "ORDEN Y ACOMODO"], "list", "Almacén",
     "Motivos (utilización de estibas o servicio) del informe de estibas.", "DEFINIDO", _V141_FUENTE),
    ("estibas_estados", ["REGISTRADO", "ENTREGADO", "OBSERVADO", "PAGADO", "ANULADO", "OTROS"], "list", "Almacén",
     "Estados del informe de estibas.", "DEFINIDO", _V141_FUENTE),
    ("estibas_retencion_renta_pct", 8.0, "float", "Almacén",
     "Retención del impuesto a la renta (%) que se descuenta del recibo cuando se marca «con retención» en el informe de "
     "estibas (total a pagar = costo − retención).", "PROPUESTO",
     f"{V141}: «si es recibo seleccionar si incluye retención por impuesto a la renta o no, y el monto total»"),
]

# --- V144 (07-dic-2026): estibas con varias mercaderías y cuadrillas de la lista del usuario
V144 = "Observaciones del usuario del 07-dic-2026 (V144)"
# El usuario autorizó expresamente dejar estas cuadrillas como opciones del desplegable («A, más una opción de otros y
# escribir el nombre»). Se agregan a lo ya registrado (no se quita ninguna, p. ej. las escritas en «Otros»).
PARAMS_AGREGAR += [("estibas_cuadrillas", ["ELIAS QUISPE", "ANIBAL PEREZ", "PANDA", "PELAYO", "JUNIOR", "MONTACARGAS J & R"],
                    f"{V144}: lista de cuadrillas / proveedores de estiba")]


# --- V147 (07-dic-2026): Calidad bloqueó un lote: aviso a todas las áreas de Operaciones
V147 = "Observaciones del usuario del 07-dic-2026 (V147)"
_ROLES_OPERACIONES_V147 = [r[0] for r in ROLES if r[2] in ("Almacén", "Distribución", "Producción", "Logística", "Operaciones")
                           and r[0] not in ROLES_FUSIONADOS] + ["JEFE_OPERACIONES"]
ALERT_TYPES += [
    ("LOTE_BLOQUEADO_CALIDAD", "Calidad bloqueó un lote", "Calidad", "Stock", "ALTA",
     sorted(set(_ROLES_OPERACIONES_V147)), "DEFINIDO",
     f"{V147}: «cuando Calidad bloquea un lote, debería salir alerta a todas las áreas de Operaciones, Almacén, "
     "Distribución y Producción»",
     "Alguien de Calidad pasó un lote disponible a observado, no utilizable, dañado, pendiente de revisión o en "
     "fumigación, o lo restringió para algunos clientes. No pickear, despachar ni usar en producción hasta que lo libere.",
     False),
]


# --- V148 (07-dic-2026): el ejecutivo ve solo los clientes de sus canales; clientes con varios canales
V148 = "Respuestas del área Comercial del 07-dic-2026 (V148)"
PERMISSIONS += [
    ("clientes.canales", "Asignar los canales comerciales de los clientes (un cliente puede tener varios)", "Comercial",
     "edicion"),
]
for _r in ("JEFE_VENTAS", "COORD_VENTAS"):
    if not any(x[0] == "clientes.canales" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("clientes.canales", "DEFINIDO", f"{V148}: «en caso que SAP no traiga esa información, "
                                                                     "que el jefe comercial o coordinador comercial lo asignen»"))
PARAMS += [
    ("sap_canales_clientes", {}, "dict", "Integración SAP",
     "Última revisión (solo lectura) del canal de los clientes en SAP: grupos y campos propios con valor (la escribe el "
     "sistema al pulsar «Revisar canal de clientes en SAP»).", "DEFINIDO",
     f"{V148}: «¿estás seguro que en SAP no está registrado un cliente para un canal?»"),
]
ALERT_TYPES += [
    ("EJECUTIVO_SIN_CANAL", "Ejecutivos sin canal asignado", "Comercial", "Canales", "MEDIA", ["JEFE_VENTAS"], "DEFINIDO",
     f"{V148}: «claro, pero sí o sí el jefe comercial lo va a tener que asignar»",
     "Aviso diario al Jefe Comercial mientras haya ejecutivos sin canal (mientras tanto ven todos los clientes).", False),
]


# --- V151 (07-dic-2026): merma de RAUMAK y Famipack, alertas de merma y registros de Calidad
V151 = "Observaciones del usuario del 07-dic-2026 (V151)"
PARAMS_AGREGAR += [("lineas_sin_merma", ["R3", "FAMIPACK"],
                    f"{V151}: «sigue apareciendo la merma R1, R2, R3, Famipack y estos no tienen merma»")]
PARAMS += [
    ("merma_tolerancia_lineas_sin_merma_pct", 0.0, "float", "Producción",
     "En las líneas que no botan merma (RAUMAK, Famipack), a partir de qué merma (%) del parte se avisa a la Jefatura de "
     "Operaciones y a Producción que revisen el proceso (0 = cualquier merma).", "PROPUESTO",
     f"{V151}: «la merma que se genera es netamente por un mal manejo del proceso de fraccionado»"),
]
ALERT_TYPES += [
    ("MERMA_MAL_MANEJO", "Merma en una línea que no debe botar merma", "Producción", "Merma", "ALTA",
     ["JEFE_OPERACIONES", "JEFE_PRODUCCION"], "DEFINIDO",
     f"{V151}: «el único responsable es el jefe de producción y supervisor de producción. En realidad esta alerta debería "
     "llegarle a ud. para que lo revise con su personal a cargo»",
     "Un parte de RAUMAK o Famipack (líneas que no botan merma) dejó merma: es por el manejo del proceso. No va a Calidad.",
     False),
]


# --- V152 (10-dic-2026): lo que Calidad observa del proceso lo levanta Producción
V152 = "Observaciones del usuario del 10-dic-2026 (V152)"
_F152 = (f"{V152}: «la alerta debe llegarle como tarea al Jefe de Producción y asistente que ingresó el proceso para que "
         "pueda levantar la observación; Calidad no resuelve, solo cumple con alertar»")
# a quien ingresó el proceso le llega por usuario (no a todos los asistentes); Calidad ya no la recibe ni la resuelve
ALERTAS_ROLES_CAMBIO += [
    ("OBS_LINEA", list(_CAL) + ["ASIST_CALIDAD", "ASIST_PRODUCCION"], ["JEFE_PRODUCCION"]),
    ("CALIDAD_CONTROL_PROCESO", ["ASIST_PRODUCCION", "JEFE_CALIDAD", "SUPERV_CALIDAD"], ["JEFE_PRODUCCION"]),
]
ALERT_TYPES += [
    ("MERMA_ACCION_PRODUCCION", "Merma fuera de rango: acción correctiva de Producción", "Producción", "Merma", "ALTA",
     ["JEFE_PRODUCCION"], "DEFINIDO",
     f"{V152}: «cuando se trate de merma fuera de rango, Producción debe indicar acción correctiva o el motivo de la "
     "merma alta»",
     "La merma del parte superó el límite de Gerencia: el Jefe de Producción y quien ingresó el parte registran la acción "
     "correctiva o el motivo (Calidad valida la merma por su lado).", False),
]


# --- V156 (10-dic-2026): los lotes nuevos que trae SAP entran disponibles; Calidad libera solo tras la fumigación
V156 = "Observación del usuario del 10-dic-2026 (V156)"
_F156 = (f"{V156}: «eso de que Calidad lo libere es en cuanto a fumigación, porque no tiene caso; si seguimos así no se "
         "va a poder hacer el picking»")
PARAMS_CAMBIO += [("estado_lote_nuevo_carga", "PENDIENTE_REVISION", "DISPONIBLE", _F156)]
PARAMS = [(k, "DISPONIBLE",
           t, area,
           "Estado de los lotes nuevos que trae una carga SAP posterior a la base inicial: entran Disponibles (se pueden "
           "reservar y pickear). La liberación de Calidad («Pendiente de revisión») aplica solo al terminar una fumigación.",
           "DEFINIDO", _F156) if k == "estado_lote_nuevo_carga" else (k, v, t, area, d, e, f)
          for k, v, t, area, d, e, f in PARAMS]


# --- V157 (11-dic-2026): el Líder Operativo valida al final lo que realmente se picó
V157 = "Respuestas del usuario del 11-dic-2026 (V157)"
_F157 = (f"{V157}: «vamos a realizar 2 validaciones, uno al inicio para que revise cuál lote está asignando el sistema y "
         "ya al último para comparar lo que realizó el auxiliar con lo asignado por el sistema; si coincide le debe decir "
         "coincide… si no coincide entonces lo debe revisar»")
PERMISSIONS += [
    ("picking.validar_final", "Validar al final lo picado cuando no coincide con lo asignado (lote cambiado, incompleto)",
     "Almacén", "edicion"),
]
# el Asistente de Almacén tiene todo lo del Líder Operativo (V66), así que también valida
for _r in ("LIDER_ALMACEN", "COORD_ALMACEN", "JEFE_LOGISTICA", "ASIST_ALMACEN"):
    if not any(x[0] == "picking.validar_final" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("picking.validar_final", "DEFINIDO", f"{V157}: «sí, todos esos pueden realizar esa validación»"))
ALERT_TYPES += [
    ("PICKING_POR_VALIDAR", "Picking que no coincide con lo asignado: validar", "Almacén", "Picking", "ALTA",
     ["LIDER_ALMACEN", "COORD_ALMACEN", "JEFE_LOGISTICA"], "DEFINIDO", _F157,
     "Lo picado no coincide con lo asignado por el sistema (lote cambiado, lote adicional o cantidad incompleta): el Líder "
     "Operativo, el Coordinador de Almacén o el Jefe de Logística lo revisa y valida, lo devuelve o reprograma la OV.", False),
    ("PICKING_OBSERVADO", "Picking devuelto para corregir", "Almacén", "Picking", "ALTA", [], "DEFINIDO", _F157,
     "Quien validó devolvió el picking con un motivo: los auxiliares asignados lo corrigen y vuelven a marcar listo.", False),
    ("PICKING_OV_REPROGRAMADA", "OV que no sale en el despacho: reprogramada", "Almacén", "Picking", "ALTA",
     ["JEFE_VENTAS", "COORD_VENTAS"], "DEFINIDO",
     f"{V157}: «puede haber casos graves donde no salgan algunas OV por completo… eso lo deciden los encargados»",
     "No se picó nada de la OV: el encargado la reprogramó a otra fecha (le llega también al ejecutivo).", False),
]
ALERT_INFORMATIVAS = set(ALERT_INFORMATIVAS) | {"PICKING_OV_REPROGRAMADA"}


# --- V158 (11-dic-2026): liberar una sola vez los lotes de SAP que quedaron pendientes de revisión (autorizado)
V158 = "Autorización del usuario del 11-dic-2026 (V158)"
ALERT_TYPES += [
    ("LOTES_SAP_LIBERADOS", "Lotes traídos de SAP liberados (una sola vez)", "Almacén", "Stock", "MEDIA",
     ["JEFE_CALIDAD", "COORD_ALMACEN", "LIDER_ALMACEN", "JEFE_LOGISTICA"], "DEFINIDO",
     f"{V158}: «sí, los lotes que se traen o actualizan del SAP al módulo sí libéralo, pero fíjate si están pasando por "
     "algún proceso dentro del módulo»",
     "Resumen de los lotes de carga SAP que estaban «Pendiente de revisión» y se liberaron, y de los que se dejaron "
     "pendientes porque están en algún proceso del módulo (fumigación, reempaque, revisión de Calidad…).", False),
]
ALERT_INFORMATIVAS = set(ALERT_INFORMATIVAS) | {"LOTES_SAP_LIBERADOS"}


# --- V161 (12-dic-2026): corregir el enlace EAN ↔ SAP (solo Sistemas y la Jefatura de Producción)
V161 = "Pedido del usuario del 12-dic-2026 (V161)"
PERMISSIONS += [
    ("gs1.corregir", "Corregir o quitar el enlace de un EAN ya asignado a un producto SAP", "Producción", "edicion"),
]
for _r in ("SISTEMAS", "JEFE_PRODUCCION"):
    if not any(x[0] == "gs1.corregir" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("gs1.corregir", "DEFINIDO", f"{V161}: «debe haber una parte donde corregir el enlace del "
                                                               "EAN porque quizá nos equivocamos, y eso que lo haga sistemas "
                                                               "y producción»"))


# --- V166 (14-dic-2026): personal por área; Calidad ve las 3 áreas; Jefatura de Operaciones registra en todas
V166 = "Pedido del usuario del 14-dic-2026 (V166)"
_F166 = (f"{V166}: «Calidad puede visualizar las 3 áreas… Jefatura de Operaciones puede visualizar todo y tener autoridad "
         "para ejecutar todo de todos los perfiles de distribución, almacén, logística y producción»")
PERMISSIONS += [
    ("asistencia.registrar_todas", "Registrar el personal y la asistencia de cualquier área de Operaciones (elige el área)",
     "Operaciones", "edicion"),
]
for _r, _p in (("JEFE_OPERACIONES", "asistencia.registrar_todas"), ("SUPERV_CALIDAD", "asistencia.ver_area")):
    if not any(x[0] == _p for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append((_p, "DEFINIDO", _F166))
PARAMS_AGREGAR = list(globals().get("PARAMS_AGREGAR", [])) + [
    ("asistencia_areas_por_rol", {r: ["Calidad", "Producción", "Almacén", "Distribución"]
                                  for r in ("JEFE_CALIDAD", "ASIST_CALIDAD", "SUPERV_CALIDAD")}, _F166),
]
for _k, _v, *_rest in PARAMS:  # V166: también en bases nuevas
    if _k == "asistencia_areas_por_rol" and isinstance(_v, dict):
        for _r in ("JEFE_CALIDAD", "ASIST_CALIDAD", "SUPERV_CALIDAD"):
            _v.setdefault(_r, ["Calidad", "Producción", "Almacén", "Distribución"])


# --- V167 (14-dic-2026): semáforo de inventarios sin lotes en cero y ALM-001 en la capacidad
V167 = "Pedido del usuario del 14-dic-2026 (V167)"
PARAMS += [
    ("capacidad_almacenes_adicionales", ["ALM-001"], "list", "Almacén",
     "Almacenes que se muestran en «Capacidad por almacén» junto a los externos (con su stock aunque aún no tengan "
     "capacidad registrada); no suman al total de los externos.", "DEFINIDO",
     f"{V167}: «añade también cuánto tengo en almacén 001, aunque todavía no tengamos la capacidad»"),
]


# --- V170 (14-dic-2026): plazo máximo desde la producción por cliente y aviso de lotes antiguos a Inventarios
V170 = "Respuestas del usuario del 14-dic-2026 (V170)"
_F170 = (f"{V170}: «el lote no puede tener más de 12 o 14 meses desde su producción (MP), al igual con PT que es 6 meses y "
         "Sodexo 1; debe recomendar el más antiguo pero dentro del rango… los que ya pasaron de los 6 meses deberían salir "
         "a los de inventarios: supervisores de almacén, líder operativo, coordinador de logística»")
PARAMS += [
    ("plazo_produccion_por_tipo", {"PT": 6}, "dict", "Almacén",
     "Meses máximos desde la fecha de producción para despachar un lote cuando el cliente no tiene su plazo en la lista de "
     "clientes (columna «vida útil»), por tipo de producto.", "DEFINIDO", _F170),
    ("lotes_antiguos_meses", 6, "int", "Almacén",
     "Meses desde la producción a partir de los cuales un lote con existencias se avisa a Inventarios.", "DEFINIDO", _F170),
]
ALERT_TYPES += [
    ("LOTES_FUERA_DE_PLAZO", "Lotes con más de 6 meses desde su producción", "Almacén", "Stock", "ALTA",
     ["SUPERV_ALMACEN", "LIDER_ALMACEN", "COORD_LOGISTICA"], "DEFINIDO", _F170,
     "Aviso diario: lotes con existencias y más de 6 meses desde su producción (ya no salen para la mayoría de clientes).",
     False),
]


# --- V171 (14-dic-2026): validan el picking también el Asistente de Almacén y el Coordinador de Logística
V171 = "Observaciones del usuario del 14-dic-2026 (V171)"
for _r in ("COORD_LOGISTICA",):
    if not any(x[0] == "picking.validar_final" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("picking.validar_final", "DEFINIDO", f"{V171}: «líder operativo o coordinador de "
                                     "almacén o asistente de almacén o jefe de logística o coordinador de logística»"))
ALERTAS_ROLES_CAMBIO += [("PICKING_POR_VALIDAR", [], ["ASIST_ALMACEN", "COORD_LOGISTICA"])]
ALERT_TYPES = [(c, n, a, g, p, (r + ["ASIST_ALMACEN", "COORD_LOGISTICA"]) if c == "PICKING_POR_VALIDAR" else r, *rest)
               for c, n, a, g, p, r, *rest in ALERT_TYPES]


# --- V174 (14-dic-2026): cada perfil ve solo las alertas que involucran su área; la pre-guía en «Mis tareas»
V174 = "Observaciones del usuario del 14-dic-2026 (V174)"
_F174 = (f"{V174}: «al asistente de distribución no le debe salir alertas de sistemas o de otras áreas, solo las que "
         "comprometen su área; además en sus tareas debe salir justo la pre-guía que se generó»")
PARAMS += [
    ("alertas_tecnicas_grupos", ["Conciliación SAP", "Integración SAP"], "list", "Alertas",
     "Grupos de alertas técnicas (SAP y sistemas) que solo ven los perfiles de «alertas_tecnicas_roles» (o a quien se "
     "le designen por nombre).", "DEFINIDO", _F174),
    ("alertas_tecnicas_roles", ["SISTEMAS", "JEFE_", "COORD_", "SUPERV_", "GERENTE", "GERENCIA", "FACTURACION"], "list", "Alertas",
     "Perfiles (código o comienzo del código) que ven las alertas técnicas.", "DEFINIDO", _F174),
    ("alertas_ocultas_por_rol", {}, "dict", "Alertas",
     "Tipos de alerta que un perfil no ve aunque vayan a su rol: {«ROL»: [«TIPO», …]}.", "DEFINIDO", _F174),
    ("tareas_del_cargo", {"GUIA_POR_VALIDAR": ["ASIST_DISTRIBUCION", "COORD_DISTRIBUCION"]}, "dict", "Alertas",
     "Tareas que aparecen en «Mis tareas» de estos perfiles sin designarlas (p. ej. la pre-guía generada al validar el "
     "picking).", "DEFINIDO", _F174),
]


# --- V177 (15-dic-2026): picking MANUAL: anotar el lote del sticker que aún no está en SAP ni en el módulo
V177 = "Observaciones del usuario del 15-dic-2026 (V177)"
_F177 = (f"{V177}: «si no encuentran stock declarado en el módulo… la opción manual debería tener una opción de anotar el "
         "lote, fv, fp del sticker que no esté en SAP y módulo para que a Jefatura de Operaciones, Coordinador de Logística, "
         "Jefatura de Producción y Asistente de Producción le llegue para realizar la liquidación en el SAP»; cuenta como "
         "picado, la guía espera la liquidación, FP y FV obligatorias, urgente si se demora")
PARAMS += [
    ("lote_por_liquidar_horas_urgente", 24, "int", "Almacén",
     "Horas desde que se anotó en el picking un lote del sticker (no está en SAP) para que el aviso de liquidarlo en SAP "
     "pase a URGENTE.", "DEFINIDO", _F177),
]
ALERT_TYPES += [
    ("LOTE_POR_LIQUIDAR", "Liquidar en SAP el lote anotado del sticker en el picking", "Producción", "Liquidación", "MEDIA",
     ["JEFE_OPERACIONES", "COORD_LOGISTICA", "JEFE_PRODUCCION", "ASIST_PRODUCCION"], "DEFINIDO", _F177,
     "El auxiliar picó un lote que no está en SAP ni en el módulo y anotó lote, FP y FV del sticker: falta liquidarlo en "
     "SAP. La guía de la OV espera. Se cierra solo cuando la actualización de stock de SAP trae el lote.", False),
]
# en «Mis tareas» de esos perfiles (base nueva: valor por defecto; base existente: se agrega la clave una sola vez)
PARAMS = [(k, dict(v, LOTE_POR_LIQUIDAR=["JEFE_OPERACIONES", "COORD_LOGISTICA", "JEFE_PRODUCCION", "ASIST_PRODUCCION"]),
           *rest) if k == "tareas_del_cargo" else (k, v, *rest) for k, v, *rest in PARAMS]
PARAMS_AGREGAR += [("tareas_del_cargo", {"LOTE_POR_LIQUIDAR": ["JEFE_OPERACIONES", "COORD_LOGISTICA", "JEFE_PRODUCCION",
                                                               "ASIST_PRODUCCION"]}, f"{V177}: liquidar lote del sticker")]


# --- V183 (15-dic-2026): todo picking terminado lo valida el líder, aunque coincida («por seguridad»)
V183 = "Observaciones del usuario del 15-dic-2026 (V183)"
PARAMS += [
    ("picking_validar_siempre", True, "bool", "Almacén",
     "Todo picking marcado «Todo listo» queda por validar por el Líder Operativo (o quien valida), aunque coincida con lo "
     "asignado. En falso vuelve la regla anterior: si coincide, pasa solo al despacho.", "DEFINIDO",
     f"{V183}: «se debe aprobar el terminar… A - sí, por seguridad»"),
]


# --- V185 (15-dic-2026): MP, GR y desmedro (ME) de 1524 van por kilos
V185 = "Observaciones del usuario del 15-dic-2026 (V185)"
_F185 = f"{V185}: «las OV que se despachan por 1524 con MP y GR no son unidades, son por peso… el desmedro es por peso también… son kilos»"
PARAMS = [(k, dict(v, ME="KG"), *rest) if k == "um_por_prefijo" else (k, v, *rest) for k, v, *rest in PARAMS]
PARAMS_AGREGAR += [("um_por_prefijo", {"ME": "KG"}, _F185)]


# --- V188–V189 (15-dic-2026): reservado = solo lo picado; asignación de auxiliares solo con el botón del líder
V189 = "Observaciones del usuario del 15-dic-2026 (V189)"
PARAMS += [
    ("picking_asignacion_automatica", False, "bool", "Almacén",
     "Al programar el picking, el sistema asigna solo al auxiliar con menor carga. Apagado: queda sin asignar hasta que "
     "el Líder Operativo asigna o pulsa «Asignar automáticamente» en el Consolidado del picking.", "DEFINIDO",
     f"{V189}: «que no sea automática hasta que recién el líder operativo apriete el botón de asignar automáticamente»"),
]


# --- V190 (16-dic-2026): la Jefatura de Operaciones tiene los permisos de Distribución, Almacén, Logística y Producción
JOP_TODO_ROLE = "JEFE_OPERACIONES"
JOP_TODO_AREAS = ["Distribución", "Almacén", "Logística", "Producción"]
# V227: «recuerda que el Jefe de Operaciones puede visualizar todo lo de las demás áreas y ejecutar todo también»:
# todas las áreas, salvo Sistemas (usuarios, configuración, integraciones) y Gerencia (decisiones de Gerencia General)
JOP_TODO_AREAS = JOP_TODO_AREAS + ["Calidad", "Comercial", "Compras", "Importaciones", "Mantenimiento", "Seguridad",
                                   "Facturación", "Finanzas", "Gestión Humana", "Operaciones"]
JOP_TODO_FUENTE = ("Observaciones del usuario del 16-dic-2026 (V190): «Jefatura de Operaciones… ejecutar todo de todos "
                   "los perfiles de distribución, almacén, logística y producción… ¿en todo el sistema? Sí»")


# --- V195 (16-dic-2026): editar lo ya guardado en el picking, con autorización
V195 = "Observaciones del usuario del 16-dic-2026 (V195)"
_F195 = (f"{V195}: «editar lo ya guardado en picking bajo autorización de líder operativo, coordinador de almacén, "
         "supervisor de almacén, jefe de logística, jefe de operaciones; cualquiera puede autorizar»")
_AUT195 = ["LIDER_ALMACEN", "ASIST_ALMACEN", "COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN", "JEFE_LOGISTICA",
           "JEFE_OPERACIONES"]  # V66: el Asistente de Almacén tiene todo lo del Líder
PERMISSIONS += [("picking.autorizar_correccion",
                 "Autorizar la corrección de lo ya picado (lote, cantidad, fecha de producción y de vencimiento)",
                 "Almacén", "aprobacion")]
for _r in _AUT195:
    if not any(x[0] == "picking.autorizar_correccion" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("picking.autorizar_correccion", "DEFINIDO", _F195))
ALERT_TYPES += [
    ("PICKING_CORRECCION_SOLICITADA", "Autorizar corrección de lo ya picado", "Almacén", "Picking", "ALTA", list(_AUT195),
     "DEFINIDO", _F195, "Un auxiliar pide cambiar el lote, la cantidad o las fechas de lo que ya registró en el picking.",
     False),
    ("PICKING_CORRECCION_RESUELTA", "Corrección del picking autorizada o rechazada", "Almacén", "Picking", "MEDIA", [],
     "DEFINIDO", _F195, "Se avisa a quien pidió la corrección.", False),
]
ALERT_INFORMATIVAS = set(ALERT_INFORMATIVAS) | {"PICKING_CORRECCION_RESUELTA"}
PARAMS = [(k, dict(v, PICKING_CORRECCION_SOLICITADA=list(_AUT195)), *rest) if k == "tareas_del_cargo" else (k, v, *rest)
          for k, v, *rest in PARAMS]
PARAMS_AGREGAR += [("tareas_del_cargo", {"PICKING_CORRECCION_SOLICITADA": list(_AUT195)}, _F195)]


# --- V202 (16-dic-2026): fecha de despacho desde SAP y picking de todas las OV del despacho
V202 = "Observaciones del usuario del 16-dic-2026 (V202)"
_F202 = (f"{V202}: «hay OV que se han cambiado fechas de despacho en el SAP por parte de Comercial y no se ve reflejado "
         "en el módulo… debes validar que todo se esté actualizando según el SAP»")
ALERT_TYPES += [
    ("OV_FECHA_CAMBIADA_SAP", "Fecha de despacho de la OV cambiada en SAP", "Almacén", "OV", "MEDIA",
     ["LIDER_ALMACEN", "ASIST_ALMACEN", "COORD_ALMACEN", "COORD_ALMACEN_MP", "COORD_DISTRIBUCION", "ASIST_DISTRIBUCION"],
     "DEFINIDO", _F202, "La OV tomó la nueva fecha de SAP; su picking no iniciado se movió a esa fecha.", False),
]
ALERT_INFORMATIVAS = set(ALERT_INFORMATIVAS) | {"OV_FECHA_CAMBIADA_SAP"}
PARAMS += [
    ("picking_programar_dias", 7, "int", "Almacén",
     "Días hacia adelante (por fecha de despacho) en que se programa el picking de las OV que se pueden picar y aún no lo "
     "tienen (también con cobertura incompleta).", "DEFINIDO", _F202),
]


# --- V205 (16-dic-2026): cambios de cantidades/productos de SAP se aplican; con picking iniciado, aviso y alerta
V205 = "Observaciones del usuario del 16-dic-2026 (V205)"
ALERT_TYPES += [
    ("OV_CAMBIO_SAP_PICKING", "OV cambiada en SAP con el picking iniciado", "Almacén", "OV", "ALTA",
     ["COORD_LOGISTICA", "LIDER_ALMACEN", "ASIST_ALMACEN", "JEFE_LOGISTICA", "JEFE_OPERACIONES", "COORD_DISTRIBUCION"],
     "DEFINIDO", f"{V205}: «desde que inicia el picado… alerta a coordinador de logística, líder operativo, asistente de "
     "almacén, jefe de logística, jefatura de operaciones, coordinador de distribución… e ir mapeando un reporte»",
     "Comercial cambió en SAP cantidades o productos de una OV que ya se está picando: revisar el picking.", False),
]


# --- V206 (16-dic-2026): GR/MP necesarios = unidades × presentación (kg) + merma
V206 = "Observaciones del usuario del 16-dic-2026 (V206)"
PARAMS += [
    ("merma_pendiente_pct", 3, "float", "Producción",
     "Merma (%) que se suma al grano (MP/GR) necesario para producir lo pendiente cuando el producto no tiene merma "
     "registrada en sus partes de producción ni en el maestro.", "DEFINIDO",
     f"{V206}: «debes multiplicar unidades por presentación… incluye merma aprox de 3% o la promedio que tengas registrado»"),
    ("merma_pendiente_dias", 180, "int", "Producción",
     "Días hacia atrás de partes de producción terminados con que se calcula la merma promedio de cada producto.",
     "DEFINIDO", f"{V206}"),
]


# --- V210 (16-dic-2026): logo de la marca en el picking manual
V210 = "Observaciones del usuario del 16-dic-2026 (V210)"
PARAMS += [
    ("logos_marca", {}, "dict", "Comercial",
     "Logo de cada marca (nombre de la marca → archivo de imagen) que se muestra en el picking en lugar del nombre.",
     "DEFINIDO", f"{V210}: «en vez de eso de CANTACLARO sería mejor poner el logo de la marca que se pide»"),
]


# --- V216 (16-dic-2026): límite de picking por peso del pedido y riesgo de no entregar
V216 = "Observaciones del usuario del 16-dic-2026 (V216)"
_F216 = (f"{V216}: «el límite del picking para pedidos que superen los 3 tn es tres días hábiles antes del despacho, "
         "para pedidos menores a esa tonelada es 2 días antes»")
PARAMS += [
    ("picking_umbral_kg", 3000, "float", "Almacén",
     "Peso del pedido (kg pendientes) por encima del cual el picking se programa con más anticipación.", "DEFINIDO", _F216),
    ("picking_dias_habiles_mayor", 3, "int", "Almacén",
     "Días hábiles antes del despacho en que se programa el picking de los pedidos que superan el umbral de peso.",
     "DEFINIDO", _F216),
    ("picking_dias_habiles_menor", 2, "int", "Almacén",
     "Días hábiles antes del despacho en que se programa el picking de los pedidos que no superan el umbral de peso.",
     "DEFINIDO", _F216),
]
PARAMS += [
    ("plan_respaldos", [], "list", "Producción",
     "Planes de Producción subidos en PDF o imagen como respaldo de la semana: [{semana, archivo, nombre, user, ts}].",
     "DEFINIDO", f"{V216}: «acá debe permitir también subir en PDF o imagen»"),
]
V217 = "Observaciones del usuario del 16-dic-2026 (V217)"
PARAMS += [
    ("plan_auto_capacidades", {}, "dict", "Producción",
     "Ajustes de la capacidad por día de cada línea para la planificación automática (por defecto, las cuotas de la "
     "hoja del Jefe de Producción: Truer 24 000 kg, IQ+ 28 000 kg, Raumak 1 y 2 46 080 und, Raumak 3 5 760 und, "
     "Famipack 19 200 und, envasado manual 500 G 1 440 und y 5 KG 2 400 und, selección manual 2 400 kg).",
     "DEFINIDO", f"{V217}: «toma la capacidad que dice la hoja y selección manual… el histórico»"),
]


# --- V219 (17-dic-2026): datos de la guía de remisión en la pre-guía y su envío a SAP
V219 = "Observaciones del usuario del 17-dic-2026 (V219)"
PARAMS += [
    ("guia_interna_ultimo", None, "int", "Distribución",
     "Último número usado de la guía interna (serie 001, una sola para todos). El módulo da el siguiente al crear la guía "
     "en SAP, para que dos personas no saquen el mismo número.", "PENDIENTE",
     f"{V219}: «es una sola serie para todos, pero luego vemos ello»"),
]


# --- V221 (17-dic-2026): rastreo de navieras por BL
V221 = "Observaciones del usuario del 17-dic-2026 (V221)"
_F221 = (f"{V221}: «que se actualice automáticamente sin errores y que Operaciones esté enterado»; la alerta a gerentes, "
         "jefatura de operaciones, jefatura de logística, coordinador de logística, supervisor de almacén 1524 y 1560")
_NAV = ["GERENCIA_GENERAL", "GERENCIA_OPERACIONES", "JEFE_OPERACIONES", "JEFE_LOGISTICA", "COORD_LOGISTICA",
        "SUPERV_ALMACEN", "IMPORTACIONES"]
ALERT_TYPES += [
    ("IMPORT_ETA_CAMBIADA", "La naviera cambió la fecha de llegada (ETA)", "Importaciones", "Seguimiento", "ALTA", _NAV,
     "DEFINIDO", _F221, "La ETA del BL se movió: revisar retiro, almacén y lo que depende de esa importación.", False),
    ("IMPORT_ROLEO", "Posible roleo: cambió la nave del BL", "Importaciones", "Seguimiento", "ALTA", _NAV,
     "DEFINIDO", _F221, "La naviera cambió la nave del embarque: la carga pudo quedar para la siguiente salida.", False),
    ("IMPORT_NAVIERA_SIN_DATO", "Importación sin dato de la naviera", "Importaciones", "Seguimiento", "MEDIA",
     ["IMPORTACIONES", "COORD_LOGISTICA"], "DEFINIDO", _F221,
     "Hace días que no hay ETA de la naviera para el BL: revisar el portal y registrarla a mano.", False),
]
PARAMS += [
    ("navieras_api", {"MSC": {"base": ""}, "HLAG": {"base": ""}, "ONE": {"base": ""}, "ZIM": {"base": ""},
                      "EGLV": {"base": ""}, "CMA": {"base": ""}}, "dict", "Importaciones",
     "URL del API de rastreo (DCSA Track & Trace) de cada naviera; se obtiene al registrarse en su portal. La clave va "
     "en la variable de entorno del servidor NAVIERA_<CODIGO>_HEADERS (JSON con las cabeceras), nunca aquí.",
     "PENDIENTE", _F221),
    ("navieras_horas_consulta", 12, "float", "Importaciones",
     "Cada cuántas horas se consulta a la naviera cada BL en tránsito (recomendado 12: dos veces al día).", "DEFINIDO",
     f"{V221}: «tú proponme lo más recomendado para no gastar tantos toques»"),
    ("navieras_dias_sin_dato", 3, "int", "Importaciones",
     "Días sin ETA de la naviera (API o manual) tras los que se avisa a Importación y Coordinación de Logística.",
     "DEFINIDO", _F221),
]


# --- V228 (17-dic-2026): casuísticas del picking con el inventario sin sincerar
V228 = "Observaciones del usuario del 17-dic-2026 (V228)"
_F228 = (f"{V228}: «el inventario es un caos, no está sincerado… que les deje picar con normalidad porque si no no vamos "
         "a poder avanzar, pero todo registrando como el historial»")
ALERT_TYPES += [
    ("PICKING_LOTE_CON_AVISO", "Lote picado con aviso: revisarlo al validar", "Almacén", "Picking", "ALTA",
     ["LIDER_ALMACEN", "ASIST_ALMACEN", "SUPERV_ALMACEN", "COORD_ALMACEN", "JEFE_OPERACIONES"], "DEFINIDO",
     f"{V228}: «picar normal pero la alerta le llega al encargado que valida para que tenga en cuenta al validar»",
     "Se picó un lote bloqueado por Calidad o fuera de la vida útil que pide el cliente: revisarlo al validar.", False),
    ("PICKING_EAN_NO_REGISTRADO", "EAN escaneado que no está registrado", "Sistemas", "Picking", "ALTA",
     ["SISTEMAS"], "DEFINIDO", f"{V228}: «el 5 solo avisa al escanear y me debe llegar a mí, al área de Sistemas»",
     "Se escaneó un código de barras que no está en el maestro de EAN: registrarlo para que no vuelva a pasar.", False),
    ("PICKING_FECHAS_STICKER", "Fechas del sticker distintas a SAP o lote sin fechas", "Almacén", "Inventario", "MEDIA",
     ["COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_CALIDAD", "JEFE_CALIDAD", "JEFE_OPERACIONES"], "DEFINIDO", _F228,
     "El sticker dice otra FP o FV que SAP, o el lote no tiene fechas: corregirlas en SAP.", False),
]
PARAMS += [
    ("picking_permitir_lote_observado", True, "bool", "Almacén",
     "Permitir picar un lote bloqueado por Calidad o fuera de la vida útil del cliente (queda registrado, avisa a quien "
     "valida y, si está bloqueado, la guía espera que Calidad lo libere). No se permite vencido ni restringido para el "
     "cliente.", "DEFINIDO", _F228),
]
PARAMS += [
    ("picking_avance_dias", 7, "int", "Almacén",
     "Días hacia adelante que muestra «Avance del picking por cliente» (sin pasar del fin de mes; mañana siempre).",
     "DEFINIDO", f"{V228}: «que solo salga por el día actual, por mañana y próximos cercanos del mes»"),
]


# --- V229 (17-dic-2026): más casuísticas del picking
V229 = "Observaciones del usuario del 17-dic-2026 (V229)"
_F229 = (f"{V229}: «el 10… puede dejar de recomendarse pero a la 3.ª vez quizá, o quizá luego lo rellenen ese lote con más "
         "porque se olvidaron de registrar… hay que mejorar esa lógica»")
ALERT_TYPES += [
    ("PICKING_LOTE_SIN_FISICO", "El picking reporta que no hay el lote en físico", "Almacén", "Inventario", "ALTA",
     ["COORD_ALMACEN", "COORD_ALMACEN_MP", "SUPERV_ALMACEN", "JEFE_LOGISTICA", "JEFE_OPERACIONES"], "DEFINIDO", _F229,
     "SAP tiene stock del lote, pero en físico no está: contar. A la 3.ª vez deja de recomendarse.", False),
    ("PICKING_SOBRANTE", "Sobrante del picking: devolver a su ubicación", "Almacén", "Picking", "MEDIA",
     ["LIDER_ALMACEN", "ASIST_ALMACEN", "SUPERV_ALMACEN"], "DEFINIDO", f"{V229}: casos de picking (sobrante)",
     "Se picó más de lo pedido: devolver el sobrante a su ubicación.", False),
]
PARAMS += [
    ("picking_no_hay_veces", 3, "int", "Almacén",
     "Avisos «no hay en físico» (en pickings distintos y con la misma cantidad en SAP) tras los que el lote deja de "
     "recomendarse hasta que Inventarios lo cuente o SAP traiga otra cantidad.", "DEFINIDO", _F229),
    ("picking_tolerancia_kg_pct", 2, "float", "Almacén",
     "Tolerancia (%) del peso real frente a lo pedido en el picking de productos en kilos (granel o sacos).", "DEFINIDO",
     f"{V229}: casos de picking (peso real del granel)"),
]


# --- V230 (17-dic-2026): sticker ilegible en el picking → se separa para desmontaje
V230 = "Observaciones del usuario del 17-dic-2026 (V230)"
ALERT_TYPES += [
    ("PICKING_STICKER_ILEGIBLE", "Producto con sticker ilegible separado para desmontaje", "Almacén", "Picking", "MEDIA",
     ["LIDER_ALMACEN", "ASIST_ALMACEN", "COORD_ALMACEN", "SUPERV_ALMACEN", "JEFE_OPERACIONES"], "DEFINIDO",
     f"{V230}: «en el caso de sticker ilegible no se pica y se separa para desmontaje… se reporta, se separa y se deriva "
     "a desmontaje; se manda a reprocesar para ser granel o vender como merma»",
     "No se pica: registrar el desembalaje (motivo «Sticker ilegible») para reprocesarlo a granel o venderlo como merma.",
     False),
]


# --- V237 (18-dic-2026): alertas con el cliente y su conjunto de OV; cambio de SAP → volver a picar lo cambiado
V237 = "Observaciones del usuario del 18-dic-2026 (V237)"
ALERT_TYPES += [
    ("OV_CAMBIO_SAP_PREGUIA", "OV cambiada en SAP con la pre-guía en proceso", "Almacén", "OV", "ALTA",
     ["COORD_LOGISTICA", "LIDER_ALMACEN", "ASIST_ALMACEN", "JEFE_LOGISTICA", "JEFE_OPERACIONES", "COORD_DISTRIBUCION",
      "ASIST_DISTRIBUCION"], "DEFINIDO",
     f"{V237}: «en caso que esté en proceso de pre-guía debería salir alerta urgente si es fecha y cambios de cantidad»",
     "Comercial cambió la OV en SAP (cantidades o fecha) y ya tiene pre-guía: corregir la pre-guía y lo picado antes de "
     "registrar la guía.", False),
]
PARAMS += [
    ("alertas_titulo_cliente", True, "bool", "General",
     "Las alertas de una OV muestran el nombre del cliente y sus OV del mismo despacho (p. ej. «CLIENTE · OV 1, 2») en "
     "lugar de solo el número de OV.", "DEFINIDO",
     f"{V237}: «en alertas no debería salir el número de OV, debería salir el nombre del cliente del pedido con su "
     "conjunto de OV»"),
    ("ov_cambio_sap_repicar", True, "bool", "Almacén",
     "Si Comercial cambia en SAP la cantidad de un producto con el picking iniciado (y sin pre-guía), se borra lo picado "
     "de ese producto y se vuelve a picar (lo demás de la OV no se toca).", "DEFINIDO",
     f"{V237}: «en ítem que se ha actualizado ya sea sumado o restado, que se borre todo el progreso y vuelva a hacer el "
     "picking»"),
]


# --- V241 (18-dic-2026): rol de la encargada de Selección Manual (solo registra la línea SEL. MANUAL)
V241 = "Pedido del usuario del 18-dic-2026 (V241)"
ROLES += [("ASIST_PROD_SEL_MANUAL", "Asistente de Producción – Selección Manual", "Producción", V241,
           "Registra solo los partes de la línea de selección manual (como la hoja «SEL. MANUAL») y consulta stock y "
           "reservas, lotes y variantes, producto fumigado almacenado, rotación y stock de seguridad, y pide movimientos "
           "punto a punto.")]
PERMISSIONS.append(("produccion.sel_manual", "Registrar el parte de la línea de selección manual (hoja «SEL. MANUAL»)",
                    "Producción", "edicion"))
ROLE_PERMISSIONS["ASIST_PROD_SEL_MANUAL"] = [
    (p, "DEFINIDO", f"{V241}: «solo lo básico, stock y reservas, lotes y variantes, producto fumigado almacenado, rotación "
                    "y stock de seguridad, movimientos punto a punto… solo registrar línea de selección manual»")
    for p in ("dashboard.ver", "alertas.ver", "stock.ver", "movimiento.solicitar", "produccion.sel_manual")]
for _r in ("JEFE_PRODUCCION", "ASIST_PRODUCCION"):
    ROLE_PERMISSIONS.setdefault(_r, []).append(("produccion.sel_manual", "DEFINIDO", V241))


# --- V248 (18-dic-2026): cliente en el informe de recepción de contenedores
V248 = "Pedido del usuario del 18-dic-2026 (V248)"
PARAMS += [
    ("contenedores_clientes", [], "list", "Almacén",
     "Clientes añadidos desde el informe de recepción de contenedores porque no estaban entre los clientes de SAP del "
     "módulo (no son clientes comerciales: esos los crea Comercial con su RUC).", "DEFINIDO",
     f"{V248}: «recepción de contenedores debe poder colocarse de manera escrita o de la data del SAP el cliente o añadir "
     "un cliente si no se encuentra»"),
]


# --- V250 (18-dic-2026): casuísticas de picking (OV anulada con el picking iniciado; producto que vuelve a 0)
V250 = "Pedido del usuario del 18-dic-2026 (V250)"
ALERT_TYPES += [
    ("PICKING_DEVOLVER_OV_ANULADA", "OV anulada o cerrada con el picking iniciado: devolver al rack", "Almacén", "Picking",
     "ALTA", ["LIDER_ALMACEN", "ASIST_ALMACEN", "SUPERV_ALMACEN", "COORD_ALMACEN", "COORD_ALMACEN_MP"], "DEFINIDO",
     f"{V250}: «sigue pensando más casuísticas para picking y resuélvelas todas»",
     "Comercial anuló o cerró la OV cuando ya se había picado: devolver a su ubicación lo separado.", False),
]


# --- V251 (18-dic-2026): avisos del parte de selección manual al Jefe y al Asistente de Producción
V251 = "Pedido del usuario del 18-dic-2026 (V251)"
ALERT_TYPES += [
    ("SEL_MANUAL_REGISTRADA", "Selección manual registrada", "Producción", "Partes", "MEDIA",
     ["JEFE_PRODUCCION", "ASIST_PRODUCCION"], "DEFINIDO",
     f"{V251}: «cuando llene la información debe ser notificado con alerta a ellos (Jefe y Asistente de Producción)»",
     "La encargada de selección manual registró una selección (grano, lote, kg, desmedro, selectoras).", False),
    ("SEL_MANUAL_TERMINADA", "Selección manual terminada: liquidar", "Producción", "Partes", "MEDIA",
     ["JEFE_PRODUCCION", "ASIST_PRODUCCION"], "DEFINIDO", f"{V251}: aviso al terminar la selección (falta liquidar)",
     "La encargada marcó que terminó la selección: falta liquidarla.", False),
]
ALERT_INFORMATIVAS = set(ALERT_INFORMATIVAS) | {"SEL_MANUAL_REGISTRADA"}


# --- V256 (19-dic-2026): OF de SAP en el parte (queda liquidado) y alerta si pasa un día sin OF
V256 = "Pedido del usuario del 19-dic-2026 (V256)"
ALERT_TYPES += [
    ("PARTE_SIN_OF", "Parte de producción sin orden de fabricación", "Producción", "Partes", "ALTA",
     ["JEFE_PRODUCCION", "ASIST_PRODUCCION"], "DEFINIDO",
     f"{V256}: «llegue alerta si pasa un día y no registran orden de fabricación»",
     "El parte terminó hace más de un día y aún no tiene OF: liquidarlo en SAP y registrar la OF.", False),
]
PARAMS += [
    ("parte_of_horas_alerta", 24, "int", "Producción",
     "Horas desde que termina un parte de producción sin número de orden de fabricación (OF) tras las que se avisa al "
     "Jefe y a los Asistentes de Producción.", "DEFINIDO", f"{V256}: alerta si pasa un día sin OF"),
]


# --- V257 (19-dic-2026): eliminar registros de Calidad con aprobación de la Jefatura
V257 = "Pedido del usuario del 19-dic-2026 (V257)"
PERMISSIONS.append(("calidad.eliminar_solicitar", "Pedir eliminar un registro de Calidad (con motivo)", "Calidad", "edicion"))
PERMISSIONS.append(("calidad.eliminar_aprobar", "Aprobar o hacer la eliminación de un registro de Calidad", "Calidad",
                    "aprobacion"))
ROLE_PERMISSIONS.setdefault("SUPERV_CALIDAD", []).append(
    ("calidad.eliminar_solicitar", "DEFINIDO", f"{V257}: «que el supervisor de calidad pueda eliminar registrando un motivo»"))
ROLE_PERMISSIONS.setdefault("JEFE_CALIDAD", []).append(
    ("calidad.eliminar_aprobar", "DEFINIDO", f"{V257}: «le llegue la solicitud al jefe de calidad; con su aprobación se elimina»"))
ALERT_TYPES += [
    ("CALIDAD_ELIMINAR_REGISTRO", "Aprobar la eliminación de un registro de Calidad", "Calidad", "Registros", "MEDIA",
     ["JEFE_CALIDAD"], "DEFINIDO", f"{V257}: solicitud de eliminación de la Supervisión de Calidad",
     "La Supervisión de Calidad pide eliminar un registro: aprobar (se elimina) o rechazar.", False),
]
# V262 (19-dic-2026): «elimina la solicitud de autorización del jefe de calidad; que lo pueda hacer o autorizar el
# supervisor de calidad registrando siempre un motivo»: la Supervisión de Calidad también elimina directamente
ROLE_PERMISSIONS.setdefault("SUPERV_CALIDAD", []).append(
    ("calidad.eliminar_aprobar", "DEFINIDO", "Pedido del usuario del 19-dic-2026 (V262): la Supervisión de Calidad "
     "elimina (o autoriza) registros con motivo, sin pedir autorización a la Jefatura"))


# --- V263 (19-dic-2026): Movimientos punto a punto: filtro por etapa, tabla, productividad e incidencias
V263 = "Pedido del usuario del 19-dic-2026 (V263)"
ALERT_TYPES += [
    ("MOVIMIENTO_INCIDENCIA", "Incidencia en un movimiento punto a punto", "Almacén", "Movimientos", "MEDIA",
     _ALM + ["MONTACARGUISTA"], "DEFINIDO", f"{V263}: «registro de incidencias»",
     "Se registró una incidencia (demora, carga dañada, derrame…) en un movimiento; avisa también a quien lo solicitó.",
     False),
]
PARAMS += [
    ("movimiento_incidencia_tipos", ["Demora", "Carga dañada", "Derrame", "Montacarga o equipo averiado",
                                     "Punto de origen o destino bloqueado", "Falta personal o equipo", "Otro"], "list",
     "Almacén", "Tipos de incidencia que se pueden registrar en un movimiento punto a punto.", "DEFINIDO",
     f"{V263}: «registro de incidencias»"),
]


# --- V265 (19-dic-2026): ¿el parte se liquidó en SAP? y a qué hora, frente a cuando terminó
V265 = "Pedido del usuario del 19-dic-2026 (V265)"
PARAMS += [
    ("parte_liq_sap_minutos", 30, "int", "Producción",
     "Cada cuántos minutos se revisa en SAP (solo lectura) si los partes pendientes ya se liquidaron.", "DEFINIDO",
     f"{V265}: «validar si se liquidó en SAP y traer la hora»"),
    ("parte_liq_sap_dias", 15, "int", "Producción",
     "Días hacia atrás de partes pendientes que se revisan en SAP para ver si ya se liquidaron.", "DEFINIDO",
     f"{V265}: revisión de la liquidación en SAP"),
]


# --- V267 (21-dic-2026): páginas lentas para Sistemas
PARAMS += [
    ("pagina_lenta_seg", 1.5, "float", "Sistemas",
     "Segundos desde los que una página se anota como lenta en «Sistemas → Páginas lentas».", "DEFINIDO",
     "Pedido del usuario del 21-dic-2026 (V267): «ver por qué tanto se demoran las pantallas de carga»"),
    ("pagina_lenta_max", 3000, "int", "Sistemas", "Cuántas páginas lentas se guardan como máximo (las últimas).",
     "DEFINIDO", "V267"),
]
PARAMS += [
    ("alerta_estado_cache_seg", 30, "int", "Sistemas",
     "V287: segundos que se reusa, por usuario, el número de alertas y el aviso de nuevas (aunque cambien). Más alto = "
     "pantallas más rápidas; las alertas nuevas aparecen con ese retraso como máximo. 0 = sin reusar.", "DEFINIDO",
     "Pedido del usuario del 21-dic-2026: «Páginas lentas» (alertas/estado.json 2049 veces, 6 s en promedio)"),
]
PARAMS += [
    ("apodos_personal", {}, "json", "Distribución",
     "V306: apodos del personal para la programación de rutas: {\"APODO\": \"Nombre como está registrado\"}. Ej.: "
     "{\"TERRY\": \"Juan Pérez\"}. Al subir el Excel o elegir en «Armar programación», el apodo se reconoce como esa "
     "persona (chofer o auxiliar).", "DEFINIDO",
     "Pedido del usuario del 22-dic-2026: «Terry sí está pero está con otro apodo»"),
]
PARAMS += [
    ("alertas_dias_visibles", 15, "int", "Sistemas",
     "V309: días que se ven las alertas en las listas y el contador (abiertas o cerradas); las más antiguas quedan "
     "guardadas (historial, informes y auditoría) y se ven filtrando por fechas. Las programadas (código con PROGRAM) se "
     "ven siempre. 0 = sin límite.", "DEFINIDO",
     "Pedido del usuario del 22-dic-2026: «que solo se quede aprox. 15 días, a menos que sean programadas» (ocultar, no borrar)"),
    ("alertas_tipos_siempre_visibles", ["LOTE_POR_LIQUIDAR"], "json", "Sistemas",
     "V309: tipos de alerta que se ven siempre aunque tengan más de «alertas_dias_visibles» días (además de las "
     "programadas). Por defecto, los lotes por liquidar (la pre-guía los sigue esperando).", "DEFINIDO",
     "Pedido del usuario del 22-dic-2026: «Lotes siempre visibles»"),
]
# V309: «Lotes siempre visibles»: si ya se creó vacío, pasa a incluir los lotes por liquidar (una sola vez)
PARAMS_CAMBIO.append(("alertas_tipos_siempre_visibles", [], ["LOTE_POR_LIQUIDAR"],
                      "V309: «Lotes siempre visibles» (22-dic-2026)"))
PARAMS += [
    ("sap_campo_canal_ov", "", "str", "Sistemas",
     "V326: nombre técnico del campo de la orden de venta de SAP donde se registra el canal (p. ej. un campo de usuario "
     "U_…). Vacío = el módulo lo detecta solo en una muestra de órdenes (un campo cuyo nombre contenga «CANAL»).",
     "DEFINIDO", "Usuario 22-dic-2026: «esa información la tienes en cada orden del SAP, ahí se coloca canal»"),
    ("sap_canal_ov", {}, "json", "Sistemas",
     "V326: canal de cada orden de venta leído de SAP ({número de OV: canal}); lo llena la lectura de SAP (solo lectura).",
     "DEFINIDO", "Usuario 22-dic-2026: «esa información la tienes en cada orden del SAP, ahí se coloca canal»"),
]
PARAMS += [
    ("guia_envio_sap_manual", True, "bool", "Distribución",
     "V329: al validar la pre-guía, la guía NO se manda sola a SAP: queda «por enviar» para completar serie, transporte, "
     "placa, conductor, OC y comentario, y se envía con «Enviar a SAP». Falso = como antes (se envía al validar).",
     "DEFINIDO", "Usuario 22-dic-2026: «al validar debería salir para completar lo que falta y recién enviar a SAP»"),
]
# V334: «mira, no trae el mismo comentario»: el de SAP es solo «Basado en Pedidos de cliente N.»; la OC va en «Referencia
# Serie / N.°». Si el formato sigue siendo el anterior, pasa al de SAP (una sola vez)
PARAMS_CAMBIO.append(("guia_comentario_formato", "{oc} {producto} Basado en Pedidos de cliente {ov}.",
                      "Basado en Pedidos de cliente {ov}.", "V334: comentario igual que SAP (22-dic-2026)"))
PARAMS += [
    ("guia_transportista_propio", {"codigo": "P20517540341", "nombre": "CORPORACION PRODUCTIVA SOCIEDAD ANONIMA CERRADA",
                                   "ruc": "20517540341", "direccion": "AV. AVIACION NRO. 1560"}, "json", "Distribución",
     "V339: datos del transportista que van a la guía en SAP cuando el transporte es PRIVADO (nuestras unidades). Con "
     "transporte público no se envía nada del transportista.", "DEFINIDO",
     "Usuario 22-dic-2026: «cuando es transporte privado va todo (imagen de SAP); cuando es público no rellena nada»"),
]
PARAMS += [
    ("sap_canal_ov_relleno", False, "bool", "Sistemas",
     "V346: ya se leyó de SAP el canal de todas las OV del periodo (lectura liviana inicial).", "DEFINIDO", "QA 22-dic-2026"),
]
PARAMS += [
    ("reserva_un_solo_lote", True, "bool", "Almacén",
     "V351: al reservar una OV, si un lote alcanza para todo lo pedido del producto se reserva solo ese (el que vence "
     "primero entre los que alcanzan), en vez de repartir en varios lotes.", "DEFINIDO",
     "Usuario 23-dic-2026: «solo recomienda al que sí alcance el 100 %»"),
    ("picking_partido_sin_lote", True, "bool", "Almacén",
     "V351: si lo reservado de un producto está repartido en 2 o más lotes y aún no se picó, el picking no muestra esos "
     "lotes: sale «sin lote recomendado» y el auxiliar elige el lote que tiene en la mano.", "DEFINIDO",
     "Usuario 23-dic-2026: «si ningún lote alcanza, mejor no muestres lote recomendado porque se confunden»"),
]
PARAMS += [
    ("liquidacion_sap_automatica", True, "bool", "Producción",
     "V357: desde el parte terminado se crea en SAP la liquidación completa (orden de fabricación liberada, emisión con "
     "lotes tipo 10, recibo con lote PT tipo 19 y cierre), como en el video de la asistente. Requiere además la escritura "
     "en SAP habilitada.", "DEFINIDO", "Autorizado por el usuario el 23-dic-2026: «te autorizo que en SAP se haga la liquidación»"),
]
PARAMS += [
    ("parte_tolerancia_rendimiento_pct", 2, "float", "Producción",
     "V359: margen sobre 100 % para el rendimiento y el OEE del parte antes de considerarlos imposibles (dato mal escrito).",
     "DEFINIDO", "Usuario 23-dic-2026: «revisa ese porcentaje, por qué sale 104, 1797, 339»"),
    ("parte_bloquear_imposibles", True, "bool", "Producción",
     "V359: al finalizar un parte con rendimiento u OEE mayor que 100 % (+ margen), no se guarda hasta corregir el dato.",
     "DEFINIDO", "Usuario 23-dic-2026"),
]
PARAMS += [
    ("parte_envasado_datos_liquidacion", False, "bool", "Producción",
     "V361: al finalizar un parte de envasado son obligatorios el lote PT, su vencimiento, el lote MP y el turno (los usa "
     "la liquidación en SAP). V386: por ahora NO (lo que falte se pide al revisar la liquidación).", "DEFINIDO",
     "Usuario 23-dic-2026: «sí, obligatorios»; 28-dic-2026: «que no sea obligatorio por ahora»"),
]
PARAMS_CAMBIO.append(("parte_envasado_datos_liquidacion", True, False,
                      "V386 (usuario 28-dic-2026): «que no sea obligatorio por ahora; si faltan datos, antes de enviar la "
                      "liquidación que salgan los campos que faltan»"))
PARAMS += [
    ("parte_duracion_minima_min", 10, "int", "Producción",
     "V395: un parte que duró menos de estos minutos (iniciado y finalizado casi a la vez, registrado después) no calcula "
     "OEE ni velocidad y avisa que se corrijan la hora de inicio y de fin. No impide finalizar.", "DEFINIDO",
     "Usuario 28-dic-2026: «OEE 3708 %, 525 %: ¿está bien? revisa»"),
]
# V404: picking avanzado recomendado (propuesto al 100 %, solo se edita lo distinto; foto de la hoja física)
PERMISSIONS.append(("picking.avanzado", "Picking avanzado: confirmar el picking propuesto al 100 % (con lo editado) con la "
                                        "foto de la hoja física", "Almacén", "edicion"))
for _r in ("LIDER_ALMACEN", "ASIST_ALMACEN", "SUPERV_ALMACEN", "COORD_ALMACEN", "COORD_ALMACEN_MP"):
    if not any(x[0] == "picking.avanzado" for x in ROLE_PERMISSIONS.setdefault(_r, [])):
        ROLE_PERMISSIONS[_r].append(("picking.avanzado", "DEFINIDO",
                                     "Usuario 28-dic-2026 (V404): «solo supervisor, asistente de almacén y líder operativo»"))
