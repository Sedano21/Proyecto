"""V22 (06-nov-2026): cuadro de despacho y rutas manuales, disponibilidad del personal, recepción de devoluciones, tickets
(«Reportar avería»), sugerencias de eficiencia, gastos por área y embudo comercial."""
from datetime import date, timedelta

from flask import Blueprint, Response, abort, current_app, g, redirect, render_template, request, url_for
from sqlalchemy import select

from ..db import db
from ..models import Absence, Driver, ReturnReceipt, Route, SalesOrder, Ticket, User, Vehicle
from ..services import ausencias as asv
from ..services import devoluciones as dev
from ..services import rutas_manual as rm
from ..services import tickets as tk
from ..services.core import BusinessError
from ..services.distribution import save_evidences
from .common import act, f_date, f_float, login_required, paginate, perm_required

bp = Blueprint("v22", __name__, url_prefix="/operacion")


def _up():
    return current_app.config["UPLOAD_DIR"]


# ------------------------------------------------------------------ cuadro de despacho y ruta manual
@bp.route("/despacho/armar", methods=["GET", "POST"])
@perm_required("distribucion.programar", "distribucion.ruta_editar")
def build_schedule():
    """V289: «Armar programación»: una planilla como su Excel; se guarda, se vuelve a abrir, se descarga en Excel y,
    con «Crear las rutas», pasa por la revisión de la programación en Excel."""
    import json
    import os
    from flask import current_app, flash, jsonify
    from ..services import programacion_armada as pa
    fecha = f_date("fecha")
    if fecha is None:  # V290: «la programación del día de mañana, como se hace con un día adelantado»
        from ..services.dias_no_laborables import siguiente_habil
        try:
            fecha = siguiente_habil("Distribución", date.today())
        except BusinessError:
            fecha = date.today() + timedelta(days=1)
    if request.method == "POST":
        accion = request.form.get("accion") or (request.get_json(silent=True) or {}).get("accion")
        datos = request.get_json(silent=True) or {}
        if not datos and request.form.get("datos"):
            try:
                datos = json.loads(request.form["datos"])
            except ValueError:
                datos = {}
        if accion == "guardar":
            try:
                d = pa.guardar(g.user, fecha, datos.get("programacion") or datos)
                db().commit()
                return jsonify({"ok": True, "vehiculos": len(d["vehiculos"]),
                                "clientes": sum(len(v["filas"]) for v in d["vehiculos"])})
            except BusinessError as e:
                db().rollback()
                return jsonify({"ok": False, "error": str(e)}), 400
        if accion == "crear":  # se guarda y pasa a la revisión de «Programación en Excel» (nada se crea sin aplicar)
            from ..services import rutas_excel as rx
            try:
                d = pa.guardar(g.user, fecha, datos.get("programacion") or datos)
                db().commit()
                up = current_app.config["UPLOAD_DIR"]
                os.makedirs(up, exist_ok=True)
                archivo = f"rutas_excel_{os.urandom(4).hex()}.xlsx"
                with open(os.path.join(up, archivo), "wb") as fh:
                    fh.write(pa.excel(fecha, d, para_rutas=True))
                res = rx.procesar(g.user, os.path.join(up, archivo), fecha, aplicar=False)
                db().rollback()
            except BusinessError as e:
                db().rollback()
                flash(str(e), "error")
                return redirect(url_for("v22.build_schedule", fecha=fecha.isoformat()))
            from ..services import rutas_imagen as _ri
            return render_template("v80_rutas_excel.html", fecha=fecha, res=res, archivo=archivo,
                                   nombre=f"Programación armada {fecha:%d-%m-%Y}.xlsx", imagen_ok=_ri.configurado(),
                                   aplicado=False)
        abort(400)
    if request.args.get("buscar") is not None:  # V290: OV o cliente de otra fecha
        return jsonify(pa.buscar(request.args.get("buscar", "")))
    if request.args.get("ov_info"):  # V301: el ojito
        return jsonify(pa.info_ov(request.args.get("ov_info")) or {"error": "No se encontró la OV."})
    actual = pa.cargar(fecha)
    if request.args.get("excel"):
        return Response(pa.excel(fecha, actual or {"vehiculos": []}), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f"attachment; filename=programacion_{fecha:%Y%m%d}.xlsx"})
    return render_template("v289_armar.html", fecha=fecha, actual=actual or {"vehiculos": []},
                           pool=pa.por_programar(fecha, actual), cat=pa.catalogos())


@bp.route("/despacho", methods=["GET", "POST"])
@perm_required("distribucion.ver")
def board():
    fecha = f_date("fecha") or date.today()
    if request.method == "POST":
        f = request.form
        if "distribucion.programar" not in g.perms:
            abort(403)
        return act(lambda: rm.create_manual(g.user, f_date("fecha_ruta") or fecha, f, f.getlist("ov"), f.getlist("traslado"),
                                            f.getlist("auxiliar")),
                   lambda r: f"Ruta #{r.id} registrada." + (" ¡Atención: sobrecarga!" if rm.overload(r) else ""),
                   url_for("v22.board", fecha=fecha.isoformat()), redirect_fn=lambda r: url_for("dist.route_detail", rid=r.id))
    if request.args.get("salida") == "cuadro_xlsx":  # V23: formato del Excel de rutas de la empresa
        return Response(rm.cuadro_empresa_excel(fecha), headers={"Content-Disposition": f"attachment; filename=rutas_{fecha:%Y%m%d}.xlsx"},
                        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if request.args.get("salida") == "programa_xlsx":  # V86: TRANSPORTE | CLIENTE | PESO | DIRECCIÓN | CITA | SALIDA | PERSONAL
        hasta = f_date("hasta") or fecha
        if hasta < fecha or (hasta - fecha).days > 31:
            hasta = fecha
        return Response(rm.programa_excel(fecha, hasta),
                        headers={"Content-Disposition": f"attachment; filename=programacion_rutas_{fecha:%Y%m%d}_{hasta:%Y%m%d}.xlsx"},
                        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if request.args.get("vista") == "cuadro":
        return render_template("v23_cuadro.html", d=rm.cuadro_empresa(fecha), fecha=fecha)
    if request.args.get("salida") == "xlsx":
        return Response(rm.board_excel(fecha), headers={"Content-Disposition": f"attachment; filename=despacho_{fecha:%Y%m%d}.xlsx"},
                        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    from ..services.distribution import dispatchable_orders, orders_in_active_route
    usados = orders_in_active_route()
    pend = [o for o in dispatchable_orders(fecha, require_prepared=False)
            if o.id not in usados or rm.automatic_proposal(o) is not None]  # las de propuestas automáticas se pueden tomar
    from ..services.orders import order_amount, order_weight_kg
    ausentes = asv.unavailable_driver_ids(fecha)
    drivers = [d for d in db().execute(select(Driver).where(Driver.disponible.is_(True)).order_by(Driver.nombre)).scalars()]
    vehicles = list(db().execute(select(Vehicle).where(Vehicle.disponible.is_(True)).order_by(Vehicle.capacidad_kg)).scalars())
    auxiliares = list(db().execute(select(User).where(User.role_code == "AUX_DESPACHO", User.activo.is_(True))
                                   .order_by(User.nombre)).scalars())
    trabajadores = list(db().execute(select(User).where(User.activo.is_(True), User.role_code.in_(
        ("EJECUTIVO_VENTAS", "COORD_VENTAS", "JEFE_VENTAS", "ASIST_VENTAS", "AUX_ALMACEN", "SUPERV_ALMACEN", "LIDER_ALMACEN",
         "COORD_DISTRIBUCION", "ASIST_DISTRIBUCION", "COMPRAS")))
        .order_by(User.nombre)).scalars())
    return render_template("v22_board.html", d=rm.daily_board(fecha), fecha=fecha, hoy_board=date.today(), pend=pend, peso=lambda o: order_weight_kg(o)[0],
                           monto=order_amount, prop=rm.automatic_proposal, drivers=drivers, ausentes=ausentes, vehicles=vehicles, auxiliares=auxiliares,
                           traslados=rm.open_transfers(), tw=rm.transfer_weight, trabajadores=trabajadores,
                           aus_txt={d: asv.texto(asv.ausencia_de("DRIVER", d, fecha) or asv.ausencia_de(
                               "USER", db().get(Driver, d).user_id, fecha)) for d in ausentes})


@bp.route("/ruta/<int:rid>", methods=["POST"])
@perm_required("distribucion.programar", "distribucion.ruta_editar", "distribucion.seguridad", "distribucion.carga",
               "distribucion.conformidad")
def route_action(rid):
    r = db().get(Route, rid) or abort(404)
    back = request.form.get("volver") or url_for("dist.route_detail", rid=rid)
    f = request.form
    acc = f.get("accion")
    if acc == "modificar":
        aux = f.getlist("auxiliar") if f.get("aux_enviado") else None
        return act(lambda: rm.modify(r, g.user, f.get("motivo", ""), f.getlist("agregar_ov"), f.getlist("quitar_stop"),
                                     f.getlist("agregar_traslado"), f.getlist("quitar_traslado"), f.get("vehicle_id") or None,
                                     f.get("driver_id") or None, aux, f),
                   lambda x: "Ruta modificada." + (" ¡Atención: sobrecarga!" if rm.overload(r) else ""), back)
    if acc == "peso_real":
        return act(lambda: rm.set_real_weight(r, g.user, f.get("peso_real_kg")),
                   lambda m: f"Peso real registrado. {m}" if m else "Peso real registrado: dentro de lo permitido.", back)
    if acc == "pernocte":
        return act(lambda: rm.register_overnight(r, g.user, save_evidences(request.files.getlist("fotos"), _up(),
                                                                           f"pernocte_{r.id}", videos=False), f.get("nota", "")),
                   "Pernocte registrado con foto.", back)
    abort(404)


@bp.route("/flota/cargas")
@perm_required("distribucion.ver", "flota.ver")
def vehicle_loads():
    dias = int(request.args.get("dias") or 90)
    from ..catalogs import IMAGENES_CHECKLIST
    fecha = f_date("fecha") or date.today()
    return render_template("v22_cargas.html", filas=rm.vehicle_load_stats(dias), dias=dias, imagenes=IMAGENES_CHECKLIST,
                           fecha=fecha, del_dia=rm.daily_loads(fecha))


@bp.route("/flota/vehiculo/<int:vid>/capacidad", methods=["POST"])
@perm_required("distribucion.flota")
def vehicle_capacity(vid):
    v = db().get(Vehicle, vid) or abort(404)

    def _do():
        from ..services.core import audit
        real, hab = f_float("capacidad_real_kg"), f_float("carga_habitual_kg")
        if real is not None and real <= 0 or hab is not None and hab <= 0:
            raise BusinessError("Los pesos deben ser mayores que cero.")
        v.capacidad_real_kg, v.carga_habitual_kg = real, hab
        img = request.form.get("imagen_checklist", "")
        from ..catalogs import IMAGENES_CHECKLIST
        if img and img not in IMAGENES_CHECKLIST:
            raise BusinessError("Imagen no válida.")
        v.imagen_checklist = img
        audit(g.user, "VEHICULO_CAPACIDAD", "Vehicle", v.id, {"real": real, "habitual": hab, "imagen": img})
    return act(_do, "Capacidades del vehículo guardadas.", request.form.get("volver") or url_for("v22.vehicle_loads"))


# ------------------------------------------------------------------ disponibilidad del personal
@bp.route("/personal/disponibilidad", methods=["GET", "POST"])
@perm_required("personal.ausencias", "asistencia.todas")
def absences():
    back = url_for("v22.absences")
    if request.method == "POST":
        f = request.form
        if f.get("accion") == "anular":
            a = db().get(Absence, int(f.get("id") or 0)) or abort(404)
            return act(lambda: asv.cancel(g.user, a, f.get("motivo", "")), "Ausencia anulada.", back)

        def _do():
            arch = save_evidences(request.files.getlist("archivo"), _up(), "ausencia", videos=False)
            return asv.register(g.user, f.get("persona"), f.get("tipo"), f_date("desde"), f_date("hasta"), f.get("motivo", ""),
                                arch[0] if arch else "")
        return act(_do, lambda a: f"Registrado: {a.nombre} · {asv.texto(a)}.", back)
    hoy = date.today()
    desde = f_date("desde") or hoy - timedelta(days=30)
    hasta = f_date("hasta") or hoy + timedelta(days=30)
    area = request.args.get("area") or None
    rows = asv.activas(desde=desde, hasta=hasta, area=area)
    choferes = []
    for d in db().execute(select(Driver).where(Driver.baja.is_(False)).order_by(Driver.nombre)).scalars():
        clientes, proximas = rm.driver_clients(d)
        a = asv.ausencia_de("DRIVER", d.id, hoy) or (asv.ausencia_de("USER", d.user_id, hoy) if d.user_id else None)
        choferes.append({"d": d, "clientes": clientes[:6], "proximas": proximas, "ausencia": a})
    # V86: también la información de los auxiliares de despacho (disponibilidad y rutas)
    auxiliares = []
    rutas_rec = list(db().execute(select(Route).where(Route.fecha >= hoy - timedelta(days=30), Route.estado != "ANULADA")).scalars())
    for u in db().execute(select(User).where(User.role_code == "AUX_DESPACHO", User.activo.is_(True)).order_by(User.nombre)).scalars():
        suyas = [r for r in rutas_rec if u.id in (r.auxiliares or ([r.auxiliar_id] if r.auxiliar_id else []))]
        auxiliares.append({"u": u, "ausencia": asv.ausencia_de("USER", u.id, hoy),
                           "rutas_30": sum(1 for r in suyas if r.fecha <= hoy),
                           "proximas": sorted([r for r in suyas if r.fecha >= hoy and r.estado in ("PROPUESTA", "CONFIRMADA")],
                                              key=lambda r: r.fecha)})
    from ..catalogs import AUSENCIA_TIPOS
    return render_template("v22_ausencias.html", rows=paginate(rows), personas=asv.personas(), tipos=AUSENCIA_TIPOS,
                           auxiliares=auxiliares,
                           desde=desde, hasta=hasta, area=area or "", choferes=choferes, texto=asv.texto,
                           resumen=asv.summary(desde, hasta), areas=sorted({x[2] for x in asv.personas() if x[2]}))


# ------------------------------------------------------------------ devoluciones
@bp.route("/devoluciones", methods=["GET", "POST"])
@perm_required("devoluciones.ver", "devoluciones.recibir", "devoluciones.dejar_en_vehiculo")
def returns():
    back = url_for("v22.returns", estado=request.args.get("estado", ""))
    if request.method == "POST":
        f = request.form
        r = db().get(ReturnReceipt, int(f.get("id") or 0)) or abort(404)
        if f.get("accion") == "en_vehiculo":
            return act(lambda: dev.leave_in_vehicle(g.user, r, f.get("motivo", ""),
                                                    save_evidences(request.files.getlist("evidencias"), _up(), f"devolucion_{r.id}_veh")),
                       "Registrado: la mercadería queda en el vehículo. Se avisó a Almacén, Logística y Distribución.", back)
        if f.get("accion") == "validar_chofer":  # V86: pre-solicitud validada por el chofer
            return act(lambda: dev.validar_chofer(g.user, r, {str(e["line_id"]): f.get(f"c_{e['line_id']}") for e in r.esperado},
                                                  f.get("observacion", "")),
                       "Devolución validada por el chofer: Almacén ya puede recibirla.", back)
        if f.get("accion") == "ingreso_sap":  # V86: número del ingreso (devolución) hecho en SAP sobre la OV
            return act(lambda: dev.registrar_ingreso_sap(g.user, r, f.get("numero", ""), f.get("observacion", "")),
                       "Ingreso en SAP registrado.", back)
        datos = {str(e["line_id"]): {"cantidad": f.get(f"q_{e['line_id']}"), "presentacion_ok": f.get(f"pres_{e['line_id']}", "1"),
                                     "danado": f.get(f"dan_{e['line_id']}", "0"), "detalle": f.get(f"det_{e['line_id']}", "")}
                 for e in r.esperado}
        return act(lambda: dev.receive(g.user, r, datos, save_evidences(request.files.getlist("evidencias"), _up(),
                                                                         f"devolucion_{r.id}"), f.get("observacion", "")),
                   lambda difs: ("Recibida con observaciones: " + "; ".join(difs) + ". Se avisó a Logística y Calidad.")
                   if difs else "Devolución recibida conforme a la guía.", back)
    estado = request.args.get("estado") or "PENDIENTE"
    q = select(ReturnReceipt).order_by(ReturnReceipt.plazo.desc() if estado != "PENDIENTE" else ReturnReceipt.plazo,
                                       ReturnReceipt.id.desc())
    if estado == "PENDIENTE":
        q = q.where(ReturnReceipt.estado.in_(dev.POR_RECIBIR))
    elif estado != "TODAS":
        q = q.where(ReturnReceipt.estado == estado)
    tipo = request.args.get("tipo", "")  # V75: TOTAL (devolución general) o PARCIAL
    if tipo in ("TOTAL", "PARCIAL", "MUESTRA"):
        q = q.where(ReturnReceipt.tipo == tipo)
    rows = list(db().execute(q).scalars())
    from ..services.core import param
    return render_template("v22_devoluciones.html", rows=paginate(rows), estado=estado, hoy=date.today(), tipo=tipo,
                           valida_chofer=bool(param("devolucion_validacion_chofer", True)))


@bp.route("/ov/<int:oid>/muestra-devuelta", methods=["POST"])
@login_required
def sample_return(oid):
    """V86: lo que vuelve de una muestra (guía interna); queda por recibir en Almacén."""
    o = db().get(SalesOrder, oid) or abort(404)
    f = request.form
    lineas = [{"line_id": a, "devuelto": b} for a, b in zip(f.getlist("line_id"), f.getlist("devuelto")) if (b or "").strip()]
    return act(lambda: dev.devolucion_muestra(g.user, o, lineas, f.get("observacion", "")),
               "Ingreso de la muestra registrado: Almacén lo recibirá.", url_for("com.order_detail", oid=oid))


# ------------------------------------------------------------------ tickets («Reportar avería»)
@bp.route("/tickets/nuevo", methods=["POST"])
@login_required
def ticket_new():
    f = request.form
    back = f.get("volver") or request.referrer or url_for("main.dashboard")
    return act(lambda: tk.create(g.user, f.get("destino"), f.get("categoria"), f.get("descripcion", ""), f.get("lugar", ""),
                                 f.get("urgente") == "1", save_evidences(request.files.getlist("evidencias"), _up(), "ticket")),
               lambda t: f"Ticket #{t.id} enviado a {tk.DESTINOS[t.destino]}." + (" Marcado como urgente." if t.urgente else ""),
               back)


@bp.route("/tickets", methods=["GET", "POST"])
@login_required
def tickets():
    back = url_for("v22.tickets", destino=request.args.get("destino", ""), estado=request.args.get("estado", ""))
    if request.method == "POST":
        f = request.form
        t = db().get(Ticket, int(f.get("id") or 0)) or abort(404)
        if f.get("accion") == "asignar":
            return act(lambda: tk.assign(g.user, t, f.get("worker_id") or None, f.get("nota", "")), "Ticket asignado.", back)
        if f.get("accion") == "trabajo":
            return act(lambda: tk.to_work_order(g.user, t, f_date("fecha") or date.today(), f.get("worker_id") or None),
                       lambda wo: f"Trabajo correctivo #{wo.id} programado.", back)
        return act(lambda: tk.set_state(g.user, t, f.get("estado"), f.get("nota", ""),
                                        save_evidences(request.files.getlist("evidencias"), _up(), f"ticket{t.id}")),
                   "Ticket actualizado.", back)
    destinos = tk.destinos_de(g.user)  # V145: solo los destinos que atiende el perfil
    destino = request.args.get("destino") or (destinos[0] if len(destinos) == 1 else None)
    if destino and destino not in destinos:
        destino = destinos[0] if len(destinos) == 1 else None
    estado = request.args.get("estado") or "ABIERTOS"
    rows = tk.visible(g.user, destino, None if estado == "TODOS" else estado)
    from ..services.mant_trabajos import technicians
    hoy = date.today()
    return render_template("v22_tickets.html", rows=paginate(rows), destino=destino or "", estado=estado, estados=tk.ESTADOS,
                           destinos=[(d, tk.DESTINOS[d]) for d in destinos],
                           tecnicos=technicians(), atiende=lambda t: tk.can_attend(g.user, t),
                           tiempos=tk.response_times(hoy - timedelta(days=30), hoy, destino))


# ------------------------------------------------------------------ gerencia, finanzas y comercial
@bp.route("/sugerencias")
@perm_required("sugerencias.ver")
def suggestions():
    from ..services import sugerencias
    rows = sugerencias.all_suggestions()
    area = request.args.get("area", "")
    areas = sorted({r["area"] for r in rows})
    return render_template("v22_sugerencias.html", rows=[r for r in rows if not area or r["area"] == area], areas=areas,
                           area=area, prod=sugerencias.productivity_summary())


@bp.route("/finanzas/gastos-por-area")
@perm_required("finanzas.gastos_areas")
def area_spending():
    from ..services import tablero_gg
    return render_template("v22_gastos.html", filas=tablero_gg.budget_by_area(), hoy=date.today(),
                           tarjetas=tablero_gg.area_cards(perms=frozenset(g.perms)))


@bp.route("/comercial/embudo")
@perm_required("informes.comercial", "ov.ver")
def funnel():
    from ..services import tablero_gg
    hoy = date.today()
    desde = f_date("desde") or hoy.replace(day=1) - timedelta(days=60)
    hasta = f_date("hasta") or hoy
    vend = request.args.get("vendedor") or None
    if g.user.role_code == "EJECUTIVO_VENTAS":
        vend = g.user.id
    vendedores = list(db().execute(select(User).where(User.role_code == "EJECUTIVO_VENTAS").order_by(User.nombre)).scalars())
    d = tablero_gg.funnel(desde, hasta, vend)
    from ..services import charts
    t = d["tablero"]
    graf = {"producto": charts.donut_parts(t["por_producto"], "oportunidades"),
            "etapas": charts.funnel_shape([(f["nombre"], f["n"]) for f in d["filas"] if f["code"] not in ("OV", "ENTREGADAS")]),
            "ejecutivo": charts.columns(t["por_ejecutivo"]["labels"], t["por_ejecutivo"]["series"], "", width=420, height=260,
                                        title="Oportunidades por ejecutivo y etapa"),
            "canal": charts.donut_parts(t["canales"], "clientes"), "tipo": charts.donut_parts(t["tipos"], "oportunidades"),
            "cierre": charts.bars(t["cierres"], "", width=420, title="Motivo de cierre", color=6),
            "dia": charts.line(t["por_dia"], "", title="Oportunidades por día y ejecutivo") if t["por_dia"] else None}
    return render_template("v22_embudo.html", d=d, graf=graf, vendedores=vendedores,
                           vend=str(vend or ""), desde=desde, hasta=hasta)


# ------------------------------------------------------------------ V27: regularización de guías emitidas en SUNAT
@bp.route("/guias-sunat", methods=["GET", "POST"])
@perm_required("guias.sunat_cargar", "guias.regularizar_inventario", "distribucion.ver")
def sunat_guides():
    import os
    import uuid
    from ..models import SunatGuide
    from ..services import guias_sunat as gs
    back = url_for("v22.sunat_guides")
    if request.method == "POST":
        f = request.form
        acc = f.get("accion")
        if acc == "cargar":
            if "guias.sunat_cargar" not in g.perms:
                abort(403)

            def _cargar():
                archivos = [x for x in request.files.getlist("archivos") if x and x.filename]
                if not archivos:
                    raise BusinessError("Elija el PDF o el XML de la guía (puede subir varias a la vez).")
                ok, errores = [], []
                for a in archivos:
                    ext = os.path.splitext(a.filename)[1].lower()
                    if ext not in (".pdf", ".xml"):
                        errores.append(f"{a.filename}: suba el PDF de SUNAT o su XML.")
                        continue
                    nombre = f"guia_sunat_{uuid.uuid4().hex[:10]}{ext}"
                    a.save(os.path.join(_up(), nombre))
                    try:
                        with db().begin_nested():
                            ok.append(gs.registrar(g.user, os.path.join(_up(), nombre), a.filename, nombre))
                    except BusinessError as e:
                        errores.append(f"{a.filename}: {e}")
                if not ok:
                    raise BusinessError(" ".join(errores))
                return ok, errores
            return act(_cargar, lambda r: f"{len(r[0])} guía(s) cargada(s)." + (f" No se cargaron: {' '.join(r[1])}" if r[1] else ""), back)
        gd = db().get(SunatGuide, int(f.get("id") or 0)) or abort(404)
        if acc == "unir":
            return act(lambda: gs.unir(g.user, gd, f.get("order_id") or None, f.get("sap_ov", ""), f.get("motivo", "")),
                       "Guía unida a su OV.", back)
        if acc == "inventario":
            return act(lambda: gs.decidir_inventario(g.user, gd, f.get("decision"), f.get("nota", "")),
                       lambda x: "Inventario: " + ("descontado del lote." if x.inventario["decision"] == "DESCONTADO" else
                                                   "ya estaba descontado (no se cambió el stock)."), back)
        if acc == "editar":  # V46: corregir lo leído de la guía y dejar una observación
            return act(lambda: gs.editar(g.user, gd, f), "Guía actualizada (queda en su historial).", back)
        if acc == "anular":  # V86: se subió por error o cambió la cantidad (se anula y se carga de nuevo)
            from ..services import guias_v86
            return act(lambda: guias_v86.anular(g.user, gd, f.get("motivo", "")),
                       lambda x: "Guía anulada." + (" Su stock volvió a los lotes." if (x.inventario or {}).get("devuelto_al_anular") else "")
                       + (" Anule también la entrega en SAP." if (x.sap or {}).get("anular_en_sap") else ""), back)
        if acc == "corregir_inventario":
            return act(lambda: gs.corregir_inventario(g.user, gd, f.get("motivo", "")),
                       lambda x: "Decisión de inventario anulada (lo descontado volvió al lote). Decida de nuevo.", back)
        if acc == "sap":
            # V35: si SAP la rechaza se guarda el error (y el préstamo, si es por inventario negativo) para verlo después
            from flask import flash
            from ..services.core import BusinessError
            try:
                x = gs.enviar_sap(g.user, gd)
                db().commit()
                flash(f"Guía registrada en SAP (entrega {x.sap.get('docnum')}).", "ok")
            except BusinessError as e:
                db().commit()
                msg = str(e)
                if (gd.prestamo or {}).get("estado") == "PENDIENTE":
                    msg += (" · SAP ya no tiene ese stock (p. ej. se descontó por reconteo): se generó el PRÉSTAMO y se avisó "
                            "a la Jefatura de Operaciones, Distribución y Logística para registrar el ingreso de mercadería.")
                flash(msg, "error")
            return redirect(back)
        abort(400)
    guias = list(db().execute(select(SunatGuide).order_by(SunatGuide.id.desc()).limit(200)).scalars())
    return render_template("guias_sunat.html", guias=paginate(guias, 25), campos_transporte=gs.CAMPOS_TRANSPORTE, cand={x.id: gs.candidatas(x) for x in guias
                                                                       if (x.sap or {}).get("estado") != "OK"})


@bp.route("/guias/detalle")
@perm_required("guias.sunat_cargar", "guias.regularizar_inventario", "distribucion.ver")
def guides_detail():
    """V86: todas las guías (SUNAT regularizadas y pre-guías de las OV) con su detalle por producto y lote."""
    from ..services import guias_v86
    hoy = date.today()
    desde, hasta = f_date("desde") or hoy.replace(day=1), f_date("hasta") or hoy
    todas = guias_v86.detalle(desde, hasta)  # V296: una sola vez (antes se calculaba dos veces)
    filas = guias_v86.filtrar(todas, request.args.get("q", ""), request.args.get("estado", ""))
    if request.args.get("salida") == "xlsx":
        return Response(guias_v86.detalle_excel(filas), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f"attachment; filename=guias_detalle_{desde:%Y%m%d}_{hasta:%Y%m%d}.xlsx"})
    estados = sorted({x["estado"] for x in todas})
    return render_template("v86_guias_detalle.html", filas=paginate(filas, 50), total=len(filas), desde=desde, hasta=hasta,
                           q=request.args.get("q", ""), estado=request.args.get("estado", ""), estados=estados,
                           kg=sum(x["cantidad"] for x in filas), guias=len({(x["origen"], x["guia"]) for x in filas}))


@bp.route("/solicitudes-traslado", methods=["GET", "POST"])
@perm_required("distribucion.ver", "distribucion.programar", "guias.sunat_cargar")
def transfer_requests():
    """V86: solicitudes de traslado de SAP abiertas (por atender) y cerradas (con su transferencia y su guía)."""
    from ..models import SapTransferRequest
    from ..services import solicitudes_traslado as st
    estado = request.args.get("estado", "ABIERTA")
    back = url_for("v22.transfer_requests", estado=estado)
    if request.method == "POST":
        f = request.form
        if f.get("accion") == "leer":
            from flask import flash
            try:
                r = st.sync(g.user)
                db().commit()
                flash(f"Leído de SAP: {r['nuevas']} solicitud(es) nueva(s), {r['cerradas']} cerrada(s).", "ok")
            except BusinessError as e:
                db().rollback()
                flash(f"No se pudo leer de SAP: {e}", "error")
            return redirect(back)
        x = db().get(SapTransferRequest, int(f.get("id") or 0)) or abort(404)
        if f.get("accion") == "nota":
            return act(lambda: st.anotar(g.user, x, f.get("nota", "")), "Nota guardada.", back)
        abort(400)
    filas = st.listar(estado if estado in ("ABIERTA", "CERRADA") else "", request.args.get("tipo", ""),
                      request.args.get("q", ""), f_date("desde"), f_date("hasta"))
    return render_template("v86_solicitudes_traslado.html", filas=paginate(filas, 30), estado=estado, tipos=st.TIPOS,
                           tipo=request.args.get("tipo", ""), q=request.args.get("q", ""), res=st.resumen(),
                           externos=", ".join(st._externos()))


@bp.route("/solicitud-traslado", methods=["GET", "POST"])
@perm_required("traslados.solicitar")
def transfer_request_new():
    """V103: solicitud de traslado registrada en el módulo (como la llena Producción en SAP) y enviada a SAP."""
    from ..models import ModuleTransferRequest, Product, Warehouse
    from ..services import traslado_modulo as tm
    from ..services.core import param as _param
    back = url_for("v22.transfer_request_new")
    if request.method == "POST":
        f = request.form
        if f.get("accion") == "enviar":
            s = db().get(ModuleTransferRequest, int(f.get("id") or 0)) or abort(404)
            return act(lambda: tm.enviar(g.user, s),
                       lambda x: (f"Solicitud #{x.id} creada en SAP (N° {x.sap.get('docnum')})." if x.estado == "EN_SAP"
                                  else f"SAP no aceptó la solicitud #{x.id}: {x.sap.get('error')}"), back)

        def _reg():
            s = tm.registrar(g.user, f)
            if f.get("enviar") == "1":
                tm.enviar(g.user, s)
            return s
        return act(_reg, lambda s: f"Solicitud de traslado #{s.id} registrada"
                   + ({"EN_SAP": f" y creada en SAP (N° {s.sap.get('docnum')}).",
                       "ERROR": f"; SAP no la aceptó: {s.sap.get('error')}"}.get(s.estado, ".")), back)
    prods = list(db().execute(select(Product).order_by(Product.code)).scalars())
    almacenes = sorted({w.code for w in db().execute(select(Warehouse)).scalars()})
    return render_template("v103_solicitud_traslado.html", filas=tm.listar(), prods=prods, almacenes=almacenes,
                           cardcode=_param("traslado_cardcode", "") or "", cardname=_param("traslado_cardname", "") or "",
                           tipo_op=_param("traslado_tipo_operacion", "11") or "", hoy=date.today(),
                           vendedores=list(g.user.vendedores_sap or []) or [g.user.nombre])


@bp.route("/ingresos-mercaderia", methods=["GET", "POST"])
@perm_required("stock.ingreso_sap", "guias.regularizar_inventario")
def goods_receipts():
    """V35: ingreso de mercadería a SAP (préstamo de stock para registrar una guía SUNAT y otros casos)."""
    from ..models import GoodsReceipt, SunatGuide, Warehouse
    from ..services import ingresos_sap as ing
    back = url_for("v22.goods_receipts")
    guia = db().get(SunatGuide, int(request.values.get("guia") or 0)) if request.values.get("guia") else None
    if request.method == "POST":
        from flask import flash
        f = request.form
        filas = [{"codigo": c, "lote": l, "cantidad": q, "fp": fp, "fv": fv}
                 for c, l, q, fp, fv in zip(f.getlist("codigo"), f.getlist("lote"), f.getlist("cantidad"),
                                            f.getlist("fp"), f.getlist("fv"))]
        udf = {k[4:]: v for k, v in f.items() if k.startswith("udf_")}  # V38: campos que pide la localización de SAP
        try:
            if f.get("accion") == "leer_campos":
                if "stock.ingreso_sap" not in g.perms:
                    abort(403)
                n = len(ing.campos_sap(refrescar=True))
                db().commit()
                flash(f"Se leyeron de SAP {n} campo(s) de la entrada de mercancías.", "ok")
                return redirect(back + "#nuevo")
            if f.get("accion") == "reintentar":  # V36: reintentar en SAP sin volver a digitar
                r = ing.reintentar(g.user, db().get(GoodsReceipt, int(f.get("id") or 0)) or abort(404), f.get("cuenta", ""),
                                   udf=udf)
            else:
                r = ing.registrar(g.user, f.get("fecha"), f.get("almacen"), f.get("motivo"), filas, guia,
                                  cuenta=f.get("cuenta", ""), udf=udf)
            db().commit()
        except BusinessError as e:
            db().rollback()
            flash(str(e), "error")
            return redirect(back)
        except Exception as e:  # noqa: BLE001  (sin conexión con SAP al leer los campos)
            db().rollback()
            flash(f"No se pudo leer de SAP: {e}", "error")
            return redirect(back)
        if r.estado == "EN_SAP":
            flash(f"Ingreso #{r.id} registrado en SAP (entrada {r.sap.get('docnum')})."
                  + (" La guía se volvió a enviar a SAP." if r.guia_id and not r.sap.get("guia_error") else "")
                  + (f" La guía aún no pasa: {r.sap['guia_error']}" if r.sap.get("guia_error") else ""), "ok")
        else:
            flash(f"Ingreso #{r.id} guardado, pero SAP lo rechazó: {ing.mensaje_error(r.sap.get('error'))}", "error")
        return redirect(back)
    ingresos = paginate(list(db().execute(select(GoodsReceipt).order_by(GoodsReceipt.id.desc())).scalars()), 25)
    pendientes = [x for x in db().execute(select(SunatGuide)).scalars() if (x.prestamo or {}).get("estado") == "PENDIENTE"]
    almacenes = list(db().execute(select(Warehouse).where(Warehouse.habilitado.is_(True)).order_by(Warehouse.code)).scalars())
    from ..models import Product
    productos = list(db().execute(select(Product).order_by(Product.code)).scalars())
    from ..services.core import param
    falta = ing.faltante(guia, request.args.get("almacen", "")) if guia is not None and request.args.get("faltante") else None
    return render_template("v35_ingresos.html", ingresos=ingresos, pendientes=pendientes, guia=guia, almacenes=almacenes,
                           falta=falta, almacen_sel=request.args.get("almacen", ""),
                           cuenta_def=param("ingreso_mercaderia_cuenta", "") or "", msg_error=ing.mensaje_error,
                           campos=(param("ingreso_mercaderia_campos_sap", {}) or {}).get("campos") or [],
                           udf_def=param("ingreso_mercaderia_valores", {}) or {},
                           productos=productos, hoy=__import__("datetime").date.today(),
                           puede="stock.ingreso_sap" in g.perms)
