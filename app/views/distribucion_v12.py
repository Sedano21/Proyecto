"""Vistas de Distribución de la ronda V12 (29-oct-2026): checklist vehicular, flujo de incidencias, pre-guías,
transporte tercero y presupuesto del área. Se registran en el blueprint de Distribución."""
import os
from datetime import date, timedelta

from flask import abort, current_app, flash, g, redirect, render_template, request, url_for
from sqlalchemy import select

from ..db import db
from ..models import AreaBudget, BudgetLine, Breakdown, Customer, Incident, Route, SalesOrder, ThirdPartyTransport, \
    VehicleChecklist, VehicleMaintenance
from ..services import budget as bsvc
from ..services import guides as gsvc
from ..services import incidents_flow as fl
from ..services import third_party as tp
from ..services import vehicle_checklist as vc
from ..services.core import BusinessError, has_perm, param
from ..services.distribution import save_upload
from .common import act, f_date, f_float, paginate, perm_required
from .distribucion import bp


def _up(campo, prefijo):
    return save_upload(request.files.get(campo), current_app.config["UPLOAD_DIR"], prefijo)


# ------------------------------------------------------------------ checklist vehicular
@bp.route("/checklists")
@perm_required("checklist.ver", "distribucion.checklist_validar")
def checklists():
    """V18: todos los checklists vehiculares (Distribución, Jefe de Logística, Jefatura de Operaciones)."""
    from datetime import date as _d, timedelta as _td
    dia = f_date("dia")  # V86: checklist de un día (filtrado) y su informe en PDF
    desde = dia or f_date("desde") or (_d.today() - _td(days=7))
    q = select(VehicleChecklist).where(VehicleChecklist.fecha >= desde).order_by(VehicleChecklist.id.desc())
    if dia:
        q = q.where(VehicleChecklist.fecha == dia)
    if request.args.get("estado"):
        q = q.where(VehicleChecklist.estado == request.args["estado"])
    # simulación integral (07-nov-2026): el registro de cada conductor y de cada vehículo
    if request.args.get("conductor"):
        q = q.where(VehicleChecklist.driver_id == int(request.args["conductor"]))
    if request.args.get("vehiculo"):
        q = q.where(VehicleChecklist.vehicle_id == int(request.args["vehiculo"]))
    if request.args.get("salida") == "pdf":
        from flask import Response
        from ..services.pdfreport import table_pdf
        nombres = dict((c, i) for c, _, i, _ in vc.items())
        filas = []
        for c in db().execute(q).scalars():
            malos = [nombres.get(k, k) for k, v in (c.items or {}).items() if v == "M"]
            filas.append([c.fecha.strftime("%d/%m/%Y"), c.vehicle.placa if c.vehicle else "", c.momento.capitalize(),
                          c.driver.nombre if getattr(c, "driver", None) else "", f"{c.km:g}" if c.km is not None else "",
                          c.estado, ", ".join(malos) or "Todo en buen estado",
                          ", ".join(nombres.get(k, k) for k in c.nn_fallidos or []), c.observaciones or "",
                          f"{len(sum((list(v) for v in (c.fotos or {}).values() if isinstance(v, list)), []))} foto(s)"])
        titulo = f"Checklist vehicular del {dia:%d/%m/%Y}" if dia else f"Checklists vehiculares desde {desde:%d/%m/%Y}"
        pdf = table_pdf(titulo, ["Fecha", "Placa", "Momento", "Chofer", "Km", "Estado", "Puntos en mal estado",
                                 "No negociables", "Observaciones", "Fotos"], filas,
                        [f"{len(filas)} checklist(s). Las fotos están en el módulo (Distribución › Checklists vehiculares)."])
        return Response(pdf, mimetype="application/pdf",
                        headers={"Content-Disposition": f"inline; filename=checklists_{(dia or desde):%Y%m%d}.pdf"})
    from ..models import Driver, Vehicle
    conductores = list(db().execute(select(Driver).order_by(Driver.nombre)).scalars())
    vehiculos = list(db().execute(select(Vehicle).order_by(Vehicle.placa)).scalars())
    return render_template("checklists.html", lista=paginate(q, 20), desde=desde, dia=dia,
                           items=dict((c, i) for c, _, i, _ in vc.items()), f=request.args, conductores=conductores,
                           vehiculos=vehiculos)


@bp.route("/ruta/<int:rid>/checklist", methods=["GET", "POST"])
@perm_required("distribucion.ver", "distribucion.checklist", "distribucion.checklist_validar", "checklist.ver")
def checklist(rid):
    r = db().get(Route, rid) or abort(404)
    back = url_for("dist.checklist", rid=rid)
    if request.method == "POST":
        f = request.form
        if f.get("accion") == "validar":
            c = db().get(VehicleChecklist, int(f.get("cid") or 0)) or abort(404)
            return act(lambda: vc.validate(g.user, c, f.get("aprobar") == "1", f.get("km"), f.get("nota", "")),
                       "Checklist revisado por Seguridad; kilometraje registrado.", back)
        valores = {k[2:]: v for k, v in f.items() if k.startswith("i_")}
        def _reg():  # V286: fotos de los daños (opcional: foto, marca en el dibujo o las dos)
            from flask import current_app
            from ..services.distribution import save_evidences
            fotos = save_evidences(request.files.getlist("fotos_danos"), current_app.config["UPLOAD_DIR"],
                                   f"chk_ruta{r.id}_dano", videos=False)
            return vc.register(g.user, r, f.get("momento"), valores, f.get("km"), f.get("observaciones", ""),
                               f.get("marcas", ""), fotos_danos=fotos)
        return act(_reg,
                   lambda c: "Checklist registrado." + (" Puntos NO NEGOCIABLES en mal estado: el vehículo no puede salir."
                                                        if c.nn_fallidos else ""), back)
    lista = list(db().execute(select(VehicleChecklist).where(VehicleChecklist.route_id == rid)
                              .order_by(VehicleChecklist.id.desc())).scalars())
    from ..catalogs import IMAGENES_CHECKLIST, PARTES_VEHICULO
    clave = (r.vehicle.imagen_checklist if r.vehicle else "") or _imagen_por_tipo(r.vehicle)
    return render_template("checklist.html", r=r, lista=lista, zonas=vc.zonas(), previo=vc.previo(r.vehicle_id) if r.vehicle_id else {}, items=dict((c, i) for c, _, i, _ in vc.items()),
                           pend_paso2=vc.pending_part2(r), puede_salir=vc.can_depart(r),
                           imagenes=IMAGENES_CHECKLIST.get(clave, (None, []))[1], partes=PARTES_VEHICULO)


def _imagen_por_tipo(v):
    """V22: imagen del checklist según el tipo de unidad cuando no se eligió una en la flota."""
    if v is None:
        return ""
    t = f"{v.tipo_unidad} {v.descripcion}".upper()
    if "TRACTO" in t or "SEMI" in t:
        return "TRACTO"
    if "CAMIONETA" in t or "PICK" in t or "SUV" in t:
        return "CAMIONETA"
    if "LIVIAN" in t or "FURG" in t or "PANEL" in t:
        return "FURGON"
    if "CAMI" in t or "TN" in t:
        return "CAMION"
    return ""


# ------------------------------------------------------------------ incidencia: paso 2, flujo y modificaciones
@bp.route("/incidencias/<int:iid>", methods=["GET", "POST"])
@perm_required("distribucion.ver", "stock.cambiar_estado", "finanzas.gestionar", "distribucion.incidencia_editar", "calidad.ver")
def incident_detail(iid):
    i = db().get(Incident, iid) or abort(404)
    back = url_for("dist.incident_detail", iid=iid)
    if request.method == "POST":
        f = request.form
        acc = f.get("accion")
        if acc == "paso2":
            lineas = [{"producto": p, "cantidad": q} for p, q in zip(f.getlist("producto"), f.getlist("cantidad")) if (p or "").strip()]
            return act(lambda: fl.register_part2(g.user, i, lineas, f.get("observacion", "")),
                       "Paso 2 registrado: se avisó a Almacén para confirmar lo devuelto.", back)
        if acc == "almacen":
            return act(lambda: fl.warehouse_confirm(g.user, i, f.get("conforme") == "1", f.get("observacion", "")),
                       "Retorno confirmado por Almacén.", back)
        if acc == "finanzas":
            return act(lambda: fl.finance_validate(g.user, i, f.get("procede") == "1", f.get("observacion", "")),
                       "Validación de Finanzas registrada.", back)
        if acc == "solicitud":
            return act(lambda: fl.request_return(g.user, i, f.get("numero", ""), f.get("observacion", "")),
                       "Solicitud registrada; incidencia cerrada.", back)
        if acc == "editar":
            cambios = {k: f.get(k) for k in fl.EDITABLES}
            return act(lambda: fl.edit(g.user, i, cambios, f.get("motivo", "")), "Incidencia modificada (queda registro).", back)
        abort(400)
    from ..catalogs import INCIDENT_TYPES
    from ..services.catalogs_helpers import incident_type_name
    return render_template("incident_detail.html", i=i, factura=fl.invoice_of(i), necesita=fl.needs_part2(i),
                           nombre=incident_type_name, tipos=INCIDENT_TYPES)


_ULTIMA_UNION = 0.0


# ------------------------------------------------------------------ pre-guías
@bp.route("/preguias", methods=["GET", "POST"])
@perm_required("distribucion.ver", "distribucion.guia_modificar")
def preguias():
    # V408: si SAP ya trajo un lote anotado del sticker, se une antes de armar la lista (la pre-guía deja de esperar).
    # Revisión: solo quien modifica guías lo dispara (no quien solo mira) y como máximo cada 2 minutos (la revisión
    # con SAP también lo hace)
    import time as _time
    global _ULTIMA_UNION
    if "distribucion.guia_modificar" in g.perms and _time.time() - _ULTIMA_UNION > 120:
        _ULTIMA_UNION = _time.time()
        try:
            from ..services.lote_por_liquidar import unir_ya_en_sap
            if unir_ya_en_sap(g.user):
                db().commit()
        except Exception:  # noqa: BLE001  (no impide ver las pre-guías)
            db().rollback()
    back = url_for("dist.preguias")
    if request.method == "POST":
        f = request.form
        if f.get("grupo"):  # V186: las pre-guías del despacho del cliente (V423: una guía por OV)
            # V329: validada → se abre «Completar y enviar a SAP» (no se manda sola)
            return act(lambda: gsvc.validate_group(g.user, f.get("grupo"), f.get("aprobar") == "1", f.get("observacion", ""),
                                                   f_date("fecha")),
                       lambda xs: (f"Pre-guías del despacho validadas ({len(xs)} OV, una guía por OV). Completa los datos de la guía y toca "
                                   "«Enviar a SAP»." + (" Las demás OV del despacho quedan en «Guías validadas · por enviar»."
                                                        if len(xs) > 1 else "") if f.get("aprobar") == "1"
                                   else f"Pre-guía del despacho observada ({len(xs)} OV)."), back,
                       (lambda xs: url_for("dist.preguia_sap_preview", oid=xs[0][0].id)) if f.get("aprobar") == "1" else None)
        o = db().get(SalesOrder, int(f.get("oid") or 0)) or abort(404)
        if f.get("accion") == "fecha":
            return act(lambda: gsvc.change_date(g.user, o, f_date("fecha", True), f.get("motivo", "")),
                       "Fecha de la guía cambiada (se envía a SAP si ya está registrada).", back)
        return act(lambda: gsvc.validate(g.user, o, f.get("aprobar") == "1", f.get("observacion", ""), f_date("fecha")),
                   lambda pg: "Pre-guía validada. Completa los datos de la guía y toca «Enviar a SAP»."
                   if pg.get("estado") == "VALIDADA" else "Pre-guía observada.", back,
                   (lambda pg: url_for("dist.preguia_sap_preview", oid=o.id)) if f.get("aprobar") == "1" else None)
    pend = gsvc.pending_validation()
    if "distribucion.guia_modificar" in g.perms:  # revisión: solo quien modifica guías
        try:  # V409: productos sin lote en pre-guías aún no validadas: se completan con lo registrado en el picking
            if gsvc.completar_lotes_pendientes(pend):
                db().commit()
        except Exception:  # noqa: BLE001  (no impide ver las pre-guías)
            db().rollback()
    # V302: «un calendario arriba para filtrar por fecha de despacho»
    despacho = f_date("despacho")
    grupos = gsvc.grupos_pendientes()
    if despacho:
        grupos = [x for x in grupos if x["fecha"] == despacho]
        recientes = [o for o in db().execute(select(SalesOrder).where(SalesOrder.fecha_compromiso == despacho)
                                             .order_by(SalesOrder.id.desc())).scalars()
                     if (o.preguia or {}).get("estado") == "VALIDADA"]
        # revisión: también las guías con esa fecha de guía aunque su despacho sea otro día
        ya = {o.id for o in recientes}
        recientes += [o for o in db().execute(select(SalesOrder).where(SalesOrder.preguia.is_not(None))
                                              .order_by(SalesOrder.id.desc()).limit(500)).scalars()
                      if o.id not in ya and (o.preguia or {}).get("estado") == "VALIDADA"
                      and (o.preguia or {}).get("fecha_guia") == despacho.isoformat()]
    else:
        recientes = [o for o in db().execute(select(SalesOrder).order_by(SalesOrder.id.desc()).limit(300)).scalars()
                     if (o.preguia or {}).get("estado") == "VALIDADA"][:40]
    # V424: agrupadas por fecha de la guía (la más reciente primero)
    recientes = sorted(recientes, key=lambda o: ((o.preguia or {}).get("fecha_guia") or "", o.id), reverse=True)
    # V18: indicador de cambios en guías emitidas (Jefe de Logística, Jefe de Operaciones y gerencias)
    indicador = gsvc.change_rate(f_date("desde"), f_date("hasta")) if g.user.role_code in INDICADOR_GUIAS_ROLES or \
        has_perm(g.user, "vista.total") else None
    return render_template("preguias.html", grupos=grupos, pend=pend, recientes=recientes, corte=param("hora_corte_rutas", "15:00"),
                           indicador=indicador, dur=gsvc.durations, despacho=despacho, registro=gsvc.registro_picking, guias_de=gsvc.guias_de,
                           bloquea=__import__("app.services.lote_por_liquidar", fromlist=["x"]).bloquea_guia,
                           es_guiada=__import__("app.services.picking_cliente", fromlist=["x"]).guiada,
                           manana=date.today() + timedelta(days=1))


INDICADOR_GUIAS_ROLES = ("JEFE_LOGISTICA", "JEFE_OPERACIONES", "GERENTE_GENERAL", "GERENTE_GENERAL_ADJUNTO",
                         "COORD_DISTRIBUCION")


@bp.route("/preguia/<int:oid>", methods=["GET", "POST"])
@perm_required("distribucion.ver", "distribucion.guia_modificar")
def preguia_detail(oid):
    """V18: revisión de la pre-guía como el precertificado de Calidad: todos los campos a la vista y editables; al
    aprobar se emite la guía (SAP) y queda imprimible. Emitida, solo se cambian fecha, cantidades o presentación con el
    lápiz, con motivo y rastro. Se llega igual desde la alerta o desde Pre-guías: lo aprobado en un lugar se ve en todos."""
    o = db().get(SalesOrder, oid) or abort(404)
    if not o.preguia:
        abort(404)
    back = url_for("dist.preguia_detail", oid=oid)
    if request.method == "POST":
        f = request.form
        acc = f.get("accion", "guardar")
        if acc == "lapiz":
            return act(lambda: gsvc.edit_emitted(g.user, o, f.get("campo", ""), f.get("motivo", ""), f.get("idx", type=int),
                                                 f.get("valor")), "Cambio guardado con su rastro.", back)
        if acc in ("aprobar", "observar"):  # como el precertificado: lo revisado se guarda aunque la aprobación falle
            try:
                gsvc.review(g.user, o, f)
                db().commit()
            except BusinessError as e:
                db().rollback()
                flash(str(e), "error")
                return redirect(back)
        if acc == "observar":
            return act(lambda: gsvc.validate(g.user, o, False, f.get("observacion", "")), "Pre-guía observada.", back)
        if acc == "aprobar":
            return act(lambda: gsvc.validate(g.user, o, True, f.get("observacion", "")),
                       "Pre-guía aprobada. Completa los datos de la guía y toca «Enviar a SAP».", back,
                       lambda pg: url_for("dist.preguia_sap_preview", oid=o.id))
        return act(lambda: gsvc.review(g.user, o, f), "Revisión guardada.", back)
    if "distribucion.guia_modificar" in g.perms and request.args.get("imprimir") != "1":
        gsvc.start_review(g.user, o)
        db().commit()
    pg = o.preguia
    st = gsvc._stop(o)
    r = st.route if st is not None else None
    fecha = date.fromisoformat(pg["fecha_guia"]) if pg.get("fecha_guia") else date.today()
    items = [dict(x, cantidad=x.get("preparado"),
                  lotes=[dict(l, fp=_d(l.get("fp")), fv=_d(l.get("fv"))) for l in x.get("lotes") or []]) for x in pg.get("items") or []]
    doc_g = {"stop": st or {"guia_numero": (pg.get("sap") or {}).get("docnum") or ""}, "order": o, "items": items,
             "almacen": "", "motivo": pg.get("motivo") or "Venta"}
    doc_r = {"fecha": fecha, "vehicle": r.vehicle if r else None, "driver": r.driver if r else None}
    # V414: la hoja muestra lo guardado en «Datos de la guía» (antes, siempre la placa y el transportista de la ruta):
    # público → transportista, placa y licencia solo si se escribieron; privado → nosotros, con la placa guardada
    from ..services import guia_datos as _gdp
    gdv = _gdp.propuesta(o, pg)
    if gdv.get("transporte") == "privado":
        tp = param("guia_transportista_propio", {}) or {}
        doc_r["trans"] = {"nombre": tp.get("nombre") or param("empresa_razon_social_completa", ""), "ruc": tp.get("ruc", ""),
                          "placa": gdv.get("placa") or "", "licencia": gdv.get("licencia") or ""}
    else:
        doc_r["trans"] = {"nombre": gdv.get("transportista_nombre") or "", "ruc": "",
                          "placa": gdv.get("placa") or "", "licencia": gdv.get("licencia") or ""}

    def peso_de(it):
        from ..models import Product
        p = db().get(Product, it["codigo"])
        if p is None or it.get("cantidad") is None:
            return None
        return it["cantidad"] if (p.um or "").upper().startswith("K") else (it["cantidad"] * p.peso_kg if p.peso_kg else None)
    editable = pg.get("estado") in ("POR_VALIDAR", "OBSERVADA") and "distribucion.guia_modificar" in g.perms
    from ..services import guia_datos as _gd  # V219
    gd_ = _gd.propuesta(o, pg)
    sug = _gd.sugerencias_interna() if editable and gd_.get("serie") == _gd.SERIE_INTERNA else {}  # V399
    return render_template("preguia_detail.html", transportista_propio=param("guia_transportista_propio", {}) or {},
                           numero_sugerido=sug.get("numero"), docnum_sugerido=sug.get("docnum"), sap_error=sug.get("error", ""),
                           hoy_txt=date.today().strftime("%d/%m/%Y"), gd=gd_, gd_series=_gd.SERIES, gd_tipos=_gd.TIPOS_OPERACION,
                           gd_motivos=_gd.MOTIVOS_TRASLADO, gd_docs=_gd.TIPOS_DOCUMENTO,
                           gd_transportes=_gd.TRANSPORTES, gd_almacenes=_gd.almacenes_salida(),
                           o=o, pg=pg, editable=editable, dur=gsvc.durations(pg), doc_g=doc_g,
                           doc_r=doc_r, peso_de=peso_de, ruc=param("empresa_ruc", ""),
                           print_mode=request.args.get("imprimir") == "1",
                           lapiz="distribucion.guia_modificar" in g.perms and pg.get("estado") == "VALIDADA")


@bp.route("/preguia/<int:oid>/vista-sap", methods=["GET", "POST"])
@perm_required("distribucion.ver", "distribucion.guia_modificar")
def preguia_sap_preview(oid):
    """V295: cómo quedaría la guía en SAP, sin enviarla («para poder revisarlo sin necesidad de mandarlo a SAP»).
    V329: tras validar, aquí se completan los datos de la guía (serie, transporte, placa, conductor, OC, comentario) y
    recién con «Enviar a SAP» se registra."""
    o = db().get(SalesOrder, oid) or abort(404)
    if not o.preguia:
        abort(404)
    aqui = url_for("dist.preguia_sap_preview", oid=oid)
    if request.method == "POST":
        if "distribucion.guia_modificar" not in g.perms:
            abort(403)
        f = request.form
        if f.get("accion") == "corregir":
            return act(lambda: gsvc.corregir_sap(g.user, o, f),
                       lambda c: f"Campos corregidos en SAP ({len(c)}). Ahora reenvíe la guía a SUNAT desde SAP (mismo número).",
                       aqui, lambda c: aqui)
        if f.get("accion") == "enviar":
            def _msg(r):
                if r.get("estado") == "ENVIADA":
                    return f"Guía registrada en SAP (N.° {r.get('docnum')})."
                # V336: el rechazo se muestra en rojo (no como si hubiera salido bien)
                flash("SAP no registró la guía: " + (r.get("error") or "la conexión con SAP no está disponible")
                      + " Lo completado quedó guardado: corrige y vuelve a tocar «Enviar a SAP».", "error")
                return None
            def _siguiente(r):
                # V424: «demasiados clics»: enviada la guía, se abre directo la siguiente OV del mismo despacho que falta
                # enviar (cada OV tiene su propia guía); si no queda ninguna, la misma pantalla
                if r.get("estado") != "ENVIADA":
                    return aqui
                try:  # revisión: si algo falla aquí, la guía ya se envió: se queda en su pantalla sin error
                    sig = gsvc.siguiente_por_enviar(o)
                except Exception:  # noqa: BLE001
                    sig = None
                if sig is not None:
                    flash(f"Sigue la OV {sig.numero} del mismo despacho: complétala y envíala.", "info")
                    return url_for("dist.preguia_sap_preview", oid=sig.id)
                return aqui
            return act(lambda: gsvc.enviar_sap(g.user, o, f), _msg, aqui, _siguiente)
        return act(lambda: gsvc.guardar_datos_guia(g.user, o, f), "Datos de la guía guardados (aún no se envía a SAP).",
                   aqui, lambda r: aqui)
    from ..services import guia_vista_previa as gvp
    v = gvp.armar(o, leer_sap=request.args.get("leer_sap") == "1")
    pg = o.preguia
    st = gsvc._stop(o)
    r = st.route if st is not None else None
    fecha = date.fromisoformat(pg["fecha_guia"]) if pg.get("fecha_guia") else date.today()
    items = [dict(x, cantidad=x.get("preparado"),
                  lotes=[dict(l, fp=_d(l.get("fp")), fv=_d(l.get("fv"))) for l in x.get("lotes") or []])
             for x in pg.get("items") or [] if (x.get("preparado") or 0) > 0]
    serie = v["gd"]["serie"]
    num = v["gd"].get("numero") or ("N.° lo pone SAP" if serie != "0001" else "N.° siguiente (se lee de SAP)")
    doc_g = {"stop": {"guia_numero": f"{serie} - {num}"}, "order": o, "items": items, "almacen": "",
             "motivo": v["gd"].get("motivo") or "Venta", "oc": v["gd"].get("oc") or "",
             "modalidad": "Transporte público" if v["gd"].get("transporte") == "publico" else "Transporte privado"}
    doc_r = {"fecha": fecha, "vehicle": r.vehicle if r else None, "driver": r.driver if r else None}
    # V414: la hoja muestra lo guardado en «Datos de la guía» (antes, siempre la placa y el transportista de la ruta):
    # público → transportista, placa y licencia solo si se escribieron; privado → nosotros, con la placa guardada
    gdv = v["gd"]
    if gdv.get("transporte") == "privado":
        tp = param("guia_transportista_propio", {}) or {}
        doc_r["trans"] = {"nombre": tp.get("nombre") or param("empresa_razon_social_completa", ""), "ruc": tp.get("ruc", ""),
                          "placa": gdv.get("placa") or "", "licencia": gdv.get("licencia") or ""}
    else:
        doc_r["trans"] = {"nombre": gdv.get("transportista_nombre") or "", "ruc": "",
                          "placa": gdv.get("placa") or "", "licencia": gdv.get("licencia") or ""}

    def peso_de(it):
        from ..models import Product
        p = db().get(Product, it["codigo"])
        if p is None or it.get("cantidad") is None:
            return None
        return it["cantidad"] if (p.um or "").upper().startswith("K") else (it["cantidad"] * p.peso_kg if p.peso_kg else None)
    import json
    from ..services import guia_datos as _gd
    sap_pg = pg.get("sap") or {}
    completar = (pg.get("estado") == "VALIDADA" and not sap_pg.get("docentry")
                 and "distribucion.guia_modificar" in g.perms)
    corregir = bool(sap_pg.get("docentry")) and "distribucion.guia_modificar" in g.perms
    return render_template("v295_guia_vista_sap.html", numero_sugerido=v["gd"].get("numero_sugerido"), docnum_sugerido=v["gd"].get("docnum_sugerido"),
                           sap_error=v["gd"].get("sap_error", ""), o=o, v=v, doc_g=doc_g, doc_r=doc_r, peso_de=peso_de,
                           completar=completar, corregir=corregir, sap_pg=sap_pg,
                           transportista_propio=param("guia_transportista_propio", {}) or {}, hoy_txt=date.today().strftime("%d/%m/%Y"), gd_series=_gd.SERIES, gd_tipos=_gd.TIPOS_OPERACION,
                           gd_motivos=_gd.MOTIVOS_TRASLADO, gd_docs=_gd.TIPOS_DOCUMENTO,
                           gd_transportes=_gd.TRANSPORTES, gd_almacenes=_gd.almacenes_salida(),
                           ruc=param("empresa_ruc", ""), json_body=json.dumps(dict(v["body"], **v["udf"]), ensure_ascii=False, indent=2))


def _d(v):
    try:
        return date.fromisoformat(v) if v else None
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ transporte tercero
@bp.route("/terceros", methods=["GET", "POST"])
@perm_required("terceros.ver", "terceros.registrar", "terceros.aprobar", "terceros.finanzas", "terceros.oc")
def terceros():
    back = url_for("dist.terceros")
    if request.method == "POST":
        f = request.form
        if f.get("accion") == "tarifario":
            filas = [{"id": i, "proveedor": p, "tipo_vehiculo": tv, "origen": o, "destino": d, "precio": pr, "vigente": v}
                     for i, p, tv, o, d, pr, v in zip(f.getlist("id"), f.getlist("proveedor"), f.getlist("tipo_vehiculo"),
                                                       f.getlist("origen"), f.getlist("destino"), f.getlist("precio"),
                                                       f.getlist("vigente"))]
            return act(lambda: tp.save_rates(g.user, filas, f.get("motivo", "")),
                       lambda c: f"Tarifario actualizado ({len(c)} cambio(s)); se avisó a Operaciones y Finanzas.", back)
        if f.get("accion") == "incidencia":
            sv = db().get(ThirdPartyTransport, int(f["servicio_id"])) if (f.get("servicio_id") or "").isdigit() else None
            return act(lambda: tp.register_incident(g.user, f.get("proveedor", ""), f.get("tipo", ""), f.get("descripcion", ""),
                                                    sv, f_date("fecha")), "Incidencia del proveedor registrada.", back)
        return act(lambda: tp.request_service(g.user, f), lambda t: f"Servicio #{t.id} registrado: pendiente de aprobación de "
                   "Gerencia de Operaciones.", back, redirect_fn=lambda t: url_for("dist.tercero", tid=t.id))
    if request.args.get("salida") == "mensual":  # V86: reporte mensual en Excel (en lugar de llenarlo a mano)
        from datetime import date as _d
        from flask import Response
        try:
            anio, mes = (int(x) for x in (request.args.get("mes") or _d.today().strftime("%Y-%m")).split("-")[:2])
            _d(anio, mes, 1)
        except ValueError:
            abort(400)
        return Response(tp.reporte_mensual_excel(anio, mes), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f"attachment; filename=transporte_tercero_{anio}{mes:02d}.xlsx"})
    from ..models import TransportRate
    return render_template("terceros.html", servicios=tp.services_for(g.user), indicadores=tp.provider_indicators(),
                           tarifas=list(db().execute(select(TransportRate).order_by(TransportRate.destino)).scalars()),
                           clientes=list(db().execute(select(Customer).where(Customer.es_prospecto.is_(False))
                                                      .order_by(Customer.nombre)).scalars()), motivos=tp.MOTIVOS)


@bp.route("/terceros/<int:tid>", methods=["GET", "POST"])
@perm_required("terceros.ver", "terceros.registrar", "terceros.aprobar", "terceros.finanzas", "terceros.oc")
def tercero(tid):
    t = db().get(ThirdPartyTransport, tid) or abort(404)
    back = url_for("dist.tercero", tid=tid)
    if request.method == "POST":
        f = request.form
        acc = f.get("accion")
        if acc == "aprobar":
            return act(lambda: tp.approve(g.user, t, f.get("aprobar") == "1", f.get("comentario", "")), "Decisión registrada.", back)
        if acc == "factura":
            return act(lambda: tp.register_invoice(g.user, t, f, _up("archivo", f"terc{t.id}_fact")),
                       "Factura registrada; Compras recibió la tarea de la OC.", back)
        if acc == "guia":
            return act(lambda: tp.fetch_guide(g.user, t, f.get("guia_numero", "").strip().upper()), "Guía traída al expediente.", back)
        if acc == "validar_guia":
            return act(lambda: tp.validate_guide(g.user, t, f.get("correcta") == "1", f_date("fecha")), "Guía revisada.", back)
        if acc == "oc":
            return act(lambda: tp.register_po(g.user, t, f.get("oc_numero", ""), _up("archivo", f"terc{t.id}_oc")),
                       "OC registrada.", back)
        if acc == "validar":
            return act(lambda: tp.finance_validate(g.user, t, f.get("observacion", "")), "Expediente validado.", back)
        if acc == "programar":
            return act(lambda: tp.schedule_payment(g.user, t, f_date("fecha", True), f.get("monto"), f.get("observacion", "")),
                       "Pago programado.", back)
        if acc == "pagar":
            return act(lambda: tp.register_payment(g.user, t, f.get("n"), _up("comprobante", f"terc{t.id}_pago"),
                                                   f_date("fecha_pago"), f.get("observacion", "")), "Pago registrado.", back)
        abort(400)
    return render_template("tercero_detail.html", t=t, exp=tp.expediente(t), tipos=param("terceros_tipos_servicio", {}) or {},
                           centros=param("terceros_centros_costo", []) or [], igv=float(param("igv_pct", 18) or 18))


# ------------------------------------------------------------------ presupuesto del área
@bp.route("/presupuesto", methods=["GET", "POST"])
@perm_required("presupuesto.ver", "presupuesto.registrar", "presupuesto.aprobar")
def presupuesto():
    anio = int(request.args.get("anio") or date.today().year)
    back = url_for("dist.presupuesto", anio=anio)
    b = bsvc.get("Distribución", anio)
    if request.method == "POST":
        f = request.form
        acc = f.get("accion")
        if acc == "excel":
            def _x():
                arch = request.files.get("archivo")
                if not arch or not arch.filename.lower().endswith((".xlsx", ".xlsm")):
                    raise BusinessError("Suba el presupuesto en Excel (modelo de Logística).")
                up = current_app.config["UPLOAD_DIR"]
                os.makedirs(up, exist_ok=True)
                path = os.path.join(up, f"presupuesto_{os.urandom(4).hex()}.xlsx")
                arch.save(path)
                try:
                    return bsvc.import_excel(g.user, path, anio)
                finally:
                    os.remove(path)  # puede contener datos del personal: no se conserva
            return act(_x, lambda x: f"Presupuesto {x.anio} cargado: {len(x.lines)} partidas.", back)
        if b is None and acc in ("partida",):
            b = bsvc.get("Distribución", anio, True, g.user)
        if b is None:
            abort(400)
        if acc == "partida":
            line = db().get(BudgetLine, int(f["lid"])) if (f.get("lid") or "").isdigit() else None
            return act(lambda: bsvc.save_line(g.user, b, f, line), "Partida guardada.", back)
        if acc == "real":
            line = db().get(BudgetLine, int(f.get("lid") or 0)) or abort(404)
            return act(lambda: bsvc.register_real(g.user, line, int(f.get("mes")), f_float("monto", True)), "Gasto real registrado.", back)
        if acc == "enviar":
            return act(lambda: bsvc.submit(g.user, b), "Presupuesto enviado a Administración y Finanzas.", back)
        if acc == "decidir":
            return act(lambda: bsvc.decide(g.user, b, f.get("aprobar") == "1", f.get("comentario", "")), "Decisión registrada.", back)
        abort(400)
    c = bsvc.consumption(b) if b else None
    return render_template("presupuesto.html", pres=b, c=c, anio=anio, umbral=float(param("presupuesto_alerta_pct", 75) or 75))


# ------------------------------------------------------------------ mantenimiento: informe, factura e incidencia con el taller
@bp.route("/mantenimiento/<tipo>/<int:mid>", methods=["POST"])
@perm_required("mantenimiento.flota", "distribucion.flota", "mantenimiento.factura")
def maintenance_docs(tipo, mid):
    from ..services import maintenance as mt
    obj = db().get(VehicleMaintenance if tipo == "preventivo" else Breakdown, mid) or abort(404)
    f = request.form
    back = request.referrer or url_for("dist.fleet")
    if f.get("accion") == "incidencia":
        return act(lambda: mt.workshop_incident(g.user, obj, f.get("motivo", ""), f.get("dias_fuera"), f.get("detalle", ""),
                                                f.get("taller", "")), "Incidencia con el taller registrada.", back)
    return act(lambda: mt.attach_document(g.user, obj, f.get("tipo_doc"), f.get("numero", ""), _up("archivo", f"mant{mid}")),
               "Documento adjuntado.", back)


# ------------------------------------------------------------------ V27: checklist vehicular diario (CP-OPE-004)
@bp.route("/checklist-diario", methods=["GET", "POST"])
@perm_required("distribucion.checklist", "distribucion.checklist_validar", "checklist.ver")
def daily_checklist():
    """El conductor inspecciona cada vehículo que maneja al comienzo y al final del día (fotos de adelante y de atrás).
    Seguridad valida y registra el kilometraje."""
    from flask import current_app
    from ..models import Vehicle
    from ..services.distribution import save_upload
    back = url_for("dist.daily_checklist")
    if request.method == "POST":
        f = request.form
        if f.get("accion") == "validar":
            c = db().get(VehicleChecklist, int(f.get("cid") or 0)) or abort(404)
            return act(lambda: vc.validate(g.user, c, f.get("aprobar") == "1", f.get("km"), f.get("nota", "")),
                       "Checklist revisado por Seguridad; kilometraje registrado.", back)
        v = db().get(Vehicle, int(f.get("vehicle_id") or 0))

        def _reg():
            up = current_app.config["UPLOAD_DIR"]
            fa = save_upload(request.files.get("foto_adelante"), up, f"chkdia_{f.get('vehicle_id')}_adelante")
            fb = save_upload(request.files.get("foto_atras"), up, f"chkdia_{f.get('vehicle_id')}_atras")
            valores = {k[2:]: x for k, x in f.items() if k.startswith("i_")}
            from ..services.distribution import save_evidences  # V94: más fotos del vehículo (costados, llantas, daños…)
            otras = save_evidences(request.files.getlist("fotos_otras"), up, f"chkdia_{f.get('vehicle_id')}_foto",
                                   videos=False)
            return vc.register_daily(g.user, v, f.get("momento"), valores, f.get("km"), f.get("observaciones", ""),
                                     f.get("marcas", ""), fa, fb, fotos_otras=otras)
        return act(_reg, lambda c: f"Checklist de {vc.MOMENTOS_DIA[c.momento].lower()} de {v.placa} registrado."
                   + (" Puntos NO NEGOCIABLES en mal estado: no movilice el vehículo." if c.nn_fallidos else ""), back)
    from datetime import date as _d
    from ..catalogs import IMAGENES_CHECKLIST, PARTES_VEHICULO
    st = vc.daily_status(g.user)
    veh = db().get(Vehicle, request.args.get("vehiculo", type=int) or 0)
    momento = request.args.get("momento", "INICIO_DIA")
    clave = (veh.imagen_checklist if veh else "") or _imagen_por_tipo(veh)
    hoy = list(db().execute(select(VehicleChecklist).where(VehicleChecklist.route_id.is_(None), VehicleChecklist.fecha == _d.today())
                            .order_by(VehicleChecklist.id.desc())).scalars()) if "distribucion.checklist_validar" in g.perms \
        or "checklist.ver" in g.perms or "distribucion.programar" in g.perms or "distribucion.ruta_editar" in g.perms else []
    # V97: Coordinación y Asistencia de Distribución también ven lo que registran los choferes
    return render_template("checklist_diario.html", st=st, veh=veh, momento=momento, previo=vc.previo(veh.id) if veh else {}, momentos=vc.MOMENTOS_DIA,
                           zonas=vc.zonas(), items=dict((c, i) for c, _, i, _ in vc.items()), hoy=hoy,
                           imagenes=IMAGENES_CHECKLIST.get(clave, (None, []))[1], partes=PARTES_VEHICULO)
