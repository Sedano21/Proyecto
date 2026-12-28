"""Vistas de Producción: solicitudes, validación, programación, BOM/calculadora, liquidaciones y recepción de PT."""
from datetime import date, datetime, timedelta

from flask import Blueprint, abort, current_app, g, redirect, render_template, request, url_for
from sqlalchemy import select

from ..db import db
from ..models import BOMLine, BOMVersion, Liquidation, Product, ProductionLine, ProductionRequest, SalesOrder, Warehouse
from ..services import production as psvc
from ..services.core import BusinessError, param, set_param
from .common import act, f_bool, f_date, f_float, paginate, perm_required

bp = Blueprint("prod", __name__, url_prefix="/produccion")


@bp.route("/", methods=["GET", "POST"])
@perm_required("produccion.ver")
def requests():
    if request.method == "POST":
        holder = {}

        def _do():
            o = None
            if request.form.get("ov"):
                o = db().execute(select(SalesOrder).where(SalesOrder.numero == request.form["ov"].strip())).scalars().first()
            cod = request.form.get("product_code", "").strip().split(" ")[0].upper()  # «código · nombre · presentación»
            holder["r"] = psvc.create_request(cod, f_float("cantidad", True),
                                              g.user, o, f_date("fecha_requerida"), origen="OV" if o else "MANUAL",
                                              observacion=request.form.get("observacion", ""),
                                              customer_id=request.form.get("customer_id") or None, validar_ov=True)
        resp = act(_do, "Solicitud preliminar creada.", url_for("prod.requests"))
        if "r" in holder and holder["r"].id:
            return redirect(url_for("prod.request_detail", rid=holder["r"].id))
        return resp
    rows = list(db().execute(select(ProductionRequest).order_by(ProductionRequest.id.desc())).scalars())
    lines = list(db().execute(select(ProductionLine).order_by(ProductionLine.code)).scalars())
    ini = f_date("desde") or date.today()
    dias = [ini + timedelta(days=i) for i in range(7)]
    prog = {}
    for r in rows:
        if r.fecha_programada and r.line_code:
            prog.setdefault((r.line_code, r.fecha_programada), []).append(r)
    carga = {(l.code, d): psvc.line_load_kg(l.code, d) for l in lines for d in dias}
    # V14: capacidad por línea o por grupo compartido (RAUMAK 1 y 2), ajustada a la jornada de cada día
    grupos = {l.code: psvc.capacity_group(l.code) for l in lines}
    cap = {}
    for l in lines:
        # V135: «gr» y no «g»: una variable local «g» tapaba el «g» de Flask en _do() (NameError al crear la solicitud)
        gr = grupos[l.code]
        base = float(gr["kg_dia"]) if gr else (l.capacidad_kg_dia or 0)
        for d in dias:
            cap[(l.code, d)] = base * psvc.day_factor(d) if base else None
            if gr and len(gr["lineas"]) > 1:  # carga del grupo compartido
                carga[(l.code, "grupo", d)] = sum(carga.get((lc, d), 0) or psvc.line_load_kg(lc, d) for lc in gr["lineas"])
    from ..models import Customer, Product
    prods = [db().get(Product, p) or p for p, _ in psvc.bom_products()]  # V17: código, nombre y presentación
    clientes = list(db().execute(select(Customer).order_by(Customer.nombre)).scalars())
    from ..services.stock import ORDEN_ESTADOS_CERRADOS
    ovs = list(db().execute(select(SalesOrder).where(SalesOrder.estado.notin_(ORDEN_ESTADOS_CERRADOS))
                            .order_by(SalesOrder.fecha_compromiso)).scalars())
    return render_template("prod_list.html", rows=rows, lines=lines, dias=dias, prog=prog, carga=carga, prods=prods, ovs=ovs,
                           grupos=grupos, cap=cap, clientes=clientes,
                           ov_prods={o.numero: sorted({l.product_code for l in o.lines if l.activa}) for o in ovs})


@bp.route("/solicitud/<int:rid>", methods=["GET", "POST"])
@perm_required("produccion.ver")
def request_detail(rid):
    r = db().get(ProductionRequest, rid) or abort(404)
    if request.method == "POST":
        acc = request.form.get("accion")
        u = g.user
        fns = {
            "recalcular": (lambda: psvc.refresh_analysis(r), "Análisis recalculado.", "produccion.solicitud"),
            "bom_ok": (lambda: psvc.review_bom(r, u, True, request.form.get("comentario", "")), "Lista de materiales confirmada.",
                       "produccion.ver"),
            "bom_obs": (lambda: psvc.review_bom(r, u, False, request.form.get("comentario", "")),
                        "Lista de materiales observada (se alertó).", "produccion.ver"),
            "enviar": (lambda: psvc.send_request(r, u), "Solicitud enviada a Producción.", "produccion.solicitud"),
            "validar": (lambda: psvc.validate_request(r, u, True, f_bool("lista_ok"), f_bool("disponibilidad_ok"), f_bool("capacidad_ok"),
                                                      f_bool("plazo_ok"), request.form.get("comentario", ""), f_date("fecha_entrega")),
                        "Solicitud validada.", "produccion.validar"),
            "rechazar": (lambda: psvc.validate_request(r, u, False, f_bool("lista_ok"), f_bool("disponibilidad_ok"), f_bool("capacidad_ok"),
                                                       f_bool("plazo_ok"), request.form.get("comentario", "")), "Solicitud rechazada.", "produccion.validar"),
            "programar": (lambda: psvc.schedule(r, u, request.form.get("line_code"), f_date("fecha_programada", True)),
                          lambda av: "Programada. " + " ".join(av or []), "produccion.programar"),
            "iniciar": (lambda: psvc.start(r, u), "Inicio registrado.", "produccion.registrar"),
            "finalizar": (lambda: psvc.finish(r, u), "Fin registrado. Registre la liquidación.", "produccion.registrar"),
            "liquidar": (lambda: psvc.register_liquidation(u, request.form.get("numero_documento", "").strip(), r.product_code,
                                                           f_float("cantidad_completada", True), request.form.get("lote", "").strip(),
                                                           f_date("fecha_fab"), f_date("fecha_venc"), r.cantidad, r, "MANUAL",
                                                           merma_mp_kg=f_float("merma_mp_kg"), merma_granel_kg=f_float("merma_granel_kg"),
                                                           merma_insumos=_insumos(), parcial=f_bool("parcial"), **_horas()),
                         _liq_msg, "produccion.liquidar"),
        }
        if acc not in fns:
            abort(404)
        fn, msg, perm = fns[acc]
        if perm not in g.perms:
            abort(403)
        return act(fn, msg, url_for("prod.request_detail", rid=rid))
    lines = list(db().execute(select(ProductionLine).where(ProductionLine.activa.is_(True))).scalars())
    liqs = list(db().execute(select(Liquidation).where(Liquidation.request_id == r.id)).scalars())
    seguimiento = psvc.missing_materials_tracking(r) if r.estado in psvc.OPEN_REQ + ("EN_PROCESO",) else []
    return render_template("prod_detail.html", r=r, a=r.analisis or {}, lines=lines, liqs=liqs, seguimiento=seguimiento,
                           liquidado=psvc.liquidated_qty(r))


def _horas():
    ops = (request.form.get("operarios") or "").strip()
    return {"horas": f_float("horas"), "operarios": int(float(ops)) if ops else None, "mp_kg": f_float("mp_kg")}


def _liq_msg(liq):
    if liq.estado == "BLOQUEADA":
        return "Liquidación BLOQUEADA: " + " ".join((liq.bloqueo or {}).get("motivos", [])) + " Se alertó al Jefe de Producción."
    return "Liquidación registrada; se alertó al montacarguista."


def _insumos():
    out = {}
    for code, q in zip(request.form.getlist("insumo_code"), request.form.getlist("insumo_qty")):
        if code.strip() and q.strip():
            out[code.strip().upper()] = float(q.replace(",", "."))
    return out


@bp.route("/bom")
@perm_required("produccion.ver")
def bom():
    versions = list(db().execute(select(BOMVersion).order_by(BOMVersion.version.desc())).scalars())
    # V46: estado de la última lectura de recetas de SAP y de su carga (para ver qué pasó si no aparece la versión)
    from ..models import UploadBatch
    from ..services import sap_sl
    job_bom = sap_sl.job_state("BOM")
    carga_sap = db().execute(select(UploadBatch).where(UploadBatch.archivo.like("SAP_SL_BOM_%"))
                             .order_by(UploadBatch.id.desc())).scalars().first()
    code = (request.args.get("producto") or "").strip().upper()
    qty = request.args.get("cantidad")
    calc = None
    lines = []
    if code:
        v = psvc.active_bom()
        if v:
            lines = list(db().execute(select(BOMLine).where(BOMLine.version_id == v.id, BOMLine.padre == code)).scalars())
        if qty:
            try:
                calc = psvc.material_requirements(code, float(qty))
            except ValueError:
                calc = None
    prods = psvc.bom_products()
    subs = {l.id: psvc.substitutes(l) for l in lines} if "produccion.plan_validar" in g.perms else {}
    return render_template("bom.html", versions=versions, code=code, qty=qty or "", calc=calc, lines=lines, prods=prods, subs=subs,
                           job_bom=job_bom, carga_sap=carga_sap)


@bp.route("/liquidaciones", methods=["GET", "POST"])
@perm_required("produccion.ver", "produccion.recibir_pt")
def liquidations():
    if request.method == "POST":
        acc = request.form.get("accion")
        if acc == "recibir":
            if "produccion.recibir_pt" not in g.perms:
                abort(403)
            liq = db().get(Liquidation, int(request.form["id"])) or abort(404)
            return act(lambda: psvc.receive_pt(liq, g.user, f_float("cantidad_recibida", True), request.form.get("presentacion_ok") == "1",
                                               request.form.get("observacion", ""), request.form.get("warehouse_code") or None),
                       "Recepción validada.", url_for("prod.liquidations"))
        if "produccion.liquidar" not in g.perms:
            abort(403)
        if acc == "sap_traer":  # V76: liquidaciones de SAP al módulo
            from ..services import sap_liquidacion as sliq
            return act(lambda: sliq.traer(g.user, current_app.config["UPLOAD_DIR"]),
                       lambda b: "Liquidaciones traídas de SAP." if b else "SAP no tiene cambios desde la última lectura.",
                       url_for("prod.liquidations"))
        if acc == "sap_enviar":  # V76: la liquidación del módulo se registra en SAP
            from ..services import sap_liquidacion as sliq
            liq = db().get(Liquidation, int(request.form["id"])) or abort(404)
            resp = act(lambda: sliq.enviar(g.user, liq), lambda n: f"Liquidación registrada en SAP (entrada {n}).",
                       url_for("prod.liquidations"))
            if (liq.sap or {}).get("error"):  # el error queda guardado junto a la liquidación
                db().commit()
            return resp
        if acc == "corregir":
            liq = db().get(Liquidation, int(request.form["id"])) or abort(404)
            ops = (request.form.get("operarios") or "").strip()
            return act(lambda: psvc.correct_liquidation(liq, g.user, f_float("cantidad_completada"), f_float("horas"),
                                                        int(float(ops)) if ops else None, f_float("mp_kg"),
                                                        request.form.get("motivo", "")), _liq_msg, url_for("prod.liquidations"))
        return act(lambda: psvc.register_liquidation(g.user, request.form.get("numero_documento", "").strip(),
                                                     request.form.get("product_code", "").strip().upper(), f_float("cantidad_completada", True),
                                                     request.form.get("lote", "").strip(), f_date("fecha_fab"), f_date("fecha_venc"),
                                                     f_float("cantidad_planificada"), None, "MANUAL", merma_mp_kg=f_float("merma_mp_kg"),
                                                     merma_granel_kg=f_float("merma_granel_kg"), merma_insumos=_insumos(), **_horas()),
                   _liq_msg, url_for("prod.liquidations"))
    a = request.args
    desde = f_date("desde") or date.today() - timedelta(days=30)
    hasta = f_date("hasta")
    rows = psvc.liquidations_list(desde, hasta, a.get("tipo", ""), a.get("producto", ""))
    whs = list(db().execute(select(Warehouse).where(Warehouse.uso == "PT")).scalars())
    from ..services.quality import lot_entries_vs_liquidation
    return render_template("liquidations.html", rows=paginate(rows), whs=whs, merma=psvc.merma_real_pct, vs_calidad=lot_entries_vs_liquidation,
                           f=a, desde=desde, total=sum(l.cantidad_completada or 0 for l in rows))


@bp.route("/plan", methods=["GET", "POST"])
@perm_required("produccion.ver")
def plan():
    """Planeamiento diario, semanal y mensual de Producción vs liquidación (tasa de cumplimiento)."""
    from ..services.lineas_prod import lineas as _lineas_v88
    PRODUCTION_LINES = _lineas_v88()  # V88: con las líneas agregadas en el módulo
    from ..models import ProductionPlan
    _puede_prod = "produccion.programar" in g.perms or "produccion.liquidar" in g.perms
    if request.method == "POST" and request.form.get("accion") in ("rango", "marcar_fila"):
        # V97: rango de referencia de capacidad (Jefe y Asistente de Producción) y PROGRAMADO/EJECUTADO de una fila del
        # plan con el formato de su Excel
        if not _puede_prod:
            abort(403)
        f = request.form
        volver = url_for("prod.plan", periodo=f.get("periodo") or "DIA", dia=f.get("dia") or None,
                         r_desde=f.get("r_desde") or None, r_hasta=f.get("r_hasta") or None)
        if f.get("accion") == "marcar_fila":
            from ..services import plan_semanal as _ps2
            return act(lambda: _ps2.marcar(g.user, f.get("fila_id"), f.get("programado"), f.get("ejecutado")),
                       "Fila del plan actualizada.", volver)

        def _rango():
            from ..services.plan_excel import _num
            lo, hi = _num(f.get("rmin")), _num(f.get("rmax"))
            if lo is None or hi is None or lo < 0 or hi <= lo or hi > 1000:
                raise BusinessError("Indique un rango válido: mínimo menor que máximo (por ejemplo 80 y 100).")
            set_param("plan_capacidad_min_pct", lo, g.user)
            set_param("plan_capacidad_max_pct", hi, g.user)
            return lo, hi
        return act(_rango, lambda r: f"Rango de referencia actualizado: {r[0]:g} % – {r[1]:g} %.", volver)
    if request.method == "POST" and request.form.get("accion") == "excel":
        # V45: actualizar el planeamiento subiendo el Excel de Producción
        import os
        from flask import current_app
        from werkzeug.utils import secure_filename
        from ..services import plan_excel
        per = request.form.get("periodo") or "DIA"
        fs = request.files.get("archivo")
        if fs and fs.filename.lower().endswith(".pdf"):
            # V223: el PDF de la hoja semanal del Jefe de Producción se lee (días, líneas, productos y cantidades) y se
            # carga como el Excel; además queda como respaldo de la semana
            from ..services import plan_respaldo
            from ..services import plan_semanal as _ps223

            def _pdf():
                d = os.path.join(current_app.config["UPLOAD_DIR"], "plan")
                os.makedirs(d, exist_ok=True)
                ruta = os.path.join(d, f"{datetime.now():%Y%m%d%H%M%S}_{secure_filename(fs.filename)}")
                fs.save(ruta)
                try:
                    res = _ps223.importar(g.user, ruta, fs.filename)
                except Exception as e:  # noqa: BLE001 — PDF que no es la hoja semanal: queda solo como respaldo
                    db().rollback()
                    fs.stream.seek(0)
                    plan_respaldo.guardar(g.user, fs, None)
                    return {"error": str(e) if isinstance(e, BusinessError) else "no se reconoce el formato"}
                fs.stream.seek(0)
                plan_respaldo.guardar(g.user, fs, res["desde"].isoformat() if res.get("desde") else None)
                return res

            def _msg(r):
                if r.get("error"):
                    return (f"El PDF no se pudo leer como plan semanal ({r['error']}). Quedó guardado como respaldo de la "
                            "semana; para que el sistema tome las cantidades, súbalo en Excel.")
                return (f"Plan semanal leído del PDF: {r['filas']} fila(s) del {r['desde']:%d/%m} al {r['hasta']:%d/%m}; "
                        f"{r['en_plan']} entraron al plan diario y {r['sin_producto']} no coinciden con un artículo del "
                        "maestro (quedan marcadas en «Plan semanal»).")
            return act(_pdf, _msg, url_for("prod.plan", periodo=per))
        if fs and fs.filename.lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".heic")):
            # V216: el plan en PDF o foto se guarda como respaldo de la semana (visible para todos); las cantidades se
            # cargan con el Excel (el PDF impreso de Excel no se puede leer con seguridad)
            from ..services import plan_respaldo
            return act(lambda: plan_respaldo.guardar(g.user, fs, request.form.get("semana") or None),
                       "Plan guardado como respaldo de la semana (PDF o imagen). Para que el sistema tome las cantidades, "
                       "súbalo en Excel.", url_for("prod.plan", periodo=per))
        if not fs or not fs.filename.lower().endswith((".xlsx", ".xlsm")):
            from flask import flash
            flash("Elija el Excel del plan (.xlsx).", "error")
            return redirect(url_for("prod.plan", periodo=per))
        d = os.path.join(current_app.config["UPLOAD_DIR"], "plan")
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, f"{datetime.now():%Y%m%d%H%M%S}_{secure_filename(fs.filename)}")
        fs.save(path)
        # V88: el Excel CONTROL DE PRODUCCION (hoja PROGRAMACION) se guarda completo, con sus 16 columnas, como Producción
        # lo registra; las filas reconocidas pasan al plan diario. Otros formatos siguen la carga anterior.
        from ..services import plan_semanal
        try:
            plan_semanal.leer(path)
            es_programacion = True
        except BusinessError:
            es_programacion = False
        except Exception:  # noqa: BLE001 — archivo dañado: lo informa la carga
            es_programacion = False
        if es_programacion:
            return act(lambda: plan_semanal.importar(g.user, path, fs.filename),
                       lambda r: (f"Plan semanal cargado desde la hoja {r['hoja']}: {r['filas']} fila(s) guardada(s) tal como "
                                  "están en el Excel" + (f" ({r['desde']:%d/%m/%Y} – {r['hasta']:%d/%m/%Y})" if r["desde"] else "")
                                  + (f"; reemplazan {r['reemplazadas']} fila(s) cargadas antes en esas fechas" if r["reemplazadas"] else "")
                                  + f". {r['en_plan']} entraron al plan diario ({r['plan_creadas']} nueva(s), "
                                  f"{r['plan_actualizadas']} actualizada(s))."
                                  + (f" {r['sin_producto']} fila(s) con producto que no coincide con el maestro y "
                                     f"{r['linea_no_reconocida']} con línea no reconocida: se ven marcadas en el plan semanal."
                                     if r["sin_producto"] or r["linea_no_reconocida"] else "")
                                  + (f" {len(r['errores'])} no entraron al plan diario: " + "; ".join(r["errores"][:5]) + "."
                                     if r["errores"] else "")),
                       url_for("prod.plan_week"),
                       redirect_fn=lambda r: url_for("prod.plan_week", desde=(r["desde"] or date.today()).isoformat(),
                                                     hasta=(r["hasta"] or date.today()).isoformat()))
        # V48: el Excel trae fechas por día: se guarda como plan diario y se ve también en la semana y el mes
        return act(lambda: plan_excel.importar(g.user, "DIA", path, fs.filename),
                   lambda r: (f"Plan actualizado desde Excel: {r['creadas']} nueva(s), {r['actualizadas']} actualizada(s), "
                              f"{r['iguales']} sin cambio" + (f", {r['pendientes']} cambio(s) por validar del Jefe de "
                                                              "Producción" if r["pendientes"] else "") + "."
                              + (f" Se reemplazaron {r['reemplazadas']} entrada(s) semanales/mensuales que se habían "
                                 "subido antes desde Excel." if r.get("reemplazadas") else "")
                              + (f" {len(r['errores'])} fila(s) con error: " + "; ".join(r["errores"][:5]) + "."
                                 if r.get("errores") else "")
                              + (" Se avisó a Almacén qué entregar." + (" Revisar: " + "; ".join(r["avisos_plan"]) + "."
                                                                         if r.get("avisos_plan") else ""))
                              + (f" {len(r['sin_producto'])} fila(s) no se cargaron (producto que no coincide con un "
                                 "artículo del sistema, sin fecha o línea no reconocida): "
                                 + "; ".join(f"fila {x['fila']} «{x['producto']}»"
                                             + (f" ({x['motivo']})" if x.get("motivo") else "")
                                             for x in r["sin_producto"][:10])
                                 + ("…" if len(r["sin_producto"]) > 10 else "") + "." if r["sin_producto"] else "")),
                   url_for("prod.plan", periodo="DIA"),
                   redirect_fn=lambda r: url_for("prod.plan", periodo="DIA",
                                                 dia=(r["primer_dia"] or date.today()).isoformat()))
    if request.method == "POST" and request.form.get("accion") == "linea_dia":
        # V49: cuadro de una línea para el día elegido (agregar, quitar o modificar)
        from ..services import v42
        f = request.form
        dia = f_date("dia") or date.today()

        def _q(v):
            try:
                return float(str(v).replace(",", ".")) if str(v or "").strip() else None
            except ValueError:
                raise BusinessError(f"Cantidad inválida: {v}")

        def _d(v):
            try:
                return date.fromisoformat(v) if v else None
            except ValueError:
                raise BusinessError(f"Fecha inválida: {v}")
        quitar = set(f.getlist("quitar"))
        filas = [{"id": i, "cantidad": _q(q), "fecha": _d(fe), "linea": ln, "quitar": i in quitar}
                 for i, q, fe, ln in zip(f.getlist("plan_id"), f.getlist("cantidad"), f.getlist("fecha_e"), f.getlist("linea_e"))]
        nuevas = [{"producto": pc, "cantidad": _q(q), "linea": ln, "comentario": co}
                  for pc, q, ln, co in zip(f.getlist("n_producto"), f.getlist("n_cantidad"), f.getlist("n_linea"),
                                           f.getlist("n_comentario"))]
        return act(lambda: v42.guardar_linea(g.user, dia, filas, nuevas, f.get("motivo", ""), f.get("linea_def") or None),
                   lambda n: f"Línea {f.get('grupo', '')} del {dia:%d/%m/%Y}: {n} cambio(s) guardado(s)"
                             + ("" if "produccion.plan_validar" in g.perms else " (los cambios quedan para validación del Jefe "
                                                                                 "de Producción)") + ".",
                   url_for("prod.plan", periodo="DIA", dia=dia.isoformat()) + f"#linea-{f.get('grupo', '')}")
    if request.method == "POST" and request.form.get("accion") == "preprogramar":
        per = request.form.get("periodo") or "SEMANA"
        holder = {}

        def _pre():
            holder["n"] = psvc.preschedule_plan(g.user, per)
            return holder["n"]
        resp = act(_pre, lambda n: (f"Planeamiento preprogramado: {len(n)} entrada(s) nuevas (abajo, con su línea sugerida)."
                                    if n else "No hay requerimientos por planificar: todo ya está en el plan."), url_for("prod.plan", periodo=per))
        if holder.get("n"):  # V18: se muestran las fechas futuras recién programadas
            return redirect(url_for("prod.plan", periodo=per, hasta=max(p.fecha for p in holder["n"]).isoformat()))
        return resp
    if request.method == "POST" and request.form.get("accion") == "validar_cambio":
        pl = db().get(ProductionPlan, int(request.form.get("plan_id") or 0)) or abort(404)
        per = pl.periodo
        return act(lambda: psvc.validate_plan_change(g.user, pl, request.form.get("aprobar") == "1", request.form.get("comentario", "")),
                   "Cambio de programa resuelto.", url_for("prod.plan", periodo=per))
    if request.method == "POST" and request.form.get("accion") == "modificar":
        f = request.form
        pl = db().get(ProductionPlan, int(f.get("plan_id") or 0)) or abort(404)
        return act(lambda: psvc.update_plan(g.user, pl, f_float("cantidad", True), f.get("comentario", ""), f_date("fecha")),
                   lambda r: ("Cambio propuesto: lo valida el Jefe de Producción." if r is not None
                               else "Programación modificada."), url_for("prod.plan", periodo=pl.periodo))
    if request.method == "POST":
        f = request.form
        # V18: varios productos a la vez (filas «+»); la periodicidad es la del selector superior de la pantalla
        from datetime import date as _d

        def _num(v):
            try:
                return float(str(v).replace(",", ".")) if str(v or "").strip() else None
            except ValueError:
                raise BusinessError(f"Cantidad inválida: {v}")
        _ins = f.getlist("insumo") + [""] * len(f.getlist("product_code"))  # V76: granel o MP a utilizar
        filas = [{"fecha": _d.fromisoformat(fe) if fe else None, "product_code": pc, "cantidad": _num(q), "line_code": ln,
                  "comentario": co, "insumo": ins}
                 for fe, pc, q, ln, co, ins in zip(f.getlist("fecha"), f.getlist("product_code"), f.getlist("cantidad"),
                                                   f.getlist("line_code"), f.getlist("comentario"), _ins)]
        return act(lambda: psvc.add_plans(g.user, f.get("periodo"), filas), lambda r: f"Plan registrado: {len(r)} producto(s).",
                   url_for("prod.plan", periodo=f.get("periodo", "DIA"), hasta=max([x["fecha"] for x in filas if x["fecha"]] or [None]) or ""))
    periodo = request.args.get("periodo", "DIA")
    d = psvc.plan_vs_real(periodo, f_date("desde"), f_date("hasta"))
    from ..services import charts
    graf = charts.line([("Plan", [(f"{k:%d/%m}", v["plan"]) for k, v in d["serie"]]),
                        ("Real (liquidado)", [(f"{k:%d/%m}", v["real"]) for k, v in d["serie"]])], "und", title="Plan vs real")
    from ..services import parte as _pt
    products, insumos_mp = _pt.productos_parte()  # V76: lo que se genera (PT o MP) y la MP o granel que ingresa
    # V18: el programa incluye lo ya planificado a futuro (no solo hasta hoy)
    from datetime import timedelta as _td
    hasta_prog = max(d["hasta"], date.today() + _td(days={"DIA": 14, "SEMANA": 42, "MES": 93}.get(d["periodo"], 42)))
    dia_sel = f_date("dia") or date.today()  # V49: el día elegido (y su semana) siempre está en la programación
    # V51: semanal y mensual no se eligen por día sino por rango de fechas (por defecto, la semana o el mes en curso)
    r_desde, r_hasta = f_date("r_desde"), f_date("r_hasta")
    if d["periodo"] != "DIA":
        if not (r_desde and r_hasta):
            r_desde = psvc._inicio(d["periodo"], date.today())
            r_hasta = psvc._fin(d["periodo"], date.today())
        if r_hasta < r_desde:
            r_desde, r_hasta = r_hasta, r_desde
        dia_sel = r_desde
        hasta_prog = max(hasta_prog, r_hasta)
    hasta_prog = max(hasta_prog, dia_sel + _td(days=7))
    entradas = list(db().execute(select(ProductionPlan).where(ProductionPlan.periodo.in_({d["periodo"], "DIA"}),
                                                              ProductionPlan.fecha >= min(psvc._inicio(d["periodo"], d["desde"]),
                                                                                          dia_sel - _td(days=7)),
                                                              ProductionPlan.fecha <= hasta_prog)
                                 .order_by(ProductionPlan.fecha.desc(), ProductionPlan.id.desc())).scalars())
    req = psvc.requirements(d["periodo"] if d["periodo"] != "DIA" else "DIA")
    faltan = [(r, psvc.missing_materials_tracking(r)) for r in db().execute(
        select(ProductionRequest).where(ProductionRequest.estado.in_(psvc.OPEN_REQ)).order_by(ProductionRequest.id)).scalars()]
    faltan = [(r, m) for r, m in faltan if m]
    estados = {e.id: psvc.plan_status(e) for e in entradas}
    capa = psvc.capacity_vs_plan(d["desde"], d["hasta"])  # mismo periodo que el resto de la pantalla
    dia_linea = f_date("dia") or date.today()  # V48: el % por línea es el del día elegido frente a su capacidad diaria
    capa_dia = psvc.capacity_vs_plan(dia_linea, dia_linea)
    from ..services.v42 import plan_por_linea
    # V76: rotación del producto y de su grano en el periodo vs el mismo periodo del año anterior
    from ..services.analisis_grano import rotacion_plan
    _rd, _rh = (dia_linea, dia_linea) if d["periodo"] == "DIA" else (r_desde, r_hasta)
    try:
        rot_p, rot_g, rot_fuente, rot_ant = rotacion_plan({e.product_code for e in entradas}, _rd, _rh)
    except Exception:  # noqa: BLE001 — sin historial de ventas la columna queda vacía; el plan se muestra igual
        rot_p, rot_g, rot_fuente, rot_ant = {}, {}, "", (None, None)
    # V88: el plan semanal con el formato de Producción (hoja PROGRAMACION) del día/rango mostrado
    from ..services import plan_semanal as _ps
    if d["periodo"] == "DIA":
        _sd = dia_linea - _td(days=dia_linea.weekday())
        _sh = _sd + _td(days=6)
    else:
        _sd, _sh = r_desde, r_hasta
    _recetas = {}

    def _receta(code, cant):
        k = (code, round(cant or 0, 6))
        if k not in _recetas:
            _recetas[k] = _ps.receta(code, cant)
        return _recetas[k]
    from ..services import plan_respaldo as _pr216
    return render_template("prod_plan.html", capa=capa, respaldos=_pr216.recientes(), semana_filas=_ps.filas(_sd, _sh), semana_rango=(_sd, _sh),
                           rmin=param("plan_capacidad_min_pct", 80), rmax=param("plan_capacidad_max_pct", 100),
                           puede_prod=_puede_prod, excel_dia=_ps.del_dia(dia_linea) if d["periodo"] == "DIA" else [],
                           ejecutado_op=_ps.EJECUTADO_OPCIONES,
                           receta=_receta, cols_semana=_ps.COLUMNAS, d=d, por_linea=plan_por_linea(entradas, capa_dia, dia_linea, r_desde, r_hasta), dia_linea=dia_linea,
                           r_desde=r_desde, r_hasta=r_hasta,
                           kg_de=psvc.kg_de, timedelta=_td, graf=graf, products=products, insumos_mp=insumos_mp, rot_p=rot_p, rot_g=rot_g, rot_fuente=rot_fuente, rot_ant=rot_ant, lineas=PRODUCTION_LINES, hoy=date.today(),
                           entradas=entradas, req=req, faltan=faltan, estados=estados,
                           nombre_periodo={"DIA": "diario", "SEMANA": "semanal", "MES": "mensual"}[d["periodo"]])


@bp.route("/partes", methods=["GET", "POST"])
@perm_required("produccion.partes_ver")
def reports():
    """Partes de producción: un solo formato (Registrar ahora / Programar), programación en tarjetas editables y
    partes recientes con rendimiento y desmedro."""
    from ..services.lineas_prod import lineas as _lineas_v88
    PRODUCTION_LINES = _lineas_v88()  # V88: con las líneas agregadas en el módulo
    from ..models import ProductionReport
    from ..services import parte as ptsvc
    from ..services.core import param
    if request.method == "POST":
        if "produccion.liquidar" not in g.perms:
            abort(403)
        f = request.form
        r = db().get(ProductionReport, int(f.get("parte_id") or 0)) or abort(404)
        if f.get("accion") == "editar":
            return act(lambda: ptsvc.edit_program(g.user, r, f_date("fecha"), f_float("cantidad"), f.get("motivo", ""),
                                                  f.get("hora_inicio"), f.get("hora_fin")),
                       "Programación actualizada.", url_for("prod.reports"))
        abort(400)
    a = request.args
    visibles = ptsvc.lines_for(g.user)  # ronda 23-oct-2026: cada asistente ve sus líneas
    q = select(ProductionReport).where(ProductionReport.linea.in_(visibles), ProductionReport.estado != "PROGRAMADO")
    desde, hasta = f_date("desde") or date.today() - timedelta(days=7), f_date("hasta")
    q = q.where(ProductionReport.fecha >= desde)
    if hasta:
        q = q.where(ProductionReport.fecha <= hasta)
    if a.get("linea") in visibles:
        q = q.where(ProductionReport.linea == a["linea"])
    if a.get("estado"):
        q = q.where(ProductionReport.estado == a["estado"])
    rows = list(db().execute(q.order_by(ProductionReport.fecha.desc(), ProductionReport.id.desc()).limit(120)).scalars())
    # V400: «lo que ya pasó de la fecha no debe estar»: solo lo programado de hoy en adelante (lo vencido no se borra)
    programados = list(db().execute(select(ProductionReport).where(ProductionReport.linea.in_(visibles),
                                                                   ProductionReport.estado == "PROGRAMADO",
                                                                   ProductionReport.fecha >= date.today())
                                    .order_by(ProductionReport.fecha, ProductionReport.id)).scalars())
    products, entradas = ptsvc.productos_parte()  # V76: todos los disponibles; lo que se genera y lo que ingresa
    from ..models import ProductGTIN
    gtins = list(db().execute(select(ProductGTIN).order_by(ProductGTIN.product_code)).scalars())  # V18: EAN en lista o escrito
    return render_template("prod_reports.html", datos_imposibles=__import__("app.services.parte", fromlist=["x"]).datos_imposibles,
                           duracion_corta=__import__("app.services.parte", fromlist=["x"]).duracion_corta, rows=paginate(rows), lineas=[x for x in PRODUCTION_LINES if x[0] in visibles], hoy=date.today(), gtins=gtins,
                           products=products, entradas=entradas, programados=programados, turnos=param("turnos_produccion", []) or [],
                           estados=ptsvc.ESTADOS_PARTE, no_editables=ptsvc.NO_EDITABLES, f=a, desde=desde,
                           formato_hora=(param("formato_hora", "24H") or "24H").upper(), fmt_hora=ptsvc.fmt_hora,
                           envasado=",".join(ptsvc.LINEAS_ENVASADO),
                           velocidades=param("velocidad_nominal", {}) or {}, combinada=ptsvc.LINEA_COMBINADA)


@bp.route("/historico-excel", methods=["GET", "POST"])
@perm_required("produccion.liquidar", "produccion.programar")
def history_excel():
    """V51: subir el Excel CONTROL DE PRODUCCION completo y cargar su histórico; ver los movimientos históricos."""
    import os
    from flask import current_app, flash
    from werkzeug.utils import secure_filename
    from ..models import ProductionHistory
    from ..services import historico_excel as hx
    from ..services.core import param
    from .common import paginate
    if request.method == "POST":
        fs = request.files.get("archivo")
        if not fs or not fs.filename.lower().endswith((".xlsx", ".xlsm")):
            flash("Elija el Excel de control de producción (.xlsx o .xlsm).", "error")
            return redirect(url_for("prod.history_excel"))
        d = os.path.join(current_app.config["UPLOAD_DIR"], "historico")
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, f"{datetime.now():%Y%m%d%H%M%S}_{secure_filename(fs.filename)}")
        fs.save(path)
        return act(lambda: hx.importar(g.user, path, fs.filename),
                   lambda r: f"Histórico cargado: {r['total']} registro(s) nuevos. Revise abajo el detalle por pestaña.",
                   url_for("prod.history_excel"))
    tipo = request.args.get("tipo", "")
    q = select(ProductionHistory).order_by(ProductionHistory.fecha.desc(), ProductionHistory.id.desc())
    if tipo:
        q = q.where(ProductionHistory.tipo == tipo)
    filas = paginate(list(db().execute(q.limit(5000)).scalars()), 50)
    tipos = [t for t, in db().execute(select(ProductionHistory.tipo).distinct()).all()]
    return render_template("prod_historico.html", ultima=param("historico_produccion_ultima_carga", {}) or {}, filas=filas,
                           tipo=tipo, tipos=sorted(tipos), desde=param("historico_produccion_desde", "2026-01-01"))


# ------------------------------------------------------------------ V72: el plan hacia Almacén, revisión y tiempos
@bp.route("/plan/materiales", methods=["GET", "POST"])
@perm_required("produccion.materiales_plan", "produccion.programar", "produccion.ver")
def plan_materials():
    """Qué materiales debe entregar Almacén a Producción y cuándo, según el plan; y la revisión del plan (capacidad
    baja, entregas no incluidas, horario extendido)."""
    from ..services import plan_produccion_v72 as pv
    from .common import f_date
    desde, hasta = f_date("desde"), f_date("hasta")
    if request.method == "POST":
        return act(lambda: pv.avisar(g.user, desde, hasta), lambda r: "Avisos enviados: Almacén recibió los materiales "
                   "por entregar" + (f"; Producción: {'; '.join(r['avisos'])}" if r["avisos"] else "") + ".",
                   url_for("prod.plan_materials", desde=desde.isoformat() if desde else "", hasta=hasta.isoformat() if hasta else ""))
    from ..services import entregas_produccion as ep
    m = ep.con_entregas(pv.materiales(desde, hasta))
    trasl = {a["componente"]: ep.traslados_de(a["componente"]) for a in m["filas"]} if can_entregar() else {}
    return render_template("v72_plan_materiales.html", m=m, r=pv.revision(desde, hasta), traslados=trasl)


def can_entregar():
    from ..services.core import has_perm
    return has_perm(g.user, "produccion.materiales_entregar")


def _volver_materiales():
    return url_for("prod.plan_materials", desde=request.form.get("desde", ""), hasta=request.form.get("hasta", ""))


@bp.route("/plan/materiales/entregas", methods=["POST"])
@perm_required("produccion.materiales_entregar")
def plan_material_delivery():
    """V84: Almacén registra lo que entrega a Producción (cantidad, lote, línea, quién recibe y el traslado)."""
    from ..services import entregas_produccion as ep
    f = request.form
    return act(lambda: ep.registrar(g.user, f.get("componente"), f_float("cantidad"), f_date("entregar_el", True),
                                    f_date("fecha_produccion"), f.get("lot_id") or None, f.get("linea", ""),
                                    f.get("recibe", ""), f.get("transfer_id") or None, f.get("sap_docnum", ""),
                                    f.get("observacion", "")),
               lambda e: f"Entrega registrada: {e.componente} × {e.cantidad:g}. " + ep.estado_sap(e)["texto"] + ".",
               _volver_materiales())


@bp.route("/plan/materiales/entregas/<int:eid>/<accion>", methods=["POST"])
@perm_required("produccion.materiales_entregar", "produccion.materiales_plan")
def plan_material_delivery_action(eid, accion):
    from ..models import PlanMaterialDelivery
    from ..services import entregas_produccion as ep
    e = db().get(PlanMaterialDelivery, eid) or abort(404)
    f = request.form
    if accion == "vincular":
        return act(lambda: ep.vincular(g.user, e, f.get("transfer_id") or None, f.get("sap_docnum", "")),
                   lambda r: "Traslado anotado: " + ep.estado_sap(e)["texto"] + ".", _volver_materiales())
    if accion == "anular":
        return act(lambda: ep.anular(g.user, e, f.get("motivo", "")), "Entrega anulada.", _volver_materiales())
    if accion == "verificar":
        return act(lambda: ep.verificar(g.user, e), lambda r: ep.estado_sap(e)["texto"] + ".", _volver_materiales())
    abort(404)


@bp.route("/plan/materiales/verificar-sap", methods=["POST"])
@perm_required("produccion.materiales_entregar", "produccion.materiales_plan")
def plan_material_verify_all():
    from ..services import entregas_produccion as ep
    return act(lambda: ep.verificar_todas(g.user, f_date("desde"), f_date("hasta")),
               lambda r: (f"Revisadas en SAP: {r['revisadas']}; verificadas {r['verificadas']}, con observación "
                          f"{r['con_problema']}." if r["revisadas"] else "No hay entregas con documento SAP por verificar."),
               _volver_materiales())


@bp.route("/tiempos")
@perm_required("produccion.ver", "produccion.partes_ver")
def product_times():
    """Qué productos toman más y menos tiempo (kg por hora y por operario), por línea; sobre todo en selección manual."""
    from ..services import analisis_grano as ag
    from ..services import charts
    from ..services import plan_produccion_v72 as pv
    from .common import f_date
    linea = request.args.get("linea", "SEL_MANUAL" if "linea" not in request.args else "")
    d = pv.tiempos(f_date("desde"), f_date("hasta"), linea)
    # V76: filtros por producto y grano, y evolución semanal de kg/h
    prod_f = (request.args.get("producto") or "").strip().upper().split(" ")[0]
    grano_f = (request.args.get("grano") or "").strip().upper()
    from ..services.plan_granos import granos_config, grano_de
    cfg = granos_config()
    for x in d["filas"]:
        x["grano"] = grano_de(x.get("descripcion") or x["producto"], cfg)
    granos = sorted({x["grano"] for x in d["filas"]})
    d["filas"] = [x for x in d["filas"] if (not prod_f or x["producto"] == prod_f) and (not grano_f or x["grano"] == grano_f)]
    fs = ag.partes(d["desde"], d["hasta"], linea, grano_f, prod_f)
    sem = {}
    for f in fs:
        if f["horas"]:
            k = (f["producto"] if prod_f or len({y["producto"] for y in fs}) <= 4 else f["grano"])
            a = sem.setdefault(k, {}).setdefault(ag._semana(f["r"].fecha), [0.0, 0.0])
            a[0] += f["kg"]
            a[1] += f["horas"]
    semanas = sorted({s for v in sem.values() for s in v})
    top = sorted(sem, key=lambda k: -sum(v[0] for v in sem[k].values()))[:6]
    evol = charts.line([(k, [(f"{s:%d/%m}", round(sem[k][s][0] / sem[k][s][1], 1) if sem[k].get(s) and sem[k][s][1] else None)
                             for s in semanas]) for k in top], "kg/h", title="Evolución semanal: kg procesados por hora")
    return render_template("v72_tiempos.html", d=d, evol=evol, granos=granos, producto=prod_f, grano=grano_f)


@bp.route("/analisis-granos")
@perm_required("produccion.ver", "produccion.partes_ver")
def grain_analysis():
    """V76: comportamiento por grano: tiempo, rendimiento y desmedro por línea, evolución, comparativo y sugerencias."""
    from ..services import analisis_grano as ag
    from ..services import charts
    from .common import f_date
    d = ag.analisis(f_date("desde"), f_date("hasta"), request.args.get("linea", ""), (request.args.get("grano") or "").upper())
    lab = lambda s: f"{s:%d/%m}"
    graf = {
        "kgh": charts.bars([(x["grano"], x["kg_hora"]) for x in d["granos"]], "kg/h", title="kg procesados por hora, por grano"),
        "rend": charts.bars([(x["grano"], x["rendimiento"]) for x in d["granos"]], "%", title="Rendimiento por grano", color=2),
        "desm": charts.bars([(x["grano"], x["desmedro"]) for x in d["granos"]], "%", title="Desmedro por grano", color=7),
        "evol_kgh": charts.line([(g, [(lab(s), a["kg_hora"] if a else None) for s, a in serie]) for g, serie in d["evolucion"].items()],
                                "kg/h", title="Evolución semanal de kg/h por grano"),
        "evol_rend": charts.line([(g, [(lab(s), a["rendimiento"] if a else None) for s, a in serie]) for g, serie in d["evolucion"].items()],
                                 "%", title="Evolución semanal del rendimiento por grano"),
        "evol_desm": charts.line([(g, [(lab(s), a["desmedro"] if a else None) for s, a in serie]) for g, serie in d["evolucion"].items()],
                                 "%", title="Evolución semanal del desmedro por grano"),
    }
    from ..services.lineas_prod import lineas as _lineas_v88
    PRODUCTION_LINES = _lineas_v88()  # V88: con las líneas agregadas en el módulo
    return render_template("v76_granos.html", d=d, graf=graf, lineas=PRODUCTION_LINES)


# ------------------------------------------------------------------ V88: plan semanal (hoja PROGRAMACION) y líneas
@bp.route("/plan/semanal", methods=["GET", "POST"])
@perm_required("produccion.ver")
def plan_week():
    """El plan de producción con el mismo formato de la hoja PROGRAMACION del Excel de Producción: todas las filas,
    editables, con su enlace al plan diario y los avisos (producto o línea no reconocidos, línea que no genera ese tipo)."""
    from flask import Response
    from ..services import plan_semanal as ps
    puede = "produccion.programar" in g.perms or "produccion.liquidar" in g.perms
    a = request.values
    hoy = date.today()
    desde = f_date("desde") or (hoy - timedelta(days=hoy.weekday()))
    hasta = f_date("hasta") or (desde + timedelta(days=6))
    if hasta < desde:
        desde, hasta = hasta, desde
    volver = url_for("prod.plan_week", desde=desde.isoformat(), hasta=hasta.isoformat(), linea=a.get("linea", ""),
                     q=a.get("q", ""))
    if request.method == "POST":
        if not puede:
            abort(403)
        f = request.form
        if f.get("accion") == "quitar":
            return act(lambda: ps.quitar(g.user, f.get("fila_id"), f.get("motivo", "")), "Fila quitada del plan.", volver)
        datos = {k: f.get(k) for k, _, _ in ps.COLUMNAS}
        return act(lambda: ps.guardar(g.user, f.get("fila_id") or None, datos, f.get("motivo", "")),
                   lambda r: ("Fila guardada" + (" y enlazada al plan diario" if r.plan_id else "")
                              + (". Revise: " + "; ".join(r.avisos) if r.avisos else "") + "."), volver)
    rows = ps.filas(desde, hasta, a.get("linea", ""), a.get("q", ""))
    if a.get("formato") == "xlsx":
        return Response(ps.excel(rows), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f"attachment; filename=plan_semanal_{desde:%Y%m%d}_{hasta:%Y%m%d}.xlsx"})
    from ..services.lineas_prod import lineas as _lineas
    resumen = {"filas": len(rows), "kg": sum(r.planificado_kg or 0 for r in rows),
               "en_plan": sum(1 for r in rows if r.plan_id), "con_aviso": sum(1 for r in rows if r.avisos),
               "programadas": sum(1 for r in rows if r.programado)}
    por_linea = {}
    for r in rows:
        k = r.line_code or r.linea or "(sin línea)"
        por_linea.setdefault(k, {"filas": 0, "kg": 0.0})
        por_linea[k]["filas"] += 1
        por_linea[k]["kg"] += r.planificado_kg or 0
    return render_template("v88_plan_semanal.html", rows=rows, desde=desde, hasta=hasta, f=a, puede=puede,
                           cols=ps.COLUMNAS, lineas=_lineas(), resumen=resumen, por_linea=sorted(por_linea.items()),
                           ejecutado_op=ps.EJECUTADO_OPCIONES, timedelta=timedelta)


@bp.route("/lineas", methods=["GET", "POST"])
@perm_required("produccion.ver")
def lines_admin():
    """V88: líneas de producción: agregar nuevas, editar nombre, capacidad, tipo y los tipos de producto que generan."""
    from ..models import ProductionLine
    from ..services import lineas_prod as lp
    if request.method == "POST":
        if "produccion.configurar" not in g.perms:
            abort(403)
        f = request.form

        def _cap():
            v = (f.get("capacidad") or "").strip()
            try:
                return float(v.replace(",", ".")) if v else None
            except ValueError:
                raise BusinessError(f"Capacidad inválida: {v}")
        return act(lambda: lp.guardar(g.user, f.get("code", ""), f.get("nombre", ""), _cap(), f.get("tipo", ""),
                                      f.getlist("tipos_producto"),
                                      [x for x in (f.get("nombres_excel") or "").split(";")], f.get("activa") == "1",
                                      nueva=f.get("accion") == "nueva"),
                   lambda l: f"Línea {l.code} guardada.", url_for("prod.lines_admin"))
    rows = list(db().execute(select(ProductionLine).order_by(ProductionLine.orden, ProductionLine.code)).scalars())
    return render_template("v88_lineas.html", rows=rows, tipos_proceso=lp.TIPOS_PROCESO, tipos_producto=lp.TIPOS_PRODUCTO,
                           puede="produccion.configurar" in g.perms)


# ------------------------------------------------------------------ V216: riesgo de no entregar
@bp.route("/riesgo-entrega")
@perm_required("produccion.ver", "almacen.consolidado", "ov.ver")
def delivery_risk():
    """V216: cruce de la programación de producción con el picking: a tiempo, en riesgo, no programado."""
    from ..services import riesgo_entrega as re_
    hasta = f_date("hasta")
    q = (request.args.get("q") or "").strip()
    cliente = (request.args.get("cliente") or "").strip()
    estado = (request.args.get("estado") or "").strip().upper()
    lineas = re_.calcular(hasta, q, cliente)
    estados, fechas = re_.resumen(lineas)
    ver = [x for x in lineas if (x["estado"] == estado if estado else x["estado"] in ("NO_PROGRAMADO", "EN_RIESGO", "A_TIEMPO"))]
    if request.args.get("excel"):
        import io
        from flask import send_file
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Riesgo de no entregar"
        ws.append(["Estado", "Despacho", "Límite de picking", "OV", "Cliente", "Código", "Producto", "Pendiente",
                   "Picado", "Estado del picado", "Falta picar", "Con stock libre", "Programado", "Fin de producción",
                   "No programado", "kg no programado"])
        for x in lineas:
            ws.append([re_.ESTADOS[x["estado"]][0], x["despacho"], x["limite_picking"], x["ov"], x["cliente"],
                       x["codigo"], x["descripcion"], x["pedido"], x["picado"], x["estado_picado"], x["falta_picar"],
                       x["con_stock"], x["programado"], x["fin_produccion"], x["no_programado"], x["kg_no_programado"]])
        buf = io.BytesIO()
        wb.save(buf)
        return send_file(io.BytesIO(buf.getvalue()), as_attachment=True, download_name="riesgo_de_no_entregar.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    return render_template("v216_riesgo.html", lineas=ver, estados=estados, fechas=fechas, estado=estado, q=q,
                           cliente=cliente, hasta=hasta, textos=re_.ESTADOS)


# ------------------------------------------------------------------ V217: planificación automática
@bp.route("/plan-automatico", methods=["GET", "POST"])
@perm_required("produccion.ver")
def plan_auto():
    """V217: propuesta de plan por línea y día (capacidades de la hoja del Jefe de Producción) con lo no programado del
    cruce con el picking y la MP que falta; el Jefe la pasa al plan diario."""
    from ..services import plan_auto as pa
    dias = min(max(int(request.values.get("dias") or 14), 3), 31)
    if request.method == "POST":
        if "produccion.programar" not in g.perms:
            abort(403)
        codigos = request.form.getlist("codigo") or None
        return act(lambda: pa.aplicar(g.user, pa.proponer(dias), codigos),
                   lambda n: f"Propuesta pasada al plan diario: {n} fila(s). Revíselas en Planeamiento.",
                   url_for("prod.plan", periodo="SEMANA"))
    prop = pa.proponer(dias)
    return render_template("v217_plan_auto.html", p=prop, dias=dias, caps=pa.capacidades())


# ------------------------------------------------------------------ V241: parte de selección manual (hoja «SEL. MANUAL»)
def _fecha_o_hoy(iso):
    try:
        return date.fromisoformat(str(iso)[:10]) if iso else date.today()
    except ValueError:
        return date.today()


def _sel_manual_form():
    f = request.form
    filas = [{"nombre": n, "inicio": i, "fin": fi, "refrigerio_min": r, "sacos": sc, "saldo_kg": sl, "desmedro_kg": d}
             for n, i, fi, r, sc, sl, d in zip(f.getlist("nombre"), f.getlist("inicio"), f.getlist("fin"),
                                               f.getlist("refrigerio_min"), f.getlist("sacos"), f.getlist("saldo_kg"),
                                               f.getlist("desmedro_kg"))]
    datos = {k: f.get(k, "") for k in ("turno", "producto", "calidad", "lote", "peso_saco", "cliente",
                                       "observacion", "estado")}
    datos["fecha"] = f_date("fecha")
    return datos, filas


@bp.route("/seleccion-manual", methods=["GET", "POST"])
@bp.route("/seleccion-manual/<int:rid>", methods=["GET", "POST"])
@perm_required("produccion.sel_manual")
def sel_manual(rid=None):
    """V241: la encargada de selección manual registra su parte como en la hoja «SEL. MANUAL», con los cálculos solos."""
    from ..models import ProductionReport
    from ..services import sel_manual as sm
    rep = None
    if rid is not None:
        rep = db().get(ProductionReport, rid)
        if rep is None or rep.linea != sm.LINEA:
            abort(404)
    from flask import flash
    desde = f_date("desde") or (date.today() - timedelta(days=31))
    hasta = f_date("hasta") or date.today()
    if request.method == "GET" and request.args.get("formato") == "xlsx":  # V251: descarga como la hoja «SEL. MANUAL»
        import io
        from flask import send_file
        return send_file(io.BytesIO(sm.excel(sm.recientes(desde=desde, hasta=hasta))), as_attachment=True,
                         download_name=f"seleccion_manual_{desde:%Y%m%d}_{hasta:%Y%m%d}.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if request.method == "POST":
        datos, filas = _sel_manual_form()
        try:
            r = sm.guardar(g.user, datos, filas, rep)
            db().commit()
            flash(f"Parte de selección manual guardado: {r.mp_kg:,.2f} kg seleccionados.", "ok")
            return redirect(url_for("prod.sel_manual", rid=r.id))
        except BusinessError as e:  # se queda lo escrito para corregir solo lo que falta
            db().rollback()
            flash(str(e), "error")
            val = dict(datos, fecha=datos["fecha"].isoformat() if datos["fecha"] else "")
    elif rep is not None:
        ind = rep.indicadores or {}
        val = {"fecha": rep.fecha.isoformat(), "turno": rep.turno, "producto": rep.product_code,
               "calidad": ind.get("calidad", ""), "lote": rep.lote, "peso_saco": rep.peso_saco_kg, "of": rep.of,
               "cliente": rep.cliente, "observacion": rep.observacion, "estado": rep.estado}
        filas = list(rep.colaboradores or [])
    else:
        val = {"fecha": date.today().isoformat(), "turno": "TURNO 1", "peso_saco": 50, "estado": "EN PROCESO"}
        filas = []
    filas = list(filas) + [{}] * max(sm.MAX_FILAS - len(filas), 0)
    return render_template("v241_sel_manual.html", rep=rep, sm=sm, v=val, filas=filas[:sm.MAX_FILAS],
                           productos=sm.productos(), lotes=sm.lotes_por_producto(),
                           selectoras=sm.selectoras(_fecha_o_hoy(val.get("fecha"))),
                           recientes=sm.recientes(desde=desde, hasta=hasta), hoy=date.today(), desde=desde,
                           hasta=hasta)
