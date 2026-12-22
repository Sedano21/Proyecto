"""Utilidades comunes de las vistas: sesión, permisos, CSRF, ejecución de acciones con commit/rollback."""
import secrets
from datetime import date, datetime
from functools import wraps

from sqlalchemy.exc import SQLAlchemyError

from flask import abort, flash, g, redirect, render_template, request, session, url_for

from ..db import db
from ..models import User
from ..services.core import BusinessError, has_perm, user_perms


def current_user():
    uid = session.get("uid")
    if not uid:
        return None
    u = db().get(User, uid)
    if u is None or not u.activo:
        return None
    return u


def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if g.user is None:
            return redirect(url_for("main.login", next=request.path))
        return fn(*a, **kw)
    return wrapper


def perm_required(*perms):
    """Requiere AL MENOS uno de los permisos indicados."""
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            if g.user is None:
                return redirect(url_for("main.login", next=request.path))
            if not any(p in g.perms for p in perms):
                # obs. demo v0.7: Gerencia General y de Operaciones visualizan todas las pantallas (solo consulta)
                if not ("vista.total" in g.perms and request.method in ("GET", "HEAD")):
                    abort(403)
            return fn(*a, **kw)
        wrapper._perms = perms  # V85: para saber qué pantallas puede abrir cada usuario (p. ej. «Mis actividades»)
        return wrapper
    return deco


def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]


def check_csrf():
    if request.method == "POST":
        tok = request.form.get("_csrf") or request.headers.get("X-CSRF")
        if not tok or tok != session.get("_csrf"):
            abort(400, "Token CSRF inválido. Recargue la página.")


def _con_reintento(fn, intentos=3):
    """V285: «sale el fallo (StaleDataError … stock_lots) y al volver a enviarlo se guarda normal»: dos personas o la
    actualización con SAP tocaron el mismo lote a la vez y la base rechazó todo (nada se guardó). Se vuelve a intentar
    solo, con los datos ya actualizados, antes de mostrar el fallo."""
    import time
    from sqlalchemy.exc import OperationalError
    from sqlalchemy.orm.exc import StaleDataError
    for i in range(intentos):
        try:
            result = fn()
            db().commit()
            return result
        except (StaleDataError, OperationalError) as e:
            if isinstance(e, OperationalError) and not any(k in str(e).lower() for k in ("deadlock", "could not serialize",
                                                                                        "database is locked")):
                raise
            db().rollback()
            db().expire_all()
            if i == intentos - 1:
                raise
            time.sleep(0.25 * (i + 1))


def act(fn, ok_msg, redirect_to, redirect_fn=None):
    """Ejecuta una acción de negocio con commit; ante BusinessError hace rollback y muestra el mensaje.
    redirect_fn(resultado) permite redirigir al objeto creado cuando la acción tiene éxito."""
    try:
        result = _con_reintento(fn)
        if g.get("user") is not None:  # V287: su número de alertas se actualiza al instante tras su acción
            from ..services.alerts import olvidar_usuario
            olvidar_usuario(g.user.id)
        if ok_msg:
            _m = ok_msg if not callable(ok_msg) else ok_msg(result)
            if _m:  # V336: un mensaje vacío (la acción ya avisó, p. ej. un rechazo de SAP en rojo) no se muestra
                flash(_m, "ok")
        if redirect_fn:
            return redirect(redirect_fn(result))
    except BusinessError as e:
        db().rollback()
        flash(str(e), "error")
    except (ValueError, TypeError) as e:
        db().rollback()
        flash(f"Dato inválido: {e}", "error")
    except SQLAlchemyError as e:  # V16: un dato que la base no acepta (texto muy largo, duplicado) no es un error 500
        db().rollback()
        from ..services import errores
        codigo, resumen = errores.registrar(e)
        flash(f"{codigo}|No se pudo guardar: la base de datos rechazó un dato ({resumen}). Nada se guardó.", "fallo")
    except Exception as e:  # noqa: BLE001  V19: todo fallo inesperado se muestra con su código en una ventana
        from flask import current_app
        if current_app.config.get("TESTING") and not current_app.config.get("CAPTURAR_FALLOS"):
            raise  # en las pruebas los errores de programación no se ocultan
        db().rollback()
        from ..services import errores
        codigo, resumen = errores.registrar(e)
        flash(f"{codigo}|Ocurrió un error inesperado y no se guardó la acción ({resumen}).", "fallo")
    return redirect(redirect_to)


def f_date(name, required=False):
    raw = (request.form.get(name) or request.args.get(name) or "").strip()
    if not raw:
        if required:
            raise BusinessError(f"La fecha '{name}' es obligatoria.")
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise BusinessError(f"Fecha inválida: {raw}")


def f_float(name, required=False, default=None):
    raw = (request.form.get(name) or "").strip().replace(",", ".")
    if raw == "":
        if required:
            raise BusinessError(f"El valor '{name}' es obligatorio.")
        return default
    try:
        return float(raw)
    except ValueError:
        raise BusinessError(f"Número inválido en '{name}': {raw}")


def f_bool(name):
    return request.form.get(name) in ("1", "on", "true", "si", "sí")


def fmt_date(d):
    if d is None or d == "":
        return ""
    if isinstance(d, str):
        try:
            d = date.fromisoformat(d[:10])
        except ValueError:
            return d
    if isinstance(d, datetime):
        return d.strftime("%d/%m/%Y %H:%M")
    return d.strftime("%d/%m/%Y")


def fmt_num(x, dec=2):
    if x is None or x == "":
        return ""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return x
    if abs(x - round(x)) < 1e-9:
        return f"{int(round(x)):,}".replace(",", " ")
    return f"{x:,.{dec}f}".replace(",", " ")


_LIBRES = {"static", "main.login", "main.logout", "main.change_password", "main.privacy_notice", "main.alerts_status",
           "main.service_worker", "main.manifest",
           "main.evidence"}


def access_gate(user):
    """Pantalla obligatoria antes de usar el sistema: aviso de datos (Ley 29733) o cambio de contraseña."""
    from datetime import timedelta
    from ..services.core import param
    version = param("aviso_datos_version", "") or ""
    if version and (user.aviso_aceptado or {}).get("version") != version:
        return "main.privacy_notice"
    if user.debe_cambiar_clave:
        return "main.change_password"
    dias = int(param("clave_dias_vigencia", 0) or 0)
    if dias and (user.clave_ts is None or datetime.now() - user.clave_ts > timedelta(days=dias)):
        return "main.change_password"
    return None


def _sap_estado():
    """V15: estado de la conexión con SAP para el aviso superior (solo si está caída)."""
    try:
        from ..services.sap_sl import connection_state
        e = connection_state()
        return e if e.get("ok") is False else None
    except Exception:  # noqa: BLE001
        return None


def install(app):
    from ..services import rendimiento  # V267: cuántas consultas a la base hace cada página
    rendimiento.contar_consultas()

    @app.before_request
    def _load_user():
        import time as _t
        g._t0 = _t.perf_counter()
        g.user = current_user()
        # V20: límite de peticiones contra abusos (scripts, recargas sin parar); en pruebas se desactiva
        if not app.config.get("TESTING") or app.config.get("LIMITES_EN_PRUEBAS"):
            from ..services import limites
            motivo = limites.revisar(request, g.user)
            if motivo:
                r = app.make_response((render_template("error.html", code=429, msg=motivo), 429))
                r.headers["Retry-After"] = "30"
                return r
        g.perms = user_perms(g.user) if g.user else set()
        check_csrf()
        # marcha blanca: aviso de datos personales y responsabilidad (primer ingreso o nueva versión) y contraseña al día
        if g.user is not None and request.endpoint not in _LIBRES:
            destino = access_gate(g.user)
            if destino:
                return redirect(url_for(destino, next=request.full_path if request.method == "GET" else None))

    @app.template_filter("lote")
    def _lote(valor):
        """V20: lote base con su variante (los puntos de SAP) a la vista; el lote exacto de SAP queda en el título."""
        from markupsafe import Markup, escape
        from ..services import lotes
        v = lotes.variante(valor)
        if not v:
            return escape(valor or "")
        return Markup(f'<span class="lote-v" title="En SAP: {escape(valor)} ({v + 1}.ª producción de este lote)">'
                      f'{escape(lotes.base(valor))}<sup>{v + 1}.ª</sup></span>')

    @app.after_request
    def _tiempo(resp):
        """V20: tiempo de respuesta en la cabecera Server-Timing y registro de las páginas lentas (> LENTA_SEG, 2 s por
        defecto) en el registro del servidor, para encontrarlas y mejorarlas."""
        import logging
        import os as _os
        import time as _t
        t0 = g.get("_t0")
        if t0 is not None:
            dt = _t.perf_counter() - t0
            resp.headers["Server-Timing"] = f"app;dur={dt * 1000:.0f}"
            try:
                lenta = float(_os.environ.get("LENTA_SEG") or 2)
            except ValueError:
                lenta = 2
            if dt > lenta:
                u = g.get("user")
                logging.getLogger("operaciones").warning("Página lenta: %.1f s %s %s (%s)", dt, request.method,
                                                         request.full_path, u.username if u else "-")
            # V267: las páginas lentas quedan para Sistemas (pantalla «Páginas lentas»), con sus consultas a la base
            try:
                from ..services.core import param as _param
                v = _param("pagina_lenta_seg", 1.5)
                umbral = float(1.5 if v is None else v)
            except Exception:  # noqa: BLE001
                umbral = 1.5
            if dt > umbral and request.endpoint != "static":
                u = g.get("user")
                from ..services import rendimiento
                rendimiento.anotar(app, dt, request.method, request.path if request.method != "GET" else request.full_path,
                                   request.endpoint, u.username if u else "-", g.get("_nq", 0), g.get("_nq_tablas"),
                                   g.get("_nq_donde"))
            resp.headers["Server-Timing"] += f", db;desc=\"{g.get('_nq', 0)} consultas\""
        return resp

    def _logo_url():
        """Logotipo oficial si Sistemas lo cargó en static/img (logo_oficial.svg/png); si no, el logo de la empresa
        usado en los formatos impresos."""
        import os
        from flask import url_for
        for n in ("logo_oficial.svg", "logo_oficial.png"):
            if os.path.exists(os.path.join(app.static_folder, "img", n)):
                return url_for("static", filename=f"img/{n}")
        return url_for("static", filename="img/logo_corporacion_productiva.png")

    @app.context_processor
    def _ctx():
        from ..services.stock import stock_freshness
        from ..services.alerts import open_count
        u = g.get("user")
        abiertas = 0
        if u is not None:
            try:
                abiertas = open_count(u)
            except Exception:  # noqa: BLE001
                abiertas = 0
        chat_n = 0
        if u is not None and "chat.usar" in g.get("perms", set()):
            try:
                from ..services.chat import no_leidos
                chat_n = no_leidos(u)
            except Exception:  # noqa: BLE001  (antes de migrar la base la tabla aún no existe)
                db().rollback()
                chat_n = 0
        return {"chat_no_leidos": chat_n, "csrf_token": csrf_token, "user": u, "perms": g.get("perms", set()), "can": lambda p: p in g.get("perms", set()),
                "ve": lambda p: p in g.get("perms", set()) or "vista.total" in g.get("perms", set()),
                "logo_url": _logo_url(), "vi": _vi, "sap_estado": _sap_estado,
                "sap_configurado": __import__("app.services.sap_sl", fromlist=["x"]).configured,
                "fmt_date": fmt_date, "fmt_num": fmt_num, "stock_info": stock_freshness() if u else None,
                "alertas_abiertas": abiertas, "today": date.today(), "demo_mode": app.config.get("DEMO_MODE"),
                "contingencia": _contingencia() if u else {}}

    def _vi(code):
        """El indicador es pertinente para el perfil del usuario (matriz de indicadores); se calcula una vez por pedido."""
        from flask import request
        from ..services.indicators import visible
        cache = request.environ.setdefault("cp.vi", {})  # por pedido HTTP (g puede durar más que un pedido)
        if code not in cache:
            cache[code] = visible(g.get("user"), code)
        return cache[code]

    def _contingencia():
        from ..services.core import contingency
        try:
            return contingency()
        except Exception:  # noqa: BLE001
            return {}

    app.jinja_env.globals["csrf_token"] = csrf_token
    # rediseño de informes (28-oct-2026): cabecera institucional disponible también dentro de las macros
    app.jinja_env.globals["logo_src"] = _logo_url
    app.jinja_env.globals["informe_meta"] = lambda n: __import__("app.services.report_center", fromlist=["x"]).META.get(n, {})
    app.jinja_env.globals["ahora"] = datetime.now
    # V265: «2 h 5 min después de terminar»
    app.jinja_env.globals["dif_liq"] = lambda m: __import__("app.services.parte_liq_sap", fromlist=["x"]).texto_diferencia(m)
    # V284: ¿el almacén pica por peso (MP y granel, 1524)?
    app.jinja_env.globals["es_almacen_peso"] = lambda c: __import__("app.services.picking_peso", fromlist=["x"]).es_almacen_peso(c)
    # V264: personal del almacén de materia prima y granel (1524 / EXT-002)
    app.jinja_env.globals["es_1524"] = lambda u: __import__("app.services.almacen_v66", fromlist=["x"]).tipos_de_usuario(u) is not None
    # V22: categorías del botón «Reportar avería» y archivos de video en las evidencias
    app.jinja_env.globals["ticket_categorias"] = lambda: __import__("app.services.tickets", fromlist=["x"]).categorias()
    app.jinja_env.globals["es_gerencia"] = lambda u: __import__("app.services.alerts", fromlist=["x"]).es_gerencia_consolidada(u)
    # V29: notas de crédito de SAP que cambiaron lo que se despacha de una OV (OV y picking)
    app.jinja_env.globals["notas_credito_ov"] = lambda o: __import__("app.services.notas_credito_ov", fromlist=["x"]).de_orden(o)
    # V30: canales para filtrar los indicadores (los de las listas de precios, agregados y asignados) y «(sin canal)»
    app.jinja_env.globals["canales_filtro"] = lambda: sorted(__import__("app.services.prices", fromlist=["x"]).canales()) + ["(sin canal)"]
    # V31: estado del botón «Actualizar con SAP» de la barra superior (None si SAP no está configurado)
    def _sap_act():
        from ..services import sap_sl
        return sap_sl.job_state("ACTUALIZAR") if sap_sl.configured() else None
    app.jinja_env.globals["sap_actualizacion"] = _sap_act
    # V35: guías de SAP relacionadas a una OV del módulo (por su número o el número que SAP le asignó)
    def _guias_sap_ov(o):
        from sqlalchemy import select as _s
        from ..models import SapMovement
        nums = [n for n in (getattr(o, "numero", ""), getattr(o, "sap_docnum", "")) if n]
        if not nums:
            return []
        return list(db().execute(_s(SapMovement).where(SapMovement.tipo == "GUIA", SapMovement.ov_numero.in_(nums))
                                 .order_by(SapMovement.fecha, SapMovement.documento)).scalars())
    app.jinja_env.globals["guias_sap_ov"] = _guias_sap_ov
    # V88: comentarios y campos internos (panel «Guía de remisión») de las guías y facturas de SAP de la OV
    app.jinja_env.globals["datos_internos_ov"] = lambda o: __import__("app.services.sap_doc_extras", fromlist=["x"]).de_ov(o)
    app.jinja_env.globals["sim_cargada"] = lambda: __import__("app.services.simulacion", fromlist=["x"]).hay_simulacion()
    app.jinja_env.globals["centros_costo"] = lambda: __import__("app.services.centros_costo", fromlist=["x"]).lista()
    app.jinja_env.globals["es_video"] = lambda n: __import__("app.services.distribution", fromlist=["x"]).es_video(n)

    def es_tarea(a):
        """La alerta es tarea para el usuario actual solo si puede accionarla (si no, se le muestra como información)."""
        from ..services.alerts import can_act
        return can_act(g.get("user"), a)
    app.jinja_env.globals["es_tarea"] = es_tarea
    app.jinja_env.globals["strptime"] = lambda iso: date.fromisoformat(str(iso)[:10])

    def productos_base():
        """Productos base que ofrecemos (lista desplegable para precios de competencia, sustitutos, mercado)."""
        from ..services.market import bases
        return sorted(bases())
    app.jinja_env.globals["productos_base"] = productos_base

    def estado_alerta(a):
        from ..services.alerts import display_state
        return display_state(a)
    app.jinja_env.globals["estado_alerta"] = estado_alerta

    def cond_cliente(customer):
        from ..services.customer_conditions import summary
        return summary(customer)
    app.jinja_env.globals["cond_cliente"] = cond_cliente

    def pd(code):
        """Descripción completa del artículo junto al código (observación del 14-oct: el producto debe mostrar su descripción)."""
        from markupsafe import Markup, escape
        from ..models import Product
        cache = g.setdefault("_pdesc", {})
        if code not in cache:
            p = db().get(Product, code) if code else None
            cache[code] = p.descripcion if p else ""
        return Markup(f'<span class="pd">{escape(cache[code])}</span>') if cache[code] else ""
    app.jinja_env.globals["pd"] = pd

    def ubics(lot):
        """V81: ubicaciones del lote para mostrarlas (stock, picking, formato)."""
        from ..services.v30 import ubicaciones_de
        return ubicaciones_de(lot)
    app.jinja_env.globals["ubics"] = ubics

    def ubic_txt(lot):
        us = ubics(lot)
        return " · ".join(x["ubicacion"] + (f": {x['cantidad']:g}" if x["cantidad"] is not None else "") for x in us)
    app.jinja_env.globals["ubic_txt"] = ubic_txt

    def doc_param(key, default=None):
        from ..services.core import param
        return param(key, default)
    app.jinja_env.globals["doc_param"] = doc_param
    app.jinja_env.filters["d"] = fmt_date
    app.jinja_env.filters["n"] = fmt_num

    def dictfmt(d):
        """Detalle legible de un registro (clave: valor) en lugar de JSON crudo."""
        from markupsafe import Markup, escape
        if not isinstance(d, dict):
            return escape(d)

        def val(v):
            if isinstance(v, dict):
                return ", ".join(f"{k}: {val(x)}" for k, x in v.items() if x not in (None, "", [], {}))
            if isinstance(v, (list, tuple)):
                return ", ".join(val(x) for x in v) or "—"
            if isinstance(v, bool):
                return "sí" if v else "no"
            return str(v)
        partes = [f"<b>{escape(str(k).replace('_', ' '))}</b>: {escape(val(v))}" for k, v in d.items()
                  if v not in (None, "", [], {})]
        return Markup('<span class="dictfmt">' + " · ".join(partes) + "</span>")
    app.jinja_env.filters["dictfmt"] = dictfmt

    def usuario_nombre(uid):  # V66: nombre de un usuario por su id (equipos de movimientos)
        from ..models import User
        u = db().get(User, int(uid)) if str(uid).isdigit() else None
        return u.nombre if u else str(uid)
    app.jinja_env.filters["usuario_nombre"] = usuario_nombre

    def titulo_alerta(a):  # V239: también las alertas ya creadas muestran el cliente y su conjunto de OV
        titulo = getattr(a, "titulo", "") or ""
        entidad, eid = getattr(a, "entidad", ""), getattr(a, "entidad_id", "")
        if entidad not in ("SalesOrder", "PickingTask"):
            return titulo
        from flask import g as _g
        from ..services.alerts import titulo_con_cliente
        cache = _g.setdefault("_titulo_alerta", {})
        k = (titulo, entidad, eid)
        if k not in cache:
            cache[k] = titulo_con_cliente(titulo, entidad, eid)
        return cache[k]
    app.jinja_env.filters["titulo_alerta"] = titulo_alerta

    def fecha_iso(iso):  # V240: «2026-12-18» → «18/12/2026»
        from datetime import date as _date
        try:
            return _date.fromisoformat(str(iso)[:10]).strftime("%d/%m/%Y") if iso else "—"
        except ValueError:
            return str(iso)
    app.jinja_env.filters["fecha_iso"] = fecha_iso
    app.jinja_env.filters["dia_semana"] = lambda n: ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado",
                                                       "domingo"][int(n) % 7]  # V74


def fail(msg, redirect_to):
    flash(msg, "error")
    return redirect(redirect_to)


# ------------------------------------------------------------------ V19: paginación de listas
class Pagina:
    """Una página de una lista: items, número, total, páginas y enlaces (conserva los filtros de la URL)."""

    def __init__(self, items, page, por, total):
        self.items, self.page, self.por, self.total = items, page, por, total
        self.pages = max(1, -(-total // por)) if por else 1
        self.desde = (page - 1) * por + 1 if total else 0
        self.hasta = min(page * por, total)

    def __iter__(self):
        return iter(self.items)

    def __len__(self):
        return len(self.items)

    def __bool__(self):
        return bool(self.items)

    def __getitem__(self, i):
        return self.items[i]

    def url(self, page, **extra):
        args = request.args.to_dict(flat=False)
        args.pop("_dl", None)
        args["page"] = [str(page)]
        for k, v in extra.items():
            args[k] = [str(v)]
        from urllib.parse import urlencode
        return f"{request.path}?{urlencode(args, doseq=True)}"

    def numeros(self):
        """Números a mostrar: 1 … 4 5 [6] 7 8 … 20 (None = salto)."""
        out, last = [], 0
        for n in range(1, self.pages + 1):
            if n in (1, self.pages) or abs(n - self.page) <= 2:
                if last and n - last > 1:
                    out.append(None)
                out.append(n)
                last = n
        return out


POR_PAGINA = 25
POR_PAGINA_OPCIONES = (25, 50, 100)


def paginate(fuente, por=None):
    """Pagina una consulta (select de SQLAlchemy) o una lista ya filtrada. Lee ?page= y ?por= de la URL.
    Con una consulta solo trae de la base la página pedida (LIMIT/OFFSET), así la lista responde rápido."""
    try:
        por = int(request.args.get("por") or por or POR_PAGINA)
    except ValueError:
        por = POR_PAGINA
    por = max(5, min(por, 200))
    try:
        page = max(1, int(request.args.get("page") or 1))
    except ValueError:
        page = 1
    buscar = (request.args.get("buscar") or "").strip()
    f_desde, f_hasta, orden = _rango_lista()
    if buscar or f_desde or f_hasta or orden:  # V31/V32: buscador, rango de fechas y orden por fecha en las listas
        if not isinstance(fuente, (list, tuple)):
            fuente = list(db().execute(fuente.limit(5000)).scalars())
        if buscar:
            fuente = [x for x in fuente if coincide(x, buscar)]
        campo = _campo_fecha(fuente)
        if campo and (f_desde or f_hasta):
            fuente = [x for x in fuente if _en_rango(_valor_fecha(x, campo), f_desde, f_hasta)]
        if campo and orden in ("asc", "desc"):
            from datetime import date as _d
            fuente = sorted(fuente, key=lambda x: _valor_fecha(x, campo) or _d.min, reverse=orden == "desc")
    if isinstance(fuente, (list, tuple)):
        total = len(fuente)
        page = min(page, max(1, -(-total // por)))
        return Pagina(list(fuente[(page - 1) * por: page * por]), page, por, total)
    from sqlalchemy import func, select
    total = db().execute(select(func.count()).select_from(fuente.order_by(None).subquery())).scalar() or 0
    page = min(page, max(1, -(-total // por)))
    items = list(db().execute(fuente.limit(por).offset((page - 1) * por)).scalars())
    return Pagina(items, page, por, total)


def _norm(t):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", str(t)) if unicodedata.category(c) != "Mn").upper()


_RELACIONES = ("customer", "order", "product", "lot", "user", "vendedor", "warehouse", "route", "vehicle", "driver",
               "proveedor", "supplier", "request")


def coincide(obj, texto):
    """V31: True si todas las palabras del texto aparecen en los datos del registro (sus columnas y los nombres de sus
    relaciones principales: cliente, OV, producto, lote, usuario, almacén…)."""
    partes = []

    def tomar(o, profundidad=0):
        if o is None:
            return
        if isinstance(o, dict):  # V32: filas armadas como diccionario (pueden traer registros dentro)
            for v in o.values():
                if getattr(v, "__table__", None) is not None and profundidad == 0:
                    tomar(v, 1)
                elif not isinstance(v, (dict,)) and getattr(v, "__table__", None) is None:
                    partes.append(str(v))
            return
        tabla = getattr(o, "__table__", None)
        if tabla is None:
            partes.append(str(o))
            return
        for c in tabla.columns:
            v = getattr(o, c.key, None)
            if v not in (None, ""):
                partes.append(str(v))
        if profundidad == 0:
            for r in _RELACIONES:
                try:
                    rel = getattr(o, r, None)
                except Exception:  # noqa: BLE001
                    rel = None
                if rel is not None and not isinstance(rel, (list, str, int, float)):
                    tomar(rel, 1)
    tomar(obj)
    for l in (getattr(obj, "lines", None) or [])[:200] if isinstance(getattr(obj, "lines", None), list) else []:
        partes.append(f"{getattr(l, 'product_code', '')} {getattr(getattr(l, 'product', None), 'descripcion', '') or ''}")
    base = _norm(" ".join(partes))
    return all(w in base for w in _norm(texto).split())


# ------------------------------------------------------------------ V32: fechas en las listas
CAMPOS_FECHA = ("fecha_compromiso", "fecha", "fecha_emision", "fecha_traslado", "fecha_entrega", "fecha_necesidad", "fecha_requerida",
                "fecha_llegada", "creado_ts", "ts", "emision")


def _rango_lista():
    """(desde, hasta, orden) del filtro de fechas de las listas: f_desde/f_hasta (calendario) o f_mes (AAAA-MM)."""
    from datetime import date as _d
    import calendar

    def leer(k):
        try:
            return _d.fromisoformat((request.args.get(k) or "")[:10]) if request.args.get(k) else None
        except ValueError:
            return None
    desde, hasta = leer("f_desde"), leer("f_hasta")
    mes = (request.args.get("f_mes") or "").strip()
    if len(mes) == 7 and not (desde or hasta):
        try:
            y, m = int(mes[:4]), int(mes[5:7])
            desde, hasta = _d(y, m, 1), _d(y, m, calendar.monthrange(y, m)[1])
        except ValueError:
            pass
    if desde and hasta and hasta < desde:
        desde, hasta = hasta, desde
    orden = (request.args.get("orden") or "").lower()
    return desde, hasta, orden if orden in ("asc", "desc") else ""


def _valor_fecha(x, campo):
    v = x.get(campo) if isinstance(x, dict) else getattr(x, campo, None)
    if v is None:
        return None
    if hasattr(v, "date") and callable(v.date):
        return v.date()
    if isinstance(v, str):
        from datetime import date as _d
        try:
            return _d.fromisoformat(v[:10])
        except ValueError:
            return None
    return v


def _campo_fecha(filas):
    pedido = request.args.get("f_campo") or ""
    muestra = filas[0] if filas else None
    if muestra is None:
        return None
    candidatos = ([pedido] if pedido in CAMPOS_FECHA else []) + list(CAMPOS_FECHA)
    for c in candidatos:
        if (isinstance(muestra, dict) and c in muestra) or (not isinstance(muestra, dict) and hasattr(type(muestra), c)):
            return c
    return None


def _en_rango(v, desde, hasta):
    if v is None:
        return False
    return (not desde or v >= desde) and (not hasta or v <= hasta)
