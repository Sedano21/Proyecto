"""Vistas de Compras nacionales, reposición e Importaciones."""
from datetime import date
from flask import Blueprint, abort, g, redirect, render_template, request, url_for
from sqlalchemy import select

from ..db import db
from ..models import DateChange, ImportPhase, ImportShipment, Product, PurchaseRequest, Warehouse
from ..services import imports as isvc
from ..services import purchasing as psvc
from ..services.core import param
from .common import act, f_bool, f_date, f_float, paginate, perm_required

bp = Blueprint("buy", __name__, url_prefix="/abastecimiento")


@bp.route("/compras", methods=["GET", "POST"])
@perm_required("compras.ver", "compras.solicitar")
def purchases():
    if request.method == "POST":
        return act(lambda: psvc.create_request(g.user, request.form.get("product_code", "").strip().upper(), f_float("cantidad", True),
                                               f_date("fecha_necesidad")), "Solicitud enviada a Compras.", url_for("buy.purchases"))
    from ..services import compras_ov  # V53/V60: quita lo ya atendido y lo que no se compra (PT, MQ, MP salvo harinas y quinua)
    if compras_ov.revisar(g.user)["ajustadas"]:
        db().commit()
    estado = request.args.get("estado") or ""
    q = select(PurchaseRequest).order_by(PurchaseRequest.id.desc())
    if not estado and request.args.get("todas") != "1":  # V60: por defecto no se listan las canceladas
        q = q.where(PurchaseRequest.estado != "CANCELADA")
    if estado:
        q = q.where(PurchaseRequest.estado == estado)
    pres = list(db().execute(q.where(PurchaseRequest.creado_por.is_(None))).scalars())  # presolicitudes automáticas
    rows = paginate(q)
    prods = list(db().execute(select(Product).order_by(Product.code)).scalars())
    return render_template("purchases.html", rows=rows, pres_todas=pres, prods=prods, estado=estado, umbral=param("umbral_mayor_volumen"))


@bp.route("/compras/<int:pid>", methods=["GET", "POST"])
@perm_required("compras.ver", "compras.solicitar")
def purchase_detail(pid):
    r = db().get(PurchaseRequest, pid) or abort(404)
    if request.method == "POST":
        acc = request.form.get("accion")
        u = g.user
        f = request.form
        fns = {
            "enviar": lambda: psvc.send(r, u),
            "cotizar": lambda: psvc.quote(r, u, f.get("proveedor", ""), f.get("cotizacion", ""), f_float("precio"), f_bool("requiere_muestra"),
                                          _archivo(), f.get("plazo", "")),
            "elegir": lambda: psvc.choose_quote(r, u, f.get("idx") or 0),
            "aprobar_log": lambda: psvc.approve_logistics(r, u, True, f.get("comentario", "")),
            "rechazar_log": lambda: psvc.approve_logistics(r, u, False, f.get("comentario", "")),
            "pedir_go": lambda: psvc.request_go_approval(r, u),
            "aprobar_go": lambda: psvc.approve_go(r, u, True, f.get("comentario", "")),
            "rechazar_go": lambda: psvc.approve_go(r, u, False, f.get("comentario", "")),
            "orden": lambda: (_centro(r, f.get("centro_costo")), psvc.generate_order(r, u, "", f_date("fecha_prevista", True),
                                                                                     f.get("warehouse_code")))[1],
            "fecha": lambda: psvc.change_date(r, u, f_date("nueva_fecha", True), f.get("motivo", "")),
            "recibir": lambda: psvc.receive(r, u, f_float("cantidad", True), f.get("lote", "").strip(), f_date("fecha_venc"), f.get("diferencias", "")),
            "bajo_observacion": lambda: psvc.authorize_under_observation(r, u, f.get("observaciones", "")),
            "subsanar": lambda: psvc.register_rectification(r, u, f.get("detalle", "")),
            "cerrar": lambda: psvc.close(r, u),
        }
        def _centro(req, codigo):
            from ..services.centros_costo import validar
            req.centro_costo = validar(codigo)  # V24: opcional

        def _archivo():
            from flask import current_app
            from ..services.distribution import save_upload
            fa = request.files.get("archivo")
            return save_upload(fa, current_app.config["UPLOAD_DIR"], f"cotizacion{r.id}") if fa and fa.filename else ""
        if acc not in fns:
            abort(404)
        return act(fns[acc], "Compra actualizada.", url_for("buy.purchase_detail", pid=pid))
    cambios = list(db().execute(select(DateChange).where(DateChange.entidad == "COMPRA", DateChange.entidad_id == r.id)
                                .order_by(DateChange.id)).scalars())
    whs = list(db().execute(select(Warehouse).order_by(Warehouse.prioridad)).scalars())
    return render_template("purchase_detail.html", r=r, cambios=cambios, whs=whs, needs_go=psvc.needs_go_approval(r),
                           go_motivo=psvc.go_reason(r))


@bp.route("/reposicion", methods=["GET", "POST"])
@perm_required("compras.ver", "compras.solicitar")
def replenishment():
    if request.method == "POST":
        return act(lambda: psvc.run_replenishment(g.user), lambda r: f"Análisis ejecutado: {len(r)} solicitud(es) preliminar(es) nueva(s).",
                   url_for("buy.replenishment"))
    prods = list(db().execute(select(Product).where((Product.categoria_reposicion != "") | (Product.stock_minimo.is_not(None)))
                              .order_by(Product.code)).scalars())
    analisis = [psvc.analyze_product(p) for p in prods]
    from ..models import LeadTime
    plazos = list(db().execute(select(LeadTime).order_by(LeadTime.categoria, LeadTime.mes_desde)).scalars())
    return render_template("replenishment.html", analisis=analisis, margen=param("margen_reposicion_dias"),
                           abc=psvc.abc_classes(), plazos=plazos)


@bp.route("/importaciones", methods=["GET", "POST"])
@perm_required("importaciones.ver")
def imports():
    if request.method == "POST":
        holder = {}

        def _do():
            holder["s"] = isvc.create_shipment(g.user, request.form.get("referencia", ""), request.form.get("proveedor", ""),
                                               request.form.get("product_code", "").strip().upper(), f_float("cantidad", True),
                                               f_date("fecha_inicio", True), f_date("fecha_llegada"), request.form.get("warehouse_code") or None,
                                               request.form.get("contenedor", ""), request.form.get("tipo_contenedor", ""))
        resp = act(_do, "Importación registrada.", url_for("buy.imports"))
        if "s" in holder and holder["s"].id:
            return redirect(url_for("buy.import_detail", sid=holder["s"].id))
        return resp
    rows = list(db().execute(select(ImportShipment).order_by(ImportShipment.id.desc())).scalars())
    prods = list(db().execute(select(Product).where(Product.tipo.in_(["MP", "GR", "INSUMO"])).order_by(Product.code)).scalars())
    whs = list(db().execute(select(Warehouse).order_by(Warehouse.prioridad)).scalars())
    return render_template("imports.html", rows=paginate(rows), prods=prods, whs=whs)


@bp.route("/importaciones/<int:sid>", methods=["GET", "POST"])
@perm_required("importaciones.ver")
def import_detail(sid):
    sh = db().get(ImportShipment, sid) or abort(404)
    if request.method == "POST":
        acc = request.form.get("accion")
        u = g.user
        f = request.form
        ph = db().get(ImportPhase, int(f["phase_id"])) if f.get("phase_id") else None
        fns = {
            "llegada": lambda: isvc.change_arrival(sh, u, f_date("nueva_fecha", True), f.get("motivo", "")),
            "fase_fecha": lambda: isvc.change_phase_date(ph, u, f_date("nueva_fecha", True), f.get("motivo", "")),
            "fase_ok": lambda: isvc.complete_phase(ph, u, f_date("fecha_real")),
            "logistica": lambda: isvc.update_logistics(sh, u, f.get("contenedor", ""), f.get("tipo_contenedor", ""),
                                                       f.get("warehouse_code") or None),
            "valor": lambda: isvc.set_goods_value(sh, u, f_float("valor", True), f.get("moneda", "USD"), f_float("tipo_cambio")),
            "costo": lambda: isvc.add_cost(sh, u, f.get("concepto", ""), f_float("monto", True), f.get("moneda", "USD"),
                                           f_float("tipo_cambio"), f.get("documento", "")),
            "recibir": lambda: isvc.receive(sh, u, f_float("cantidad", True), f.get("lote", "").strip(), f.get("warehouse_code"),
                                            f_date("fecha_venc"), f.get("diferencias", "")),
        }
        if acc not in fns:
            abort(404)
        return act(fns[acc], "Importación actualizada.", url_for("buy.import_detail", sid=sid))
    cambios = list(db().execute(select(DateChange).where(DateChange.entidad.in_(["IMPORTACION", "FASE"])).order_by(DateChange.id)).scalars())
    phase_ids = {p.id for p in sh.phases}
    cambios = [c for c in cambios if (c.entidad == "IMPORTACION" and c.entidad_id == sh.id) or (c.entidad == "FASE" and c.entidad_id in phase_ids)]
    whs = list(db().execute(select(Warehouse).order_by(Warehouse.prioridad)).scalars())
    from datetime import date
    from ..services.core import param as _param
    return render_template("import_detail.html", sh=sh, cambios=cambios, whs=whs, hoy=date.today(), costos=isvc.cost_summary(sh),
                           conceptos=_param("conceptos_costo_importacion", []) or [])


# ------------------------------------------------------------------ V81: control de costos de importación
@bp.route("/importaciones/costos", methods=["GET", "POST"])
@perm_required("importaciones.costos", "importaciones.ver")
def import_costs():
    """Formato «CONTROL DE IMPORTACIONES» en el módulo: lo registran el Asistente y el Coordinador de Importaciones."""
    import os
    from flask import current_app, send_file
    from io import BytesIO
    from ..models import ImportCostControl
    from ..services import abastecimiento_v81 as av
    from ..services.core import BusinessError
    a = request.args
    if request.method == "POST":
        f = request.form
        if f.get("accion") == "importar":
            def _imp():
                fs = request.files.get("archivo")
                if not fs or not fs.filename.lower().endswith((".xlsx", ".xlsm")):
                    raise BusinessError("Suba el Excel CONTROL DE IMPORTACIONES (.xlsx).")
                up = current_app.config["UPLOAD_DIR"]
                os.makedirs(up, exist_ok=True)
                path = os.path.join(up, f"imp_costos_{os.urandom(4).hex()}.xlsx")
                fs.save(path)
                try:
                    return av.importar_costos(g.user, path, fs.filename, f.get("unidad", "TM"))
                finally:
                    os.remove(path)
            return act(_imp, lambda r: f"{r['creados']} registro(s) cargados." + (
                " No se cargaron: " + " | ".join(r["errores"][:8]) if r["errores"] else ""), url_for("buy.import_costs"))
        x = db().get(ImportCostControl, int(f["id"])) if f.get("id") else None
        return act(lambda: av.guardar_costo(g.user, f, x), "Registro guardado." if x is None else "Cambios guardados.",
                   url_for("buy.import_costs", estado=a.get("estado", ""), q=a.get("q", "")))
    rows = av.costos(a.get("estado", ""), a.get("q", ""), a.get("familia", ""), a.get("proveedor", ""))
    if a.get("excel"):
        return send_file(BytesIO(av.exportar_costos(rows)), as_attachment=True, download_name="control_importaciones.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    todos = av.costos()
    prods = list(db().execute(select(Product).where(Product.tipo.in_(("GR", "MP", "PT", "MQ"))).order_by(Product.code)).scalars())
    return render_template("v81_import_costos.html", rows=rows, calc=av.calculo, estados=av.ESTADOS,
                           umbral=float(param("variacion_costo_alerta_pct", 5) or 0),
                           resumen=av.resumen_costos(rows), puede=av.puede_importaciones(g.user), prods=prods,
                           familias=sorted({x.familia for x in todos if x.familia}),
                           proveedores=sorted({x.proveedor for x in todos if x.proveedor}),
                           pct=float(param("importaciones_gastos_pct", 6) or 0),
                           tc_ult=next((x.tc for x in todos if x.tc), None))


# ------------------------------------------------------------------ V81: precios de mercado de compras nacionales
@bp.route("/compras/precios-mercado", methods=["GET", "POST"])
@perm_required("compras.precios_mercado", "compras.ver")
def market_visits():
    """Visitas del Coordinador de Compras (varias por semana) y reporte semanal como «VARIACIÓN PRECIOS SEMANALES»."""
    from flask import send_file
    from io import BytesIO
    from ..services import abastecimiento_v81 as av
    if request.method == "POST":
        f = request.form
        items = list(zip(f.getlist("v_sku"), f.getlist("v_precio"), f.getlist("v_prov"), f.getlist("v_obs")))
        return act(lambda: av.registrar_visita(g.user, f.get("fecha"), f.get("lugar", ""), items, f.get("observacion", "")),
                   lambda v: f"Visita registrada con {len(v.items)} precio(s).", url_for("buy.market_visits"))
    hasta = f_date("hasta") or date.today()
    desde = f_date("desde") or date(hasta.year, 1, 1)
    rep = av.reporte_precios(desde, hasta)
    sap = av.reporte_compras_sap(hasta.year)
    if request.args.get("excel"):
        return send_file(BytesIO(av.exportar_precios(rep, sap)), as_attachment=True,
                         download_name=f"variacion_precios_semanales_{hasta:%Y%m%d}.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    prods = list(db().execute(select(Product).where(Product.tipo.in_(("GR", "MP"))).order_by(Product.code)).scalars())
    return render_template("v81_precios_mercado.html", rep=rep, sap=sap, prods=prods, puede=av.puede_precios(g.user),
                           hoy=date.today())
