"""Vistas generales: acceso, tablero, alertas, configuración, usuarios/permisos, auditoría y exportación."""
import io
import os
import time
from datetime import date, datetime, timedelta

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template, request, send_file, send_from_directory,
                   session, url_for)
from sqlalchemy import select
from werkzeug.security import check_password_hash, generate_password_hash

from ..db import db
from ..models import (Alert, AlertType, AuditLog, Customer, EmailOutbox, GGAlertPreference, ImportPhaseTemplate,
                      LeadTime, Param, ParamHistory, Permission, Product, ProductionLine, PurchaseVariationRule, Role,
                      RolePermission, User, Warehouse)
from ..services import alerts as alert_svc
from ..services import prices as prices_svc
from ..services.core import BusinessError, audit, coerce_param, set_param
from .common import act, f_date, f_float, install, login_required, paginate, perm_required

bp = Blueprint("main", __name__)
_FAILS = {}


def register_views(app):
    install(app)
    from . import calidad, comercial, compras, distribucion, produccion, almacen
    from . import calidad_v13, comercial_mb2, distribucion_v12, produccion_liq, produccion_mb2  # noqa: F401  (rutas adicionales en los mismos blueprints)
    app.register_blueprint(bp)
    app.register_blueprint(comercial.bp)
    app.register_blueprint(almacen.bp)
    app.register_blueprint(produccion.bp)
    app.register_blueprint(calidad.bp)
    app.register_blueprint(compras.bp)
    app.register_blueprint(distribucion.bp)
    from . import finanzas, m365, informes, marcha
    app.register_blueprint(finanzas.bp)
    app.register_blueprint(m365.bp)
    app.register_blueprint(informes.bp)
    app.register_blueprint(marcha.bp)
    from . import mantenimiento, suministro
    app.register_blueprint(mantenimiento.bp)
    app.register_blueprint(suministro.bp)
    from . import seguimiento
    app.register_blueprint(seguimiento.bp)
    from . import operacion_v22, planta_v22  # V22: rutas manuales, personal, devoluciones, tickets, mantenimiento y limpieza
    app.register_blueprint(operacion_v22.bp)
    app.register_blueprint(planta_v22.bp)
    from . import analisis_v23  # V23: demanda proyectada (cumplimiento, materiales, carga) e informe para el Directorio
    app.register_blueprint(analisis_v23.bp)
    from . import gestion_v24  # V24: compras nacionales, importaciones, costos, tablero de la empresa y reposición
    app.register_blueprint(gestion_v24.bp)
    from . import simulacion  # simulación integral de operaciones (solo entorno de pruebas)
    app.register_blueprint(simulacion.bp)
    from . import chat  # V25: chat interno uno a uno
    app.register_blueprint(chat.bp)
    from . import v29  # V29: notas de crédito sobre OV y balance de peso de las órdenes de fabricación de SAP
    app.register_blueprint(v29.bp)
    from . import v30  # V30: ubicación de lotes, clientes sin movimiento y facturas de reserva sin entrega
    app.register_blueprint(v30.bp)
    from . import facturacion  # V56: pre-facturas (desde las guías de SAP) y regularización de facturas de SUNAT
    app.register_blueprint(facturacion.bp)

    from ..services import codigo_reporte as _cr  # V85: código único por cada informe emitido

    @app.before_request
    def _codigo_reporte():
        _cr.antes()

    @app.after_request
    def _registro_reporte(resp):
        return _cr.despues(resp)

    @app.after_request
    def _aviso_descarga(resp):
        """V19: al terminar de generar un archivo (Excel, PDF…), una cookie avisa a la página para quitar el velo de carga."""
        token = request.args.get("_dl", "")
        if token and token.isalnum() and len(token) <= 20 and \
                ("attachment" in (resp.headers.get("Content-Disposition") or "") or resp.mimetype in (
                    "application/pdf", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    "application/vnd.openxmlformats-officedocument.presentationml.presentation", "text/csv", "application/zip")):
            resp.set_cookie("descarga", token, max_age=120, samesite="Lax", path="/")
        return resp

    @app.after_request
    def _otro_formato(resp):
        """V146: «todo lo que son reportes e informes que permita descarga en Excel y PDF». Cualquier descarga en Excel
        también sale en PDF (?pdf=1) y cualquier informe en pantalla o en PDF también sale en Excel (?xls=1), con el
        mismo contenido. La pantalla agrega el botón que falta junto a cada descarga (static/v146.js)."""
        return _cr_otro_formato(resp)

    @app.errorhandler(403)
    def _403(e):
        return render_template("error.html", code=403, msg="Su rol no tiene permiso para esta función."), 403

    @app.errorhandler(404)
    def _404(e):
        return render_template("error.html", code=404, msg="No encontrado."), 404

    @app.errorhandler(400)
    def _400(e):
        return render_template("error.html", code=400, msg=str(getattr(e, "description", e))), 400

    @app.errorhandler(500)
    def _500(e):
        """V16/V19: en vez de «Internal Server Error», una ventana con el código del fallo para Sistemas (el detalle
        completo queda en el registro del servidor y en Sistemas → Errores del sistema)."""
        from ..db import db as _db
        from ..services import errores
        try:
            _db().rollback()
        except Exception:  # noqa: BLE001
            pass
        codigo, resumen = errores.registrar(e)
        if request.headers.get("X-Parcial") == "1":
            r = app.response_class(f"Fallo {codigo}: {resumen}", status=500, mimetype="text/plain")
            r.headers["X-Error-Code"] = codigo
            return r
        try:
            r = app.make_response((render_template("error.html", code=500, codigo=codigo, msg=(
                "Ocurrió un error inesperado. No se guardó la acción. Envíe a Sistemas el código del fallo."),
                detalle=resumen), 500))
        except Exception:  # noqa: BLE001
            r = app.make_response((f"Error inesperado. Código del fallo: {codigo} ({resumen})", 500))
        r.headers["X-Error-Code"] = codigo
        return r


# ------------------------------- acceso ------------------------------------
@bp.route("/login", methods=["GET", "POST"])
def login():
    from .m365 import enabled as m365_enabled
    if request.method == "POST":
        if os.environ.get("LOCAL_LOGIN", "1") == "0":
            abort(403)  # solo Microsoft 365
        username = (request.form.get("username") or "").strip().lower()
        u = db().execute(select(User).where(User.username == username)).scalars().first()
        ahora = datetime.now()
        if u is not None and u.bloqueado_hasta and u.bloqueado_hasta > ahora:
            audit(None, "LOGIN_BLOQUEADO", "User", username)
            db().commit()
            flash("Usuario bloqueado por intentos fallidos. " + ("Pida a Sistemas que lo desbloquee."
                  if u.bloqueado_hasta.year >= 9000 else f"Intente después de las {u.bloqueado_hasta:%H:%M}."), "error")
            return render_template("login.html", local_login=True)
        fails = [t for t in _FAILS.get(username, []) if time.time() - t < 300]  # usuarios inexistentes
        if u is None and len(fails) >= 5:
            flash("Demasiados intentos. Espere unos minutos.", "error")
            return render_template("login.html", local_login=True)
        if u and u.activo and check_password_hash(u.password_hash, request.form.get("password") or ""):
            tok = session.get("_csrf")
            session.clear()
            session["uid"] = u.id
            if tok:
                session["_csrf"] = tok
            if request.form.get("recordar") == "1":  # V138: la sesión sigue abierta aunque se cierre el navegador
                from flask import current_app
                from ..services.core import param
                current_app.permanent_session_lifetime = timedelta(days=int(param("sesion_recordar_dias", 30) or 30))
                session.permanent = True
            u.intentos_fallidos, u.bloqueado_hasta = 0, None
            _FAILS.pop(username, None)
            audit(u, "LOGIN", "User", u.id)
            db().commit()
            nxt = request.args.get("next") or url_for("main.dashboard")
            seguro = nxt.startswith("/") and not nxt.startswith("//") and "\\" not in nxt
            return redirect(nxt if seguro else url_for("main.dashboard"))
        if u is not None:  # marcha blanca: bloqueo tras N intentos fallidos seguidos
            from ..services.core import param
            u.intentos_fallidos = (u.intentos_fallidos or 0) + 1
            limite = int(param("clave_intentos_bloqueo", 5) or 5)
            if u.intentos_fallidos >= limite:
                mins = int(param("clave_minutos_bloqueo", 15) or 0)
                u.bloqueado_hasta = ahora + timedelta(minutes=mins) if mins else datetime(9999, 1, 1)
                u.intentos_fallidos = 0
                audit(None, "USUARIO_BLOQUEADO", "User", username, {"intentos": limite, "minutos": mins or "hasta desbloqueo"})
        else:
            fails.append(time.time())
            _FAILS[username] = fails
        audit(None, "LOGIN_FALLIDO", "User", username)
        db().commit()
        flash("Usuario o contraseña incorrectos.", "error")
    demo_users = []
    if g.get("user") is None and _demo():
        demo_users = list(db().execute(select(User).order_by(User.role_code)).scalars())
    return render_template("login.html", demo_users=demo_users, m365=m365_enabled(),
                           local_login=os.environ.get("LOCAL_LOGIN", "1") != "0")


def _demo():
    from flask import current_app
    return current_app.config.get("DEMO_MODE")


@bp.route("/demo/usuarios")
def demo_users():
    """V23: solo en modo demostración. Usuarios de cada perfil con la contraseña de la demostración y botón para entrar
    con ese perfil. En producción (DEMO_MODE=0) no existe: responde 404."""
    from ..seed import DEMO_PASSWORD
    if not _demo():
        abort(404)
    usuarios = [u for u in db().execute(select(User).where(User.activo.is_(True)).order_by(User.role_code, User.username)).scalars()]
    por_area = {}
    for u in usuarios:
        por_area.setdefault((u.role.area if u.role else "") or "General", []).append(u)
    return render_template("demo_usuarios.html", por_area=dict(sorted(por_area.items())), clave=DEMO_PASSWORD)


@bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("main.login"))


def check_new_password(user, nueva):
    """Política de contraseñas (marcha blanca): longitud mínima configurable y distinta del usuario."""
    from ..services.core import param
    minimo = int(param("clave_longitud_minima", 8) or 8)
    if len(nueva or "") < minimo:
        raise BusinessError(f"La contraseña debe tener al menos {minimo} caracteres.")
    if user is not None and (nueva or "").lower() == user.username.lower():
        raise BusinessError("La contraseña no puede ser igual al usuario.")


@bp.route("/cambiar-clave", methods=["GET", "POST"])
@login_required
def change_password():
    from ..services.core import param
    if request.method == "POST" and request.form.get("accion") == "nombre":
        # V27: cada usuario corrige su propio nombre (el usuario de ingreso y el perfil los cambia Sistemas)
        def _nombre():
            n = " ".join((request.form.get("nombre") or "").split())
            if len(n) < 3:
                raise BusinessError("Escriba su nombre completo.")
            if len(n) > 120:
                raise BusinessError("El nombre es muy largo (máximo 120 caracteres).")
            antes = g.user.nombre
            g.user.nombre = n
            audit(g.user, "NOMBRE_CAMBIADO", "User", g.user.id, {"antes": antes, "despues": n})
        return act(_nombre, "Nombre actualizado.", url_for("main.change_password"))
    if request.method == "POST":
        def _do():
            if not check_password_hash(g.user.password_hash, request.form.get("actual") or ""):
                raise BusinessError("La contraseña actual no es correcta.")
            nueva = request.form.get("nueva") or ""
            if nueva != (request.form.get("repetir") or ""):
                raise BusinessError("La nueva contraseña y su confirmación no coinciden.")
            check_new_password(g.user, nueva)
            if check_password_hash(g.user.password_hash, nueva):
                raise BusinessError("La nueva contraseña debe ser distinta de la actual.")
            g.user.password_hash = generate_password_hash(nueva)
            g.user.debe_cambiar_clave = False
            g.user.clave_ts = datetime.now()
            audit(g.user, "CLAVE_CAMBIADA", "User", g.user.id)
        nxt = request.args.get("next") or ""
        return act(_do, "Contraseña actualizada.", nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("main.dashboard"))
    dias = int(param("clave_dias_vigencia", 0) or 0)
    vencida = bool(dias and (g.user.clave_ts is None or datetime.now() - g.user.clave_ts > timedelta(days=dias)))
    return render_template("change_password.html", minimo=int(param("clave_longitud_minima", 8) or 8), dias=dias,
                           obligatorio=g.user.debe_cambiar_clave or vencida, vencida=vencida and not g.user.debe_cambiar_clave)


@bp.route("/aviso-datos", methods=["GET", "POST"])
@login_required
def privacy_notice():
    """Aviso de datos personales (Ley 29733) y responsabilidad por el usuario y la contraseña: se acepta al primer
    ingreso y cada vez que cambia su versión."""
    from ..services.core import param
    version = param("aviso_datos_version", "") or ""
    if request.method == "POST":
        if request.form.get("accion") == "rechazar":
            audit(g.user, "AVISO_DATOS_RECHAZADO", "User", g.user.username, {"version": version})
            db().commit()
            session.clear()
            flash("Para usar el sistema debe aceptar el aviso de datos personales y la responsabilidad por su usuario.", "error")
            return redirect(url_for("main.login"))
        if not (request.form.get("acepto_datos") and request.form.get("acepto_responsabilidad")
                and request.form.get("acepto_confidencialidad")):
            flash("Marque las tres casillas para continuar.", "error")
            return redirect(url_for("main.privacy_notice", next=request.args.get("next")))
        g.user.aviso_aceptado = {"version": version, "ts": datetime.now().isoformat(timespec="seconds"), "confidencialidad": True,
                                 "ip": request.headers.get("X-Forwarded-For", request.remote_addr or "")}
        audit(g.user, "AVISO_DATOS_ACEPTADO", "User", g.user.username, {"version": version})
        db().commit()
        nxt = request.args.get("next") or ""
        return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("main.dashboard"))
    return render_template("privacy_notice.html", texto=param("aviso_datos_texto", "") or "", version=version,
                           aceptado=(g.user.aviso_aceptado or {}))


# ------------------------------- tablero -----------------------------------
@bp.route("/")
@login_required
def dashboard():
    from ..services import indicators as ind
    from ..services.core import param as _p
    inicio = (_p("inicio_por_rol", {}) or {}).get(g.user.role_code)
    if inicio is None and g.user.role_code == "CONDUCTOR":  # V268: el chofer entra directo a «Mi ruta» (paso a paso)
        inicio = "dist.my_route"
    if inicio and not request.args:  # V67: p. ej. el montacarguista entra directo a sus tareas (movimientos)
        try:
            return redirect(url_for(inicio))
        except Exception:
            pass
    from ..services.kpis import compute
    desde = request.args.get("desde")
    hasta = request.args.get("hasta")
    d1 = date.fromisoformat(desde) if desde else None
    d2 = date.fromisoformat(hasta) if hasta else None
    canal = (request.args.get("canal") or "").strip()  # V30: indicadores por canal o en general
    mios = ind.default_set(g.user) if "dashboard.ver" in g.perms else set()
    # rediseño 28-oct-2026: cada perfil ve solo los indicadores pertinentes (matriz de indicadores)
    from ..services.core import ttl_cache  # V20: los indicadores agregados se recalculan como máximo cada 60 s
    k = ttl_cache(("kpis", d1, d2, canal, date.today()), 60, lambda: compute(d1, d2, canal)) \
        if mios - {c for c in mios if c.startswith("PROD_")} else None
    prod = ind.production_summary(d1, d2, mios) if any(c.startswith("PROD_") for c in mios) else None
    hoy_prod = None
    if mios & {"PROD_LINEAS_HOY", "PROD_PLAN_HOY", "PROD_PENDIENTES", "PROD_REEMPAQUES"}:
        from ..services.prod_home import summary as prod_hoy  # V12: la operación del día para el Jefe de Producción
        hoy_prod = prod_hoy()
    tareas = alert_svc.my_tasks(g.user)
    ids = {a.id for a in tareas}
    mis = alert_svc.by_priority(g.user, [a for a in alert_svc.inbox(g.user, solo_abiertas=True) if a.id not in ids])[:40]
    tareas = alert_svc.by_priority(g.user, tareas)
    # V428: «Mis tareas debe ser solo las del día de hoy»: en el Inicio, las creadas hoy; las de días anteriores siguen
    # en «Alertas y tareas» (se muestra cuántas son, con el enlace)
    _hoy = date.today()
    tareas_antes = sum(1 for a in tareas if a.creado_ts and a.creado_ts.date() < _hoy)
    tareas = [a for a in tareas if a.creado_ts and a.creado_ts.date() >= _hoy]
    from ..services.shifts import pending_carryover
    com = None
    if g.user.role_code in ("COORD_VENTAS", "JEFE_VENTAS", "GERENTE_COMERCIAL", "GERENCIA_GENERAL", "GERENTE_GENERAL_ADJUNTO"):
        from ..services.commercial_mgmt import home_summary
        com = home_summary(g.user)  # V7: metas por vendedor/canal/total (S/ y kg) y pedidos del mes en la portada
    # V17: cada indicador abre su detalle; el ejecutivo ve el avance de sus OV; logística, operaciones y gerencias ven el
    # nivel de servicio del mes (OTIF, fill rate y a tiempo sobre las OV que se despachan en el mes)
    from ..services import seguimiento as seg
    p = g.perms

    def _u(endpoint, perm=None, **kw):
        return url_for(endpoint, **kw) if (perm is None or perm in p) else "#"
    servicio = "seg.service" if ("indicadores.servicio" in p or "informes.comercial" in p) else None
    det = {"PED_PENDIENTES": _u("com.orders", "ov.ver"), "PED_COBERTURA": _u("com.orders", "ov.ver"),
           "VOLUMEN_OV_KG": _u("com.orders", "ov.ver"), "MONTO_OV": _u("com.orders", "ov.ver"),
           "PRECIO_BAJO_MINIMO": _u("com.orders", "ov.ver"), "PED_ESTADOS": _u("com.orders", "ov.ver"),
           "PED_DETENIDOS": _u("com.orders", "ov.ver"),
           "OTIF_SALIDA": url_for(servicio, ver="otif_no") if servicio else "#",
           "FILL_RATE": url_for(servicio, ver="incompletas") if servicio else "#",
           "FILL_DETALLE": url_for(servicio) if servicio else "#",
           "RECHAZOS": _u("dist.incidents", "distribucion.ver"), "INCIDENCIAS": _u("dist.incidents", "distribucion.ver"),
           "T_PREPARACION": _u("seg.performance", "desempeno.equipo"), "T_DESPACHO": _u("seg.performance", "desempeno.equipo"),
           "COMPRAS_PENDIENTES": _u("buy.purchases", "compras.ver"), "PRODUCCION_PENDIENTE": _u("prod.requests", "produccion.ver"),
           "DIF_INVENTARIO": _u("alm.counts", "stock.conteo"), "DIF_RECEPCION_PT": _u("prod.liquidations", "produccion.ver"),
           "FALTANTES": _u("alm.stock", "stock.ver"), "FACTURACION": _u("fin.board", "finanzas.ver"),
           "PROD_CUMPLIMIENTO": _u("prod.plan", "produccion.ver"), "PROD_PRODUCIDO": _u("prod.liquidations", "produccion.ver"),
           "PROD_RENDIMIENTO": _u("prod.reports", "produccion.ver"), "PROD_MERMA_FUERA": _u("prod.reports", "produccion.ver"),
           "PROD_CAPACIDAD": _u("prod.plan", "produccion.ver"), "PROD_PARADAS": _u("prod.control", "produccion.ver"),
           "PROD_OEE": _u("prod.oee_dashboard", "produccion.ver")}
    mis_ov = seg.seller_orders(g.user) if g.user.role_code == "EJECUTIVO_VENTAS" else None
    # V18: despachos agrupados por cliente y fecha (pronóstico de cumplimiento, modificaciones y problemas)
    despachos = seg.dispatch_board(g.user) if g.user.role_code in (
        "JEFE_LOGISTICA", "JEFE_OPERACIONES", "GERENCIA_GENERAL", "GERENTE_GENERAL_ADJUNTO", "GERENTE_COMERCIAL",
        "COORD_VENTAS", "JEFE_VENTAS", "COORD_LOGISTICA", "EJECUTIVO_VENTAS") else None
    nivel = seg.service_month(canal=canal) if ("indicadores.servicio" in p and g.user.role_code in (
        "COORD_LOGISTICA", "JEFE_LOGISTICA", "JEFE_OPERACIONES", "GERENCIA_GENERAL", "GERENTE_GENERAL_ADJUNTO")) else None
    # V22: Gerencia General y Gerente General Adjunto ven los principales indicadores de cada área y las sugerencias
    areas_gg = sug = None
    if g.user.role_code in ("GERENCIA_GENERAL", "GERENTE_GENERAL_ADJUNTO"):
        from ..services import tablero_gg
        areas_gg = tablero_gg.area_cards(perms=frozenset(p))
    if "sugerencias.ver" in p and g.user.role_code in ("GERENCIA_GENERAL", "GERENTE_GENERAL_ADJUNTO", "JEFE_OPERACIONES"):
        from ..services.sugerencias import all_suggestions
        sug = all_suggestions()[:4]
    # V23: las gerencias ven sus alertas agrupadas (prioritarias, por accionar e informativas consolidadas por área)
    bandeja = alert_svc.gerencia_bandeja(g.user) if alert_svc.es_gerencia_consolidada(g.user) else None
    # V25: indicador de stock sin rotación en el inicio de quien puede verlo (lleva a la pestaña de stock sin rotación)
    rot = None
    if "rotacion.ver" in p:
        from ..services.supply import rotation_summary
        rot = rotation_summary()
    return render_template("dashboard.html", rot=rot, ver_costos=("costos.ver" in p or "costos.analisis" in p), k=k, prod=prod, hp=hoy_prod, mis_alertas=mis, tareas=tareas, tareas_antes=tareas_antes, desde=desde or "", hasta=hasta or "",
                           canal=canal, areas_gg=areas_gg, sug=sug, bandeja=bandeja,
                           estado_txt=alert_svc.ESTADO_TXT, arrastre=pending_carryover(g.user), com=com, det=det,
                           mis_ov=mis_ov, nivel=nivel, despachos=despachos, actividades=_actividades())


def _actividades():
    from ..actividades_rol import para
    return para(g.user, g.perms)


@bp.route("/practica", methods=["GET", "POST"])
@login_required
def practice():
    """V86: simulador de práctica por rol. Cada ensayo ejecuta la lógica real con datos ficticios y se deshace."""
    from flask import current_app, url_for as _u
    from ..services import practica
    resultado = None
    if request.method == "POST":
        try:
            ok, msg = practica.ensayar(g.user, request.form.get("ejercicio", ""), request.form)
            resultado = {"ejercicio": request.form.get("ejercicio"), "ok": ok, "msg": msg, "form": request.form}
        except BusinessError as e:
            db().rollback()
            resultado = {"ejercicio": request.form.get("ejercicio"), "ok": False, "msg": str(e), "form": request.form}
        db().commit()  # solo la auditoría de que practicó
    otras = [(t, _u(ep)) for t, ep in practica.OTRAS.get(g.user.role_code, []) if ep in current_app.view_functions]
    return render_template("v86_practica.html", ejercicios=practica.de_rol(g.user), resultado=resultado, otras=otras)


@bp.route("/verificaciones", methods=["POST"])
@perm_required("alertas.configurar", "config.editar", "dashboard.ver")
def run_checks():
    from ..services.scheduler import run_checks as rc
    return act(lambda: rc(g.user), lambda r: f"Verificaciones ejecutadas: {r}", request.referrer or url_for("main.dashboard"))


# ------------------------------- alertas -----------------------------------
@bp.route("/alertas")
@login_required
def alerts():
    f = {k: request.args.get(k) or None for k in ("estado", "area", "prioridad", "grupo", "type_code")}
    tipos = alert_svc.visible_types(g.user)
    codes = {t.code for t in tipos}
    if f["type_code"] and f["type_code"] not in codes:
        f["type_code"] = None
    # solo los tipos de su área o que se comunican con ella; V20: las cerradas, de los últimos 30 días (salvo filtro de estado)
    # V31: filtro por fechas (desde/hasta de creación); con «desde» se incluyen también las cerradas de ese rango
    from .common import f_date
    desde, hasta = f_date("desde"), f_date("hasta")
    if desde and hasta and hasta < desde:
        desde, hasta = hasta, desde
    from ..services.core import param as _param
    dias = int(request.args.get("dias") or _param("alertas_dias_visibles", 15) or 15)  # V309: 15 días
    if desde:
        dias = max(dias, (date.today() - desde).days + 1)
    if desde or request.args.get("dias"):  # V309: con fechas elegidas se ven también las más antiguas
        f["ventana"] = False
    # V107: «las alertas atendidas y resueltas deben salir del panel»: por defecto solo las abiertas; las cerradas
    # (completadas, desaprobadas, reconocidas) siguen guardadas y se consultan con «Ver historial» o filtrando su estado
    historial = request.args.get("historial") == "1"
    if historial or f["estado"]:
        rows = alert_svc.inbox(g.user, dias_cerradas=dias, **f)
    else:
        rows = alert_svc.inbox(g.user, solo_abiertas=True, **f)
    if desde or hasta:
        rows = [a for a in rows if (not desde or a.creado_ts.date() >= desde) and (not hasta or a.creado_ts.date() <= hasta)]
    naturaleza = request.args.get("naturaleza") or ""
    if naturaleza in ("TAREA", "INFORMATIVA"):
        rows = [a for a in rows if alert_svc.nature_for(g.user, a) == naturaleza]
    rows = alert_svc.by_priority(g.user, rows)  # V7: urgentes y las que requieren acción primero
    agrupar = request.args.get("agrupar")
    grupos = {}
    if agrupar:
        for a in rows:
            key = (a.area if agrupar == "area" else a.type.grupo if agrupar == "grupo" else a.type.nombre, a.prioridad)
            grupos.setdefault(key, []).append(a)
        grupos = dict(sorted(grupos.items(), key=lambda kv: (alert_svc.PRIORIDAD_ORDEN.get(kv[0][1], 9), kv[0][0])))
    if agrupar and request.args.get("buscar"):
        from .common import coincide
        grupos = {k: [a for a in v if coincide(a, request.args["buscar"])] for k, v in grupos.items()}
        grupos = {k: v for k, v in grupos.items() if v}
    # V32: sin filtros se ven tarjetas por área (en rojo si tiene urgentes); al tocar una se despliega su lista
    # V33: las tarjetas agrupan por PROCESO (Compras e importaciones, Stock y movimientos, Pedidos…)
    proceso = request.args.get("proceso") or ""
    if proceso:
        rows = [a for a in rows if alert_svc.proceso_de(a.type) == proceso]
    filtros_activos = any(request.args.get(k) for k in ("estado", "area", "prioridad", "grupo", "type_code", "naturaleza",
                                                        "agrupar", "buscar", "desde", "hasta", "vista", "proceso", "historial"))
    tarjetas = []
    if not filtros_activos:
        por_area = {}
        for a in rows:
            pr = alert_svc.proceso_de(a.type)
            t = por_area.setdefault(pr, {"area": pr, "total": 0, "alta": 0, "tareas": 0, "abiertas": 0})
            t["total"] += 1
            abierta = a.estado not in alert_svc.CERRADOS
            t["abiertas"] += 1 if abierta else 0
            t["alta"] += 1 if abierta and a.prioridad == "ALTA" else 0
            t["tareas"] += 1 if abierta and alert_svc.nature_for(g.user, a) == "TAREA" else 0
        tarjetas = sorted(por_area.values(), key=lambda t: (-t["alta"], -t["tareas"], -t["abiertas"], t["area"]))
    return render_template("alerts.html", desde=desde, hasta=hasta, tarjetas=tarjetas, proceso=proceso, rows=rows if agrupar else paginate(rows), f=f, tipos=tipos, agrupar=agrupar, grupos=grupos,
                           areas=sorted({t.area for t in tipos}), grupos_tipo=sorted({t.grupo for t in tipos}),
                           estados=alert_svc.ESTADOS, estado_txt=alert_svc.ESTADO_TXT, naturaleza=naturaleza,
                           historial=historial)


@bp.route("/alertas/gerencia")
@login_required
def alerts_management():
    """V23: bandeja agrupada de las gerencias (entidades máximas): prioritarias de sus áreas, las que deben accionar y
    las informativas consolidadas por área y tipo."""
    if not alert_svc.es_gerencia_consolidada(g.user):
        return redirect(url_for("main.alerts"))
    return render_template("alerts_gerencia.html", d=alert_svc.gerencia_bandeja(g.user))


@bp.route("/alertas/estado.json")
@login_required
def alerts_status():
    """Estado de alertas para el aviso sonoro: tareas abiertas que el usuario puede accionar, importantes (ALTA) y las
    más recientes visibles. Las importantes suenan distinto y se repiten hasta que se resuelvan (obs. demo v0.7)."""
    from ..services.core import param
    # V20: cada pestaña consulta esto cada pocos segundos; si ninguna alerta cambió desde la última vez, se responde
    # lo mismo sin recalcular (la clave cambia con cualquier alerta nueva, evento o cambio de estado)
    import time as _t
    from sqlalchemy import func as _f
    from ..models import AlertEvent as _AE
    from flask import current_app as _ca
    huella = (id(_ca._get_current_object()), g.user.id, g.user.role_code, request.args.get("desde", type=int) or 0,
              db().execute(select(_f.max(Alert.id))).scalar(), db().execute(select(_f.max(_AE.id))).scalar(),
              db().execute(select(_f.count(Alert.id)).where(Alert.estado.notin_(alert_svc.CERRADOS))).scalar())
    guardado = _ESTADO_ALERTAS.get(huella)
    if guardado and _t.time() - guardado[0] < 120:
        return guardado[1]
    # V287: en producción las alertas cambian a cada rato (sincronización con SAP) y la huella casi nunca se repetía: se
    # recalculaba en cada consulta de cada pestaña (2049 veces en 7 días, 6 s en promedio). Ahora, por usuario, el
    # resultado se reusa hasta «alerta_estado_cache_seg» (30 s) aunque haya cambios
    reciente = _ESTADO_USUARIO.get((huella[0], g.user.id, g.user.role_code, huella[3]))
    ttl = alert_svc.ttl_estado()
    if reciente and _t.time() - reciente[0] < ttl:
        return reciente[1]
    resp = _alerts_status_calc()
    if len(_ESTADO_ALERTAS) > 1000:
        _ESTADO_ALERTAS.clear()
    if len(_ESTADO_USUARIO) > 2000:
        _ESTADO_USUARIO.clear()
    _ESTADO_ALERTAS[huella] = (_t.time(), resp)
    _ESTADO_USUARIO[(huella[0], g.user.id, g.user.role_code, huella[3])] = (_t.time(), resp)
    return resp


_ESTADO_ALERTAS = {}
_ESTADO_USUARIO = {}  # V287


def _alerts_status_calc():
    from ..services.core import param
    rows = alert_svc.inbox(g.user, solo_abiertas=True)
    # V287: primero lo barato (dirigida al usuario) y solo en esas, si la puede accionar
    tareas = [a for a in rows if alert_svc.is_direct(g.user, a) and alert_svc.can_act(g.user, a)]
    tarea_ids = {a.id for a in tareas}
    criticas = [a for a in tareas if a.prioridad == "ALTA"]
    recientes = sorted(rows, key=lambda a: -a.id)[:5]
    # versión: último movimiento (creación, designación, avance, cierre, comentario) de una alerta que el usuario ve;
    # si cambia, las pantallas de alertas abiertas se actualizan solas (obs. demo v0.7: información siempre certera)
    from ..models import AlertEvent
    desde = request.args.get("desde", type=int) or 0
    version, cambios = 0, []
    evs = list(db().execute(select(AlertEvent).order_by(AlertEvent.id.desc()).limit(200)).scalars())
    # V287: las alertas de esos movimientos en una sola consulta (antes, una por movimiento: 200 consultas)
    ids = {ev.alert_id for ev in evs if ev.alert_id}
    if ids:
        list(db().execute(select(Alert).where(Alert.id.in_(ids))).scalars())
    vistos = {}
    for ev in evs:
        if ev.alert is None:
            continue
        if ev.alert_id not in vistos:
            vistos[ev.alert_id] = alert_svc.can_see(g.user, ev.alert)
        if not vistos[ev.alert_id]:
            continue
        version = max(version, ev.id)
        if desde and ev.id > desde and ev.user_id and ev.user_id != g.user.id and len(cambios) < 5:
            cambios.append({"alerta": ev.alert_id, "titulo": ev.alert.titulo, "accion": alert_svc.ESTADO_TXT.get(ev.accion, ev.accion),
                            "usuario": ev.user.nombre if ev.user else "Sistema",
                            "url": url_for("main.alert_detail", aid=ev.alert_id)})
    return {"abiertas": len(rows), "tareas": len(tareas), "criticas": len(criticas), "version": version, "cambios": cambios,
            "actualizar_seg": int(param("alerta_actualizacion_seg", 10) or 10),
            "ultimo_id": max([a.id for a in rows], default=0),
            "recientes": [{"id": a.id, "titulo": current_app.jinja_env.filters["titulo_alerta"](a), "prioridad": a.prioridad,
                           "tarea": a.id in tarea_ids, "url": url_for("main.alert_detail", aid=a.id)}
                          for a in recientes],
            "consulta_seg": int(param("alerta_sonido_consulta_seg", 60) or 60),
            "repetir_seg": int(param("alerta_sonido_repetir_seg", 120) or 120)}


@bp.route("/alertas/<int:aid>")
@login_required
def alert_detail(aid):
    from ..services import alert_actions
    a = db().get(Alert, aid) or abort(404)
    if not alert_svc.can_see(g.user, a):
        abort(403)
    users, roles = alert_svc.assignable(g.user)
    todos = list(db().execute(select(User).where(User.activo.is_(True)).order_by(User.nombre)).scalars())
    roles_nombre = {r.code: r.nombre for r in db().execute(select(Role)).scalars()}
    entidad_txt = {"SalesOrder": "OV", "Route": "Ruta", "ProductionRequest": "Solicitud de producción", "PurchaseRequest": "Compra",
                   "RepackRequest": "Reempaque", "Transfer": "Traslado", "ImportShipment": "Importación", "Certificate": "Certificado",
                   "StockLot": "Lote", "UploadBatch": "Carga", "PriceListMeta": "Lista de precios", "Liquidation": "Liquidación",
                   "OVChangeRequest": "Solicitud de modificación", "PhysicalCount": "Conteo", "Alert": "Tarea", "Vehicle": "Vehículo",
                   "Customer": "Cliente", "Incident": "Incidencia", "MarketPrice": "Precio de mercado", "Product": "Producto",
                   "ProductionOrderSAP": "Orden de fabricación de SAP"}
    from ..services.produccion_obs import parte_de_alerta  # V152: «Ir al parte» para levantar lo reportado
    return render_template("alert_detail.html", a=a, users=users, roles=roles, todos=todos, svc=alert_svc,
                           parte_id=parte_de_alerta(a),
                           roles_nombre=roles_nombre, entidad_txt=entidad_txt,
                           puede_decidir=alert_actions.can_decide(a) and alert_actions.user_can_decide(g.user, a),
                           motivo_aprobar=alert_actions.motivo_obligatorio(a),
                           estado_txt=alert_svc.ESTADO_TXT)


@bp.route("/alertas/<int:aid>/<accion>", methods=["POST"])
@login_required
def alert_action(aid, accion):
    from flask import current_app
    from ..models import AlertIncident
    from ..services import alert_actions
    from ..services.distribution import save_upload
    a = db().get(Alert, aid) or abort(404)
    f = request.form

    def _completar():
        ev = save_upload(request.files.get("evidencia"), current_app.config["UPLOAD_DIR"], f"tarea{a.id}")
        alert_svc.complete(a, g.user, f.get("motivo", ""), f.get("accion", ""), ev, f.get("proceso_pendiente", ""))

    def _resolver():
        inc = db().get(AlertIncident, int(f.get("inc_id") or 0))
        if inc is None or inc.alert_id != a.id:
            raise BusinessError("Incidencia no encontrada.")
        alert_svc.resolve_incident(inc, g.user, f.get("resolucion", ""), f.get("acciones", ""))
    fn = {
        "asignar": lambda: alert_svc.assign(a, g.user, f.get("user_id") or None, f.get("comentario", ""), rol=f.get("rol") or None),
        "tomar": lambda: alert_svc.take(a, g.user),
        "atender": lambda: alert_svc.attend(a, g.user, f.get("comentario", "")),
        "comentar": lambda: alert_svc.comment(a, g.user, f.get("comentario", "")),
        "completar": _completar,
        "cerrar": lambda: alert_svc.close(a, g.user, f.get("motivo", ""), f.get("accion", "")),
        "reconocer": lambda: alert_svc.acknowledge(a, g.user, f.get("comentario", "")),
        "incidencia": lambda: alert_svc.open_incident(a, g.user, f.get("situacion", ""), f.get("acciones", ""),
                                                      f.get("responsable_id") or None),
        "resolver": _resolver,
        "iniciar_foto": lambda: alert_svc.start_with_photo(
            a, g.user, save_upload(request.files.get("foto"), current_app.config["UPLOAD_DIR"], f"tarea{a.id}_ini"),
            f.get("comentario", "")),
        "terminar_foto": lambda: alert_svc.finish_with_photo(
            a, g.user, save_upload(request.files.get("foto"), current_app.config["UPLOAD_DIR"], f"tarea{a.id}_fin"),
            f.get("observacion", "")),
        "aprobar": lambda: alert_actions.decide(a, g.user, True, f.get("motivo", "")),
        "desaprobar": lambda: alert_actions.decide(a, g.user, False, f.get("motivo", "")),
    }.get(accion) or abort(404)
    return act(fn, "Alerta actualizada.", url_for("main.alert_detail", aid=aid))


@bp.route("/alertas/configuracion", methods=["GET", "POST"])
@perm_required("alertas.configurar")
def alert_config():
    tipos = list(db().execute(select(AlertType).order_by(AlertType.area, AlertType.code)).scalars())
    roles = list(db().execute(select(Role).order_by(Role.area, Role.nombre)).scalars())
    users = list(db().execute(select(User).order_by(User.nombre)).scalars())
    from ..services import shifts as ssvc
    from ..services.core import param
    if request.method == "POST" and request.form.get("accion") == "plazos":
        return act(lambda: ssvc.save_deadlines(g.user, request.form), "Plazos de atención guardados.",
                   url_for("main.alert_config") + "#plazos")
    if request.method == "POST":
        def _do():
            t = db().get(AlertType, request.form["code"])
            antes = {"roles": t.roles, "prioridad": t.prioridad, "correo": t.enviar_correo, "activo": t.activo,
                     "usuarios": t.usuarios}
            t.roles = request.form.getlist("roles")
            t.usuarios = [int(x) for x in request.form.getlist("usuarios")]
            t.prioridad = request.form.get("prioridad", t.prioridad)
            if request.form.get("naturaleza") in ("TAREA", "INFORMATIVA"):
                antes["naturaleza"] = t.naturaleza
                t.naturaleza = request.form["naturaleza"]
            t.enviar_correo = request.form.get("enviar_correo") == "1"
            t.activo = request.form.get("activo") == "1"
            t.origen_destinatarios = "DEFINIDO" if request.form.get("validado") == "1" else t.origen_destinatarios
            audit(g.user, "ALERTA_TIPO_EDITADO", "AlertType", t.code, {"antes": antes, "despues": {
                "roles": t.roles, "prioridad": t.prioridad, "correo": t.enviar_correo, "activo": t.activo, "usuarios": t.usuarios}})
        return act(_do, "Configuración de alerta guardada.", url_for("main.alert_config") + f"#{request.form['code']}")
    import os
    return render_template("alert_config.html", tipos=tipos, roles=roles, users=users, prioridades=ssvc.PRIORIDADES,
                           areas=sorted({t.area for t in tipos if t.naturaleza == "TAREA"}),
                           plazo_general=param("horas_plazo_tarea", {}) or {},
                           plazo_area=param("minutos_plazo_tarea_por_area", {}) or {},
                           fin_turno=param("minutos_antes_fin_turno_por_area", {}) or {},
                           intervalo=int(os.environ.get("CHECK_INTERVAL_MIN", "1") or 0))


@bp.route("/alertas/preferencias", methods=["GET", "POST"])
@login_required
def gg_prefs():
    if g.user.role_code not in ("GERENCIA_GENERAL", "GERENTE_GENERAL_ADJUNTO"):
        abort(403)
    tipos = list(db().execute(select(AlertType).order_by(AlertType.area, AlertType.nombre)).scalars())
    if request.method == "POST":
        def _do():
            marcados = set(request.form.getlist("directo"))
            for t in tipos:
                p = db().execute(select(GGAlertPreference).where(GGAlertPreference.user_id == g.user.id,
                                                                 GGAlertPreference.type_code == t.code)).scalars().first()
                if p is None:
                    p = GGAlertPreference(user_id=g.user.id, type_code=t.code)
                    db().add(p)
                p.recibir_directo = t.code in marcados
            audit(g.user, "GG_PREFERENCIAS", "User", g.user.id, {"directas": sorted(marcados)})
        return act(_do, "Preferencias guardadas.", url_for("main.gg_prefs"))
    prefs = {p.type_code for p in db().execute(select(GGAlertPreference).where(
        GGAlertPreference.user_id == g.user.id, GGAlertPreference.recibir_directo.is_(True))).scalars()}
    return render_template("gg_prefs.html", tipos=tipos, prefs=prefs)


# ------------------------------- V20: notificaciones en el celular (Web Push) y aplicación instalable
@bp.route("/sw.js")
def service_worker():
    """El service worker se sirve desde la raíz para poder recibir las notificaciones de todo el sistema."""
    from flask import current_app
    r = send_from_directory(current_app.static_folder, "sw.js", mimetype="application/javascript", max_age=0)
    r.headers["Service-Worker-Allowed"] = "/"
    r.headers["Cache-Control"] = "no-cache"
    return r


@bp.route("/manifest.webmanifest")
def manifest():
    from flask import current_app
    return send_from_directory(current_app.static_folder, "manifest.webmanifest", mimetype="application/manifest+json")


@bp.route("/notificaciones", methods=["GET", "POST"])
@login_required
def notifications():
    """Dispositivos del usuario con notificaciones activas; activar, probar o quitar."""
    from ..services import push
    if request.method == "POST":
        f = request.form
        if f.get("accion") == "probar":
            return act(lambda: push.enviar_a_usuario(g.user, "Prueba de notificación",
                                                     "Si ve este aviso, las alertas le llegarán a este dispositivo.", "/alertas"),
                       lambda n: f"Notificación de prueba enviada a {n} dispositivo(s)." if n else
                       "No tiene dispositivos con notificaciones activas.", url_for("main.notifications"))
        if f.get("accion") == "quitar":
            def _q():
                from ..models import PushSubscription
                x = db().get(PushSubscription, f.get("sid", type=int) or 0)
                if x is not None and x.user_id == g.user.id:
                    db().delete(x)
            return act(_q, "Dispositivo quitado.", url_for("main.notifications"))
        abort(400)
    return render_template("notificaciones.html", dispositivos=push.devices(g.user), disponible=push.disponible())


@bp.route("/push/clave")
@login_required
def push_key():
    from ..services import push
    if not push.disponible():
        return {"error": "Las notificaciones no están disponibles en el servidor."}, 503
    return {"clave": push.public_key()}


@bp.route("/push/suscribir", methods=["POST"])
@login_required
def push_subscribe():
    from ..services import push
    datos = request.get_json(silent=True) or {}
    try:
        push.subscribe(g.user, datos.get("suscripcion") or {}, (request.user_agent.string or "")[:200])
        db().commit()
    except BusinessError as e:
        db().rollback()
        return {"ok": False, "error": str(e)}, 400
    return {"ok": True}


@bp.route("/push/baja", methods=["POST"])
@login_required
def push_unsubscribe():
    from ..services import push
    datos = request.get_json(silent=True) or {}
    push.unsubscribe(g.user, datos.get("endpoint") or "")
    db().commit()
    return {"ok": True}


@bp.route("/sistemas/errores")
@perm_required("config.editar")
def system_errors():
    """V19: fallos del sistema por código (el que ve el usuario en la ventana emergente), con su detalle técnico."""
    from ..services import errores
    q = (request.args.get("q") or "").strip()
    return render_template("errores.html", rows=paginate(errores.ultimos(500, q)), q=q)


@bp.route("/sistemas/paginas-lentas")
@perm_required("config.editar")
def slow_pages():
    """V267: qué pantallas demoran (el gato se ve mientras el servidor responde) y cuántas consultas hacen."""
    from flask import current_app
    from ..services import rendimiento
    try:
        dias = max(1, min(int(request.args.get("dias") or 7), 60))
    except ValueError:
        dias = 7
    return render_template("v267_lentas.html", d=rendimiento.resumen(current_app, dias))


@bp.route("/correo", methods=["GET", "POST"])
@perm_required("alertas.configurar")
def outbox():
    from ..services.mailer import flush_outbox, smtp_configured
    if request.method == "POST":
        return act(flush_outbox, lambda r: f"Resultado: {r}", url_for("main.outbox"))
    rows = list(db().execute(select(EmailOutbox).order_by(EmailOutbox.id.desc()).limit(300)).scalars())
    return render_template("outbox.html", rows=paginate(rows), smtp=smtp_configured())


# ------------------------------- manual de usuario -------------------------
@bp.route("/ayuda")
@login_required
def help():
    """Manual de usuario por rol: el del propio rol; Sistemas y Gerencia General pueden consultar el de cualquier rol."""
    from .. import manual
    rol = request.args.get("rol") or g.user.role_code
    if rol != g.user.role_code and g.user.role_code not in ("SISTEMAS", "GERENCIA_GENERAL", "GERENTE_GENERAL_ADJUNTO"):
        rol = g.user.role_code
    r = db().get(Role, rol) or abort(404)
    return render_template("help.html", m=manual.for_role(r), rol=r,
                           roles=list(db().execute(select(Role).order_by(Role.nombre)).scalars()))


# ------------------------------- configuración -----------------------------
@bp.route("/configuracion")
@perm_required("config.ver")
def config():
    s = db()
    from .. import catalogs
    vigentes = {x[0] for x in catalogs.PARAMS}  # los parámetros retirados del catálogo no se muestran (no se borran)
    params = [p for p in s.execute(select(Param).order_by(Param.grupo, Param.key)).scalars() if p.key in vigentes]
    return render_template("config.html", params=params,
                           warehouses=list(s.execute(select(Warehouse).order_by(Warehouse.uso, Warehouse.prioridad, Warehouse.code)).scalars()),
                           lead_times=list(s.execute(select(LeadTime).order_by(LeadTime.categoria)).scalars()),
                           lines=list(s.execute(select(ProductionLine)).scalars()),
                           grupos_cap={lc: gr for gr in (__import__("app.services.core", fromlist=["x"]).param("capacidad_lineas", []) or [])
                                       for lc in (gr.get("lineas") or [])},
                           phases=list(s.execute(select(ImportPhaseTemplate).order_by(ImportPhaseTemplate.orden)).scalars()),
                           roles=list(s.execute(select(Role).order_by(Role.nombre)).scalars()),
                           var_rules=list(s.execute(select(PurchaseVariationRule).where(PurchaseVariationRule.activo.is_(True))
                                                    .order_by(PurchaseVariationRule.alcance, PurchaseVariationRule.canal)).scalars()),
                           canales=sorted(set(prices_svc.canales()) | {c.canal_precio for c in s.execute(
                               select(Customer).where(Customer.canal_precio != "")).scalars() if c.canal_precio}),
                           clientes=list(s.execute(select(Customer).order_by(Customer.nombre)).scalars()))


@bp.route("/configuracion/variacion-compra", methods=["POST"])
@perm_required("config.editar")
def variation_rule_edit():
    from ..services import customer_behavior as cb
    fm = request.form
    if fm.get("accion") == "baja":
        def _baja():
            r = db().get(PurchaseVariationRule, int(fm.get("id") or 0))
            if r is None:
                raise BusinessError("Regla no encontrada.")
            cb.remove_variation_rule(g.user, r)
        return act(_baja, "Regla desactivada.", url_for("main.config") + "#variacion")
    return act(lambda: cb.save_variation_rule(g.user, fm.get("alcance"), fm.get("canal"), fm.get("customer_id"),
                                              f_float("umbral_pct"), int(fm["dias"]) if fm.get("dias") else None,
                                              fm.get("alerta", "1") == "1", fm.get("id")),
               "Regla de variación de compra guardada.", url_for("main.config") + "#variacion")


@bp.route("/configuracion/param/<key>", methods=["POST"])
@perm_required("config.editar")
def param_edit(key):
    p = db().get(Param, key) or abort(404)
    def _do():
        try:
            val = coerce_param(p.tipo, request.form.get("valor"))
        except Exception as e:  # noqa: BLE001
            raise BusinessError(f"Valor inválido para {key} ({p.tipo}): {e}")
        set_param(key, val, g.user, request.form.get("estado") or None)
    return act(_do, f"Parámetro {key} actualizado (nueva versión).", url_for("main.config") + "#params")


@bp.route("/configuracion/param/<key>/historial")
@perm_required("config.ver")
def param_history(key):
    rows = list(db().execute(select(ParamHistory).where(ParamHistory.key == key).order_by(ParamHistory.version.desc())).scalars())
    return render_template("simple_table.html", title=f"Historial del parámetro {key}",
                           headers=["Versión", "Valor", "Estado", "Fecha", "Usuario"],
                           rows=[[r.version, r.valor.get("v"), r.estado, r.ts, r.user_id] for r in rows])


@bp.route("/configuracion/almacen", methods=["POST"])
@perm_required("config.editar")
def warehouse_edit():
    def _do():
        code = request.form["code"].strip()
        w = db().get(Warehouse, code)
        if w is None:
            w = Warehouse(code=code, nombre=code)
            db().add(w)
        antes = {"nombre": w.nombre, "uso": w.uso, "prioridad": w.prioridad, "reservable": w.reservable, "habilitado": w.habilitado}
        w.nombre = request.form.get("nombre", w.nombre)
        w.uso = request.form.get("uso", w.uso)
        w.prioridad = int(request.form.get("prioridad") or 99)
        w.reservable = request.form.get("reservable") == "1"
        if "habilitado" in request.form:
            w.habilitado = request.form.get("habilitado") == "1"
        w.observacion = request.form.get("observacion", w.observacion)
        cap = (request.form.get("capacidad") or "").strip().replace(",", ".")
        if cap != "":  # V134: capacidad instalada del almacén (semáforo de capacidad), desde Configuración
            from ..services import semaforo_lotes as sl
            from ..services.core import param as _param
            db().flush()
            actual = (_param("almacen_capacidad_ton", {}) or {}).get(code) or {}
            try:
                cap_t = float(cap)
            except ValueError:
                raise BusinessError("Capacidad inválida: indique las toneladas (0 = variable).") from None
            if cap_t != actual.get("capacidad") or (request.form.get("tipo_capacidad") or "") != (actual.get("tipo") or ""):
                sl.guardar_capacidad(g.user, code, cap_t, request.form.get("tipo_capacidad", ""), actual.get("observacion", ""))
        audit(g.user, "ALMACEN_EDITADO", "Warehouse", code, {"antes": antes, "despues": {
            "nombre": w.nombre, "uso": w.uso, "prioridad": w.prioridad, "reservable": w.reservable, "habilitado": w.habilitado}})
    return act(_do, "Almacén guardado.", url_for("main.config") + "#almacenes")


@bp.route("/configuracion/plazo", methods=["POST"])
@perm_required("config.editar")
def leadtime_edit():
    def _do():
        lid = request.form.get("id")
        lt = db().get(LeadTime, int(lid)) if lid else None
        if lt is None:
            lt = LeadTime(categoria=request.form["categoria"], dias_min=0, dias_max=0, fuente="Configuración")
            db().add(lt)
        lt.categoria = request.form.get("categoria", lt.categoria)
        lt.dias_min = int(request.form.get("dias_min") or 0)
        lt.dias_max = int(request.form.get("dias_max") or 0)
        lt.mes_desde = int(request.form["mes_desde"]) if request.form.get("mes_desde") else None
        lt.mes_hasta = int(request.form["mes_hasta"]) if request.form.get("mes_hasta") else None
        if lt.dias_min > lt.dias_max:
            raise BusinessError("Plazo mínimo mayor que el máximo.")
        audit(g.user, "PLAZO_EDITADO", "LeadTime", lt.categoria, {"min": lt.dias_min, "max": lt.dias_max,
                                                                  "meses": [lt.mes_desde, lt.mes_hasta]})
    return act(_do, "Plazo guardado.", url_for("main.config") + "#plazos")


@bp.route("/configuracion/linea", methods=["POST"])
@perm_required("config.editar", "produccion.programar")
def line_edit():
    def _do():
        from ..services.core import param
        ln = db().get(ProductionLine, request.form["code"]) or abort(404)
        cap = f_float("capacidad_kg_dia")
        grupos = [dict(x) for x in (param("capacidad_lineas", []) or [])]
        for gr in grupos:  # la capacidad de un grupo de líneas se edita en el grupo (parámetro capacidad_lineas)
            if ln.code in (gr.get("lineas") or []) and cap is not None and cap != gr.get("kg_dia"):
                gr["kg_dia"] = cap
                set_param("capacidad_lineas", grupos, g.user)
                break
        ln.capacidad_kg_dia = cap if len(next((gr["lineas"] for gr in grupos if ln.code in (gr.get("lineas") or [])), [ln.code])) == 1 else None
        ln.activa = request.form.get("activa") == "1"
        audit(g.user, "LINEA_EDITADA", "ProductionLine", ln.code, {"capacidad": ln.capacidad_kg_dia, "activa": ln.activa})
    return act(_do, "Línea guardada.", request.referrer or url_for("main.config"))


@bp.route("/configuracion/fase", methods=["POST"])
@perm_required("config.editar", "importaciones.gestionar")
def phase_edit():
    def _do():
        pid = request.form.get("id")
        ph = db().get(ImportPhaseTemplate, int(pid)) if pid else None
        if request.form.get("eliminar") == "1" and ph is not None:
            db().delete(ph)
            audit(g.user, "FASE_PLANTILLA_ELIMINADA", "ImportPhaseTemplate", pid)
            return
        if ph is None:
            ph = ImportPhaseTemplate(orden=0, nombre="")
            db().add(ph)
        ph.orden = int(request.form.get("orden") or 0)
        ph.nombre = request.form.get("nombre", "").strip()
        ph.dias_desde_inicio = int(request.form.get("dias_desde_inicio") or 0)
        ph.recordatorio_dias = int(request.form.get("recordatorio_dias") or 0)
        ph.responsable_rol = request.form.get("responsable_rol") or "IMPORTACIONES"
        ph.estado_def = request.form.get("estado_def") or "PROPUESTO"
        if not ph.nombre:
            raise BusinessError("Nombre de fase obligatorio.")
        audit(g.user, "FASE_PLANTILLA_EDITADA", "ImportPhaseTemplate", ph.nombre)
    return act(_do, "Fase guardada.", url_for("main.config") + "#fases")


@bp.route("/configuracion/productos")
@perm_required("config.ver")
def products():
    q = (request.args.get("q") or "").strip().upper()
    stmt = select(Product).order_by(Product.code)
    if q:
        stmt = stmt.where((Product.code.like(f"%{q}%")) | (Product.descripcion.like(f"%{q}%")))
    rows = list(db().execute(stmt.limit(300)).scalars())
    from ..catalogs import PCC1_HUMEDAD
    cats = [lt.categoria for lt in db().execute(select(LeadTime)).scalars()]
    return render_template("products.html", rows=paginate(rows), q=q, cats=sorted(set(cats)), pcc1=PCC1_HUMEDAD)


@bp.route("/configuracion/productos/<code>", methods=["POST"])
@perm_required("config.editar")
def product_edit(code):
    p = db().get(Product, code) or abort(404)
    def _do():
        antes = {k: getattr(p, k) for k in ("peso_kg", "tipo", "um", "categoria_reposicion", "stock_minimo", "periodo_analisis_dias",
                                            "margen_seguridad_dias", "merma_pct", "tiempo_max_almacen_dias", "grupo_humedad",
                                            "producto_base", "calidad", "marca", "presentacion", "costo_max_compra")}
        for k in ("tipo", "um", "categoria_reposicion", "grupo_humedad", "producto_base", "calidad", "marca", "presentacion",
                  "proveedor_habitual"):
            if k in request.form:
                setattr(p, k, request.form.get(k, "").strip())
        for k in ("peso_kg", "stock_minimo", "merma_pct", "costo_max_compra", "unidades_por_bulto"):
            if k in request.form:
                setattr(p, k, f_float(k))
        for k in ("periodo_analisis_dias", "margen_seguridad_dias", "tiempo_max_almacen_dias"):
            if k in request.form:
                v = request.form.get(k, "").strip()
                setattr(p, k, int(v) if v else None)
        audit(g.user, "PRODUCTO_EDITADO", "Product", code, {"antes": antes})
    return act(_do, f"Producto {code} actualizado.", url_for("main.products", q=request.form.get("q", "")))


@bp.route("/configuracion/clientes", methods=["GET", "POST"])
@perm_required("config.ver", "ov.crear")
def customers():
    if request.method == "POST":
        if "config.editar" not in g.perms and "ov.crear" not in g.perms:
            abort(403)
        def _do():
            cid = request.form.get("id")
            c = db().get(Customer, int(cid)) if cid else None
            if c is None:
                ruc = request.form.get("ruc", "").strip()
                if not ruc:
                    raise BusinessError("RUC obligatorio.")
                if db().execute(select(Customer).where(Customer.ruc == ruc)).scalars().first():
                    raise BusinessError("El RUC ya existe.")
                c = Customer(ruc=ruc, nombre="")
                db().add(c)
            for k in ("nombre", "grupo", "direccion", "distrito", "provincia", "horario_recepcion"):
                if k in request.form:
                    setattr(c, k, request.form.get(k, "").strip())
            if "canal_precio" in request.form and request.form.get("canal_precio", "") != (c.canal_precio or ""):
                if "clientes.canal" not in g.perms:
                    raise BusinessError("El canal de precios del cliente lo asigna el Jefe Comercial o Sistemas.")
                audit(g.user, "CLIENTE_CANAL", "Customer", c.ruc, {"antes": c.canal_precio, "despues": request.form["canal_precio"]})
                c.canal_precio = request.form["canal_precio"].strip()
            c.requiere_cita = request.form.get("requiere_cita") == "1"
            v = request.form.get("vida_util_min_dias", "").strip()
            c.vida_util_min_dias = int(v) if v else None
            if not c.nombre:
                raise BusinessError("Nombre obligatorio.")
            audit(g.user, "CLIENTE_GUARDADO", "Customer", c.ruc)
        return act(_do, "Cliente guardado.", url_for("main.customers"))
    rows = list(db().execute(select(Customer).order_by(Customer.nombre)).scalars())
    from ..services import prices as psvc
    from ..services.core import param
    canales = sorted(set(psvc.canales()) | set(param("lista_granel_canales", []) or []))
    from ..services.customers import customer_groups
    return render_template("customers.html", rows=paginate(rows), canales=canales, canal_de=psvc.channel_of, grupos=customer_groups())


@bp.route("/configuracion/guia", methods=["POST"])
@perm_required("config.editar")
def guide_data():
    """Datos de la guía de remisión (correo, web y dirección de partida por almacén), modificables (16-oct)."""
    from ..services.core import param
    f = request.form

    def _do():
        set_param("empresa_correo_documentos", f.get("correo", "").strip(), g.user)
        set_param("empresa_web", f.get("web", "").strip(), g.user)
        dirs = dict(param("direccion_partida_por_almacen", {}) or {})
        for k, v in f.items():
            if k.startswith("partida_"):
                code = k[len("partida_"):]
                if v.strip():
                    dirs[code] = v.strip()
                else:
                    dirs.pop(code, None)
        set_param("direccion_partida_por_almacen", dirs, g.user)
    return act(_do, "Datos de la guía de remisión guardados.", url_for("main.config") + "#guia")


@bp.route("/configuracion/feriados", methods=["GET", "POST"])
@perm_required("config.editar", "produccion.programar")
def holidays():
    """Feriados: carga anual (Excel o PDF) o uno por uno; cada feriado puede marcarse «se trabaja» (16-oct)."""
    from ..services import calendar as cal
    if request.method == "POST":
        f = request.form
        acc = f.get("accion")
        volver = url_for("main.holidays")
        if acc == "trabaja":
            return act(lambda: cal.set_worked(g.user, f.get("fecha", ""), f.get("se_trabaja") == "1"),
                       "Feriado actualizado.", volver)
        if acc == "quitar":
            return act(lambda: cal.remove_holiday(g.user, f.get("fecha", "")), "Feriado quitado.", volver)
        if acc == "archivo":
            def _imp():
                import os
                import tempfile
                fa = request.files.get("archivo")
                if fa is None or not fa.filename:
                    raise BusinessError("Seleccione el archivo de feriados (Excel o PDF).")
                suf = ".pdf" if fa.filename.lower().endswith(".pdf") else ".xlsx"
                with tempfile.NamedTemporaryFile(suffix=suf, delete=False) as tmp:
                    fa.save(tmp.name)
                try:
                    n, errores, anios = cal.import_holidays(g.user, tmp.name, fa.filename)
                finally:
                    os.unlink(tmp.name)
                for e in errores[:20]:
                    flash(e, "error")
                return n, anios
            return act(_imp, lambda r: f"{r[0]} feriado(s) cargados para {', '.join(r[1])} (reemplazan los de ese año).", volver)
        return act(lambda: cal.add_holiday(g.user, f_date("fecha", True), f.get("nombre", ""), f.get("se_trabaja") == "1"),
                   "Feriado registrado.", volver)
    anio = request.args.get("anio", type=int) or date.today().year
    todos = cal.holidays()
    anios = sorted({int(k[:4]) for k in todos} | {date.today().year})
    return render_template("holidays.html", filas=[v for k, v in todos.items() if k.startswith(str(anio))], anio=anio,
                           anios=anios, dias=["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"])


@bp.route("/configuracion/canales", methods=["GET", "POST"])
@perm_required("canales.gestionar")
def channels():
    """Canales de precios y grupos de cliente (obs. demo v0.7): los agregan el Coordinador de Ventas, el Jefe de Ventas
    y Sistemas cuando es necesario."""
    from ..services import customers as csvc
    from ..services import prices as psvc
    from ..services.core import param
    if request.method == "POST":
        f = request.form
        if f.get("accion") == "grupo":
            return act(lambda: csvc.add_group(g.user, f.get("nombre", ""), f.get("canal", "")),
                       lambda n: f"Grupo {n} agregado.", url_for("main.channels"))
        volver = f.get("volver", "")
        volver = volver if volver.startswith("/") and not volver.startswith("//") else url_for("main.channels")
        return act(lambda: csvc.add_channel(g.user, f.get("nombre", "")), lambda n: f"Canal {n} agregado.", volver)
    mapa = param("canal_precio_por_grupo", {}) or {}
    return render_template("channels.html", canales=psvc.canales(), adicionales=param("canales_adicionales", []) or [],
                           grupos=csvc.customer_groups(), mapa=mapa)


# ------------------------------- usuarios ----------------------------------
@bp.route("/usuarios", methods=["GET", "POST"])
@perm_required("usuarios.administrar")
def users():
    s = db()
    if request.method == "POST" and request.form.get("accion") == "perfil_adicional":
        # V67: usuario «dual» (p. ej. montacarguista que también hace de chofer): perfiles adicionales por usuario
        def _dual():
            from ..services.core import param as _pp, set_param as _sp
            u = s.get(User, int(request.form.get("user_id") or 0))
            if u is None:
                raise BusinessError("Usuario no válido.")
            roles = [r for r in request.form.getlist("roles") if r and s.get(Role, r) is not None and r != u.role_code]
            cfg = dict(_pp("produccion_alcance_usuarios", {}) or {})
            d = dict(cfg.get(u.username) or {})
            antes = d.get("permisos_de")
            if roles:
                d["permisos_de"] = roles
            else:
                d.pop("permisos_de", None)
            cfg[u.username] = d
            _sp("produccion_alcance_usuarios", cfg)
            audit(g.user, "USUARIO_PERFIL_ADICIONAL", "User", u.username, {"antes": antes, "despues": roles})
        return act(_dual, "Perfiles adicionales guardados.", url_for("main.users"))
    if request.method == "POST" and request.form.get("accion") == "excel":
        def _xls():
            import os
            from flask import current_app
            from ..services.users_import import import_users
            arch = request.files.get("archivo")
            if not arch or not arch.filename.lower().endswith((".xlsx", ".xlsm")):
                raise BusinessError("Suba el Excel (.xlsx) de usuarios.")
            up = current_app.config["UPLOAD_DIR"]
            os.makedirs(up, exist_ok=True)
            path = os.path.join(up, f"usuarios_{os.urandom(4).hex()}.xlsx")
            arch.save(path)
            try:
                return import_users(g.user, path)
            finally:
                os.remove(path)  # contiene datos personales: no se conserva
        return act(_xls, lambda r: f"Usuarios: {len(r['creados'])} creados, {len(r['actualizados'])} actualizados."
                   + (f" Sin perfil válido (no se cargaron): {'; '.join(r['sin_rol'][:8])}." if r["sin_rol"] else "")
                   + (f" Errores: {'; '.join(r['errores'][:8])}." if r["errores"] else ""), url_for("main.users"))
    if request.method == "POST":
        def _do():
            uid = request.form.get("id")
            if uid:
                u = s.get(User, int(uid))
                if request.form.get("accion") == "desbloquear":  # solo desbloquea; no toca el resto de la ficha
                    u.bloqueado_hasta, u.intentos_fallidos = None, 0
                    audit(g.user, "USUARIO_DESBLOQUEADO", "User", u.username)
                    return
                antes = {"rol": u.role_code, "activo": u.activo, "nombre": u.nombre, "almacen": u.almacen}
                if s.get(Role, request.form.get("role_code", u.role_code)) is None:
                    raise BusinessError("Perfil inexistente.")
                u.role_code = request.form.get("role_code", u.role_code)
                u.nombre = (request.form.get("nombre") or u.nombre).strip()
                u.almacen = request.form.get("almacen", u.almacen) or ""
                u.activo = request.form.get("activo") == "1"
                u.email = request.form.get("email", u.email)
                if request.form.get("password"):
                    check_new_password(u, request.form["password"])
                    u.password_hash = generate_password_hash(request.form["password"])
                    u.debe_cambiar_clave = True  # la clave asignada por Sistemas se cambia en el primer ingreso
                    u.bloqueado_hasta, u.intentos_fallidos = None, 0
                audit(g.user, "USUARIO_EDITADO", "User", u.username, {"antes": antes, "rol": u.role_code, "activo": u.activo})
            else:
                from ..seed import create_user
                pwd = request.form.get("password") or ""
                un = request.form.get("username", "").strip().lower()
                check_new_password(None, pwd)
                if not un or s.execute(select(User).where(User.username == un)).first():
                    raise BusinessError("Usuario vacío o existente.")
                if s.get(Role, request.form.get("role_code", "")) is None:
                    raise BusinessError("Elija el perfil del usuario.")
                u = create_user(un, (request.form.get("nombre") or un).strip(), request.form["role_code"], pwd,
                                request.form.get("email") or None)
                u.almacen = request.form.get("almacen", "")
                u.debe_cambiar_clave = True
                audit(g.user, "USUARIO_CREADO", "User", un, {"rol": u.role_code})
        return act(_do, "Usuario guardado.", url_for("main.users"))
    roles = list(s.execute(select(Role).order_by(Role.area, Role.nombre)).scalars())
    from ..services.core import param
    from ..models import Warehouse
    _alc = param("produccion_alcance_usuarios", {}) or {}
    duales = {u: (v.get("permisos_de") if isinstance(v.get("permisos_de"), list) else [v.get("permisos_de")])
              for u, v in _alc.items() if isinstance(v, dict) and v.get("permisos_de")}
    return render_template("users.html", duales=duales, users=list(s.execute(select(User).order_by(User.role_code, User.username)).scalars()), roles=roles,
                           almacenes=list(s.execute(select(Warehouse).order_by(Warehouse.code)).scalars()),
                           now_=datetime.now(), minimo=int(param("clave_longitud_minima", 8) or 8))


@bp.route("/usuarios/permisos")
@perm_required("usuarios.administrar")
def permissions():
    """Permisos por rol con una vista amigable (observaciones al demo v0.5): por rol con interruptores agrupados por
    módulo, o matriz compacta filtrable por área."""
    s = db()
    roles = list(s.execute(select(Role).order_by(Role.area, Role.nombre)).scalars())
    perms = list(s.execute(select(Permission).order_by(Permission.modulo, Permission.code)).scalars())
    matrix = {}
    for rp in s.execute(select(RolePermission)).scalars():
        matrix[(rp.role_code, rp.perm_code)] = rp
    rol = request.args.get("rol") or (roles[0].code if roles else "")
    modulos = {}
    for p in perms:
        modulos.setdefault(p.modulo, []).append(p)
    conteo = {r.code: sum(1 for (rc, _pc) in matrix if rc == r.code) for r in roles}
    areas = sorted({r.area for r in roles})
    return render_template("permissions.html", roles=roles, perms=perms, matrix=matrix, rol=rol, modulos=modulos,
                           conteo=conteo, areas=areas, vista=request.args.get("vista", "rol"),
                           area=request.args.get("area", ""))


@bp.route("/usuarios/permiso", methods=["POST"])
@perm_required("usuarios.administrar")
def perm_toggle():
    def _do():
        role, perm = request.form["role_code"], request.form["perm_code"]
        rp = db().execute(select(RolePermission).where(RolePermission.role_code == role,
                                                       RolePermission.perm_code == perm)).scalars().first()
        if rp:
            db().delete(rp)
            audit(g.user, "PERMISO_RETIRADO", "RolePermission", f"{role}:{perm}", {"origen": rp.origen})
        else:
            db().add(RolePermission(role_code=role, perm_code=perm, origen="PROPUESTO",
                                    fuente=f"Asignado por {g.user.nombre} (configuración)"))
            audit(g.user, "PERMISO_OTORGADO", "RolePermission", f"{role}:{perm}")
    volver = request.form.get("volver") or ""
    return act(_do, "Permisos actualizados.", volver if volver.startswith("/usuarios/permisos") else url_for("main.permissions"))


# ------------------------------- auditoría ---------------------------------
@bp.route("/auditoria", endpoint="audit")
@perm_required("auditoria.ver")
def audit_view():
    q = select(AuditLog).order_by(AuditLog.id.desc())
    ent = request.args.get("entidad")
    acc = request.args.get("accion")
    if ent:
        q = q.where(AuditLog.entidad == ent)
    if acc:
        q = q.where(AuditLog.accion.like(f"%{acc.upper()}%"))
    uid = request.args.get("user_id")
    if uid and uid.isdigit():
        q = q.where(AuditLog.user_id == int(uid))
    eid = (request.args.get("entidad_id") or "").strip()
    if eid:
        q = q.where(AuditLog.entidad_id == eid)
    d1, d2 = request.args.get("desde"), request.args.get("hasta")
    if d1:
        q = q.where(AuditLog.ts >= datetime.combine(date.fromisoformat(d1), datetime.min.time()))
    if d2:
        q = q.where(AuditLog.ts <= datetime.combine(date.fromisoformat(d2), datetime.max.time()))
    rows = list(db().execute(q.limit(1000)).scalars())
    usuarios = list(db().execute(select(User).order_by(User.nombre)).scalars())
    entidades = sorted({e for e in db().execute(select(AuditLog.entidad).distinct()).scalars() if e})
    return render_template("audit.html", rows=paginate(rows), ent=ent or "", acc=acc or "", usuarios=usuarios, entidades=entidades,
                           f=request.args)


@bp.route("/auditoria/reportes", methods=["GET", "POST"])
@perm_required("auditoria.reportes", "auditoria.ver")
def report_codes():
    """V85: auditoría de reportes: buscar un código y comprobar si un archivo es el mismo que se entregó."""
    from ..models import ReportIssue
    from ..services import codigo_reporte as cr
    codigo = (request.values.get("codigo") or "").strip().upper()
    ri = cr.buscar(codigo) if codigo else None
    verif = None
    if request.method == "POST" and ri is not None and request.files.get("archivo"):
        verif = cr.verificar_archivo(ri, request.files["archivo"].read())
    q = select(ReportIssue).order_by(ReportIssue.id.desc())
    uid = request.args.get("user_id")
    if uid and uid.isdigit():
        q = q.where(ReportIssue.user_id == int(uid))
    filas = paginate(list(db().execute(q.limit(1000)).scalars()))
    usuarios = list(db().execute(select(User).order_by(User.nombre)).scalars())
    return render_template("v85_auditoria_reportes.html", codigo=codigo, ri=ri, verif=verif, filas=filas,
                           usuarios=usuarios, f=request.args)


@bp.route("/sistemas/respaldos", methods=["GET", "POST"])
@perm_required("usuarios.administrar")
def backups():
    """V86: respaldo mensual (activar/desactivar, día del mes) y respaldo a mano con descarga (solo Sistemas)."""
    from ..services import respaldo
    from ..services.core import param
    if request.method == "POST":
        f = request.form
        if f.get("accion") == "config":
            def _cfg():
                dia = int(f.get("dia") or 1)
                if not 1 <= dia <= 28:
                    raise BusinessError("El día debe estar entre 1 y 28.")
                set_param("respaldo_mensual_activo", f.get("activo") == "1", g.user)
                set_param("respaldo_mensual_dia", dia, g.user)
                audit(g.user, "RESPALDO_CONFIG", "Respaldo", "", {"activo": f.get("activo") == "1", "dia": dia})
            return act(_cfg, "Configuración del respaldo mensual guardada.", url_for("main.backups"))
        if f.get("accion") == "generar":
            return act(lambda: respaldo.generar(g.user, "manual"),
                       lambda i: f"Respaldo generado: {i['archivo']} ({i['filas']} filas de {i['tablas']} tablas).",
                       url_for("main.backups"))
        abort(400)
    if request.args.get("descargar"):
        try:
            p = respaldo.ruta_segura(request.args["descargar"])
        except BusinessError as e:
            flash(str(e), "error")
            return redirect(url_for("main.backups"))
        audit(g.user, "RESPALDO_DESCARGADO", "Respaldo", request.args["descargar"], {})
        db().commit()
        return send_file(p, as_attachment=True, download_name=os.path.basename(p))
    return render_template("v86_respaldos.html", activo=bool(param("respaldo_mensual_activo", False)),
                           dia=int(param("respaldo_mensual_dia", 1) or 1), guardar=param("respaldo_meses_guardados", 6),
                           ultimo=param("respaldo_ultimo", {}) or {}, archivos=respaldo.listar())


@bp.route("/sistemas/inicio-marcha-blanca", methods=["GET", "POST"])
@perm_required("usuarios.administrar")
def pilot_cleanup():
    """V92: eliminar los registros de prueba (tickets, observaciones, movimientos del montacarguista) anteriores al
    inicio de la marcha blanca, con respaldo previo y confirmación escrita (solo Sistemas)."""
    from datetime import date as _date
    from ..services import inicio_marcha_blanca as imb
    try:
        corte = _date.fromisoformat(request.values.get("corte") or "") if request.values.get("corte") else imb.INICIO
    except ValueError:
        corte = imb.INICIO
    if request.method == "POST":
        f = request.form
        return act(lambda: imb.limpiar(g.user, f.getlist("categoria"), corte, f.get("confirmacion", "")),
                   lambda r: "Registros de prueba eliminados (se generó un respaldo antes): "
                             + "; ".join(f"{imb.CATEGORIAS[k][0]}: {n}" for k, n in r.items()) + ".",
                   url_for("main.pilot_cleanup", corte=corte.isoformat()))
    return render_template("v92_inicio_marcha_blanca.html", filas=imb.resumen(corte), corte=corte)


@bp.route("/sistemas/monitoreo-sap")
@perm_required("sap.monitoreo", "auditoria.ver")
def sap_monitor():
    """V85: qué se trae de SAP (y cuándo) y qué quedó sin enviar a SAP o con error."""
    from ..services import sap_monitor as sm
    return render_template("v85_monitoreo_sap.html", d=sm.panel())


# ------------------------------- exportación -------------------------------
EXPORTS = {
    "ov": ("ov.ver", "Órdenes de venta"), "stock": ("stock.ver", "Stock por lote"), "alertas": ("alertas.ver", "Alertas"),
    "auditoria": ("auditoria.ver", "Auditoría"), "compras": ("compras.ver", "Compras"),
    "produccion": ("produccion.ver", "Producción"), "incidencias": ("distribucion.ver", "Incidencias"),
    "rutas": ("distribucion.ver", "Rutas"), "calidad": ("calidad.ver", "Registros de calidad"),
    "liquidaciones": ("produccion.ver", "Liquidaciones"),
}


@bp.route("/exportar/<entidad>.xlsx")
@login_required
def export(entidad):
    import openpyxl
    from .exports import build_rows
    if entidad not in EXPORTS:
        abort(404)
    perm, nombre = EXPORTS[entidad]
    if perm not in g.perms or "export.datos" not in g.perms:
        abort(403)
    headers, rows = build_rows(entidad, g.user)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = nombre[:30]
    ws.append(headers)
    for r in rows:
        ws.append([v if not isinstance(v, (list, dict)) else str(v) for v in r])
    bio = io.BytesIO()
    wb.save(bio)
    bio.seek(0)
    audit(g.user, "EXPORTACION", entidad, "", {"filas": len(rows)})
    db().commit()
    return send_file(bio, as_attachment=True, download_name=f"{entidad}_{date.today():%Y%m%d}.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@bp.route("/evidencias/<path:name>")
@login_required
def evidence(name):
    from flask import current_app
    carpeta, base = current_app.config["UPLOAD_DIR"], os.path.basename(name)
    if base.lower().endswith((".heic", ".heif")):  # V145: foto de iPhone: se entrega en JPEG para que se vea
        from ..services.fotos_heic import jpeg_de
        jpg = jpeg_de(carpeta, base)
        if jpg:
            return send_from_directory(carpeta, jpg, mimetype="image/jpeg")
    return send_from_directory(carpeta, base)


# ------------------------------- V27: días no laborables por área ----------------------------------------------
@bp.route("/dias-no-laborables", methods=["GET", "POST"])
@perm_required("dias.no_laborables")
def days_off():
    from ..models import AreaDayOff
    from ..services import dias_no_laborables as dnl
    from .common import f_date
    back = url_for("main.days_off")
    if request.method == "POST":
        f = request.form
        acc = f.get("accion")
        if acc == "registrar":
            areas = f.getlist("area")  # V33: una, varias o «Todas las áreas» (*)
            return act(lambda: dnl.registrar_varios(g.user, areas, f_date("fecha"), f.get("motivo", "")),
                       lambda ds: f"{', '.join(d.area for d in ds)}: el {ds[0].fecha:%d/%m/%Y} queda como día no laborable. "
                       "Se avisó a todas las áreas.", back)
        d = db().get(AreaDayOff, int(f.get("id") or 0)) or abort(404)
        if acc == "replanificar":
            return act(lambda: dnl.replanificar(g.user, d, f_date("destino"), f.getlist("item") or None),
                       lambda r: f"{r['movidos']} programación(es) pasaron al {r['destino']:%d/%m/%Y}."
                       + (f" OV en riesgo de fecha: {', '.join(r['riesgo'])} (se avisó a Comercial)." if r["riesgo"] else ""), back)
        if acc == "anular":
            return act(lambda: dnl.anular(g.user, d), "Día no laborable anulado.", back)
        abort(400)
    dias = [d for d in dnl.proximos() if d.area in dnl.areas_de(g.user)]
    return render_template("dias_no_laborables.html", areas=dnl.areas_de(g.user), dias=dias,
                           afectados={d.id: dnl.afectados(d.area, d.fecha) for d in dias},
                           siguiente={d.id: dnl.siguiente_habil(d.area, d.fecha) for d in dias})


@bp.route("/api/productos/sugerencias")
@login_required
def product_suggestions():
    """V130: productos (mercadería) que coinciden con lo escrito, por código o descripción y con varias palabras en
    cualquier orden, para el listado bajo los campos de producto (data-sug="productos")."""
    import unicodedata
    from flask import jsonify

    def _n(t):
        return unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()
    pal = [p for p in _n(request.args.get("q", "")).split() if p]
    out = []
    for p in db().execute(select(Product).order_by(Product.code)).scalars():
        k = _n(f"{p.code} {p.descripcion}")
        if all(x in k for x in pal):
            out.append({"v": p.code, "l": p.descripcion or ""})
            if len(out) >= 60:
                break
    return jsonify(out)


XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _cr_otro_formato(resp):
    """V146: convierte la respuesta al otro formato cuando se pide con ?pdf=1 o ?xls=1 (solo GET y respuestas 200)."""
    import re as _re
    a = request.args
    quiere = "pdf" if a.get("pdf") == "1" else ("xlsx" if a.get("xls") == "1" else "")
    if not quiere or request.method != "GET" or resp.status_code != 200:
        return resp
    from flask import current_app
    from ..services import pdfreport
    m = _re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', resp.headers.get("Content-Disposition") or "")
    nombre = os.path.splitext(m.group(1))[0] if m else ""
    resp.direct_passthrough = False
    try:
        if resp.mimetype == "text/html":
            html = resp.get_data(as_text=True)
            h1 = _re.search(r"<h1[^>]*>(.*?)</h1>", html, _re.S)
            titulo = _re.sub(r"<[^>]+>|\s+", " ", h1.group(1)).strip() if h1 else "Informe"
            nombre = nombre or _re.sub(r"[^A-Za-z0-9]+", "_", titulo.encode("ascii", "ignore").decode())[:60].strip("_") or "informe"
            datos = pdfreport.html_to_pdf(html, titulo) if quiere == "pdf" else pdfreport.html_to_xlsx(html, titulo)
        elif resp.mimetype == XLSX_MIME and quiere == "pdf":
            titulo = (nombre or "Reporte").replace("_", " ").strip()
            datos = pdfreport.xlsx_to_pdf(resp.get_data(), titulo)
        else:
            return resp  # ya está en el formato pedido (o no se puede convertir)
    except Exception:  # noqa: BLE001 - si no se puede convertir, se entrega lo que había
        current_app.logger.exception("V146: no se pudo convertir a %s", quiere)
        return resp
    from flask import Response
    from datetime import date as _date
    ext = "pdf" if quiere == "pdf" else "xlsx"
    nuevo = Response(datos, mimetype="application/pdf" if quiere == "pdf" else XLSX_MIME)
    nuevo.headers["Content-Disposition"] = f'attachment; filename="{nombre or "reporte"}_{_date.today():%Y%m%d}.{ext}"'
    for k, v in resp.headers.items():
        if k.lower() == "set-cookie":
            nuevo.headers.add(k, v)
    return nuevo
