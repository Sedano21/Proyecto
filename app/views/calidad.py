"""Vistas de Calidad: liberación, formatos REG-*, certificados."""
import os
from datetime import date

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, send_file, url_for
from sqlalchemy import select

from ..catalogs import CHECKLIST_CALIDAD, CRITERIO_PESO_PENDIENTE, CRITERIOS_PESO, PCC1_HUMEDAD, SPEC_CALIDAD_SUPERIOR
from ..db import db
from ..models import Certificate, Product, PurchaseRequest, QualityRecord, StockLot
from ..services import purchasing as buysvc
from ..services import quality as qsvc
from ..services.core import audit
from .common import act, f_date, login_required, paginate, perm_required

bp = Blueprint("cal", __name__, url_prefix="/calidad")


@bp.route("/")
@perm_required("calidad.ver")
def home():
    # V124: «solo debe salir lo observado o en fumigación» (no lo que entra de la carga SAP como pendiente de revisión,
    # p. ej. etiquetas); lo que terminó la fumigación y espera la liberación de Calidad también sale
    from ..services.fumigados import fin_fumigacion
    pend = [l for l in db().execute(select(StockLot).where(StockLot.cantidad > 0, StockLot.estado.in_(
        ["PENDIENTE_REVISION", "EN_FUMIGACION", "OBSERVADO"])).order_by(StockLot.estado, StockLot.id)).scalars()
            if l.estado != "PENDIENTE_REVISION" or fin_fumigacion(l)]
    # V13: revisión de formatos por día o rango de fechas y por uno o varios tipos de formato
    sel = [x for x in request.args.getlist("formato") if x]
    formato = sel[0] if len(sel) == 1 else ""
    desde, hasta = f_date("desde"), f_date("hasta")
    if f_date("dia"):
        desde = hasta = f_date("dia")
    q = select(QualityRecord).order_by(QualityRecord.fecha.desc(), QualityRecord.id.desc())
    if sel:
        q = q.where(QualityRecord.formato.in_(sel))
    if desde:
        q = q.where(QualityRecord.fecha >= desde)
    if hasta:
        q = q.where(QualityRecord.fecha <= hasta)
    recs = paginate(q, 50)  # V19
    muestras = list(db().execute(select(PurchaseRequest).where(PurchaseRequest.estado == "MUESTRA_EN_CALIDAD")).scalars())
    lotes = list(db().execute(select(StockLot).where(StockLot.cantidad > 0).order_by(StockLot.product_code, StockLot.lote)).scalars())
    fum = qsvc.fumigation_plan()
    # V14: líneas en proceso de producción con su avance, merma y desviaciones (observaciones abiertas, alertas del parte)
    from ..models import LineObservation
    from ..services import parte as ptsvc
    from ..services import prod_home
    en_proceso = []
    for f in prod_home.line_status()[0]:
        r = f.get("parte")
        if r is None or f["estado"] in ("SIN PROGRAMA",):
            continue
        lv = ptsvc.live(r)
        obs = db().execute(select(LineObservation).where(LineObservation.linea == f["linea"],
                                                         LineObservation.fase != "CERRADA")).scalars().all()
        en_proceso.append({"f": f, "r": r, "live": lv, "obs": len(obs)})
    from ..catalogs import HIGIENE_PERSONAL
    nombres = {k: v[1] + (" (retirado)" if k in qsvc.FORMATOS_RETIRADOS else "") for k, v in qsvc.FORMATOS.items()} \
        | {k: v[1] for k, v in CHECKLIST_CALIDAD.items()} | {"HIGIENE_PERSONAL": HIGIENE_PERSONAL[1]}
    return render_template("cal_home.html", en_proceso=en_proceso, pend=pend, recs=recs, formatos={k: v for k, v in qsvc.FORMATOS.items()
                                                                          if k not in qsvc.FORMATOS_RETIRADOS | qsvc.FORMATOS_PRODUCCION},
                           formato=formato, sel=sel, desde=desde, hasta=hasta, dia=f_date("dia"), nombres=nombres,
                           checklists=CHECKLIST_CALIDAD, muestras=muestras,
                           lotes=lotes, tipos=qsvc.CERT_TIPOS, fum=fum, etapas=qsvc.ETAPAS_PRODUCCION,
                           fum_veces=qsvc.fumigation_counts(),
                           etapas_todos={k for v in qsvc.ETAPAS_PRODUCCION.values() for k in v})


@bp.route("/lote/<int:lid>/fumigacion", methods=["POST"])
@perm_required("calidad.ver")
def fumigation(lid):
    lot = db().get(StockLot, lid) or abort(404)
    return act(lambda: qsvc.schedule_fumigation(lot, g.user, f_date("fecha", True)), "Fumigación programada.", url_for("cal.home"))


@bp.route("/abrir")
@perm_required("calidad.registrar")
def open_record():
    """Selector de formatos (lista desplegable): abre el formato elegido, opcionalmente con el lote."""
    formato = request.args.get("formato_sel", "")
    if formato in CHECKLIST_CALIDAD:
        return redirect(url_for("cal.checklist_format", formato=formato))
    if formato not in qsvc.FORMATOS or formato in qsvc.FORMATOS_RETIRADOS:
        abort(404)
    return redirect(url_for("cal.new_record", formato=formato, lot_id=request.args.get("lot_id") or None))


@bp.route("/lote/<int:lid>/liberar", methods=["POST"])
@perm_required("calidad.liberar")
def release(lid):
    lot = db().get(StockLot, lid) or abort(404)
    aprobar = request.form.get("decision") == "liberar"
    return act(lambda: qsvc.release_lot(lot, g.user, aprobar, request.form.get("motivo", "") or ("Liberado" if aprobar else "Rechazado"),
                                        request.form.get("estado_rechazo") or "NO_UTILIZABLE"),
               "Decisión registrada.", url_for("cal.home"))


@bp.route("/muestra/<int:pid>", methods=["POST"])
@perm_required("calidad.evaluar_muestra")
def sample(pid):
    r = db().get(PurchaseRequest, pid) or abort(404)
    return act(lambda: buysvc.evaluate_sample(r, g.user, request.form.get("decision") == "aprobar", request.form.get("observacion", "")),
               "Evaluación de muestra registrada.", url_for("cal.home"))


@bp.route("/registro/nuevo/<formato>", methods=["GET", "POST"])
@perm_required("calidad.registrar", "distribucion.seguridad", "produccion.lote_nuevo")
def new_record(formato):
    if formato not in qsvc.FORMATOS or formato in qsvc.FORMATOS_RETIRADOS:
        abort(404)
    if formato in qsvc.FORMATOS_PRODUCCION and "produccion.lote_nuevo" not in g.perms:
        abort(403)
    if request.method == "POST":
        holder = {}

        def _do():
            from ..services.distribution import save_upload
            from ..services.core import BusinessError
            if formato in qsvc.FORMATOS_RESULTADO_ELEGIDO and request.form.get("resultado") not in ("CONFORME", "NO_CONFORME"):
                raise BusinessError("Elija el resultado al final: Conforme o No conforme.")  # V261
            datos = qsvc.parse_form(formato, request.form)
            adj = [n for n in (save_upload(f, current_app.config["UPLOAD_DIR"], f"cal_{formato.lower()}")
                               for f in request.files.getlist("adjuntos")) if n]
            holder["r"] = qsvc.register(g.user, formato, datos, (request.form.get("product_code") or "").strip().upper() or None,
                                        request.form.get("lote", "").strip(), request.form.get("lot_id") or None,
                                        request.form.get("resultado") or None, request.form.get("observaciones", ""),
                                        request.form.get("referencia_tipo", ""), int(request.form["referencia_id"]) if request.form.get("referencia_id") else None,
                                        f_date("fecha"))
            holder["r"].adjuntos = adj
            return holder["r"]
        resp = act(_do, lambda r: f"Registro #{r.id} guardado. Resultado: {r.resultado or '-'}.", url_for("cal.new_record", formato=formato))
        if "r" in holder and holder["r"].id:
            return redirect(url_for("cal.record_detail", rid=holder["r"].id))
        return resp
    lots = list(db().execute(select(StockLot).where(StockLot.cantidad > 0).order_by(StockLot.product_code)).scalars())
    from ..services.quality_mgmt import external_warehouses
    pre = {}  # V14: datos que el sistema ya conoce (p. ej. fechas de la fumigación puestas al bloquear el lote)
    lid = request.args.get("lot_id")
    lot_sel = db().get(StockLot, int(lid)) if lid and lid.isdigit() else None
    if formato == "FUMIGACION" and lot_sel is not None and lot_sel.fumigacion:
        fu = lot_sel.fumigacion
        pre = {"inicio_fecha": fu.get("inicio", ""), "fin_fecha": fu.get("liberacion", ""), "zona": fu.get("zona", "")}
    if request.args.get("referencia_tipo") == "ImportFollowup" and (request.args.get("referencia_id") or "").isdigit():
        from ..models import ImportFollowup
        imp = db().get(ImportFollowup, int(request.args["referencia_id"]))
        if imp is not None:  # V25: el informe de recepción de la importación sale con los datos del contrato
            pre = {"referencia": f"Contrato {imp.contrato}" + (f" · {imp.codigo_sap}" if imp.codigo_sap else ""),
                   "proveedor": imp.proveedor, "procedencia": imp.pais_origen,
                   "fecha_ingreso": (imp.retiro_fecha or imp.fecha_llegada or date.today()).isoformat(),
                   "revision_documentaria": "; ".join(d.get("nombre", "") for d in (imp.documentos or [])) or ""}
    zonas = qsvc.zonas_fumigacion()  # V106: sin las zonas que no se fumigan (servicios higiénicos)
    return render_template("cal_form.html", formato=formato, fdef=qsvc.FORMATOS[formato], lots=lots, pcc1=PCC1_HUMEDAD,
                           zonas=zonas, externos=external_warehouses(), pre=pre, ref_tipo=request.args.get("referencia_tipo", ""),
                           ref_id=request.args.get("referencia_id", ""), prod_ini=request.args.get("product_code", ""),
                           spec=SPEC_CALIDAD_SUPERIOR, pesos=CRITERIOS_PESO, peso_pend=CRITERIO_PESO_PENDIENTE,
                           lot_id=request.args.get("lot_id", ""),
                           # V130: toda la mercadería (p. ej. lo que se recibe aún no tiene stock), no solo lo que tiene lote
                           productos=list(db().execute(select(Product).order_by(Product.code)).scalars()))


@bp.route("/registro/<int:rid>/corregir", methods=["POST"])
@perm_required("calidad.editar_registros", "calidad.registrar")
def record_edit(rid):
    """V103: la Jefatura y la Supervisión de Calidad corrigen lo que registró el Asistente (con historial). V151: quien
    lo registró también corrige el suyo, y se pueden agregar o quitar fotos."""
    from ..services import calidad_v74 as c74
    from ..services.distribution import save_upload
    r = db().get(QualityRecord, rid) or abort(404)

    def _fotos():
        return [n for n in (save_upload(fs, current_app.config["UPLOAD_DIR"], f"cal_{(r.formato or '').lower()}")
                            for fs in request.files.getlist("adjuntos") if fs and fs.filename) if n]
    return act(lambda: c74.editar_registro(g.user, r, request.form, _fotos()),
               lambda c: f"Registro corregido ({len(c)} dato(s)).", url_for("cal.record_detail", rid=rid))


@bp.route("/registro/<int:rid>/eliminar", methods=["POST"])
@perm_required("calidad.eliminar_solicitar", "calidad.eliminar_aprobar")
def record_delete(rid):
    """V257: la Supervisión pide eliminar (con motivo); la Jefatura aprueba o rechaza (o elimina directamente)."""
    from ..services import calidad_eliminar as ce
    r = db().get(QualityRecord, rid) or abort(404)
    f = request.form
    acc = f.get("accion", "solicitar")
    volver = url_for("cal.record_detail", rid=rid)
    vv = (f.get("volver") or "").strip()  # V401: eliminar desde la ficha del parte vuelve a la ficha
    destino = vv if vv.startswith("/") and not vv.startswith("//") else None
    if acc == "solicitar":
        return act(lambda: ce.solicitar(g.user, r, f.get("motivo", "")),
                   lambda x: "Registro eliminado." if x == "ELIMINADO" else
                   "Solicitud enviada al Jefe de Calidad: el registro se elimina cuando lo apruebe.",
                   volver, (lambda x: destino or url_for("cal.home")) if "calidad.eliminar_aprobar" in g.perms else None)
    if acc in ("aprobar", "rechazar"):
        return act(lambda: ce.resolver(g.user, r, acc == "aprobar", f.get("comentario", "")),
                   lambda x: "Registro eliminado." if x == "ELIMINADO" else "Solicitud rechazada: el registro queda.",
                   volver, (lambda x: url_for("cal.home")) if acc == "aprobar" else None)
    abort(400)


@bp.route("/registro/<int:rid>")
@perm_required("calidad.ver", "distribucion.seguridad")
def record_detail(rid):
    r = db().get(QualityRecord, rid) or abort(404)
    if r.formato == "HIGIENE_PERSONAL":  # V14: PHS-003, grilla por persona
        return redirect(url_for("cal.records_report", id=r.id))
    if r.formato in qsvc.FORMATOS:
        fdef = qsvc.FORMATOS[r.formato]
    elif r.formato in CHECKLIST_CALIDAD:
        fdef = (CHECKLIST_CALIDAD[r.formato][0], CHECKLIST_CALIDAD[r.formato][1], [])
    else:
        abort(404)
    from ..services.calidad_v74 import puede_corregir
    from ..services.calidad_eliminar import pendiente
    return render_template("cal_record.html", r=r, fdef=fdef, enc=qsvc.ENCABEZADOS.get(r.formato),
                           puede_corregir=puede_corregir(g.user, r), eliminacion=pendiente(r))


@bp.route("/certificados", methods=["GET", "POST"])
@perm_required("calidad.ver")
def certificates():
    if request.method == "POST":
        if "calidad.certificado_revisar" not in g.perms and "calidad.registrar" not in g.perms:
            abort(403)
        lot = db().get(StockLot, int(request.form["lot_id"])) or abort(404)
        tipo = request.form.get("tipo") or None
        return act(lambda: qsvc.generate_certificate(lot, g.user, tipo=tipo),
                   lambda c: f"Certificado {c.numero} generado (borrador).", url_for("cal.certificates"))
    rows = list(db().execute(select(Certificate).order_by(Certificate.id.desc())).scalars())
    lots = list(db().execute(select(StockLot).where(StockLot.cantidad > 0).order_by(StockLot.product_code)).scalars())
    return render_template("certificates.html", puede_firmar=_puede_firmar(g.user),
                           tiene_firma=os.path.exists(_firma_path(g.user.id)), rows=paginate(rows), lots=lots, tipos=qsvc.CERT_TIPOS)


@bp.route("/certificados/<int:cid>", methods=["GET", "POST"])
@perm_required("calidad.ver")
def certificate_detail(cid):
    from ..services import calidad_v74 as c74
    c = db().get(Certificate, cid) or abort(404)
    if request.method == "POST":
        if request.form.get("accion") == "regenerar":
            return act(lambda: qsvc.regenerate_certificate(c, g.user, request.form.get("tipo", "")),
                       lambda n: f"Certificado regenerado como {n.numero}.", url_for("cal.certificate_detail", cid=cid),
                       redirect_fn=lambda n: url_for("cal.certificate_detail", cid=n.id))
        cambios = {k: v for k, v in request.form.items() if k not in ("_csrf", "accion", "extra_etiqueta", "extra_descripcion")}
        if "extra_etiqueta" in request.form:  # V13: filas de datos adicionales del certificado
            cambios["datos_adicionales"] = list(zip(request.form.getlist("extra_etiqueta"), request.form.getlist("extra_descripcion")))
        # obs. demo v0.7: el avance se guarda siempre; si la aprobación falla (datos pendientes) no se pierde lo escrito
        resp = act(lambda: qsvc.review_certificate(c, g.user, cambios, False),
                   "Avance del certificado guardado (borrador)." if request.form.get("accion") != "aprobar" else None,
                   url_for("cal.certificate_detail", cid=cid))
        if request.form.get("accion") == "aprobar" and c.estado != "APROBADO":
            from ..services.core import BusinessError
            try:
                qsvc.review_certificate(c, g.user, {}, True)
                db().commit()
                flash("Certificado aprobado.", "ok")
            except BusinessError as e:
                db().rollback()
                flash(f"Se guardó el avance, pero aún no se puede aprobar: {e}", "error")
        return resp
    return render_template("certificate.html", c=c, d=c.datos, editable=qsvc.EDITABLE_CERT_FIELDS,
                           print_mode=request.args.get("imprimir") == "1", tipos=qsvc.CERT_TIPOS, etiquetas=qsvc.CERT_ETIQUETAS,
                           procesado=qsvc.CERT_PROCESADO,
                           firma_url=_firma_url(c), espec=c74.documentos(c.product_code), pk=c74.picking_de_certificado(c))


def _firma_url(c):
    """Firma impresa: la de quien aprobó (si es Jefatura o Supervisión de Calidad); los certificados anteriores a V27
    conservan la firma general."""
    f = (c.datos or {}).get("firmante") or {}
    if f.get("user_id"):
        return url_for("cal.firma", u=f["user_id"]) if os.path.exists(_firma_path(f["user_id"])) else None
    return url_for("cal.firma") if os.path.exists(_firma_path()) else None


def _firma_path(user_id=None):
    """V27: una firma por persona (Jefatura y Supervisión de Calidad); sin usuario, la firma general anterior."""
    nombre = f"firma_user_{int(user_id)}.png" if user_id else "firma_certificado.png"
    return os.path.join(current_app.instance_path, "firmas", nombre)


def _puede_firmar(user):
    from ..services.core import param
    return user is not None and user.role_code in (param("firma_certificado_roles", ["JEFE_CALIDAD", "SUPERV_CALIDAD"]) or [])


@bp.route("/firma", methods=["GET", "POST"])
@login_required
def firma():
    """Imagen de la firma de los certificados: cada firmante autorizado (Jefatura y Supervisión de Calidad) carga la suya;
    se guarda en el servidor (fuera del repositorio) y se imprime solo en los certificados que esa persona aprobó."""
    if request.method == "POST":
        if not _puede_firmar(g.user):  # V27: solo la Jefatura y la Supervisión de Calidad usan firma
            abort(403)
        f = request.files.get("archivo")
        if not f or not f.filename.lower().endswith(".png"):
            flash("Seleccione una imagen PNG de la firma.", "error")
            return redirect(url_for("cal.certificates"))
        os.makedirs(os.path.dirname(_firma_path(g.user.id)), exist_ok=True)
        f.save(_firma_path(g.user.id))
        audit(g.user, "FIRMA_CERTIFICADO_CARGADA", "User", g.user.id, {})
        db().commit()
        flash("Su firma quedó cargada: se imprimirá en los certificados que usted apruebe.", "ok")
        return redirect(url_for("cal.certificates"))
    uid = request.args.get("u", type=int)
    if "calidad.ver" not in g.perms or not os.path.exists(_firma_path(uid)):
        abort(404)
    return send_file(_firma_path(uid), mimetype="image/png")


@bp.route("/fumigados")
@perm_required("calidad.ver", "stock.ver")
def fumigated():
    """V26: producto ya fumigado que sigue almacenado (máximo 20 días): seguimiento de Calidad y Almacén."""
    from ..services import fumigados
    return render_template("fumigados.html", d=fumigados.listar())


@bp.route("/fumigacion/solicitudes", methods=["GET", "POST"])
@perm_required("fumigacion.solicitar", "fumigacion.aprobar", "fumigacion.ingreso", "calidad.ver")
def fumigation_requests():
    """V27: solicitudes de fumigación (Calidad, Producción o Almacén), aprobación de Calidad e ingreso con checklist."""
    from ..models import FumigationRequest
    from ..services import fumigacion_solicitudes as fs
    back = url_for("cal.fumigation_requests")
    if request.method == "POST":
        f = request.form
        acc = f.get("accion")
        if acc == "solicitar":
            lineas = [{"lot_id": a, "cantidad": b} for a, b in zip(f.getlist("lot_id"), f.getlist("cantidad"))]
            return act(lambda: fs.solicitar(g.user, f.get("area", ""), f.get("motivo", ""), lineas),
                       lambda r: f"Solicitud de fumigación #{r.id} enviada a Calidad.", back)
        r = db().get(FumigationRequest, int(f.get("id") or 0)) or abort(404)
        if acc in ("fumigar", "no_fumigar"):  # V74: Calidad decide si se fumiga
            return act(lambda: fs.decidir(g.user, r, acc == "fumigar", f.get("comentario", "")),
                       f"Fumigación #{r.id}: " + ("Almacén recibió la alerta para confirmar el espacio." if acc == "fumigar"
                                                  else "no se fumiga."), back)
        if acc in ("hay_espacio", "sin_espacio"):  # V74: Almacén confirma el espacio
            return act(lambda: fs.confirmar_espacio(g.user, r, acc == "hay_espacio", f.get("lugar", ""), f.get("nota", "")),
                       f"Fumigación #{r.id}: " + ("espacio confirmado, Calidad la programa." if acc == "hay_espacio"
                                                  else "queda pendiente por falta de espacio."), back)
        if acc == "aprobar":
            return act(lambda: fs.aprobar(g.user, r, f.get("lugar", ""), f_date("inicio"), f_date("liberacion"), f.get("comentario", "")),
                       f"Fumigación #{r.id} programada: Almacén recibió el checklist de ingreso.", back)
        if acc == "rechazar":
            return act(lambda: fs.rechazar(g.user, r, f.get("comentario", "")), f"Solicitud #{r.id} rechazada.", back)
        if acc == "ingreso":
            cant = {k[5:]: v for k, v in f.items() if k.startswith("cant_")}
            return act(lambda: fs.confirmar_ingreso(g.user, r, cant, f.get("observacion", "")),
                       f"Ingreso a fumigación #{r.id} confirmado: los lotes quedaron en fumigación.", back)
        abort(400)
    area_rol = (g.user.role.area or "") if g.user.role else ""
    propia = "Calidad" if "Calidad" in area_rol else ("Producción" if "Producci" in area_rol else "Almacén")
    areas = [propia] + [a for a in ("Calidad", "Producción", "Almacén") if a != propia]
    return render_template("fumigacion_solicitudes.html", reqs=fs.listar(request.args.get("estado", "")),
                           lotes=fs.lotes_disponibles() if "fumigacion.solicitar" in g.perms else [],
                           lugares=fs.lugares(), areas=areas, estado=request.args.get("estado", ""), fs=fs)


# ------------------------------------------------------------------ V66: etiquetas para el despacho
@bp.route("/etiquetas", methods=["GET", "POST"])
@perm_required("calidad.etiquetas", "calidad.ver")
def labels():
    """Calidad registra la etiqueta que se pega en el despacho (marca de terceros) con su foto; Almacén la ve en el picking."""
    from ..models import Customer, LabelSpec
    from ..services import etiquetas as esvc
    from ..services.distribution import save_upload
    back = url_for("cal.labels")
    if request.method == "POST":
        f = request.form
        if f.get("accion") == "desactivar":
            e = db().get(LabelSpec, int(f.get("eid") or 0)) or abort(404)
            return act(lambda: esvc.desactivar(g.user, e), "Etiqueta retirada.", back)
        return act(lambda: esvc.guardar(g.user, f.get("product_code", ""), f.get("customer_id") or f.get("cliente") or None,
                                        f.get("marca", ""), f.get("instrucciones", ""),
                                        save_upload(request.files.get("foto"), current_app.config["UPLOAD_DIR"], "etiqueta"),
                                        f.get("eid") or None, f.get("lote", ""), f.get("fecha_vencimiento", "")),
                   "Etiqueta guardada: se verá en el picking.", back)
    clientes = list(db().execute(select(Customer).order_by(Customer.nombre)).scalars())
    return render_template("v66_etiquetas.html", rows=esvc.listar(), productos=esvc.productos(), clientes=clientes,
                           marcas=esvc.MARCAS)


# ------------------------------------------------------------------ V74: especificaciones por producto
@bp.route("/especificaciones", methods=["GET", "POST"])
@perm_required("calidad.ver")
def specifications():
    """Archivos del producto que están en la base de datos (ficha técnica, especificaciones y certificados). Calidad
    sube o actualiza las especificaciones en PDF o Excel."""
    from ..models import ProductDocument
    from ..services import calidad_v74 as c74
    code = (request.values.get("producto") or "").strip().upper().split(" ")[0]
    back = url_for("cal.specifications", producto=code) if code else url_for("cal.specifications")
    if request.method == "POST":
        f = request.form
        if f.get("accion") == "retirar":
            d = db().get(ProductDocument, int(f.get("doc_id") or 0)) or abort(404)
            return act(lambda: c74.retirar(g.user, d), "Archivo retirado.", back)
        p = db().get(Product, code)
        if p is None:
            flash("Elija el producto de la lista.", "error")
            return redirect(back)

        def _subir():
            arch = [c74.guardar_archivo(fs, current_app.config["UPLOAD_DIR"], f"espec_{p.code}")
                    for fs in request.files.getlist("archivos")]
            return c74.subir(g.user, p, f.get("carpeta", "ESPECIFICACIONES"), arch, f.get("reemplazar") == "1")
        return act(_subir, lambda r: f"{len(r[0])} archivo(s) guardados" + (f"; {r[1]} anterior(es) reemplazado(s)." if r[1] else "."),
                   back)
    p = db().get(Product, code) if code else None
    docs, vistas = (c74.documentos(p.code), {}) if p else ({}, {})
    for lst in docs.values():
        for d in lst:
            if d.archivo.lower().endswith((".xlsx", ".xlsm")):
                vistas[d.id] = c74.vista_excel(os.path.join(current_app.config["UPLOAD_DIR"], d.archivo))
    productos = list(db().execute(select(Product).where(Product.tipo.in_(("MP", "PT", "GR")))
                                  .order_by(Product.code)).scalars())
    con = c74.con_especificacion()
    return render_template("v74_especificaciones.html", p=p, docs=docs, vistas=vistas, carpetas=c74.CARPETAS_CALIDAD,
                           productos=productos, con=con, code=code)


@bp.route("/referencias", methods=["GET", "POST"])
@perm_required("calidad.ver")
def references():
    """V74: tabla de referencias de los certificados por tipo de producto (la mantiene Calidad)."""
    from ..services import calidad_v74 as c74
    if request.method == "POST":
        filas = list(zip(request.form.getlist("tipo"), request.form.getlist("referencia")))
        return act(lambda: c74.guardar_referencias(g.user, filas), "Tabla de referencias guardada: los certificados nuevos la usan.",
                   url_for("cal.references"))
    return render_template("v74_referencias.html", refs=c74.referencias())


@bp.route("/informes-recepcion", methods=["GET", "POST"])
@perm_required("calidad.ver", "compras.ver", "importaciones.ver", "importaciones.calidad")
def reception_reports():
    """V74: informe de recepción de Calidad de las compras nacionales y de las importaciones (PDF o Excel)."""
    from ..models import ImportFollowup
    from ..services import calidad_v74 as c74
    from ..services import importaciones_v24 as imp
    back = url_for("cal.reception_reports", tab=request.args.get("tab", "compras"))
    if request.method == "POST":
        f = request.form
        arch, nombre = c74.guardar_archivo(request.files.get("archivo"), current_app.config["UPLOAD_DIR"],
                                           f"informe_recepcion_{f.get('tipo', '')}{f.get('id', '')}")
        if f.get("tipo") == "suelto":  # V122: informe sin compra o importación en la lista
            return act(lambda: c74.subir_informe_recepcion(g.user, f.get("tipo_compra"), arch, nombre, f.get("proveedor", ""),
                                                           f.get("producto", ""), f.get("lote", ""), f_date("fecha"),
                                                           f.get("resultado", ""), f.get("nota", ""),
                                                           c74.leer_ingresos(f.getlist("ing_fecha"), f.getlist("ing_cantidad"))),
                       lambda r: f"Informe de recepción guardado (registro #{r.id}); se avisó a Compras e Importaciones.",
                       back)
        if f.get("tipo") == "compra":
            pr = db().get(PurchaseRequest, int(f.get("id") or 0)) or abort(404)
            return act(lambda: c74.subir_informe_compra(g.user, pr, arch, nombre, f.get("nota", ""), f.get("resultado", "")),
                       "Informe de recepción guardado; se avisó a Compras.", back)
        fila = db().get(ImportFollowup, int(f.get("id") or 0)) or abort(404)
        return act(lambda: imp.upload_quality_report(g.user, fila, arch, f.get("nota", "")),
                   "Informe de recepción guardado; se avisó a Importaciones.", back)
    return render_template("v74_informes_recepcion.html", compras=c74.compras_para_informe(),
                           importaciones=c74.importaciones_para_informe(), informe_compra=c74.informe_compra,
                           tab=request.args.get("tab", "compras"), puede="calidad.registrar" in g.perms,
                           subidos=c74.informes_subidos(),
                           productos=list(db().execute(select(Product).order_by(Product.code)).scalars())
                           if "calidad.registrar" in g.perms else [])


@bp.route("/formatos")
@perm_required("calidad.ver")
def formats_hub():
    """V74: todos los formatos de Calidad en un solo lugar (higiene del personal incluida), con registrar y reporte, y
    todas las pantallas que ve y usa la Jefatura de Calidad."""
    from ..catalogs import HIGIENE_PERSONAL
    formatos = {k: v for k, v in qsvc.FORMATOS.items() if k not in qsvc.FORMATOS_RETIRADOS
                and k not in qsvc.FORMATOS_PRODUCCION and k != "VEHICULO_SEGURIDAD"}
    # V76: todos los registros que hay en la base, por formato (también los de formatos ya retirados o sin pantalla propia)
    from sqlalchemy import func
    conteo = {f: (n, u) for f, n, u in db().execute(select(QualityRecord.formato, func.count(QualityRecord.id),
                                                          func.max(QualityRecord.fecha)).group_by(QualityRecord.formato))}
    nombres = {k: v[1] for k, v in qsvc.FORMATOS.items()}
    nombres.update({k: v[1] for k, v in CHECKLIST_CALIDAD.items()})
    nombres["HIGIENE_PERSONAL"] = HIGIENE_PERSONAL[1]
    en_bd = sorted(((f, nombres.get(f, f.replace("_", " ").capitalize()), n, u) for f, (n, u) in conteo.items()),
                   key=lambda x: -x[2])
    return render_template("v74_formatos.html", formatos=formatos, checklists=CHECKLIST_CALIDAD, higiene=HIGIENE_PERSONAL,
                           etapas=qsvc.ETAPAS_PRODUCCION, conteo=conteo, en_bd=en_bd)


@bp.route("/fumigacion/planificacion", methods=["GET", "POST"])
@perm_required("fumigacion.aprobar", "calidad.registrar", "distribucion.seguridad")
def fumigation_plan():
    """V86: Calidad planifica las fumigaciones (producto, unidades, planta o almacén) para que Seguridad sepa quién y
    cuándo llega; Seguridad registra en su panel la hora de ingreso y de salida."""
    from ..models import FumigationVisit
    from ..services import fumigacion_visitas as fv
    if request.method == "POST":
        f = request.form
        if f.get("accion") == "anular":
            v = db().get(FumigationVisit, int(f.get("vid") or 0)) or abort(404)
            return act(lambda: fv.anular(g.user, v, f.get("motivo", "")), "Fumigación anulada.", url_for("cal.fumigation_plan"))
        return act(lambda: fv.planificar(g.user, f_date("fecha", True), f.get("hora", ""), f.get("tipo", "PRODUCTO"),
                                         f.get("lugar", ""), f.get("empresa", ""), f.get("observacion", "")),
                   "Fumigación planificada: Seguridad ya la ve en su panel.", url_for("cal.fumigation_plan"))
    return render_template("v86_fumigacion_plan.html", filas=fv.listar(), tipos=fv.TIPOS)
