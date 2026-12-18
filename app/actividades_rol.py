"""V85 (30-nov-2026): «Mis actividades» en el Inicio. Lo que cada perfil está encargado de registrar en el módulo, con el
enlace a la pantalla donde lo hace (el mismo paso a paso del manual, sección 11). Solo se muestran las pantallas que el
usuario puede abrir con su perfil. Las tareas y alertas del día siguen apareciendo aparte, en «Mis tareas»."""

_COM_EJE = [
    ("Registrar las OV con la orden de compra del cliente", "com.order_new"),
    ("Seguir el estado de mis OV (preparación, carga, ruta, entrega)", "com.order_status"),
    ("Registrar oportunidades y cotizaciones", "com.opportunities"),
    ("Revisar mi proyección y lo vendido y despachado", "v23.demand"),
]
_COM_ASIS = [
    ("Registrar OV (con su OC)", "com.order_new"),
    ("Regularizar OV atendidas sin registro previo", "com.regularization"),
    ("Cargar OV desde SAP (Excel)", "com.sap_excel_upload"),
    ("Mantener los datos de los clientes (correos, estiba, condiciones)", "com.customer_list"),
]
_COM_JEFE = [
    ("Aprobar precios de mercado", "com.market_approve"),
    ("Actualizar listas de precios", "com.prices"),
    ("Decidir los clientes sin movimiento (18 meses)", "v30.inactive_customers"),
    ("Revisar notas de crédito sobre OV", "v29.credit_notes"),
    ("Revisar facturas de reserva sin entrega", "v30.reserve_invoices"),
    ("Seguir el embudo comercial", "v22.funnel"),
]
_GER = [
    ("Atender la bandeja de gerencia (decisiones pendientes)", "main.alerts_management"),
    ("Revisar cómo va la empresa", "v24.company"),
    ("Revisar el nivel de servicio (OTIF a la salida, fill rate)", "seg.service"),
    ("Revisar informes", "rep.home"),
]
_ALM_COORD = [
    ("Programar el picking del día", "alm.picking_schedule"),
    ("Registrar ingresos a almacén", "alm.entries"),
    ("Registrar y seguir traslados", "alm.transfers"),
    ("Entregar a Producción los materiales del plan", "prod.plan_materials"),
    ("Abrir y validar conteos físicos", "alm.counts"),
    ("Registrar desembalajes de PT", "alm.unpackings"),
    ("Revisar pedidos de última hora y fuera de horario", "alm.late_orders"),
]
_ALM_SUP = [
    ("Registrar ubicaciones de los lotes", "alm.stock"),
    ("Cambiar el estado de lotes", "alm.lot_review"),
    ("Registrar reempaques", "alm.repacks"),
    ("Registrar movimientos punto a punto", "sup.moves"),
    ("Entregar a Producción los materiales del plan", "prod.plan_materials"),
    ("Revisar indicadores de pedidos y operación", "alm.indicators"),
]
_ALM_AUX = [
    ("Preparar el picking", "com.preparation"),
    ("Probar el escaneo con el celular o la pistola RF", "alm.scan_practice"),
    ("Registrar lo contado en los conteos abiertos", "alm.counts"),
    ("Recibir devoluciones", "v22.returns"),
    ("Cargar las unidades (checklist de carga por guía)", "alm.loading"),
    ("Entregar a Producción los materiales del plan", "prod.plan_materials"),
]
_LOG = [
    ("Registrar ubicaciones de los lotes", "alm.stock"),
    ("Revisar rotación y stock de seguridad", "alm.rotation_analysis"),
    ("Revisar stock sin rotación (vence en 3 y 6 meses)", "sup.rotation"),
    ("Revisar el semáforo de inventarios", "alm.stock_light"),
    ("Autorizar traslados", "alm.transfers"),
    ("Revisar el nivel de servicio", "seg.service"),
]
_DIST_COORD = [
    ("Programar las rutas (en pantalla o por Excel)", "dist.routes"),
    ("Cuadro de despacho y ruta manual", "v22.board"),
    ("Revisar pre-guías y guías de remisión", "dist.preguias"),
    ("Regularizar guías SUNAT", "v22.sunat_guides"),
    ("Revisar incidencias y demoras en clientes", "dist.incidents"),
    ("Recorrido de los vehículos", "dist.routes_by_vehicle"),
    ("Capacitar choferes con la ruta de práctica", "dist.my_route_practice"),
]
_DIST_ASIS = [
    ("Preparar pre-guías", "dist.preguias"),
    ("Guías de remisión", "dist.guides"),
    ("Registrar el ingreso de mercadería a SAP", "v22.goods_receipts"),
    ("Seguir la flota", "dist.fleet_tracking"),
]
_CHOFER = [
    ("Checklist vehicular al inicio y al final del día", "dist.daily_checklist"),
    ("Hacer la ruta paso a paso (llegué, en atención, conformidad, salí)", "dist.my_route"),
    ("Mis entregas", "dist.my_deliveries"),
    ("Practicar la ruta (ejemplo)", "dist.my_route_practice"),
]
_SEG = [
    ("Validar salidas, traslados y llegadas del día", "dist.security_today"),
    ("Llegadas de compras e importaciones", "dist.arrivals"),
    ("Visto bueno de la carga", "dist.routes"),
]
_PROD_JEFE = [
    ("Planear la producción", "prod.plan"),
    ("Plan semanal con el formato de Producción (subir el Excel o registrar)", "prod.plan_week"),
    ("Agregar o editar líneas de producción", "prod.lines_admin"),
    ("Revisar el plan y los materiales (y lo entregado por Almacén)", "prod.plan_materials"),
    ("Atender solicitudes de Almacén y Comercial", "prod.requests"),
    ("Confirmar liquidaciones", "prod.liquidations"),
    ("Revisar el tablero OEE", "prod.oee_dashboard"),
]
_PROD_ASIS = [
    ("Registrar los partes de producción", "prod.reports"),
    ("Plan semanal con el formato de Producción", "prod.plan_week"),
    ("Registrar la asistencia", "prod.attendance"),
    ("Seguir la línea en tiempo real", "prod.monitor"),
]
_CAL_JEFE = [
    ("Liberar o retener lotes (bandeja de Calidad)", "cal.inbox"),
    ("Decidir solicitudes de fumigación", "cal.fumigation_requests"),
    ("Firmar certificados", "cal.certificates"),
    ("Visto bueno de la carga", "dist.routes"),
    ("Inspecciones, visitas, quejas y NC", "cal.management"),
]
_CAL_ASIS = [
    ("Registrar nuevos lotes", "cal.new_record"),
    ("Control en la línea y merma", "cal.line"),
    ("Llenar los formatos del día", "cal.formats_hub"),
    ("Subir informes de recepción", "cal.reception_reports"),
    ("Imprimir etiquetas para el despacho", "cal.labels"),
]
_COMPRAS = [
    ("Registrar compras nacionales", "buy.purchases"),
    ("Registrar visitas de precios de mercado", "buy.market_visits"),
    ("Analizar la reposición", "buy.replenishment"),
]
_IMPORT = [
    ("Base de importaciones (reporte RE001): llegadas, pagos, PFI y retiros", "v24.imports_base"),
    ("Registrar y seguir importaciones", "buy.imports"),
    ("Registrar el control de costos (toneladas o kilos)", "buy.import_costs"),
    ("Revisar abastecimiento (quiebre y por ingresar)", "v24.abastecimiento"),
]
_FIN = [
    ("Cobranza y condiciones de los clientes", "fin.board"),
    ("Rendiciones, movilidad y centros de costo", "v24.expenses"),
    ("Revisar informes", "rep.home"),
]
_MANT = [
    ("Atender el panel de mantenimiento", "mant2.panel"),
    ("Registrar trabajos", "mant2.works"),
    ("Informe de mantenimiento", "mant2.report"),
]

ACTIVIDADES = {
    "EJECUTIVO_VENTAS": _COM_EJE,
    "ASIST_VENTAS": _COM_ASIS,
    "COORD_VENTAS": _COM_JEFE + _COM_ASIS[:2],
    "JEFE_VENTAS": _COM_JEFE,
    "GERENTE_COMERCIAL": [("Revisar margen", "com.margin_report"), ("Revisar incentivos", "com.incentives"),
                          ("Costos vs mercado", "com.costs"), ("Configuración comercial", "com.commercial_config")] + _GER[:1],
    "GERENCIA_GENERAL": [("Definir la meta de ventas", "com.targets")] + _GER,
    "GERENTE_GENERAL_ADJUNTO": _GER,
    "GERENTE_ADMIN_FINANZAS": _GER + [("Cobranza y condiciones", "fin.board"), ("Margen bruto", "v24.gross_margin")],
    "JEFE_ADMIN_FINANZAS": _FIN,
    "COORD_FINANZAS": _FIN,
    "FACTURACION": [("Validar y enviar pre-facturas a SAP", "fac.prefacturas"), ("Regularizar guías SUNAT", "v22.sunat_guides")],
    "COSTOS_PRESUPUESTOS": [("Costos y reposición", "v24.costs"), ("Costos vs mercado", "com.costs"),
                            ("Control de costos de importación", "buy.import_costs")],
    "JEFE_OPERACIONES": [("Aprobar pedidos fuera de horario", "alm.out_of_hours"),
                         ("Registrar ubicaciones de los lotes", "alm.stock"), ("Días no laborables", "main.days_off"),
                         ("Revisar el nivel de servicio", "seg.service")],
    "COORD_ALMACEN": _ALM_COORD, "COORD_ALMACEN_MP": _ALM_COORD,
    "SUPERV_ALMACEN": _ALM_SUP, "LIDER_ALMACEN": _ALM_SUP + [("Preparar el picking", "com.preparation")],
    "AUX_ALMACEN": _ALM_AUX, "ASIST_ALMACEN": _ALM_AUX,
    "MONTACARGUISTA": [("Registrar mis movimientos (con fotos)", "sup.moves"), ("Ubicaciones de los lotes", "alm.stock")],
    "JEFE_LOGISTICA": _LOG, "COORD_LOGISTICA": _LOG,
    "COORD_DISTRIBUCION": _DIST_COORD, "ASIST_DISTRIBUCION": _DIST_ASIS,
    "CONDUCTOR": _CHOFER, "AUX_DESPACHO": _CHOFER[1:],
    "SEGURIDAD": _SEG,
    "JEFE_PRODUCCION": _PROD_JEFE, "ASIST_PRODUCCION": _PROD_ASIS,
    "ASIST_PROD_SEL_MANUAL": [("Registrar la selección manual", "prod.sel_manual"), ("Stock y reservas", "alm.stock"),
                              ("Lotes y variantes", "alm.lot_review")],  # V241
    "JEFE_CALIDAD": _CAL_JEFE, "SUPERV_CALIDAD": _CAL_JEFE, "ASIST_CALIDAD": _CAL_ASIS,
    "COMPRAS": _COMPRAS, "IMPORTACIONES": _IMPORT, "ASIST_IMPORTACIONES": _IMPORT[:3],
    "JEFE_MANTENIMIENTO": _MANT, "TECNICO_MANTENIMIENTO": _MANT[:2],
    "PERSONAL_LIMPIEZA": [("Registrar la limpieza", "mant2.cleaning")],
    "GESTION_HUMANA": [("Desempeño por persona", "seg.people_performance"), ("Disponibilidad del personal", "v22.absences"),
                       ("Asistencia por área", "prod.attendance")],
    "SISTEMAS": [("Usuarios y perfiles", "main.users"), ("Parámetros", "main.config"),
                 ("Monitoreo de SAP y auditoría", "main.sap_monitor"), ("Errores del sistema", "main.system_errors")],
}


def para(user, perms):
    """[(texto, url)] de las actividades del perfil (y de su perfil adicional) que el usuario puede abrir."""
    from flask import current_app, url_for
    from .services.core import roles_of
    roles = [user.role_code] + sorted(r for r in roles_of(user, equivalentes=False) if r != user.role_code)
    vistos, out = set(), []
    for r in roles:
        for texto, ep in ACTIVIDADES.get(r, []):
            if ep in vistos or ep not in current_app.view_functions:
                continue
            req = getattr(current_app.view_functions[ep], "_perms", None)
            if req and not any(p in perms for p in req):
                continue
            try:
                out.append((texto, url_for(ep)))
                vistos.add(ep)
            except Exception:  # noqa: BLE001 — la ruta necesita parámetros
                continue
    return out
