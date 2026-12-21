"""Cadena de suministro (ronda UX 24-oct-2026): proyección de demanda, stock sin rotación, movimientos punto a punto del
montacarguista y aviso de atraso de la OV por el Jefe de Logística."""
import os

from flask import Blueprint, abort, current_app, g, render_template, request, url_for
from sqlalchemy import select

from ..db import db
from ..models import MoveRequest, Product, SalesOrder, Warehouse
from ..services import supply as ssvc
from ..services.core import BusinessError
from ..services.distribution import save_upload
from .common import act, f_date, paginate, perm_required

bp = Blueprint("sup", __name__, url_prefix="/suministro")


def _ejecutivos():
    """V69: ejecutivos comerciales activos, para asignarles la proyección."""
    from ..models import User
    return list(db().execute(select(User).where(User.activo.is_(True), User.role_code.in_(
        ["EJECUTIVO_VENTAS", "COORD_VENTAS", "JEFE_VENTAS"])).order_by(User.nombre)).scalars())


@bp.route("/demanda", methods=["GET", "POST"])
@perm_required("demanda.ver", "demanda.cargar")
def demand():
    back = url_for("sup.demand", desde=request.args.get("desde", ""))
    if request.method == "POST":
        f = request.form
        from ..services import demand_plan as dp
        if f.get("accion") == "a_plan":  # V12: preprogramación → planeamiento (Producción)
            return act(lambda: dp.to_plan(g.user, f.get("mes")), lambda r: f"{len(r)} entrada(s) agregadas al planeamiento "
                       "como preprogramación del sistema (el Jefe de Producción las revisa).", back)
        if f.get("accion") == "presolicitud":  # V12: Compras genera la presolicitud de una MP faltante
            return act(lambda: dp.create_presolicitud(g.user, f.get("mes"), f.get("code")),
                       lambda r: f"Presolicitud de compra #{r.id} creada en borrador.", back)
        if "demanda.cargar" not in g.perms:
            abort(403)
        if f.get("accion") == "excel":
            def _x():
                arch = request.files.get("archivo")
                if not arch or not arch.filename.lower().endswith((".xlsx", ".xlsm")):
                    raise BusinessError("Suba la proyección en Excel (.xlsx).")
                up = current_app.config["UPLOAD_DIR"]
                os.makedirs(up, exist_ok=True)
                path = os.path.join(up, f"demanda_{os.urandom(4).hex()}.xlsx")
                arch.save(path)
                return ssvc.import_forecast(g.user, path, (f.get("mes_excel") or "").strip()[:7] or None)
            return act(_x, lambda r: f"{r[0]} fila(s) cargadas." + (f" Errores: {' | '.join(r[1][:5])}" if r[1] else ""), back)
        if f.get("accion") == "grupo":
            ejes = f.getlist("ejecutivo_id") or [""] * len(f.getlist("product_code"))
            filas = [{"product_code": p, "cantidad": q, "canal": c, "customer_id": cl, "observacion": o, "ejecutivo_id": e}
                     for p, q, c, cl, o, e in zip(f.getlist("product_code"), f.getlist("cantidad"), f.getlist("canal"),
                                                  f.getlist("customer_id"), f.getlist("observacion"), ejes)]
            return act(lambda: ssvc.save_forecast_group(g.user, f.get("mes"), filas),
                       lambda r: f"{r['nuevas']} proyección(es) registradas" + (f"; {r['cambios']} cambio(s) enviados a "
                                                                              "Gerencia General para su autorización" if r["cambios"] else "") + ".",
                       back)
        abort(400)
    d = ssvc.forecast_view(request.args.get("desde") or None, int(request.args.get("meses") or 3))
    prods = list(db().execute(select(Product).where(Product.tipo.in_(["PT", "GR", "MP"])).order_by(Product.code)).scalars())
    from ..models import Customer
    from .comercial_mb2 import _canales
    clientes = list(db().execute(select(Customer).where(Customer.es_prospecto.is_(False)).order_by(Customer.nombre)).scalars())
    from ..services import demand_plan as dp
    mes = (request.args.get("desde") or d["meses"][0])[:7]
    vistas = {v: dp.can_see(g.user, v) for v in ("compras", "llegadas", "produccion")}
    an = dp.analyze(mes) if any(vistas.values()) or "demanda.cargar" in g.perms else None
    return render_template("demand.html", d=d, prods=prods, f=request.args, canales=_canales(), clientes=clientes,
                           pendientes=ssvc.pending_changes(), an=an, vistas=vistas, mes=mes, ejecutivos=_ejecutivos())


@bp.route("/demanda/cambio/<int:fid>", methods=["POST"])
@perm_required("demanda.aprobar_cambio")
def demand_change(fid):
    from ..models import DemandForecast
    fc = db().get(DemandForecast, fid) or abort(404)
    ok = request.form.get("decision") == "aprobar"
    return act(lambda: ssvc.decide_change(fc, g.user, ok, request.form.get("comentario", "")),
               "Cambio autorizado." if ok else "Cambio no autorizado.", url_for("sup.demand"))


@bp.route("/rotacion")
@perm_required("rotacion.ver")
def rotation():
    sel = [a for x in request.args.getlist("almacen") for a in x.split(",") if a]  # V42: varios almacenes
    d = ssvc.rotation_ranking(request.args.get("dias") or None, almacen=sel)
    almacenes = list(db().execute(select(Warehouse).where(Warehouse.habilitado.is_(True)).order_by(Warehouse.code)).scalars())
    return render_template("rotation.html", d=d, ver_costos="costos.ver" in g.perms, frente=request.args.get("frente", "tiempo"),
                           almacenes=almacenes)


def _fecha_arg(k):
    """V263: fecha de la URL; una fecha mal escrita se ignora (no rompe la página)."""
    from datetime import date
    try:
        return date.fromisoformat((request.args.get(k) or "")[:10]) if request.args.get(k) else None
    except ValueError:
        return None


@bp.route("/movimientos", methods=["GET", "POST"])
@perm_required("movimiento.solicitar", "movimiento.ejecutar", "movimiento.ver_todos")
def moves():
    back = url_for("sup.moves")
    if request.method == "POST":
        f = request.form
        acc = f.get("accion")
        up = current_app.config["UPLOAD_DIR"]
        if acc == "solicitar":
            def _sol():
                prog = None
                if f.get("cuando") == "PROGRAMADO":  # V12: el día y la hora por separado (la hora se puede cambiar)
                    prog = ssvc._when(f.get("prog_fecha"), f.get("prog_hora")) or f.get("programado_para")
                    if prog is None:
                        raise BusinessError("Indique el día del movimiento programado.")
                carga = {k: f.get(f"carga_{k}") for k in ("tipo", "cantidad", "producto", "kg", "mp", "customer_id", "sacos")}
                return ssvc.request_move(g.user, ssvc.zone_from_form(f, "origen"), ssvc.zone_from_form(f, "destino"),
                                         f.get("detalle", ""), f.get("cantidad", ""),
                                         f.get("prioridad"), f.get("almacen", ""), f.get("observacion", ""), prog,
                                         f.get("asignado_id") or None, f.get("aviso_min"), carga=carga,
                                         adicionales=[{"producto": a, "cantidad": b, "unidad": c} for a, b, c in
                                                      zip(f.getlist("adic_producto"), f.getlist("adic_cantidad"),
                                                          f.getlist("adic_unidad"))],
                                         equipo=f.getlist("equipo"),
                                         plano=ssvc.marcas_plano(f.get("plano_p1"), f.get("plano_p2")))
            return act(_sol, "Movimiento solicitado.", back)
        if acc == "plano":  # V136: el plano de la planta para marcar los puntos
            return act(lambda: ssvc.guardar_plano(g.user, save_upload(request.files.get("plano"), up, "plano_planta")),
                       "Plano de la planta guardado.", back)
        m = db().get(MoveRequest, int(f.get("move_id") or 0)) or abort(404)
        if acc == "iniciar":
            return act(lambda: ssvc.start_move(g.user, m, save_upload(request.files.get("foto"), up, f"mov{m.id}_ini")),
                       "Movimiento iniciado.", back)
        if acc == "terminar":
            return act(lambda: ssvc.finish_move(g.user, m, save_upload(request.files.get("foto"), up, f"mov{m.id}_fin"),
                                                f.get("observacion", ""),
                                                [save_upload(x, up, f"mov{m.id}_extra") for x in request.files.getlist("fotos")],
                                                f.get("lote_id") or None, f.get("ubicacion", "")),
                       "Movimiento completado y validado.", back)
        if acc == "reasignar":
            return act(lambda: ssvc.reassign_move(g.user, m, f.get("asignado_id") or None, f.get("motivo", "")),
                       "Movimiento reasignado (queda registrado el cambio).", back)
        if acc == "reprogramar":
            return act(lambda: ssvc.reschedule_move(g.user, m, f.get("prog_fecha"), f.get("prog_hora"), f.get("motivo", "")),
                       "Movimiento reprogramado.", back)
        if acc == "anular":
            return act(lambda: ssvc.cancel_move(g.user, m, f.get("motivo", "")), "Solicitud eliminada.", back)
        if acc in ("reabrir", "editar"):  # V276: corregir un movimiento (p. ej. cerrado por error en una prueba)
            from ..services import movimientos_resumen as mres
            if acc == "reabrir":
                return act(lambda: mres.reabrir(g.user, m, f.get("motivo", "")),
                           "Movimiento reabierto: quien lo hacía lo termina con su foto.", back)
            return act(lambda: mres.editar(g.user, m, {k: f.get(k) for k in mres.CAMPOS_EDITABLES}, f.get("motivo", "")),
                       "Movimiento corregido (queda en su historial).", back)
        if acc == "incidencia":  # V263: registro de incidencias del movimiento
            from ..services import movimientos_resumen as mres
            return act(lambda: mres.registrar_incidencia(g.user, m, f.get("tipo_incidencia", ""), f.get("descripcion", ""),
                                                         save_upload(request.files.get("foto"), up, f"mov{m.id}_inc")
                                                         if request.files.get("foto") else ""),
                       "Incidencia registrada (se avisó a Almacén y a quien solicitó).",
                       url_for("sup.moves", vista=f.get("vista") or None))
        abort(400)
    from ..models import Customer, Product
    prods = list(db().execute(select(Product).order_by(Product.code)).scalars())
    from ..services.stock import product_kind
    # V263: filtro por etapa (sin atender, atendido, en proceso, culminado, anulado) y vistas tarjetas / tabla /
    # productividad / incidencias; tabla, productividad e incidencias usan el período elegido (por defecto 7 días)
    from ..services import movimientos_resumen as mres
    etapa_sel = request.args.get("etapa", "") if request.args.get("etapa", "") in mres.ETAPAS else ""
    vista = request.args.get("vista", "") if request.args.get("vista", "") in ("tabla", "prod", "inc") else ""
    p_desde, p_hasta = mres.periodo(_fecha_arg("p_desde"), _fecha_arg("p_hasta"))
    # V264: las tarjetas muestran un día (por defecto hoy): lo pedido ese día y lo programado para ese día; hoy además
    # lo que quedó sin terminar de días anteriores. Nada se borra: otro día se ve cambiando la fecha.
    from datetime import date as _date
    # V270: quien hace los movimientos (montacarguista, auxiliares) ve una pantalla simple: solo HOY, lo suyo y lo que no
    # tiene dueño; sin tabla, productividad ni incidencias (eso es para jefes, coordinadores y supervisores)
    simple = g.user.role_code in ssvc.EJECUTORES_MOV and "movimiento.ver_todos" not in g.perms
    if simple:
        vista, etapa_sel = "", ""
    dia = _date.today() if simple else (_fecha_arg("dia") or _date.today())
    hoy_d = mres.del_dia(g.user, dia) if not vista else {"dia": dia, "lista": [], "previos": [], "proximos": 0}
    periodo_rows = mres.del_periodo(g.user, p_desde, p_hasta) if vista else []
    base = periodo_rows if vista == "tabla" else hoy_d["lista"] + hoy_d["previos"]
    lista = mres.filtrar(periodo_rows if vista == "tabla" else hoy_d["lista"], etapa_sel)
    conteo = {k: 0 for k in mres.ETAPAS}
    for m in base:
        conteo[mres.etapa(m)] += 1
    resumen = {"vista": vista, "etapa": etapa_sel, "p_desde": p_desde, "p_hasta": p_hasta, "conteo": conteo,
               "dia": dia, "dia_texto": mres.dia_texto(dia), "previos": mres.filtrar(hoy_d["previos"], etapa_sel),
               "proximos": hoy_d["proximos"], "es_hoy": dia == _date.today(),
               "ayer": dia - __import__("datetime").timedelta(days=1), "manana": dia + __import__("datetime").timedelta(days=1),
               "prod": mres.productividad(periodo_rows) if vista == "prod" else [],
               "inc": mres.lista_incidencias(periodo_rows) if vista == "inc" else [],
               "tipos_inc": mres.tipos_incidencia()}
    S = None
    if simple:
        todos = hoy_d["lista"] + hoy_d["previos"]
        es_mio = (lambda m: m.asignado_a == g.user.id or g.user.id in (m.equipo or []))
        S = {"dia_texto": mres.dia_texto(dia), "tipos_inc": mres.tipos_incidencia(),
             "mios": [m for m in todos if es_mio(m) and m.estado in mres.ABIERTOS],
             "libres": [m for m in todos if not m.asignado_a and not (m.equipo or []) and m.estado == "SOLICITADA"],
             "hechos": [m for m in hoy_d["lista"] if es_mio(m) and m.estado == "COMPLETADA"]}
    return render_template("moves.html", simple=simple, S=S, rows=paginate(lista, 20 if not vista else 50), ejecutores=ssvc.move_executors(),
                           mres=mres, resumen=resumen,
                           tipos_carga=ssvc.TIPOS_CARGA, prod_pt=[p for p in prods if (p.code or "")[:2].upper() in ("PT", "MQ")], prods=prods,  # V135: solo PT y MQ
                           prod_mp=[p for p in prods if product_kind(p) in ("MP", "GR")],
                           clientes=list(db().execute(select(Customer).order_by(Customer.nombre)).scalars()),
                           hora_def=__import__("app.services.core", fromlist=["x"]).param("hora_movimiento_programado", "08:00"),
                           puntos=ssvc.move_points(g.user.almacen or ""), ubicaciones=ssvc.ubicaciones_internas(),
                           plano=ssvc.plano_planta(),
                           lotes_alm=[{"id": l.id, "t": f"{l.product_code} · lote {l.lote} · {l.warehouse_code}"
                                       + (f" · {l.ubicacion}" if l.ubicacion else ""), "w": l.warehouse_code}
                                      for l in db().execute(select(__import__("app.models", fromlist=["x"]).StockLot).where(
                                          __import__("app.models", fromlist=["x"]).StockLot.cantidad > 0).order_by(
                                          __import__("app.models", fromlist=["x"]).StockLot.product_code)).scalars()][:800],
                           almacenes=list(db().execute(select(Warehouse).where(Warehouse.habilitado.is_(True))
                                                       .order_by(Warehouse.code)).scalars()))


@bp.route("/ov/<int:oid>/atraso", methods=["POST"])
@perm_required("ov.reportar_atraso")
def order_delay(oid):
    o = db().get(SalesOrder, oid) or abort(404)
    return act(lambda: ssvc.report_delay(g.user, o, request.form.get("motivo", ""), f_date("nueva_fecha")),
               "Aviso de atraso enviado a Comercial.", url_for("com.order_detail", oid=oid))
