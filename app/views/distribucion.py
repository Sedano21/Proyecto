"""Vistas de Distribución: programación de rutas, salida, Seguridad, entrega con evidencia, incidencias y flota."""
from datetime import date, datetime

from flask import Blueprint, abort, current_app, g, redirect, render_template, request, url_for
from sqlalchemy import select

from ..catalogs import INCIDENT_TYPES
from ..services.core import BusinessError
from ..db import db
from ..models import Certificate, Driver, Incident, Route, RouteStop, SalesOrder, Vehicle
from ..services import despacho as dsp
from ..services import distribution as dsvc
from ..services.core import BusinessError
from ..services.core import audit
from .common import act, f_bool, f_date, f_float, paginate, perm_required

bp = Blueprint("dist", __name__, url_prefix="/distribucion")


@bp.route("/", methods=["GET", "POST"])
@perm_required("distribucion.ver", "distribucion.visto_bueno_calidad")
def routes():
    fecha = f_date("fecha") or date.today()
    if request.method == "POST":
        return act(lambda: dsvc.propose_routes(fecha, g.user), lambda r: f"{len(r)} ruta(s) propuesta(s).",
                   url_for("dist.routes", fecha=fecha.isoformat()))
    rows = list(db().execute(select(Route).where(Route.fecha == fecha).order_by(Route.id)).scalars())
    otras = list(db().execute(select(Route).where(Route.estado.in_(["PROPUESTA", "CONFIRMADA", "EN_RUTA"]), Route.fecha != fecha)
                              .order_by(Route.fecha)).scalars())
    pend = dsvc.dispatchable_orders(fecha)
    from ..services.orders import order_weight_kg
    from ..services.rutas_recomendaciones import recomendaciones
    usados = dsvc.orders_in_active_route()
    recs = recomendaciones(fecha, [o for o in dsvc.dispatchable_orders(fecha, require_prepared=False) if o.id not in usados])
    from ..services.ruta_puntos import puntos
    # V99: se ve la programación cargada (Excel, imagen o a mano) y lo ya confirmado; las propuestas automáticas
    # del sistema quedan aparte, plegadas
    cargadas = [r for r in rows if r.estado != "ANULADA" and (r.manual or r.estado != "PROPUESTA")]
    automaticas = [r for r in rows if r not in cargadas]
    otras = [r for r in otras if r.manual or r.estado != "PROPUESTA"]
    from ..services.rutas_excel import programaciones_subidas
    return render_template("routes.html", subidas=programaciones_subidas(fecha), rows=automaticas, cargadas=cargadas, puntos=puntos, otras=otras, fecha=fecha,
                           pend=pend, peso=lambda o: order_weight_kg(o)[0], recs=recs)


@bp.route("/programacion-excel", methods=["GET", "POST"])
@perm_required("distribucion.programar", "distribucion.ruta_editar")  # V113: también quien edita rutas cargadas
def routes_excel():
    """V80: el Coordinador de Distribución sube su programación de rutas en Excel (con chofer y auxiliares)."""
    import os
    import re as _re
    from io import BytesIO
    from flask import send_file
    from ..services import rutas_excel as rx
    fecha = f_date("fecha")
    if fecha is None:  # V305: se programa con un día de adelanto: por defecto, el siguiente día hábil
        try:
            from ..services.dias_no_laborables import siguiente_habil
            fecha = siguiente_habil("Distribución", date.today())
        except Exception:  # noqa: BLE001
            fecha = date.today()
    if request.args.get("descargar"):
        return send_file(BytesIO(rx.plantilla(fecha)), as_attachment=True,
                         download_name=f"programacion_rutas_{fecha:%Y%m%d}.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    res, archivo, nombre = None, "", ""
    if request.method == "POST":
        up = current_app.config["UPLOAD_DIR"]
        accion = request.form.get("accion", "revisar")
        try:
            if accion == "aplicar":
                archivo = os.path.basename(request.form.get("archivo", ""))
                nombre = request.form.get("nombre", "")[:120]
                if not _re.fullmatch(r"rutas_excel_[0-9a-f]{8}\.(xlsx|csv|png|jpg|jpeg|webp|gif)", archivo) or \
                        not os.path.exists(os.path.join(up, archivo)):
                    raise BusinessError("Vuelva a subir el archivo.")
                res = rx.procesar(g.user, os.path.join(up, archivo), fecha, aplicar=True, nombre_archivo=nombre)
                # V136: el archivo aplicado se conserva para que Logística (y quien vea la programación) lo vea o descargue
                rx.guardar_programacion(g.user, up, archivo, nombre, fecha, res.get("creadas") or [])
                db().commit()
                if os.path.exists(os.path.join(up, archivo + ".json")):  # V91: lo leído de la imagen
                    os.remove(os.path.join(up, archivo + ".json"))
                archivo = ""
            else:
                fs = request.files.get("archivo")
                from ..services import rutas_imagen
                nom = (fs.filename or "").lower() if fs else ""
                if not fs or not nom.endswith((".xlsx", ".xlsm", ".csv") + tuple(rutas_imagen.TIPOS)):
                    raise BusinessError("Suba su programación en Excel (.xlsx), CSV o una imagen (foto o captura: JPG, PNG).")
                os.makedirs(up, exist_ok=True)
                ext = ".csv" if nom.endswith(".csv") else (os.path.splitext(nom)[1] if rutas_imagen.es_imagen(nom)
                                                            else ".xlsx")
                archivo, nombre = f"rutas_excel_{os.urandom(4).hex()}{ext}", fs.filename[:120]
                fs.save(os.path.join(up, archivo))
                # V305: la fecha que trae el Excel manda (antes se usaba la de la pantalla: el 22/12 quedó del 21/12)
                f_arch = rx.fecha_del_archivo(os.path.join(up, archivo))
                if f_arch and f_arch != fecha:
                    from flask import flash as _fl
                    _fl(f"El Excel es de la programación del {f_arch:%d/%m/%Y}: las rutas se crearán para ese día "
                        f"(la pantalla decía {fecha:%d/%m/%Y}).", "info")
                    fecha = f_arch
                res = rx.procesar(g.user, os.path.join(up, archivo), fecha, aplicar=False)
                db().rollback()
        except BusinessError as e:
            db().rollback()
            from flask import flash
            flash(str(e), "error")
            archivo = ""
    from ..services import rutas_imagen as _ri
    return render_template("v80_rutas_excel.html", fecha=fecha, res=res, archivo=archivo, nombre=nombre,
                           imagen_ok=_ri.configurado(),
                           aplicado=request.form.get("accion") == "aplicar" and res is not None)


@bp.route("/programacion-subida/<int:aid>")
@perm_required("distribucion.ver", "distribucion.programar", "distribucion.ruta_editar")
def uploaded_schedule(aid):
    """V136: la programación tal como la subió Distribución (Excel o imagen): se ve en pantalla o se descarga."""
    import os
    from flask import send_from_directory
    from ..services import rutas_excel as rx
    p = rx.programacion_subida(aid) or abort(404)
    up = current_app.config["UPLOAD_DIR"]
    if not os.path.exists(os.path.join(up, p["archivo"])):
        abort(404)
    if request.args.get("descargar"):
        return send_from_directory(up, p["archivo"], as_attachment=True, download_name=p["nombre"] or p["archivo"])
    tabla = rx.leer_para_ver(os.path.join(up, p["archivo"])) if not p["imagen"] else None
    return render_template("v136_programacion_subida.html", p=p, tabla=tabla)


@bp.route("/ruta/<int:rid>/puntos", methods=["POST"])
@perm_required("distribucion.programar", "distribucion.ruta_editar", "distribucion.ruta_eliminar")
def route_points(rid):
    """V99: peso de un cliente de la ruta, cancelar la visita a un cliente (alerta al chofer) o eliminar la ruta."""
    from ..services import ruta_puntos as rp
    r = db().get(Route, rid) or abort(404)
    f = request.form
    volver = f.get("volver") or ""
    if not volver.startswith("/") or volver.startswith("//"):
        volver = url_for("dist.route_detail", rid=rid)
    acc = f.get("accion")
    if acc == "peso":
        return act(lambda: rp.cambiar_peso(g.user, r, f.get("tipo"), f.get("ref"), f.get("kg"), f.get("desc")),
                   "Peso actualizado.", volver)
    if acc == "cancelar":
        return act(lambda: rp.cancelar(g.user, r, f.get("tipo"), f.get("ref"), f.get("motivo", ""), f.get("desc")),
                   lambda reg: f"Visita a {reg['cliente']} cancelada: el chofer y los auxiliares recibieron la alerta"
                               + (" y la OV queda libre para reprogramarla." if reg.get("ov") else "."), volver)
    if acc == "eliminar":
        destino = url_for("dist.routes", fecha=r.fecha.isoformat())
        return act(lambda: rp.eliminar_ruta(g.user, r, f.get("motivo", "")),
                   lambda d: f"Ruta #{rid} eliminada" + (f"; sus OV ({', '.join(d['ov'])}) quedan libres para programarlas."
                                                          if d["ov"] else "."), destino)
    abort(400)


@bp.route("/ruta/<int:rid>", methods=["GET", "POST"])
@perm_required("distribucion.ver", "distribucion.carga", "distribucion.visto_bueno_calidad", "distribucion.ruta_editar")
def route_detail(rid):
    r = db().get(Route, rid) or abort(404)
    back = url_for("dist.route_detail", rid=rid)
    if request.method == "POST":
        acc = request.form.get("accion")
        u = g.user
        f = request.form
        if acc == "ajustar":
            aux = f.get("auxiliar_id", "-")
            fn = lambda: dsvc.update_route(r, u, f.get("vehicle_id") or None, f.get("driver_id") or None,  # noqa: E731
                                           None if aux == "-" else aux)
        elif acc == "mover":
            stop = db().get(RouteStop, int(f["stop_id"]))
            target = db().get(Route, int(f["target"]))
            fn = lambda: dsvc.move_stop(stop, u, target)  # noqa: E731
        elif acc == "confirmar":
            fn = lambda: dsvc.confirm_route(r, u)  # noqa: E731
        elif acc == "seguridad":
            lineas = []
            for e in dsvc.expected_lines(r):
                i = e["order_line_id"]
                lineas.append({**e, "guia": f_float(f"guia_{i}", default=0), "cargado": f_float(f"cargado_{i}", default=0),
                               "presentacion_ok": f.get(f"pres_{i}", "1") == "1",
                               "conforme": f.get(f"conf_{i}") == "1", "motivo": f.get(f"motivo_{i}", "")})

            def fn():
                arch = dsvc.save_upload(request.files.get("foto"), current_app.config["UPLOAD_DIR"], f"ruta{r.id}_seguridad")
                res = dsvc.register_security_check(r, u, f.get("guia_numero", ""), lineas)
                if arch:
                    dsp.add_photo(r, u, "seguridad_guia", arch, "Validación contra la guía")
                return res
        elif acc == "hora_seguridad":
            fn = lambda: dsvc.register_security_time(r, u, f.get("evento", ""), f.get("hora", ""))  # noqa: E731
        elif acc == "aprobar_guia":
            stop = db().get(RouteStop, int(f["stop_id"]))
            fn = lambda: dsp.approve_guide(stop, u, f.get("comentario", ""))  # noqa: E731
        elif acc == "salida":
            def fn():
                km = f_float("km_salida")
                if km is not None:
                    r.km_salida = km
                    if r.vehicle and (r.vehicle.km_actual is None or km > r.vehicle.km_actual):
                        r.vehicle.km_actual = km
                dsvc.confirm_departure(r, u, {k: f_bool(k) for k, _ in dsvc.CHECKLIST})
        elif acc == "llegada":
            fn = lambda: dsvc.register_arrival(db().get(RouteStop, int(f["stop_id"])), u)  # noqa: E731
        elif acc == "entrega":
            stop = db().get(RouteStop, int(f["stop_id"]))
            fn = lambda: _conformidad(stop, u)  # noqa: E731
        elif acc == "foto":
            def fn():  # V94: todas las fotos que se suban (sin límite)
                archs = dsvc.save_evidences(request.files.getlist("archivo"), current_app.config["UPLOAD_DIR"],
                                            f"ruta{r.id}_{f.get('etapa')}", videos=False)
                if not archs:
                    raise BusinessError("Adjunte la fotografía.")
                for arch in archs:
                    dsp.add_photo(r, u, f.get("etapa"), arch, f.get("nota", ""))
        elif acc == "incidencia_carga":
            def fn():
                archs = dsvc.save_evidences(request.files.getlist("archivo"), current_app.config["UPLOAD_DIR"],
                                            f"ruta{r.id}_incid", videos=False)
                if not archs:
                    raise BusinessError("Adjunte la foto de la incidencia.")
                dsp.register_loading_incident(r, u, archs[0], f.get("motivo", ""), f.get("hora", ""))
                for extra in archs[1:]:  # V94: las demás fotos de la incidencia, como fotos de la carga
                    dsp.add_photo(r, u, "incidencia_carga", extra, f.get("motivo", ""))
        elif acc == "chofer_carga":
            ids = [k[4:] for k in f if k.startswith("chq_")]
            lineas = {i: {"cantidad": f.get(f"chq_{i}"), "producto_ok": f.get(f"producto_ok_{i}", "1"),
                          "presentacion_ok": f.get(f"presentacion_ok_{i}", "1"), "lote_ok": f.get(f"lote_ok_{i}", "1")} for i in ids}
            fn = lambda: dsp.driver_check_load(r, u, lineas, f.get("observacion", ""))  # noqa: E731
        elif acc == "validar_carga":
            lineas = {k[4:]: {"cargado": v, "correcto": f.get(f"ok_{k[4:]}", "1") == "1"} for k, v in f.items() if k.startswith("car_")}
            fn = lambda: dsp.validate_load(r, u, lineas, f.get("observacion", ""))  # noqa: E731
        elif acc == "guia":
            stop = db().get(RouteStop, int(f["stop_id"]))

            def fn():
                arch = dsvc.save_upload(request.files.get("archivo"), current_app.config["UPLOAD_DIR"], f"guia_{stop.order.numero}")
                dsp.set_guide(stop, u, "", f.get("origen", "SAP"), arch,
                              f.get("motivo", "") if f.get("origen") == "SISTEMA" else None)
        elif acc == "factura":
            stop = db().get(RouteStop, int(f["stop_id"]))

            def fn():
                arch = dsvc.save_upload(request.files.get("archivo"), current_app.config["UPLOAD_DIR"], f"factura_{stop.order.numero}")
                return dsp.set_invoice(stop, u, f.get("numero", ""), arch)
        elif acc == "revisar_documentos":
            fn = lambda: dsp.review_documents(r, u, f_bool("impresos"))  # noqa: E731
        elif acc == "aprobar_discrepancia":
            fn = lambda: dsp.approve_exit_with_discrepancy(r, u, f.get("motivo", ""))  # noqa: E731
        elif acc == "visto_bueno":
            fn = lambda: dsp.give_exit_ok(r, u, f.get("nota", ""), f.get("rol") or None)  # noqa: E731
        elif acc == "resolver_guia":
            fn = lambda: dsp.resolve_guide_discrepancy(r, u, f.get("detalle", ""))  # noqa: E731
        elif acc == "retorno":
            def fn():
                archs = dsvc.save_evidences(request.files.getlist("foto"), current_app.config["UPLOAD_DIR"],
                                            f"ruta{r.id}_retorno", videos=False)
                for arch in archs:  # V94: todas las fotos del vehículo al retornar
                    dsp.add_photo(r, u, "vehiculo_retorno", arch, f.get("nota", ""))
                dsp.register_return(r, u, f_float("km_retorno"))
        elif acc == "costos":
            def fn():
                if "distribucion.programar" not in g.perms:
                    raise BusinessError("Los costos y la hora de salida los registra Distribución.")
                hs = (f.get("hora_salida_prog") or "").strip()
                if hs and (len(hs) != 5 or hs[2] != ":"):
                    raise BusinessError("Hora de salida programada inválida (HH:MM).")
                r.hora_salida_prog = hs
                r.costo_transporte = f_float("costo_transporte")
                r.costo_estiba = f_float("costo_estiba")
                from ..services.core import audit
                audit(u, "RUTA_COSTOS", "Route", r.id, {"hora_salida_prog": hs, "costo_transporte": r.costo_transporte,
                                                        "costo_estiba": r.costo_estiba})
        elif acc in ("externo_ok", "externo_no"):
            fn = lambda: dsvc.validate_external(r, u, acc == "externo_ok", f.get("comentario", ""))  # noqa: E731
        elif acc == "trafico":
            from ..services import maps
            if "distribucion.ver" not in g.perms:
                abort(403)
            def fn():
                res = maps.check_traffic(r, u)
                if res is None:
                    raise BusinessError("El servicio de mapas no está configurado (GOOGLE_MAPS_API_KEY): no hay datos de tráfico.")
                return res
        elif acc == "incidencia":
            stop = db().get(RouteStop, int(f["stop_id"])) if f.get("stop_id") else None
            fn = lambda: dsvc.register_incident(u, f.get("tipo"), f.get("descripcion", ""), stop=stop, route=r,  # noqa: E731
                                                cantidad=f_float("cantidad"))
        else:
            abort(404)
        msgs = {"chofer_carga": lambda res: ("Diferencias: " + "; ".join(res) + ". Se avisó para corregir.") if res else
                "Carga validada por el chofer: sigue el auxiliar.",
                "validar_carga": lambda res: ("Incongruencias: " + "; ".join(res) + ". Se avisó al almacén.") if res else
                "Carga validada: camión cargado (alerta enviada).",
                "revisar_documentos": lambda res: ("Documentos faltantes: " + "; ".join(res) + ". Se reportó a las áreas.") if res
                else "Documentos completos: Seguridad dio conformidad. Falta la autorización de salida del Líder Operativo.",
                "factura": lambda res: "Factura cargada" + (" (con modificaciones respecto a la OV: " + "; ".join(res) + ")" if res else ".")}
        return act(fn, msgs.get(acc, "Ruta actualizada."), back)
    vehicles = list(db().execute(select(Vehicle).where(Vehicle.disponible.is_(True)).order_by(Vehicle.capacidad_kg)).scalars())
    drivers = list(db().execute(select(Driver).where(Driver.disponible.is_(True))).scalars())
    others = list(db().execute(select(Route).where(Route.fecha == r.fecha, Route.id != r.id,
                                                   Route.estado.in_(["PROPUESTA", "CONFIRMADA"]))).scalars())
    certs = {st.id: list(db().execute(select(Certificate).where(Certificate.order_id == st.order_id,
                                                                  Certificate.estado != "ANULADO")).scalars()) for st in r.stops}
    from ..services import maps
    from ..models import User
    auxiliares = list(db().execute(select(User).where(User.role_code == "AUX_DESPACHO", User.activo.is_(True))
                                   .order_by(User.nombre)).scalars())
    from ..services.ov_sap import guias_de  # V70: guía y factura de SAP de cada OV para validar la carga
    from ..services import carga_v70
    from ..services.ruta_chofer_v73 import certificados_de
    from ..services.ruta_puntos import puntos as _puntos_v99
    return render_template("route_detail.html", r=r, guias=guias_de([st.order for st in r.stops]), carga_v70=carga_v70,
                           puntos_bol=_puntos_v99(r),
                           certs_ov=certificados_de([r]),
                           vehicles=vehicles, drivers=drivers, others=others, auxiliares=auxiliares,
                           gmaps=maps.gmaps_link(r), embed=maps.embed_url(r), estimado=maps.estimate(r) if not maps.api_key() else None,
                           maps_ok=bool(maps.api_key()),
                           checklist=dsvc.CHECKLIST, expected=dsvc.expected_lines(r), tipos=INCIDENT_TYPES,
                           grupos=__import__("app.catalogs", fromlist=["x"]).INCIDENT_GROUPS,
                           subtipos=__import__("app.catalogs", fromlist=["x"]).INCIDENT_SUBTYPES,
                           preguia=dsp.preguia(r), etapas=dsp.ETAPAS_FOTO, certs=certs,
                           faltan=dsp.missing_documents(r) if r.estado == "CONFIRMADA" else [],
                           billing=dsp.billing_status, vb_req=dsp.required_exit_approvals(r), vb_label=dsp.VB_LABEL,
                           vb_puede=dsp.roles_vb_de(r, g.user),
                           horas_seg=dsvc.HORAS_SEGURIDAD, v22=_v22_ctx(r, auxiliares))


def _v22_ctx(r, auxiliares):
    """V22: cambios a la ruta, varios auxiliares, traslados, peso permitido y real, pernocte."""
    from ..services import rutas_manual as rm
    from ..services.ausencias import unavailable_driver_ids
    from ..services.orders import order_weight_kg
    ctx = {"traslados": rm.route_transfers(r), "sobrecarga": rm.overload(r), "permitido": rm.capacidad(r.vehicle)[0],
           "real": rm.capacidad(r.vehicle)[1], "auxs": [a for a in auxiliares if a.id in (r.auxiliares or [])] or
           ([r.auxiliar] if r.auxiliar else []), "ausentes": unavailable_driver_ids(r.fecha)}
    if r.estado in rm.EDITABLES and ("distribucion.programar" in g.perms or "distribucion.ruta_editar" in g.perms):
        usados = dsvc.orders_in_active_route()
        ctx["pend"] = [(o, rm.peso_ov(o)) for o in dsvc.dispatchable_orders(r.fecha, require_prepared=False)
                       if o.id not in usados or rm.automatic_proposal(o, r) is not None]
        ctx["libres"] = [(t, rm.transfer_weight(t)) for t in rm.open_transfers()]
    return ctx


def _conformidad(stop, u):
    """Conformidad digital del chofer: nombre y DNI de quien recibe, firma en pantalla, foto y guía firmada."""
    f = request.form
    updir = current_app.config["UPLOAD_DIR"]
    firma = dsvc.save_signature(f.get("firma", ""), updir, f"ov{stop.order.numero}")
    foto = dsvc.save_upload(request.files.get("foto"), updir, f"foto_{stop.order.numero}")
    # V33: solo la guía de remisión firmada de esta parada: foto o PDF y el número de la guía, que debe coincidir
    from ..services.v33 import verificar_guia_firmada
    verificar_guia_firmada(stop, request.files.get("guia"), f.get("guia_numero_adjunta", ""))
    guia = dsvc.save_upload(request.files.get("guia"), updir, f"guia_{stop.order.numero}")
    entregas = {k[4:]: v for k, v in f.items() if k.startswith("ent_") and v != ""}
    foto_rec = dsvc.save_upload(request.files.get("receptor_foto"), updir, f"receptor_{stop.order.numero}")
    novedades = {k[9:]: {"tipo": v, "observado": f.get(f"nov_obs_{k[9:]}", ""), "motivo": f.get(f"nov_motivo_{k[9:]}", "")}
                 for k, v in f.items() if k.startswith("nov_tipo_") and v}  # V70: inconformidad por SKU
    recepcion = f.get("recepcion") or "CONFORME"
    if recepcion == "CONFORME":
        entregas, novedades = {}, {}
    dsvc.register_delivery(stop, u, foto, guia, entregas, f.get("observacion", ""), f.get("receptor_nombre", ""),
                           f.get("receptor_dni", ""), firma, f.get("receptor_tipo", "DNI"), foto_rec,
                           f.get("receptor_motivo", ""), recepcion, novedades)


@bp.route("/mis-entregas", methods=["GET", "POST"])
@perm_required("distribucion.conformidad")
def my_deliveries():
    """Vista simple del chofer: sus paradas en tarjetas, «Llegué» y la conformidad digital (sin reportes manuales)."""
    back = url_for("dist.my_deliveries")
    if request.method == "POST" and request.form.get("accion") == "averia":  # V18: el chofer reporta una avería
        from flask import current_app
        from ..services import maintenance as msvc
        from ..services.distribution import save_upload
        v = db().get(Vehicle, int(request.form.get("vehicle_id") or 0)) or abort(404)
        return act(lambda: msvc.report_breakdown(g.user, v, request.form.get("descripcion", ""), request.form.get("severidad"),
                                                 request.form.get("km"), save_upload(request.files.get("foto"),
                                                                                     current_app.config["UPLOAD_DIR"], f"averia_{v.id}")),
                   "Avería reportada: Distribución y Mantenimiento ya fueron alertados.", back)
    if request.method == "POST":
        stop = db().get(RouteStop, int(request.form.get("stop_id") or 0)) or abort(404)
        drv = stop.route.driver
        if drv is None or drv.user_id != g.user.id:
            abort(403)
        if request.form.get("accion") == "llegada":
            return act(lambda: dsvc.register_arrival(stop, g.user), "Llegada registrada.", back)
        return act(lambda: _conformidad(stop, g.user), "Conformidad registrada.", back)
    rutas = dsvc.driver_stops(g.user)
    mios = {r.vehicle for r, *_ in rutas if getattr(r, "vehicle", None)} if rutas and isinstance(rutas[0], tuple) else set()
    vehiculos = sorted(mios, key=lambda v: v.placa) or list(db().execute(select(Vehicle).where(Vehicle.baja.is_(False)).order_by(Vehicle.placa)).scalars())
    from ..services.vehicle_checklist import driver_checklists
    return render_template("my_deliveries.html", rutas=rutas, vehiculos=vehiculos, checks=driver_checklists(g.user))


@bp.route("/rastreo", methods=["GET", "POST"])
@perm_required("distribucion.rastreo")
def tracking():
    """Rastreo de unidades en movimiento (GEOSATELITAL)."""
    from ..services import geosat
    from ..services.fleet import soat_status
    if request.method == "POST":
        v = db().get(Vehicle, int(request.form.get("vehicle_id") or 0)) or abort(404)
        return act(lambda: geosat.set_vehicle_link(v, g.user, request.form.get("geosat_link", ""), request.form.get("horas")),
                   f"Enlace de seguimiento de {v.placa} guardado.", url_for("dist.tracking"))
    vehs = list(db().execute(select(Vehicle).where(Vehicle.baja.is_(False)).order_by(Vehicle.propio.desc(), Vehicle.placa)).scalars())
    en_ruta = {r.vehicle_id: r for r in db().execute(select(Route).where(Route.estado == "EN_RUTA")).scalars()}
    return render_template("tracking.html", t=geosat.tracking_board(vehs), en_ruta=en_ruta, soat=soat_status,
                           link_status=geosat.link_status)


@bp.route("/ruta/<int:rid>/folio")
@perm_required("distribucion.ver", "distribucion.carga", "distribucion.visto_bueno_salida", "distribucion.seguridad",
               "distribucion.visto_bueno_calidad", "calidad.ver", "picking.asignar", "tareas.ejecutar")  # V70: todos los que validan
def folio(rid):
    """Pre-guía / guía del sistema y folio de documentos por pedido (imprimible)."""
    r = db().get(Route, rid) or abort(404)
    certs = {st.id: list(db().execute(select(Certificate).where(Certificate.order_id == st.order_id,
                                                                  Certificate.estado != "ANULADO")).scalars()) for st in r.stops}
    from ..models import Product
    from ..services.core import param
    pg = dsp.preguia(r)
    ov = request.args.get("ov", type=int)
    if ov:  # una sola OV (expediente de la OV)
        pg = [x for x in pg if x["order"].id == ov]

    def peso_de(it):
        p = db().get(Product, it["codigo"])
        if p is None:
            return None
        if (p.um or "").upper().startswith("K"):
            return it["cantidad"]
        return it["cantidad"] * p.peso_kg if p.peso_kg else None
    return render_template("folio.html", r=r, preguia=pg, certs=certs, empresa=param("empresa_razon_social", ""),
                           ruc=param("empresa_ruc", ""), tipo=request.args.get("tipo", "folio"), peso_de=peso_de)


@bp.route("/seguridad/hoy", methods=["GET", "POST"])
@perm_required("distribucion.seguridad", "seguridad.llegadas", "distribucion.checklist_validar")
def security_today():
    """V79: panel del día de Seguridad: checklists vehiculares para contrastar, unidades programadas para hoy,
    traslados y llegadas de compras e importaciones, cada uno con su botón «Validar»."""
    if not ({"distribucion.seguridad", "distribucion.checklist_validar"} & set(g.perms)):
        # V138: «a Calidad le está saliendo el checklist de distribución»: quien solo valida llegadas (Calidad) va a ellas
        return redirect(url_for("dist.arrivals"))
    from ..models import VehicleChecklist
    from ..services import seguridad_v79 as sv
    back = url_for("dist.security_today", _anchor=request.form.get("ancla", "")) if request.method == "POST" else ""
    if request.method == "POST":
        f = request.form
        if f.get("accion") == "contrastar":
            c = db().get(VehicleChecklist, int(f.get("cid") or 0)) or abort(404)
            valores = {k[2:]: x for k, x in f.items() if k.startswith("s_")}
            return act(lambda: sv.contrastar(g.user, c, valores, f.get("km"), f.get("nota", "")),
                       lambda c: "Checklist contrastado: coincide con el chofer." if c.estado == "VALIDADO"
                       else "Checklist observado: se avisó a Distribución.", back)
        if f.get("accion") in ("fumi_ingreso", "fumi_salida"):  # V86: ingreso y salida del equipo de fumigación
            from ..models import FumigationVisit
            from ..services import fumigacion_visitas as fv
            v = db().get(FumigationVisit, int(f.get("vid") or 0)) or abort(404)
            hora = None
            if f.get("hora"):
                try:
                    hora = datetime.combine(date.today(), datetime.strptime(f["hora"], "%H:%M").time())
                except ValueError:
                    hora = None
            if f["accion"] == "fumi_ingreso":
                return act(lambda: fv.registrar_ingreso(g.user, v, hora, f.get("personas", ""), f.get("placa", ""),
                                                        f.get("observacion", "")), "Ingreso de la fumigación registrado.", back)
            return act(lambda: fv.registrar_salida(g.user, v, hora, f.get("observacion", "")),
                       "Salida de la fumigación registrada.", back)
        tipo = f.get("tipo", "")

        def _validar():
            up = current_app.config["UPLOAD_DIR"]
            fotos = [dsvc.save_upload(x, up, f"seg_{tipo}_{f.get('id')}") for x in request.files.getlist("fotos")][:6]
            contados = {int(k[3:]): f_float(k) for k in f if k.startswith("ct_")}
            return sv.validar(g.user, tipo, f.get("id"), contados, f.get("estado_ok", "1") == "1", f.get("estado_obs", ""),
                              f.get("vehiculo_ok", "1") == "1", f.get("vehiculo_obs", ""), f.get("placa", ""),
                              f.get("chofer", ""), f.get("incidente", ""), fotos, f.get("hora", ""))
        return act(_validar, lambda c: "Validación conforme registrada." if c.conforme
                   else "Validación no conforme registrada y notificada.", back)
    dia = f_date("fecha") if request.args.get("fecha") else None
    from ..services import fumigacion_visitas as fv
    return render_template("v79_seguridad.html", p=sv.panel(dia), tipos=sv.TIPOS, puede=sv.has_perm,
                           momentos={**vc_momentos()}, fumigaciones=fv.del_dia(dia), tipos_fumi=fv.TIPOS)


def vc_momentos():
    from ..services import vehicle_checklist as vc
    return {**vc.MOMENTOS_DIA, "SALIDA": "Salida de ruta", "RETORNO": "Retorno de ruta"}


@bp.route("/seguridad/llegadas", methods=["GET", "POST"])
@perm_required("seguridad.llegadas")
def arrivals():
    """Seguridad: cuadro de llegadas de compras nacionales e importaciones (obs. demo v0.7)."""
    from ..services import security as ssvc
    if request.method == "POST":
        f = request.form

        def _do():
            foto = dsvc.save_upload(request.files.get("foto"), current_app.config["UPLOAD_DIR"], f"llegada_{f.get('tipo')}_{f.get('id')}")
            return ssvc.register_arrival_check(g.user, f.get("tipo"), int(f.get("id") or 0), f_float("cantidad"),
                                               f.get("conforme") == "1", f.get("motivo", ""), foto, f.get("placa", ""),
                                               f.get("chofer", ""), f.get("hora", ""))
        return act(_do, lambda c: "Llegada conforme registrada." if c.conforme else "Incidente registrado y notificado.",
                   url_for("dist.arrivals"))
    return render_template("arrivals.html", filas=ssvc.arrivals(int(request.args.get("dias") or 7)))


@bp.route("/incidencias", methods=["GET", "POST"])
@perm_required("distribucion.ver")
def incidents():
    from datetime import date as _date
    if request.method == "POST":
        f = request.form
        o = db().execute(select(SalesOrder).where(SalesOrder.numero == f.get("ov", "").strip())).scalars().first()
        lineas = []
        if o is not None:  # novedades por ítem de la OV elegida (devuelto y/o novedad)
            for l in o.lines:
                dev = f_float(f"dev_{l.id}")
                nov = f.get(f"nov_{l.id}", "").strip()
                if dev or nov:
                    lineas.append({"line_id": l.id, "producto": l.product_code, "devuelto": dev or 0,
                                   "motivo": f.get(f"mot_{l.id}", "").strip() or nov, "novedad": nov})
        return act(lambda: dsvc.register_incident(g.user, f.get("tipo"), f.get("descripcion", ""), order=o,
                                                  cantidad=f_float("cantidad"), entrega=f.get("entrega", ""), lineas=lineas),
                   "Incidencia registrada y alertada.", url_for("dist.incidents"))
    try:
        dia = _date.fromisoformat(request.args.get("fecha") or _date.today().isoformat())
    except ValueError:
        dia = _date.today()
    paradas = dsvc.orders_on_route() if not request.args.get("fecha") else dsvc.todays_orders(dia)
    rows = list(db().execute(select(Incident).order_by(Incident.id.desc()).limit(200)).scalars())
    from ..catalogs import INCIDENT_GROUPS, INCIDENT_SUBTYPES
    from ..services.catalogs_helpers import incident_group_name, incident_type_name
    return render_template("incidents.html", rows=paginate(rows), tipos=INCIDENT_TYPES, grupos=INCIDENT_GROUPS, subtipos=INCIDENT_SUBTYPES,
                           nombre=incident_type_name, grupo_nombre=incident_group_name, paradas=paradas, dia=dia,
                           por_dia=bool(request.args.get("fecha")))


@bp.route("/flota", methods=["GET", "POST"])
@perm_required("distribucion.flota")
def fleet():
    s = db()
    if request.method == "POST":
        f = request.form

        if f.get("tipo") == "excel":
            from ..services.fleet import import_vehicles

            def _xls():
                arch = request.files.get("archivo")
                if not arch or not arch.filename.lower().endswith((".xlsx", ".xlsm", ".csv")):
                    raise BusinessError("Suba el Excel (.xlsx) o CSV de unidades.")
                import os
                up = current_app.config["UPLOAD_DIR"]
                os.makedirs(up, exist_ok=True)
                path = os.path.join(up, f"flota_{os.urandom(4).hex()}{os.path.splitext(arch.filename)[1].lower()}")
                arch.save(path)
                return import_vehicles(g.user, path)
            return act(_xls, lambda r: f"Unidades: {r['nuevas']} nuevas, {r['actualizadas']} actualizadas."
                       + (" Errores: " + " | ".join(r["errores"][:5]) if r["errores"] else "")
                       + " Registre la capacidad (kg) de las unidades nuevas para asignarlas a rutas.", url_for("dist.fleet"))

        if f.get("accion") == "eliminar":  # V94: eliminar unidad o conductor (de baja si tiene historial)
            from ..services.fleet import eliminar
            return act(lambda: eliminar(g.user, f.get("tipo"), f.get("id"), f.get("motivo", ""),
                                        f.get("desactivar_usuario") == "1", f.get("desvincular") == "1"),
                       lambda r: f"{'Unidad' if f.get('tipo') == 'vehiculo' else 'Conductor'} "
                                 + ("eliminado de Flota." if r == "eliminado" else
                                    "dado de baja: ya no aparece en Flota ni se puede asignar; su historial se conserva."),
                       url_for("dist.fleet"))

        def _do():
            if f.get("tipo") == "vehiculo":
                v = s.get(Vehicle, int(f["id"])) if f.get("id") else None
                if v is None:
                    v = Vehicle(placa=f["placa"].strip().upper(), capacidad_kg=0)
                    s.add(v)
                v.descripcion = f.get("descripcion", v.descripcion)
                for campo in ("marca", "modelo", "tipo_unidad", "flota", "nombre_geosat"):
                    if campo in f:
                        setattr(v, campo, f.get(campo, "").strip()[:60])
                if f.get("anio"):
                    v.anio = int(f["anio"])
                if f.get("km_actual"):
                    v.km_actual = f_float("km_actual")
                v.propio = f.get("propio") == "1"
                v.capacidad_kg = f_float("capacidad_kg", True)
                v.volumen_m3 = f_float("volumen_m3")
                v.disponible = f.get("disponible") == "1"
                v.conductor_habitual_id = int(f["conductor_habitual_id"]) if f.get("conductor_habitual_id") else None
                audit(g.user, "VEHICULO_GUARDADO", "Vehicle", v.placa, {"capacidad": v.capacidad_kg, "disponible": v.disponible})
            else:
                d = s.get(Driver, int(f["id"])) if f.get("id") else None
                if d is None:
                    d = Driver(nombre=f["nombre"].strip())
                    s.add(d)
                d.licencia = f.get("licencia", d.licencia)
                d.externo = f.get("externo") == "1"
                d.disponible = f.get("disponible") == "1"
                # V86: del chofer externo (tercero) se guarda su DNI con foto, teléfono y empresa
                for campo, largo in (("documento", 20), ("telefono", 30), ("empresa", 160)):
                    if campo in f:
                        setattr(d, campo, f.get(campo, "").strip()[:largo])
                foto = dsvc.save_upload(request.files.get("foto_dni"), current_app.config["UPLOAD_DIR"], "dni_chofer")
                if foto:
                    d.foto_dni = foto
                if d.externo and not d.user_id and not (d.documento and d.foto_dni):
                    raise BusinessError("Del chofer externo registre su DNI y suba la foto del DNI.")
                audit(g.user, "CONDUCTOR_GUARDADO", "Driver", d.nombre, {"disponible": d.disponible, "dni": d.documento,
                                                                       "foto_dni": bool(d.foto_dni)})
        return act(_do, "Guardado.", url_for("dist.fleet"))
    from ..services.fleet import soat_status, sync_conductor_users
    if sync_conductor_users():  # V28: los usuarios con perfil de conductor aparecen solos
        db().commit()
    ver_baja = request.args.get("baja") == "1"  # V94: los dados de baja solo se ven si se pide
    vq, dq = select(Vehicle).order_by(Vehicle.capacidad_kg), select(Driver).order_by(Driver.nombre)
    if not ver_baja:
        vq, dq = vq.where(Vehicle.baja.is_(False)), dq.where(Driver.baja.is_(False))
    from sqlalchemy import func as _f
    n_baja = (s.execute(select(_f.count()).select_from(Vehicle).where(Vehicle.baja.is_(True))).scalar() or 0) + \
        (s.execute(select(_f.count()).select_from(Driver).where(Driver.baja.is_(True))).scalar() or 0)
    return render_template("fleet.html", vehicles=list(s.execute(vq).scalars()), drivers=list(s.execute(dq).scalars()),
                           soat=soat_status, ver_baja=ver_baja, n_baja=n_baja)


# ------------------- seguimiento de flota (obs. demo v0.6) -------------------
@bp.route("/flota/seguimiento")
@perm_required("flota.ver", "distribucion.flota")
def fleet_tracking():
    from ..services import fleet
    vehs = list(db().execute(select(Vehicle).where(Vehicle.baja.is_(False)).order_by(Vehicle.propio.desc(), Vehicle.placa)).scalars())
    return render_template("fleet_tracking.html", filas=[(v, fleet.status(v)) for v in vehs], tipos=fleet.TIPOS_DOC)


@bp.route("/flota/vehiculo/<int:vid>", methods=["GET", "POST"])
@perm_required("flota.ver", "distribucion.flota", "mantenimiento.factura")
def vehicle_detail(vid):
    from ..models import VehicleDocument, VehicleMaintenance
    from ..services import fleet
    v = db().get(Vehicle, vid) or abort(404)
    if request.method == "POST":
        f = request.form
        acc = f.get("accion")
        up = current_app.config["UPLOAD_DIR"]
        fn = {
            "documento": lambda: fleet.add_document(g.user, v, f.get("tipo"), f.get("numero", ""), f_date("fecha"), f_date("vencimiento"),
                                                    f_float("monto"), f.get("estado", ""), f.get("observacion", ""),
                                                    dsvc.save_upload(request.files.get("archivo"), up, f"veh{v.id}_doc"), f.get("hora", "")),
            "combustible": lambda: fleet.add_fuel(g.user, v, f_date("fecha"), f_float("km", True), f_float("galones", True),
                                                  f_float("monto")),
            "mantenimiento": lambda: fleet.add_maintenance(g.user, v, f_date("fecha"), f.get("tipo", "PREVENTIVO"), f_float("km"),
                                                           f.get("descripcion", ""), f_float("costo"), f_float("proximo_km"),
                                                           f_date("proxima_fecha")),
        }.get(acc) or abort(400)
        return act(fn, "Registro guardado.", url_for("dist.vehicle_detail", vid=vid))
    docs = list(db().execute(select(VehicleDocument).where(VehicleDocument.vehicle_id == v.id)
                             .order_by(VehicleDocument.id.desc())).scalars())
    mants = list(db().execute(select(VehicleMaintenance).where(VehicleMaintenance.vehicle_id == v.id)
                              .order_by(VehicleMaintenance.fecha.desc())).scalars())
    consulta = None
    if request.args.get("fecha"):
        consulta = fleet.who_had(v, f_date("fecha"))
    return render_template("vehicle_detail.html", v=v, st=fleet.status(v), docs=docs, mants=mants, tipos=fleet.TIPOS_DOC,
                           consulta=consulta, fecha_consulta=request.args.get("fecha", ""),
                           rutas=list(db().execute(select(Route).where(Route.vehicle_id == v.id).order_by(Route.fecha.desc())
                                                   .limit(15)).scalars()))


# ------------------- guías de remisión (ronda UX 24-oct-2026, sección 5) -------------------
GUIA_ESTADOS = {"EMITIDA": "Emitida", "IMPRESA": "Impresa", "EN_RUTA": "En ruta", "FIRMADA": "Firmada por el cliente",
                "OBSERVADA": "Observada", "DEVUELTA": "Devuelta", "ANULADA": "Anulada"}


@bp.route("/guias", methods=["GET", "POST"])
@perm_required("guias.estado")
def guides():
    """El Auxiliar de Despacho consulta las guías de remisión y reporta su estado."""
    from ..services.core import audit as _audit
    from ..models import now as _now
    if request.method == "POST":
        f = request.form
        st = db().get(RouteStop, int(f.get("stop_id") or 0)) or abort(404)

        def _do():
            e = f.get("estado", "")
            if e not in GUIA_ESTADOS:
                raise BusinessError("Estado de guía no válido.")
            if e in ("OBSERVADA", "DEVUELTA", "ANULADA") and not f.get("nota", "").strip():
                raise BusinessError("Indique el motivo.")
            st.guia_estado = e
            st.guia_estado_hist = list(st.guia_estado_hist or []) + [{"estado": e, "nota": f.get("nota", "").strip(),
                                                                       "user": g.user.nombre,
                                                                       "ts": _now().isoformat(timespec="minutes")}]
            _audit(g.user, "GUIA_ESTADO", "RouteStop", st.id, {"guia": st.guia_numero, "estado": e, "nota": f.get("nota", "")})
        return act(_do, "Estado de la guía reportado.", url_for("dist.guides", fecha=f.get("fecha", "")))
    fecha = f_date("fecha") or date.today()
    rutas = list(db().execute(select(Route).where(Route.fecha == fecha, Route.estado != "ANULADA").order_by(Route.id)).scalars())
    q = (request.args.get("q") or "").strip().upper()
    paradas = [st for r in rutas for st in r.stops
               if not q or q in (st.guia_numero or "").upper() or q in st.order.numero.upper() or q in st.order.customer.nombre.upper()]
    return render_template("guides.html", paradas=paradas, fecha=fecha, estados=GUIA_ESTADOS, q=q)


@bp.route("/recorridos")
@perm_required("distribucion.ver", "distribucion.programar")
def routes_by_vehicle():
    """V70: recorrido punto a punto de cada vehículo en el día (central → clientes → retorno → nueva carga…)."""
    from ..services import recorrido
    return render_template("v70_recorridos.html", d=recorrido.del_dia(f_date("fecha") or date.today()))


# ------------------------------------------------------------------ V73: mi ruta paso a paso (chofer y auxiliar)
@bp.route("/mi-ruta", methods=["GET", "POST"])
@perm_required("distribucion.conformidad", "distribucion.visto_bueno_salida", "distribucion.carga", "distribucion.programar")
def my_route():
    """Pantalla simple, para el celular, del chofer y del auxiliar de distribución: validar la carga guía por guía, salir,
    llegar, ser atendido, dar la conformidad y salir del cliente; además, avisar si no los dejan ingresar, reportar
    peajes, combustible y parqueo, y ver los documentos y el correo de la cita."""
    from ..services import ruta_chofer_v73 as rc
    from ..services.distribution import save_upload
    back = url_for("dist.my_route")
    if request.method == "POST":
        f = request.form
        acc = f.get("accion")
        up = current_app.config["UPLOAD_DIR"]
        if acc == "zona_limpia":  # V97: foto(s) de la zona de carga limpia
            r = db().get(Route, int(f.get("rid") or 0)) or abort(404)
            from ..services import despacho as _dsp
            from ..services.distribution import save_evidences

            def _zl():
                if not rc.es_de_la_ruta(g.user, r) and "distribucion.programar" not in g.perms:
                    raise BusinessError("Lo registra el chofer o el auxiliar de la ruta.")
                archs = save_evidences(request.files.getlist("fotos"), up, f"ruta{r.id}_zona_limpia", videos=False)
                if not archs:
                    raise BusinessError("Tome la foto de la zona de carga limpia.")
                for a in archs:
                    _dsp.add_photo(r, g.user, "zona_limpia", a, "")
            return act(_zl, "Foto de la zona de carga limpia registrada.", back + f"#ruta{r.id}")
        if acc in ("libre_llegada", "libre_entrega"):  # V99: clientes sin OV de la programación
            r = db().get(Route, int(f.get("rid") or 0)) or abort(404)
            from ..services import ruta_puntos as _rp
            from ..services.distribution import save_evidences

            def _li():
                fotos = save_evidences(request.files.getlist("fotos"), up, f"ruta{r.id}_sinov", videos=False) \
                    if acc == "libre_entrega" else []
                return _rp.marcar_libre(g.user, r, f.get("ref"), acc[6:], f.get("desc"), fotos)
            return act(_li, "Llegada registrada." if acc == "libre_llegada" else "Entrega registrada.",
                       back + f"#parada-L{f.get('ref')}")
        if acc in ("unidad_lista", "quienes_cargan", "vb_chofer"):  # V143: todo el paso de la carga desde «Mi ruta»
            r = db().get(Route, int(f.get("rid") or 0)) or abort(404)
            from ..services import carga_v70 as _cv, chofer_v143 as _ch
            if acc == "unidad_lista":
                return act(lambda: _cv.unidad_lista(g.user, r, f.get("limpia") == "1", f.get("ubicacion"), f.get("otra", ""),
                                                    f.get("nota", "")), "Aviso enviado: Almacén ya sabe que la unidad está lista.",
                           back + f"#ruta{r.id}")
            if acc == "quienes_cargan":
                return act(lambda: _ch.marcar_quienes_cargan(g.user, r, f.getlist("asignados"), f.get("nota", "")),
                           "Registrado quiénes están cargando.", back + f"#ruta{r.id}")

            def _vb():
                req = _ch.requisitos_salida(r, g.user)
                if not req["puede_vb"]:
                    raise BusinessError("Antes de su visto bueno falta: " + ", ".join(req["falta"] or ["nada pendiente suyo"]) + ".")
                from ..services import despacho as _dsp
                return _dsp.give_exit_ok(r, g.user, "Desde Mi ruta", "CHOFER")
            return act(_vb, "Visto bueno de salida registrado: falta la autorización del Líder Operativo.", back + f"#ruta{r.id}")
        if acc in ("checklist", "gasto"):
            r = db().get(Route, int(f.get("rid") or 0)) or abort(404)
            if acc == "checklist":
                lineas = {k[3:]: {"ok": f.get(f"ok_{k[3:]}") == "1", "cantidad": v} for k, v in f.items() if k.startswith("ca_")}
                extras = [{"producto": p, "cantidad": c} for p, c in zip(f.getlist("extra_producto"), f.getlist("extra_cantidad"))]
                return act(lambda: rc.registrar_checklist(g.user, r, f.get("oid"), lineas, f.get("observacion", ""),
                                                          f.get("mal_paletizado") == "1", f.get("obs_calidad", ""),
                                                          no_sale=f.get("no_sale") == "1", extras=extras),
                           lambda res: "Checklist de la guía guardado: todo conforme." if res[0]["conforme"]
                           else "Checklist guardado: se avisó a Almacén lo que no cuadra.", back + f"#ruta{r.id}")
            foto = save_upload(request.files.get("foto"), up, f"gasto_ruta{r.id}") if request.files.get("foto") else ""
            return act(lambda: rc.registrar_gasto(g.user, r, f.get("tipo"), f.get("monto"), f.get("lugar", ""),
                                                  f.get("comprobante") == "1", foto, f.get("nota", "")),
                       "Registrado: ya les llegó el aviso.", back + f"#ruta{r.id}")
        stop = db().get(RouteStop, int(f.get("stop_id") or 0)) or abort(404)
        dest = back + f"#parada{stop.id}"
        if acc == "llegada":
            return act(lambda: dsvc.register_arrival(stop, g.user), "Llegada registrada.", dest)
        if acc in ("atencion", "descarga_fin", "salida"):
            return act(lambda: rc.marcar(g.user, stop, acc), "Registrado: Comercial ya fue avisado.", dest)
        if acc == "guia_firmada":  # V95: foto(s) de la guía firmada por el cliente
            from ..services.distribution import save_evidences
            archs = save_evidences(request.files.getlist("guia_fotos"), up, f"guia_firmada_{stop.order.numero}", videos=False)
            return act(lambda: rc.subir_guia_firmada(g.user, stop, archs), "Guía firmada guardada en el expediente.", dest)
        if acc == "impedimento":
            return act(lambda: rc.impedimento(g.user, stop, f.get("nota", "")),
                       "Aviso enviado a Comercial y a Distribución para que habiliten el ingreso.", dest)
        if acc == "correo_cita":
            arch = save_upload(request.files.get("archivo"), up, f"cita_{stop.order.numero}")
            return act(lambda: rc.adjuntar_correo_cita(g.user, stop, arch, f.get("nota", "")), "Correo de la cita adjuntado.", dest)
        abort(400)
    rutas = rc.rutas_de(g.user)
    from ..services.ov_sap import guias_de
    from ..services import carga_v70
    # V79: pantalla rediseñada para el chofer y el auxiliar (un paso a la vez, guía desplegable)
    from ..services import chofer_v143 as ch
    carga = {r.id: {"personal": ch.personal_para_marcar(r), "sugeridos": ch.cargadores_sugeridos(r),
                    "req": ch.requisitos_salida(r, g.user)} for r in rutas}  # V143
    return render_template("v79_mi_ruta.html", vistas=[rc.vista_ruta(r, g.user) for r in rutas], pasos=rc.PASOS,
                           carga_v70=carga_v70, tipos_gasto=rc.TIPOS_GASTO, practica=False, carga=carga, guia_de=rc.guia_de,
                           guias=guias_de([st.order for r in rutas for st in r.stops]), certs_ov=rc.certificados_de(rutas))


@bp.route("/mi-ruta/practica")
@perm_required("distribucion.conformidad", "distribucion.visto_bueno_salida", "distribucion.carga", "distribucion.programar")
def my_route_practice():
    """V79: ruta de práctica para capacitar a choferes y auxiliares: ficticia, no guarda nada ni avisa a nadie."""
    from ..services import ruta_chofer_v73 as rc
    return render_template("v79_mi_ruta.html", vistas=[rc.vista_practica()], pasos=rc.PASOS, tipos_gasto=rc.TIPOS_GASTO,
                           practica=True)


@bp.route("/demoras-clientes")
@perm_required("distribucion.ver", "distribucion.programar")
def customer_delays():
    """V73: cuánto se espera y cuánto dura la atención en cada cliente (para reducir unidades de terceros)."""
    from ..services import ruta_chofer_v73 as rc
    return render_template("v73_demoras.html", d=rc.demoras(f_date("desde"), f_date("hasta")))


# ------------------------------------------------------------------ V85: informe de incidencias de la ruta
@bp.route("/ruta/<int:rid>/incidencias")
@perm_required("distribucion.ver", "distribucion.carga", "distribucion.seguridad", "ov.ver")
def route_incident_report(rid):
    """Informe de incidencias de la ruta con sus evidencias y el motivo de cada llegada tarde (imprimible como PDF) y la
    descarga de las evidencias en un ZIP."""
    import io
    from flask import current_app, send_file
    from ..services import informe_incidencias_ruta as iir
    r = db().get(Route, rid) or abort(404)
    if request.args.get("formato") == "zip":
        return send_file(io.BytesIO(iir.zip_evidencias(r, current_app.config["UPLOAD_DIR"])), mimetype="application/zip",
                         as_attachment=True, download_name=f"evidencias_ruta_{r.id}_{r.fecha:%Y%m%d}.zip")
    return render_template("v85_informe_incidencias.html", d=iir.informe(r))
