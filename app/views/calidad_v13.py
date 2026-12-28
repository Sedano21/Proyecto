"""Vistas de Calidad de la ronda V13 (30-oct-2026): bandeja (devoluciones, reempaques, revisiones, bloqueados), acciones
sobre lotes (observar, fumigar, fechas de producción, solicitar revisión o liberación), Producción ↔ Calidad
(observaciones en línea, validación de merma, reproceso, material previo, saldo por proceso), gestión (inspecciones,
visitas a almacenes externos, quejas y no conformidades), formatos de verificación por puntos y consolidado Excel."""
import io
import os
import uuid
from datetime import date, datetime

from flask import abort, current_app, flash, g, redirect, render_template, request, send_file, url_for
from sqlalchemy import select

from ..catalogs import CHECKLIST_CALIDAD, OBS_CATEGORIAS
from ..db import db
from ..models import (ExternalVisit, Inspection, LineObservation, MermaValidation, ProductionLine, ProductionReport,
                      ReviewRequest, StockLot)
from ..services import quality_mgmt as qm
from ..services import quality_v13 as q13
from ..services.core import BusinessError
from ..services.distribution import save_upload
from .calidad import bp
from .common import act, f_date, perm_required


def _fotos(campo, prefijo):
    """Una o varias fotos opcionales."""
    up = current_app.config["UPLOAD_DIR"]
    return [n for n in (save_upload(f, up, prefijo) for f in request.files.getlist(campo)) if n]


def _back(default):
    nxt = request.form.get("next") or ""
    return nxt if nxt.startswith("/") and not nxt.startswith("//") else default


def _zonas():
    from ..services.quality import zonas_fumigacion
    z = zonas_fumigacion(solo_activas=False)  # V106: sin las zonas que no se fumigan (servicios higiénicos)
    return z, qm.external_warehouses()


def _zona_form(f):
    z = f.get("zona") or ""
    if z == "OTRO":
        donde = (f.get("zona_otro") or "").strip()
        if not donde:
            raise BusinessError("Indique dónde se fumiga.")
        return f"Otro: {donde}"
    return z


# ------------------------------------------------------------------ bandeja
@bp.route("/bandeja")
@perm_required("calidad.ver")
def inbox():
    data = q13.inbox()
    zonas, externos = _zonas()
    return render_template("cal_bandeja.html", **data, rep={r.id: q13.repack_detail(r) for r in data["reempaques"]},
                           cats=OBS_CATEGORIAS, zonas=zonas, externos=externos, hoy=date.today(),
                           en_fumigacion=productos_en_fumigacion())


def productos_en_fumigacion(hoy=None):
    """V204: «en la bandeja de Calidad, los productos en fumigación: qué productos, cantidad, dónde se encuentra
    (contenedor 1, 2, patio…), fecha de inicio, de liberación y tiempo de fumigación»."""
    from sqlalchemy import select
    from ..db import db
    from ..models import StockLot
    hoy = hoy or date.today()

    def _d(v):
        try:
            return date.fromisoformat(str(v)[:10]) if v else None
        except ValueError:
            return None
    out = []
    for l in db().execute(select(StockLot).where(StockLot.estado == "EN_FUMIGACION", StockLot.cantidad > 0)).scalars():
        fu = l.fumigacion or {}
        ini, lib = _d(fu.get("inicio")), _d(fu.get("liberacion"))
        out.append({"lot": l, "lugar": fu.get("zona") or fu.get("lugar") or l.ubicacion or "", "inicio": ini,
                    "liberacion": lib, "dias": (hoy - ini).days if ini else None,
                    "previstos": (lib - ini).days if ini and lib else None,
                    "faltan": (lib - hoy).days if lib else None})
    out.sort(key=lambda x: (x["liberacion"] or date.max, x["lot"].product_code))
    return out


@bp.route("/lote/<int:lid>/observar", methods=["POST"])
@perm_required("calidad.registrar", "calidad.liberar")
def observe(lid):
    lot = db().get(StockLot, lid) or abort(404)
    return act(lambda: q13.observe_lot(g.user, lot, request.form.get("categoria", ""), request.form.get("detalle", "")),
               "Lote observado: se avisó a Almacén, Calidad y Producción.", _back(url_for("cal.inbox")))


@bp.route("/lote/<int:lid>/fumigar", methods=["POST"])
@perm_required("calidad.registrar", "calidad.liberar")
def fumigate(lid):
    lot = db().get(StockLot, lid) or abort(404)
    return act(lambda: q13.set_fumigation(g.user, lot, f_date("inicio") or date.today(), f_date("liberacion", True),
                                          _zona_form(request.form)),
               "Lote en fumigación con fecha prevista de liberación.", _back(url_for("cal.inbox")))


@bp.route("/lote/<int:lid>/revision", methods=["POST"])
@perm_required("calidad.revision_solicitar", "stock.cambiar_estado")
def review_request(lid):
    lot = db().get(StockLot, lid) or abort(404)
    return act(lambda: q13.request_review(g.user, lot, request.form.get("tipo", ""), request.form.get("motivo", "")),
               "Solicitud enviada a Calidad.", _back(url_for("alm.stock")))


@bp.route("/revision/<int:rid>", methods=["POST"])
@perm_required("calidad.liberar")
def review_resolve(rid):
    r = db().get(ReviewRequest, rid) or abort(404)
    f = request.form
    return act(lambda: q13.resolve_review(g.user, r, f.get("resultado", ""), f.get("comentario", ""), f_date("inicio"),
                                          f_date("liberacion"), _zona_form(f) if f.get("resultado") == "A_FUMIGACION" else ""),
               "Solicitud resuelta.", _back(url_for("cal.inbox")))


@bp.route("/lote/<int:lid>/fechas", methods=["GET", "POST"])
@perm_required("calidad.ver", "stock.cambiar_estado", "produccion.liquidar")
def production_dates(lid):
    lot = db().get(StockLot, lid) or abort(404)
    back = url_for("cal.production_dates", lid=lid)
    if request.method == "POST":
        f = request.form
        if f.get("accion") == "estado":
            return act(lambda: q13.update_production_date(g.user, lot, f.get("fecha"), f.get("estado", ""), f.get("nota", "")),
                       "Estado de la fecha actualizado.", back)
        filas = [{"fecha": fe, "cantidad": c, "estado": e, "nota": n} for fe, c, e, n in
                 zip(f.getlist("f_fecha"), f.getlist("f_cantidad"), f.getlist("f_estado"), f.getlist("f_nota"))]
        return act(lambda: q13.add_production_dates(g.user, lot, filas), "Fechas de producción registradas.", back)
    return render_template("cal_lote_fechas.html", lot=lot, estados=q13.ESTADOS_FECHA)


# ------------------------------------------------------------------ Producción ↔ Calidad
@bp.route("/linea", methods=["GET", "POST"])
@perm_required("calidad.ver", "produccion.liquidar")
def line():
    back = url_for("cal.line")
    if request.method == "POST":
        f = request.form
        acc = f.get("accion")
        if acc == "observar":
            rep = db().get(ProductionReport, int(f["report_id"])) if f.get("report_id") else None
            pallets = [{"pallet": p, "detalle": d} for p, d in zip(f.getlist("pallet"), f.getlist("pallet_detalle"))]
            return act(lambda: q13.observe_line(g.user, f.get("linea", ""), f.get("descripcion", ""), pallets, rep,
                                                _fotos("fotos", "obslinea")),
                       "Observación notificada a Producción.", back)
        if acc == "fase":
            o = db().get(LineObservation, int(f["oid"])) or abort(404)
            return act(lambda: q13.advance_observation(g.user, o, f.get("fase", ""), f.get("motivo", "")), "Observación actualizada.", back)
        if acc == "merma":
            mv = db().get(MermaValidation, int(f["mid"])) or abort(404)
            return act(lambda: q13.validate_merma(g.user, mv, f.get("decision") == "conforme", f.get("grano_bueno"),
                                                  f.get("grano_danado"), _fotos("fotos", "merma"), f.get("observacion", "")),
                       "Validación de merma registrada.", back)
        if acc == "control_calidad":  # V74: controles de Calidad en el proceso en tiempo real
            from ..services import calidad_v74 as c74
            rep = db().get(ProductionReport, int(f.get("report_id") or 0)) or abort(404)
            return act(lambda: c74.registrar_desde_form(g.user, rep, f),
                       "Control de Calidad registrado.", back + f"#controles-calidad{rep.id}")
        if acc == "levantar_control":  # V152: Producción levanta la observación del control
            from ..services import produccion_obs as pobs
            rep = db().get(ProductionReport, int(f.get("report_id") or 0)) or abort(404)
            return act(lambda: pobs.levantar_control(g.user, rep, f.get("n"), f.get("accion_correctiva", "")),
                       "Observación levantada.", back + f"#controles-calidad{rep.id}")
        if acc == "eliminar_control":  # V401: Supervisión y Jefatura de Calidad eliminan con motivo
            from ..services import calidad_v74 as c74
            rep = db().get(ProductionReport, int(f.get("report_id") or 0)) or abort(404)
            return act(lambda: c74.eliminar_control(g.user, rep, f.get("n"), f.get("motivo", "")), "Control eliminado.",
                       back + f"#controles-calidad{rep.id}")
        if acc == "editar_control":  # V103: Jefatura y Supervisión de Calidad corrigen lo registrado
            from ..services import calidad_v74 as c74
            rep = db().get(ProductionReport, int(f.get("report_id") or 0)) or abort(404)
            return act(lambda: c74.editar_control(g.user, rep, f.get("n"), f), "Control corregido.",
                       back + f"#controles-calidad{rep.id}")
        if acc == "ficha_granos":  # V102: ficha de control de calidad de granos del parte
            from ..services import calidad_v74 as c74
            rep = db().get(ProductionReport, int(f.get("report_id") or 0)) or abort(404)
            return act(lambda: c74.registrar_ficha_granos(g.user, rep, f),
                       "Fila de la ficha de control de calidad de granos guardada.", back + f"#ficha-granos{rep.id}")
        if acc == "reproceso":
            mv = db().get(MermaValidation, int(f["mid"])) or abort(404)
            return act(lambda: q13.attend_reprocess(g.user, mv, f.get("nota", "")), "Reproceso registrado como atendido.", back)
        abort(400)
    obs = list(db().execute(select(LineObservation).order_by(LineObservation.fase == "CERRADA", LineObservation.id.desc())
                            .limit(100)).scalars())
    from ..services.parte import sin_merma
    mvs = [m for m in db().execute(select(MermaValidation).order_by(MermaValidation.estado.notin_(("PENDIENTE", "REPROCESO")),
                                                                    MermaValidation.id.desc()).limit(100)).scalars()
           if not (m.estado == "PENDIENTE" and m.report is not None and sin_merma(m.report.linea))]  # V124: RAUMAK sin merma
    lineas = list(db().execute(select(ProductionLine).where(ProductionLine.activa.is_(True)).order_by(ProductionLine.code)).scalars())
    # V102: Calidad ve lo que Producción va registrando: los partes en curso y todos los del día (programados, en proceso,
    # pausados y terminados), con lo último que se actualizó, y la programación de hoy que aún no tiene parte
    from datetime import date as _date
    from ..services import calidad_v74 as c74, plan_semanal
    from ..services import parte as _pt
    partes = list(db().execute(select(ProductionReport).where(
        ProductionReport.estado.in_(("EN PROCESO", "PAUSADO")) |
        ((ProductionReport.fecha == _date.today()) & (ProductionReport.estado != "ANULADO")))
        .order_by(ProductionReport.estado.notin_(("EN PROCESO", "PAUSADO")), ProductionReport.linea,
                  ProductionReport.id.desc())).scalars())
    try:
        plan_hoy = plan_semanal.monitor_dia(g.user, [(x, _pt.live(x)) for x in partes])
    except Exception:  # noqa: BLE001 — sin programación cargada la pantalla se muestra igual
        plan_hoy = []
    from ..services.core import param as _param
    return render_template("cal_linea.html", obs=obs, mvs=mvs, lineas=lineas, partes=partes, c74=c74, plan_hoy=plan_hoy,
                           sugeridos=_param("calidad_parametros_proceso", []) or [])


@bp.route("/material")
@perm_required("calidad.ver", "produccion.ver")
def materials():
    dias = int(request.args.get("dias") or 7)
    return render_template("cal_material.html", filas=q13.materials_for_production(dias), dias=dias,
                           saldo=q13.balance_by_line(f_date("desde"), f_date("hasta")))


# ------------------------------------------------------------------ gestión: inspecciones, visitas, quejas y NC
@bp.route("/gestion", methods=["GET", "POST"])
@perm_required("calidad.ver")
def management():
    back = url_for("cal.management")
    if request.method == "POST":
        f = request.form
        if f.get("accion") == "inspeccion":
            return act(lambda: qm.schedule_inspection(g.user, f), "Inspección programada.", back,
                       redirect_fn=lambda i: url_for("cal.inspection", iid=i.id))
        if f.get("accion") == "visita":
            cuando = f"{f.get('fecha')}T{f.get('hora') or '09:00'}"
            return act(lambda: qm.propose_visit(g.user, f.get("warehouse_code", ""), cuando, f.get("tipo", "VISITA"),
                                                f.get("observacion", "")),
                       "Propuesta enviada a Almacén para confirmar o reprogramar.", back,
                       redirect_fn=lambda v: url_for("cal.visit", vid=v.id))
        abort(400)
    insp = list(db().execute(select(Inspection).order_by(Inspection.fecha.desc()).limit(100)).scalars())
    vis = list(db().execute(select(ExternalVisit).order_by(ExternalVisit.propuesta.desc()).limit(100)).scalars())
    rep = qm.complaints_report(f_date("desde"), f_date("hasta"))
    return render_template("cal_gestion.html", insp=insp, vis=vis, rep=rep, externos=qm.external_warehouses(),
                           tab=request.args.get("tab") or "inspecciones")


def _findings(obj, back):
    f = request.form
    if f.get("accion") == "hallazgo":
        return act(lambda: qm.add_finding(g.user, obj, f.get("descripcion", ""), f.get("area", ""), f_date("plazo"),
                                          fotos=_fotos("foto", "hallazgo")),
                   "Hallazgo registrado y asignado como tarea al área.", back)
    if f.get("accion") == "levantar":
        return act(lambda: qm.close_finding(g.user, obj, f.get("n"), f.get("evidencia", ""), fotos=_fotos("foto", "levanta")),
                   "Hallazgo levantado.", back)
    return None


@bp.route("/inspeccion/<int:iid>", methods=["GET", "POST"])
@perm_required("calidad.ver", "alertas.gestionar")
def inspection(iid):
    i = db().get(Inspection, iid) or abort(404)
    back = url_for("cal.inspection", iid=iid)
    if request.method == "POST":
        f = request.form
        r = _findings(i, back)
        if r is not None:
            return r
        if f.get("accion") == "iniciar":
            return act(lambda: qm.start_inspection(g.user, i, f.get("hora_inicio", "")), "Inspección en proceso.", back)
        if f.get("accion") == "cerrar":
            return act(lambda: qm.close_inspection(g.user, i, f.get("resultado", ""), f.get("puntaje"), f.get("n_hallazgos"),
                                                   _fotos("fotos_resultado", "insp_res"), _fotos("fotos_hallazgos", "insp_hal")),
                       "Resultado de la inspección registrado.", back)
        abort(400)
    return render_template("cal_inspeccion.html", i=i, areas=list(qm.AREAS_TAREA))


@bp.route("/visita/<int:vid>", methods=["GET", "POST"])
@perm_required("calidad.ver", "stock.cambiar_estado", "stock.autorizar_carga", "alertas.gestionar")
def visit(vid):
    v = db().get(ExternalVisit, vid) or abort(404)
    back = url_for("cal.visit", vid=vid)
    if request.method == "POST":
        f = request.form
        r = _findings(v, back)
        if r is not None:
            return r
        if f.get("accion") == "responder":
            nueva = f"{f.get('fecha')}T{f.get('hora') or '09:00'}" if f.get("fecha") else None
            return act(lambda: qm.answer_visit(g.user, v, f.get("confirmar") == "1", nueva, f.get("motivo", "")),
                       "Respuesta registrada.", back)
        if f.get("accion") == "realizada":
            return act(lambda: qm.complete_visit(g.user, v, f.get("observacion", "")), "Visita registrada como realizada.", back)
        abort(400)
    return render_template("cal_visita.html", v=v, areas=list(qm.AREAS_TAREA))


# ------------------------------------------------------------------ formatos de verificación por puntos
@bp.route("/verificacion/<formato>", methods=["GET", "POST"])
@perm_required("calidad.registrar", "calidad.formatos_configurar")
def checklist_format(formato):
    if formato not in CHECKLIST_CALIDAD:
        abort(404)
    back = url_for("cal.checklist_format", formato=formato)
    if request.method == "POST":
        f = request.form
        if f.get("accion") == "puntos":
            return act(lambda: qm.save_points(g.user, formato, f.get("puntos", "")), "Puntos del formato guardados.", back)
        valores = {k[2:]: v for k, v in f.items() if k.startswith("v_")}
        obs = {k[2:]: v for k, v in f.items() if k.startswith("o_")}
        return act(lambda: qm.register_checklist(g.user, formato, f_date("fecha"), valores, obs),
                   lambda r: f"Registro #{r.id} guardado: {r.resultado.replace('_', ' ').lower()}.", back,
                   redirect_fn=lambda r: url_for("cal.record_detail", rid=r.id))
    codigo, nombre, grupos = qm.checklist_points(formato)
    return render_template("cal_verificacion.html", formato=formato, codigo=codigo, nombre=nombre, grupos=grupos,
                           hoy=date.today(), total=sum(len(ps) for _, ps in grupos),
                           configurable=not CHECKLIST_CALIDAD[formato][2])


# ------------------------------------------------------------------ consolidado Excel
@bp.route("/consolidado", methods=["GET", "POST"])
@perm_required("calidad.formatos_revisar")  # V17: exclusivo de Calidad
def consolidated():
    if request.method == "POST":
        f = request.files.get("archivo")
        if not f or not f.filename.lower().endswith(".xlsx"):
            flash("Seleccione el consolidado en Excel (.xlsx).", "error")
            return redirect(url_for("cal.home"))
        path = os.path.join(current_app.config["UPLOAD_DIR"], f"consolidado_{uuid.uuid4().hex[:10]}.xlsx")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        f.save(path)
        return act(lambda: qm.import_consolidated(g.user, path),
                   lambda r: f"Base cargada: {r['cargados']} registro(s); {r['omitidos']} ya existían."
                             + (f" Con observaciones: {'; '.join(r['errores'][:5])}" if r["errores"] else ""),
                   url_for("cal.home"))
    data = qm.export_consolidated(f_date("desde"), f_date("hasta"), request.args.getlist("formatos") or None,
                                  request.args.get("solo_mp") == "1")
    nombre = f"consolidado_calidad{'_MP' if request.args.get('solo_mp') == '1' else ''}_{date.today():%Y%m%d}.xlsx"
    return send_file(io.BytesIO(data), as_attachment=True, download_name=nombre,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ------------------------------------------------------------------ V14: higiene del personal (PHS-003) y de equipos
@bp.route("/higiene-personal", methods=["GET", "POST"])
@perm_required("calidad.registrar")
def personal_hygiene():
    from ..catalogs import HIGIENE_AREAS, HIGIENE_CRITERIOS, HIGIENE_PERSONAL
    if request.method == "POST":
        f = request.form
        filas = [{"nombre": n, "area": a, "obs": o, **{k: f.get(f"m_{k}_{i}") for k, _ in HIGIENE_CRITERIOS}}
                 for i, (n, a, o) in enumerate(zip(f.getlist("nombre"), f.getlist("area"), f.getlist("obs")))]
        return act(lambda: qm.register_personal_hygiene(g.user, f_date("fecha"), filas, f.get("observaciones", "")),
                   lambda r: f"Registro #{r.id} guardado: {r.resultado.replace('_', ' ').lower()}.", url_for("cal.personal_hygiene"),
                   redirect_fn=lambda r: url_for("cal.record_detail", rid=r.id))
    dia = qm.personal_del_dia(f_date("fecha") or date.today())  # V166: el personal que asistió ese día
    return render_template("cal_higiene_personal.html", personas=dia["personas"] or [{"nombre": "", "area": ""}],
                           criterios=HIGIENE_CRITERIOS, areas=HIGIENE_AREAS, codigo=HIGIENE_PERSONAL[0],
                           nombre=HIGIENE_PERSONAL[1], hoy=dia["fecha"], dia=dia)


@bp.route("/higiene-equipos")
@perm_required("calidad.registrar", "calidad.ver")
def equipment_hygiene():
    return render_template("cal_higiene_equipos.html", formatos=CHECKLIST_CALIDAD)


# ------------------------------------------------------------------ V14: reporte de registros (fecha o rango; PDF o Excel)
@bp.route("/reporte")
@perm_required("calidad.formatos_revisar")  # V17: exclusivo de Calidad
def records_report():
    from ..services.pdfreport import html_to_pdf
    a = request.args
    try:
        dia = f_date("dia")
        desde, hasta = (dia, dia) if dia else (f_date("desde"), f_date("hasta"))
    except BusinessError as e:  # V134: una fecha mal escrita no lleva a la pantalla de error
        flash(str(e) + " Use el selector de fecha.", "error")
        dia, desde, hasta = None, None, None
    formatos = [x for x in a.getlist("formato") if x]
    ids = [x for x in a.getlist("id") if x.isdigit()]
    recs = qm.report_records(formatos, desde, hasta, ids)
    salida = a.get("salida", "html")
    nombre = f"registros_calidad_{date.today():%Y%m%d}"
    if salida == "xlsx":
        return send_file(io.BytesIO(qm.report_excel(recs)), as_attachment=True, download_name=f"{nombre}.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    html = render_template("cal_reporte.html", recs=recs, nombre_de=qm.record_name, desde=desde, hasta=hasta,
                           solo=bool(ids), print_mode=salida == "pdf")
    if salida == "pdf":
        titulo = "Registros de Calidad" if len(recs) != 1 else " ".join(qm.record_name(recs[0].formato)[::-1])
        return send_file(io.BytesIO(html_to_pdf(html, titulo)), as_attachment=True, download_name=f"{nombre}.pdf",
                         mimetype="application/pdf")
    return html
