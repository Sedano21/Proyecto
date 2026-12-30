"""Vistas de Almacén: stock y estados, cargas de archivos, conteos, traslados y reempaques."""
import os
import uuid
from datetime import date, datetime

from flask import Blueprint, abort, current_app, g, redirect, render_template, request, url_for
from sqlalchemy import func, select

from ..catalogs import REPACK_TYPES
from ..db import db
from ..models import (Customer, PhysicalCount, Product, RepackRequest, StockLot, Transfer, UploadBatch, UploadRow, Warehouse)
from ..services import inventory as isvc
from ..services import repack as rsvc
from ..services import transfers as tsvc
from ..services import uploads as usvc
from ..services.core import BusinessError
from ..services.stock import (BLOQUEADOS, ESTADOS_FISICOS, ESTADOS_LABEL, base_qty, change_lot_state, free_qty, product_stock_summary,
                              reserved_qty)
from .common import act, f_date, f_float, fail, login_required, paginate, perm_required

bp = Blueprint("alm", __name__, url_prefix="/almacen")


@bp.route("/lotes")
@perm_required("stock.ver")
def lot_review():
    """V21: lotes y sus variantes por puntos (cada nueva producción del mismo número), con las anomalías a corregir en SAP
    (comas, variantes con las mismas fechas, variantes sin fechas, caracteres no válidos). Exportable a Excel."""
    from ..services import lotes
    q = (request.args.get("q") or "").strip()
    tipo = request.args.get("tipo") or ""
    grupo = []
    if q:
        b = lotes.base(q)
        filas = db().execute(select(StockLot).where(StockLot.lote.like(f"{b}%"), StockLot.cantidad > 0)
                             .order_by(StockLot.product_code, StockLot.lote)).scalars()
        grupo = [l for l in filas if lotes.base(l.lote) == b]
    anom = lotes.anomalias()
    tipos = {}
    for a in anom:
        tipos[a["tipo"]] = tipos.get(a["tipo"], 0) + 1
    if tipo:
        anom = [a for a in anom if a["tipo"] == tipo]
    if request.args.get("salida") == "xlsx":
        import io
        from flask import send_file
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Lotes a corregir"
        ws.append(["Tipo", "Artículo", "Lote(s) en SAP", "Almacén", "Qué corregir"])
        for a in anom:
            ws.append([a["tipo"], a["producto"], a["lote"], a["almacen"], a["detalle"]])
        for col, w in zip("ABCDE", (30, 14, 40, 10, 70)):
            ws.column_dimensions[col].width = w
        out = io.BytesIO()
        wb.save(out)
        out.seek(0)
        return send_file(out, as_attachment=True, download_name=f"lotes_a_corregir_{date.today():%Y%m%d}.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    return render_template("lotes.html", q=q, grupo=grupo, anomalias=paginate(anom, 50), tipos=tipos, tipo=tipo,
                           lotes=lotes)


GRUPOS_STOCK = ("GR", "MP", "MQ", "PT", "AB", "EN", "ME", "SU")  # V192 (V198: + EN, ME y SU): grupos por el prefijo del código


@bp.route("/stock")
@perm_required("stock.ver")
def stock():
    q = (request.args.get("q") or "").strip().upper()
    wh = request.args.get("almacen") or ""
    est = request.args.get("estado") or ""
    from ..services.stock import enabled_warehouses
    stmt = select(StockLot).where(StockLot.cantidad > 0, StockLot.warehouse_code.in_(enabled_warehouses()))
    if q:
        # V20: también por lote; «000863FA» encuentra todas sus variantes (000863FA., 000863FA..)
        stmt = stmt.join(Product).where((StockLot.product_code.like(f"%{q}%")) | (Product.descripcion.like(f"%{q}%"))
                                        | StockLot.lote.like(f"%{q.rstrip('.,')}%") | StockLot.ubicacion.like(f"%{q}%"))
    if wh:
        stmt = stmt.where(StockLot.warehouse_code == wh)
    grupo = (request.args.get("grupo") or "").strip().upper()  # V192: grupo de artículo por el prefijo del código
    if grupo in GRUPOS_STOCK:
        stmt = stmt.where(StockLot.product_code.like(f"{grupo}%"))
    else:
        grupo = ""
    # V369: «filtro por marca (MERKAT, VALLE NORTE, CAMPERO, DON CHEF…)»: la marca del producto (o la que dice su
    # descripción tras el último « - », como los logos del picking); solo las marcas con stock (del grupo elegido)
    from ..services.logos_marca import marca_de, marca_limpia as _marca_limpia, normalizar as _norm_marca
    q_prod = select(Product.code, Product.marca, Product.descripcion).where(
        Product.code.in_(select(StockLot.product_code).where(StockLot.cantidad > 0)))
    # V370: «solo para MQ, PT, GR y MP; hay varias que no son marcas» (tamaños o presentaciones)
    grupos_marca = ("MQ", "PT", "GR", "MP")
    if grupo:
        q_prod = q_prod.where(Product.code.like(f"{grupo}%") if grupo in grupos_marca else Product.code == "")
    else:
        from sqlalchemy import or_ as _or
        q_prod = q_prod.where(_or(*[Product.code.like(f"{x}%") for x in grupos_marca]))
    marca_cod = {}
    for cod, mc, desc in db().execute(q_prod):
        m = _marca_limpia(_norm_marca(mc) or marca_de(desc))
        if m:
            marca_cod.setdefault(m, []).append(cod)
    marcas = sorted(marca_cod)
    marca = _norm_marca(request.args.get("marca") or "")
    if marca in marca_cod:
        stmt = stmt.where(StockLot.product_code.in_(marca_cod[marca]))
    else:
        marca = ""
    orden = request.args.get("orden") or ""  # V192: por la cantidad de SAP (mayor a menor o al revés)
    if est == "FUMIGADO":  # V121: lotes ya fumigados (fumigación terminada) que siguen en almacén, en cualquier estado
        from ..services.fumigados import fin_fumigacion
        ids = [l.id for l in db().execute(select(StockLot).where(StockLot.cantidad > 0, StockLot.fumigacion.is_not(None)))
               .scalars() if l.estado != "EN_FUMIGACION" and fin_fumigacion(l)]
        stmt = stmt.where(StockLot.id.in_(ids or [-1]))
    elif est:
        stmt = stmt.where(StockLot.estado == est)
    por = {"cant_desc": (StockLot.cantidad.desc(), StockLot.product_code), "cant_asc": (StockLot.cantidad.asc(), StockLot.product_code)}
    lots = paginate(stmt.order_by(*por.get(orden, (StockLot.product_code, StockLot.fecha_venc))), 50)  # V19: solo la página pedida
    codes = sorted({l.product_code for l in lots})
    resumen = {c: product_stock_summary(c) for c in codes[:300]}
    whs = list(db().execute(select(Warehouse).where(Warehouse.habilitado.is_(True)).order_by(Warehouse.prioridad, Warehouse.code)).scalars())
    productos = list(db().execute(select(Product).where(Product.code.in_(select(StockLot.product_code).where(StockLot.cantidad > 0)))
                                  .order_by(Product.code)).scalars())
    from ..services.quality import fumigaciones_de_lotes, zonas_fumigacion
    fumig = fumigaciones_de_lotes(list(lots))  # V106: cuándo y cuántas veces se fumigó cada lote
    from ..services.fumigados import fin_fumigacion
    return render_template("stock.html", lots=lots, resumen=resumen, q=q, wh=wh, est=est, whs=whs, estados=ESTADOS_FISICOS,
                           grupo=grupo, orden=orden, grupos=GRUPOS_STOCK, marca=marca, marcas=marcas,
                           fin_fum=fin_fumigacion,
                           fumig=fumig, zonas_fum=zonas_fumigacion() if "calidad.registrar" in g.perms else [],
                           labels=ESTADOS_LABEL, reserved=__import__("app.services.stock", fromlist=["x"]).reservado_picado,
                           free=__import__("app.services.stock", fromlist=["x"]).libre_real,
                           recomendado=__import__("app.services.stock", fromlist=["x"]).recomendado_qty, base=base_qty, productos=productos,
                           blocked=BLOQUEADOS, ubicaciones=__import__("app.services.v30", fromlist=["x"]).ubicaciones_usadas(),
                           clientes=(list(db().execute(select(Customer).where(Customer.es_prospecto.is_(False))
                                                       .order_by(Customer.nombre)).scalars())
                                     if "lote.reglas_clientes" in g.perms else []))


@bp.route("/lote/<int:lid>/fumigacion-historica", methods=["POST"])
@perm_required("calidad.registrar")
def lot_fumigation_history(lid):
    """V106: Calidad registra una fumigación ya realizada del lote (total o parcial, inicio y fin) desde Stock."""
    from ..services.quality import registrar_fumigacion_historica
    lot = db().get(StockLot, lid) or abort(404)
    f = request.form
    return act(lambda: registrar_fumigacion_historica(g.user, lot, f.get("alcance"), f.get("cantidad"), f.get("inicio"),
                                                      f.get("fin"), f.get("zona", ""), f.get("observaciones", "")),
               f"Fumigación del lote {lot.lote} registrada.", (request.referrer or url_for("alm.stock")).split("#")[0] + f"#lote{lid}")


@bp.route("/lote/<int:lid>/estado", methods=["POST"])
@perm_required("stock.cambiar_estado", "calidad.liberar")
def lot_state(lid):
    lot = db().get(StockLot, lid) or abort(404)
    nuevo = request.form.get("estado")
    if nuevo == "DISPONIBLE" and "calidad.liberar" not in g.perms and lot.estado in ("PENDIENTE_REVISION", "NO_UTILIZABLE",
                                                                                   "EN_FUMIGACION"):
        return fail("La liberación a Disponible la realiza Calidad.", request.referrer or url_for("alm.stock"))
    from ..services import lotes_v70  # V70: total o parcial (cantidad y ubicación)
    f = request.form
    return act(lambda: lotes_v70.cambiar_estado(g.user, lot, nuevo, f.get("motivo", ""), f.get("alcance", "TOTAL"),
                                                f.get("cantidad"), f.get("ubicacion", "")),
               f"Lote {lot.lote} actualizado.", request.referrer or url_for("alm.stock"))


@bp.route("/lote/<int:lid>/clientes", methods=["POST"])
@perm_required("lote.reglas_clientes")
def lot_customers(lid):
    """V70: Calidad define que el lote solo se despache a ciertos clientes o que se bloquee para ciertos clientes."""
    from ..services import lotes_v70
    lot = db().get(StockLot, lid) or abort(404)
    f = request.form
    ids = [] if f.get("accion") == "quitar" else f.getlist("cliente_id")
    return act(lambda: lotes_v70.restringir_clientes(g.user, lot, f.get("modo"), ids, f.get("motivo", "")),
               lambda r: f"Lote {lot.lote}: " + ("regla de clientes guardada." if r else "regla de clientes quitada."),
               request.referrer or url_for("alm.stock"))


# ------------------------------- cargas ------------------------------------
@bp.route("/cargas")
@perm_required("stock.cargar", "produccion.bom_cargar", "ov.importar", "produccion.liquidar", "config.editar", "precios.editar", "costos.cargar", "clientes.canal", "distribucion.documentos")
def uploads():
    """Cada área ve solo sus cargas (observaciones al demo v0.5): ?area=Almacén / Comercial / Producción / Configuración."""
    area = request.args.get("area", "")
    propios = usvc.specs_for(g.user, area or None)
    tipos = set(propios) if area else set(usvc.specs_for(g.user))
    rows = [r for r in db().execute(select(UploadBatch).order_by(UploadBatch.id.desc()).limit(400)).scalars() if r.tipo in tipos]
    return render_template("uploads.html", rows=paginate(rows), specs=usvc.SPECS, propios=propios, area=area,
                           areas=[a for a in usvc.AREAS if usvc.specs_for(g.user, a)])


@bp.route("/cargas/nueva", methods=["GET", "POST"])
@perm_required("stock.cargar", "produccion.bom_cargar", "ov.importar", "produccion.liquidar", "config.editar", "precios.editar", "costos.cargar", "clientes.canal", "distribucion.documentos")
def upload_new():
    disponibles = usvc.specs_for(g.user)
    tipo = request.values.get("tipo") or next(iter(disponibles), "STOCK")
    if tipo not in disponibles:
        abort(403)
    if request.method == "POST":
        f = request.files.get("archivo")
        if not f or not f.filename:
            return fail("Seleccione un archivo.", url_for("alm.upload_new", tipo=tipo))
        ext = os.path.splitext(f.filename)[1].lower()
        if ext not in (".xlsx", ".xlsm", ".pdf"):
            return fail("Se aceptan archivos Excel (.xlsx, .xlsm) o PDF.", url_for("alm.upload_new", tipo=tipo))
        path = os.path.join(current_app.config["UPLOAD_DIR"], f"carga_{uuid.uuid4().hex[:10]}{ext}")
        f.save(path)
        holder = {}

        def _do():
            holder["b"] = usvc.create_batch(g.user, tipo, path, os.path.basename(f.filename), request.form.get("hoja") or None)
            return holder["b"]
        resp = act(_do, lambda b: f"Archivo leído: {len(b.rows)} filas. Revise errores y advertencias antes de autorizar.",
                   url_for("alm.uploads"))
        if "b" in holder and holder["b"].id:
            return redirect(url_for("alm.upload_detail", bid=holder["b"].id))
        return resp
    area = usvc.SPECS[tipo].get("area")
    return render_template("upload_new.html", tipo=tipo, specs=usvc.specs_for(g.user, area))


@bp.route("/cargas/<int:bid>")
@perm_required("stock.cargar", "produccion.bom_cargar", "ov.importar", "produccion.liquidar", "config.editar", "precios.editar", "costos.cargar", "clientes.canal", "distribucion.documentos")
def upload_detail(bid):
    b = db().get(UploadBatch, bid) or abort(404)
    filtro = request.args.get("filtro", "problemas")
    rows = b.rows
    if filtro == "problemas":
        rows = [r for r in rows if r.errores or r.advertencias or r.excluida or r.editada]
    # V19: resumen por tipo de aviso (p. ej. «Lote con puntos o comas al final»: 298) y filtro por ese tipo
    from collections import Counter

    def _tipo(m):
        return m.split(":")[0].split("'")[0].strip()
    tipos = Counter(_tipo(m) for r in rows for m in (r.errores or []) + (r.advertencias or []))
    aviso = request.args.get("aviso", "")
    if aviso:
        rows = [r for r in rows if any(_tipo(m) == aviso for m in (r.errores or []) + (r.advertencias or []))]
    return render_template("upload_detail.html", bt=b, rows=paginate(rows, 50), filtro=filtro, spec=usvc.SPECS[b.tipo],
                           tipos=tipos.most_common(), aviso=aviso)


@bp.route("/cargas/<int:bid>/fila/<int:rid>", methods=["POST"])
@perm_required("stock.cargar", "produccion.bom_cargar", "ov.importar", "produccion.liquidar", "config.editar", "precios.editar", "costos.cargar", "clientes.canal", "distribucion.documentos")
def upload_row(bid, rid):
    b = db().get(UploadBatch, bid) or abort(404)
    r = db().get(UploadRow, rid) or abort(404)
    if r.batch_id != b.id:
        abort(404)
    accion = request.form.get("accion")
    if accion == "excluir":
        fn = lambda: usvc.exclude_row(b, r, g.user, request.form.get("motivo", ""))  # noqa: E731
    elif accion == "incluir":  # V30: incluir tal como viene, con motivo (excluida o con observaciones)
        fn = lambda: usvc.include_row(b, r, g.user, request.form.get("motivo", ""))  # noqa: E731
    else:
        nuevos = {k[2:]: v for k, v in request.form.items() if k.startswith("c_")}
        fn = lambda: usvc.edit_row(b, r, g.user, nuevos)  # noqa: E731
    return act(fn, "Fila actualizada y carga revalidada.", url_for("alm.upload_detail", bid=bid) + f"#f{r.id}")


@bp.route("/cargas/<int:bid>/<accion>", methods=["POST"])
@perm_required("stock.cargar", "produccion.bom_cargar", "ov.importar", "produccion.liquidar", "config.editar", "precios.editar", "costos.cargar", "clientes.canal", "distribucion.documentos")
def upload_action(bid, accion):
    b = db().get(UploadBatch, bid) or abort(404)
    if accion == "confirmar":
        opciones = {k: v for k, v in request.form.items() if k not in ("_csrf",)}
        return act(lambda: usvc.confirm(b, g.user, opciones), lambda r: f"Carga autorizada e incorporada: {r}",
                   url_for("alm.upload_detail", bid=bid))
    if accion == "descartar":
        return act(lambda: usvc.discard(b, g.user), "Carga descartada.", url_for("alm.uploads"))
    if accion == "excluir_errores":
        return act(lambda: usvc.exclude_errors(b, g.user, request.form.get("motivo", "")),
                   lambda n: f"{n} fila(s) con error excluidas. Ya puede autorizar la carga.", url_for("alm.upload_detail", bid=bid))
    abort(404)


# ------------------------------- conteos -----------------------------------
@bp.route("/conteos", methods=["GET", "POST"])
@perm_required("stock.conteo")
def counts():
    if request.method == "POST":
        holder = {}

        def _do():
            f = request.form
            modo = f.get("modo", "")  # V81: forma elegida en el asistente
            wh = f.get("warehouse_code", "")
            if modo == "AJUSTE":
                holder["c"] = isvc.ajuste(g.user, wh, f.get("aj_producto", "").split(" ")[0], f.get("aj_cantidad"),
                                          f.get("aj_motivo", ""), f.get("aj_lot_id") or None, f.get("aj_lote_nuevo", ""),
                                          f.get("aj_comentario", ""))
                return
            base = db().get(PhysicalCount, int(f["base_id"])) if f.get("base_id") and modo in ("", "ANTERIOR") else None
            codigos = [x for x in f.get("lista", "").replace(",", "\n").splitlines() if x.strip()] if modo in ("", "LISTA") else []
            if modo == "PRODUCTOS":
                codigos = [x.split(" ")[0] for x in f.getlist("codigo") if x.strip()]
                if not codigos:
                    raise BusinessError("Elija al menos un producto para contar.")
            tipos = f.getlist("tipo_art") if modo == "TIPOS" else None
            if modo == "TIPOS" and not tipos:
                raise BusinessError("Elija al menos un tipo de artículo.")
            if modo == "ANTERIOR" and base is None:
                raise BusinessError("Elija el conteo anterior que quiere repetir.")
            holder["c"] = isvc.open_count(g.user, wh or (base.warehouse_code if base else ""),
                                          f.get("prefijo", "").strip().upper() if modo in ("", "PREFIJO") else "",
                                          f.get("observacion", ""), base, codigos or None,
                                          por_producto=(f.get("por_producto") == "1" or modo == "VACIO"), tipos=tipos)
        resp = act(_do, lambda _: ("Ajuste registrado: quedó por validar por el Jefe de Logística."
                                   if holder.get("c") is not None and holder["c"].tipo == "AJUSTE" else "Conteo abierto."),
                   url_for("alm.counts"))
        if "c" in holder and holder["c"].id:
            return redirect(url_for("alm.count_detail", cid=holder["c"].id))
        return resp
    rows = list(db().execute(select(PhysicalCount).order_by(PhysicalCount.id.desc())).scalars())
    whs = list(db().execute(select(Warehouse).order_by(Warehouse.prioridad)).scalars())
    from ..models import Product
    prods = [{"c": p.code, "d": p.descripcion or "", "t": (p.tipo or "").upper()}
             for p in db().execute(select(Product).order_by(Product.code)).scalars()]
    return render_template("counts.html", rows=paginate(rows), whs=whs, prods=prods, anteriores=rows[:30])


@bp.route("/conteos/lotes")
@perm_required("stock.conteo")
def count_lots():
    """V81: lotes de un producto en un almacén (para el ajuste de inventario), con su cantidad y ubicaciones."""
    from flask import jsonify
    from ..services.v30 import ubicaciones_de
    code = (request.args.get("producto") or "").split(" ")[0].strip().upper()
    q = select(StockLot).where(StockLot.warehouse_code == request.args.get("almacen", ""), StockLot.product_code == code)
    return jsonify([{"id": l.id, "lote": l.lote, "cantidad": l.cantidad, "estado": l.estado,
                     "vence": l.fecha_venc.isoformat() if l.fecha_venc else "",
                     "ubicacion": " · ".join(x["ubicacion"] + (f": {x['cantidad']:g}" if x["cantidad"] is not None else "")
                                             for x in ubicaciones_de(l))}
                    for l in db().execute(q.order_by(StockLot.lote)).scalars()])


@bp.route("/conteos/<int:cid>", methods=["GET", "POST"])
@perm_required("stock.conteo", "conteo.validar")
def count_detail(cid):
    c = db().get(PhysicalCount, cid) or abort(404)
    back = url_for("alm.count_detail", cid=cid)
    if request.method == "POST" and request.form.get("accion") == "agregar":  # V17: producto por producto
        return act(lambda: isvc.add_products(c, g.user, request.form.getlist("producto"), request.form.get("lote", "").strip()),
                   lambda n: f"{n} línea(s) agregada(s): registre lo contado.", back)
    if request.method == "POST" and request.form.get("accion") in ("validar", "devolver"):  # V17: Jefe de Logística
        return act(lambda: isvc.validate_count(c, g.user, request.form["accion"] == "validar", request.form.get("comentario", "")),
                   "Conteo validado: se actualizó el sistema." if request.form["accion"] == "validar" else
                   "Conteo devuelto para revisar.", back)
    if request.method == "POST":
        vals = {}
        for line in c.lines:
            vals[str(line.id)] = {"conteo": request.form.get(f"conteo_{line.id}"),
                                  "peso_unitario": request.form.get(f"peso_{line.id}"),
                                  "comentario": request.form.get(f"com_{line.id}", "")}
            if f"rec_{line.id}" in request.form:
                vals[str(line.id)]["recuento"] = request.form.get(f"rec_{line.id}")
        def _do():
            isvc.save_lines(c, g.user, vals)
            if request.form.get("cerrar") == "1":
                return isvc.close_count(c, g.user)
        return act(_do, lambda r: "Conteo enviado al Jefe de Logística para su validación." if r is not None else "Conteo guardado.",
                   url_for("alm.count_detail", cid=cid))
    from ..models import Product
    prods = list(db().execute(select(Product).order_by(Product.code)).scalars()) if c.estado == "ABIERTO" else []
    return render_template("count_detail.html", c=c, recontar=isvc.needs_recount, prods=prods,
                           puede_validar=isvc.can_validate(g.user))


# ------------------------------- traslados ---------------------------------
@bp.route("/traslados")
@perm_required("traslados.ver")
def transfers():
    return render_template("transfers.html", rows=paginate(select(Transfer).order_by(Transfer.id.desc())))


@bp.route("/traslados/<int:tid>")
@perm_required("traslados.ver")
def transfer_detail(tid):
    """Formato de la (pre)solicitud de traslado para revisarla antes de decidir (observaciones al demo v0.6)."""
    from ..models import User
    t = db().get(Transfer, tid) or abort(404)
    sol = db().get(User, t.solicitado_por) if t.solicitado_por else None
    aut = db().get(User, t.autorizado_por) if t.autorizado_por else None
    return render_template("transfer_detail.html", t=t, sol=sol, aut=aut, libre=tsvc.transferable_qty(t.lot))


@bp.route("/traslados/<int:tid>/<accion>", methods=["POST"])
@perm_required("traslados.ver")
def transfer_action(tid, accion):
    t = db().get(Transfer, tid) or abort(404)
    def _llegada():
        raw = (request.form.get("llegada") or "").strip()
        if not raw:
            return None
        try:
            return datetime.fromisoformat(raw)
        except ValueError:
            raise BusinessError(f"Fecha y hora inválidas: {raw}")
    fns = {
        "autorizar": lambda: tsvc.authorize(t, g.user, True, request.form.get("observacion", ""), _llegada()),
        "llegada": lambda: tsvc.set_arrival(t, g.user, _llegada()),
        "rechazar": lambda: tsvc.authorize(t, g.user, False, request.form.get("observacion", "")),
        "salida": lambda: tsvc.ship(t, g.user),
        "recibir": lambda: tsvc.receive(t, g.user, f_float("cantidad_recibida", True), request.form.get("observacion", "")),
    }
    if accion not in fns:
        abort(404)
    return act(fns[accion], "Traslado actualizado.", url_for("alm.transfers"))


# ------------------------------- reempaque ---------------------------------
@bp.route("/reempaques", methods=["GET", "POST"])
@perm_required("reempaque.ver")
def repacks():
    if request.method == "POST" and request.form.get("accion") == "excel":
        def _x():
            import os
            from flask import current_app
            arch = request.files.get("archivo")
            if not arch or not arch.filename.lower().endswith((".xlsx", ".xlsm")):
                raise BusinessError("Suba la solicitud de reempaque en Excel (.xlsx).")
            up = current_app.config["UPLOAD_DIR"]
            os.makedirs(up, exist_ok=True)
            path = os.path.join(up, f"reempaque_{os.urandom(4).hex()}.xlsx")
            arch.save(path)
            return rsvc.import_requests(g.user, path)
        return act(_x, lambda r: f"{len(r[0])} solicitud(es) enviadas a Calidad." + (f" Errores: {' | '.join(r[1][:5])}" if r[1] else ""),
                   url_for("alm.repacks"))
    if request.method == "POST":
        return act(lambda: rsvc.request(g.user, request.form.get("tipo"), request.form.get("lot_id"), f_float("cantidad", True),
                                        (request.form.get("producto_destino") or "").strip().upper() or None, None, None,
                                        request.form.get("motivo", "")),
                   "Solicitud de reempaque enviada a Calidad.", url_for("alm.repacks"))
    rows = list(db().execute(select(RepackRequest).order_by(RepackRequest.id.desc())).scalars())
    # V70: por cliente, fecha de despacho y OV
    a = request.args
    cli = (a.get("cliente") or "").strip().upper()
    ovq = (a.get("ov") or "").strip().upper()
    fd, fh = f_date("desde"), f_date("hasta")
    if cli:
        rows = [r for r in rows if r.order and cli in (r.order.customer.nombre or "").upper()]
    if ovq:
        rows = [r for r in rows if r.order and ovq in (r.order.numero or "").upper()]
    if fd:
        rows = [r for r in rows if r.order and r.order.fecha_compromiso >= fd]
    if fh:
        rows = [r for r in rows if r.order and r.order.fecha_compromiso <= fh]
    vista = a.get("vista", "")
    grupos = []
    if vista == "ov":
        por = {}
        for r in rows:
            k = r.order.id if r.order else 0
            por.setdefault(k, {"order": r.order, "rows": []})["rows"].append(r)
        grupos = sorted(por.values(), key=lambda x: (x["order"].fecha_compromiso if x["order"] else date.max))
    lots = list(db().execute(select(StockLot).where(StockLot.cantidad > 0, StockLot.estado.in_(["DISPONIBLE", "PENDIENTE_REVISION"]),
                                                    StockLot.product_code.like("P%")).order_by(StockLot.product_code)).scalars())
    prods = list(db().execute(select(Product).where(Product.tipo == "PT").order_by(Product.code)).scalars())
    return render_template("repacks.html", rows=paginate(rows), lots=lots, prods=prods, tipos=REPACK_TYPES, free=free_qty,
                           vista=vista, grupos=grupos, f=a)


@bp.route("/reempaques/<int:rid>", methods=["GET", "POST"])
@perm_required("reempaque.ver")
def repack_detail(rid):
    r = db().get(RepackRequest, rid) or abort(404)
    if request.method == "POST":
        acc = request.form.get("accion")
        fns = {
            "aprobar_pre": lambda: rsvc.approve_presolicitud(r, g.user, True, request.form.get("comentario", "")),
            "desestimar_pre": lambda: rsvc.approve_presolicitud(r, g.user, False, request.form.get("comentario", "")),
            "aprobar": lambda: rsvc.evaluate(r, g.user, True, request.form.get("resultado", "")),
            "desaprobar": lambda: rsvc.evaluate(r, g.user, False, request.form.get("resultado", "")),
            "iniciar": lambda: rsvc.start(r, g.user),
            "finalizar": lambda: rsvc.finish(r, g.user, request.form.get("lote_resultante", "").strip(),
                                             f_float("cantidad_resultante", True), f_date("nueva_fecha_fab"), f_date("nueva_fecha_venc")),
        }
        if acc not in fns:
            abort(404)
        return act(fns[acc], "Reempaque actualizado.", url_for("alm.repack_detail", rid=rid))
    return render_template("repack_detail.html", r=r, tipos={c: (n, d) for c, n, d in REPACK_TYPES})


# ---------------- programación del picking por persona (obs. demo v0.6) ----------------
def _picking_access():
    return any(p in g.perms for p in ("preparacion.registrar", "picking.asignar", "tareas.ejecutar"))


@bp.route("/picking/informe-dia")
@perm_required("picking.asignar", "picking.ver", "picking.validar_final")
def picking_day_report():
    """V246: informe de lo que se hizo en el picking durante el día (PDF o Excel)."""
    import io
    from flask import send_file
    from ..services import picking_informe as pi
    dia = f_date("fecha") or date.today()
    alm = (request.args.get("almacen") or "").strip()
    d = pi.informe(dia, alm)
    nombre = f"informe_picking_{dia:%Y%m%d}" + (f"_{alm}" if alm else "")
    if request.args.get("formato") == "xlsx":
        return send_file(io.BytesIO(pi.xlsx(d)), as_attachment=True, download_name=nombre + ".xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    return send_file(io.BytesIO(pi.pdf(d)), as_attachment=True, download_name=nombre + ".pdf",
                     mimetype="application/pdf")


@bp.route("/picking")
@perm_required("preparacion.registrar", "picking.asignar", "tareas.ejecutar", "picking.ver")
def picking_schedule():
    from datetime import date, timedelta
    from ..services import picking as pk
    vista = request.args.get("vista", "dia")
    try:
        ref = date.fromisoformat(request.args.get("fecha") or date.today().isoformat())
    except ValueError:
        ref = date.today()
    desde = ref if vista == "dia" else ref - timedelta(days=ref.weekday())
    hasta = ref if vista == "dia" else desde + timedelta(days=6)
    if vista == "semana" and request.args.get("desde") and request.args.get("hasta"):  # V17: rango de fechas elegido
        try:
            desde, hasta = date.fromisoformat(request.args["desde"]), date.fromisoformat(request.args["hasta"])
        except ValueError:
            pass
        if hasta < desde:
            desde, hasta = hasta, desde
        hasta = min(hasta, desde + timedelta(days=62))
    asigna = "picking.asignar" in g.perms
    # V125: Calidad ve todos los pickings (solo consulta) para vigilar que no se pique un lote bloqueado
    solo_mios = not asigna and "picking.ver" not in g.perms
    wh = request.args.get("almacen") or ""
    rows = [t for t in pk.schedule(g.user, desde, hasta, wh or None, solo_mios=solo_mios) if _con_pendiente(t)]
    antiguos, secciones = [], None
    if vista == "dia":  # V368: también al elegir otra fecha (antes solo si era hoy): ese día, el siguiente y lo pendiente
        # V128: «lo primero que debe aparecer son los picking para el día de hoy y luego para mañana, al final el que
        # quedó pendiente del día anterior» (parámetro «picking_arrastre_dias»: días hábiles hacia atrás, 1 por defecto).
        # Lo más antiguo sin picar no se mezcla: queda aparte, plegado (V124)
        from ..services.core import param
        from ..services.dias_no_laborables import siguiente_habil
        manana = siguiente_habil("Almacén", ref)
        vistos = {t.id for t in rows}
        # V382: una sola lectura hacia adelante y otra hacia atrás (antes se pedían rangos encimados a la base)
        _pend = {}

        def con_pend(t):
            if t.id not in _pend:
                _pend[t.id] = _con_pendiente(t)
            return _pend[t.id]
        futuros = pk.schedule(g.user, ref + timedelta(days=1), ref + timedelta(days=60), wh or None, solo_mios=solo_mios)
        previos = pk.schedule(g.user, ref - timedelta(days=60), ref - timedelta(days=1), wh or None, solo_mios=solo_mios)
        de_manana = [t for t in futuros if t.fecha == manana and t.id not in vistos and con_pend(t)]
        # V368: «y los próximos cercanos»: también por FECHA DE DESPACHO (no solo por día de picking): lo que sale mañana
        # y los próximos días (parámetro «picking_avance_dias», 7), aunque su picking se programe otro día.
        # Lo ya picado no se arrastra (V121); V372: lo programado para picar antes va en «Pendiente» (no dos veces)
        dias_prox = int(param("picking_avance_dias", 7) or 7)
        cercanos = [t for t in futuros
                    if t.order.fecha_compromiso and ref < t.order.fecha_compromiso <= ref + timedelta(days=dias_prox)
                    and t.estado != "LISTO" and con_pend(t)]
        ya = vistos | {t.id for t in de_manana}
        de_manana += [t for t in cercanos if t.order.fecha_compromiso <= manana and t.id not in ya]
        ya |= {t.id for t in de_manana}
        proximos = [t for t in cercanos if t.order.fecha_compromiso > manana and t.id not in ya]
        corte = _habil_atras(ref, int(param("picking_arrastre_dias", 1) or 0))
        atras = [t for t in previos if t.estado != "LISTO" and t.id not in vistos and con_pend(t)]
        # V364: «el lunes no salen los despachos de ese día, solo salían para picarlo el viernes; igual deberían salir por
        # si se olvidan»: lo que se despacha HOY (aunque su picking se programó antes, picado o no) va en «Hoy»
        despacho_hoy = [t for t in previos if t.fecha >= ref - timedelta(days=14) and t.order.fecha_compromiso == ref
                        and t.id not in vistos and con_pend(t)]
        ids_hoy = {t.id for t in despacho_hoy}
        rows = rows + despacho_hoy
        atras = [t for t in atras if t.id not in ids_hoy]
        anteriores = [t for t in atras if t.fecha >= corte]
        antiguos = sorted([t for t in atras if t.fecha < corte], key=lambda t: (t.fecha, t.id))
        es_hoy = ref == date.today()
        secciones = [((f"Hoy {ref:%d/%m/%Y}" if es_hoy else f"Despacho del {ref:%d/%m/%Y}"), "hoy", rows),
                     ((f"Mañana {manana:%d/%m/%Y}" if es_hoy else f"Siguiente día hábil {manana:%d/%m/%Y}"), "manana", de_manana),
                     ("Pendiente del día anterior", "anterior", anteriores)]
        secciones.insert(2, ("Próximos días (por fecha de despacho)", "proximos", proximos))
        rows = rows + de_manana + proximos + anteriores
    clientes = sorted({t.order.customer for t in rows if t.order.customer}, key=lambda c: c.nombre)
    cli = request.args.get("cliente", "")
    if secciones is None:
        secciones = [("", "periodo", rows)]
    secciones = _despacho_completo(secciones, antiguos)  # V178: las OV del mismo despacho que no salían, juntas
    rows = [t for _, _, ts in secciones for t in ts]
    clientes = sorted({t.order.customer for t in rows if t.order.customer}, key=lambda c: c.nombre)
    if cli.isdigit():  # filtro opcional por cliente
        rows = [t for t in rows if t.order.customer_id == int(cli)]
        secciones = [(a, b, [t for t in ts if t.order.customer_id == int(cli)]) for a, b, ts in secciones]
    tablero = _tablero_picking(rows + [t for t in antiguos if not cli.isdigit() or t.order.customer_id == int(cli)])  # V203

    from ..services import picking_informe as _pi
    historial_ov = {}

    def _por_cliente(ts):  # programación organizada por cliente
        gr = {}
        for t in ts:
            gr.setdefault(t.order.customer, []).append(t)
        out = []
        for c, xs in gr.items():  # V249: una fila por OV (su picking más reciente); lo anterior, como historial
            ult, hist = _pi.ultimas_por_ov(xs)
            historial_ov.update(hist)
            out.append((c, ult))
        return sorted(out, key=lambda kv: kv[0].nombre if kv[0] else "")
    secciones = [(a, b, _por_cliente(ts)) for a, b, ts in secciones]
    grupos = [x for _, _, gs in secciones for x in gs]
    personal = {w: pk.asignables(w) for w in sorted({t.warehouse_code for t in rows} | ({wh} if wh else set()))}
    # V87: OV listas para preparar (incluidas las de factura de reserva) que aún no tienen picking programado
    from ..services.orders import preparation_queue
    sin_programar = [o for o in preparation_queue() if not pk.tasks_of(o)] if asigna else []
    # V115: «a veces pican 1 día antes»: el picking de otro día (por defecto, el siguiente día hábil) para adelantarlo
    adelantar, adel_de = [], None
    if asigna and vista == "dia":
        from ..services.dias_no_laborables import siguiente_habil
        try:
            adel_de = date.fromisoformat(request.args.get("adelantar_de") or "")
        except ValueError:
            adel_de = siguiente_habil("Almacén", ref + timedelta(days=1))
        otros = [t for t in pk.schedule(g.user, adel_de, adel_de, wh or None) if t.estado != "LISTO"]
        por_cli = {}
        for t in otros:
            por_cli.setdefault(t.order.customer, []).append(t)
        adelantar = sorted(por_cli.items(), key=lambda kv: kv[0].nombre if kv[0] else "")
    from ..services.almacen_v66 import productos_de_ordenes
    def avance_cli(tareas):  # V196: avance del picking del cliente (picado frente a lo pedido, todas sus OV)
        from ..services.picking_validacion import _objetivo
        ords = {t.order_id: t.order for t in tareas}.values()
        obj = hecho = 0.0
        from ..services.picking_validacion import avance_linea as _al
        for o in ords:
            for l in o.lines:
                if l.activa:
                    ob, hh = _al(l)  # V356
                    obj += ob
                    hecho += hh
        return round(100.0 * hecho / obj, 2) if obj else 100.0

    def avance_txt(v):  # V348: «avanzaron poco pero no debe quedar en 0»: con decimales si es menos de 10 %
        v = float(v or 0)
        if v <= 0:
            return "0 %"
        if v < 0.1:
            return "<0.1 %"
        return f"{v:.1f} %" if v < 10 and abs(v - round(v)) > 1e-9 else f"{round(v):.0f} %"
    return render_template("picking_schedule.html", avance_cli=avance_cli, historial_ov=historial_ov,
                           estado_grupo=lambda ts: (_pi.ESTADOS[_pi.estado_de(ts)], _pi.CLASES[_pi.estado_de(ts)]),
                           estado_ov=lambda t: (_pi.ESTADOS[_pi.estado_tarea(t)], _pi.CLASES[_pi.estado_tarea(t)]), tablero=tablero, rows=rows, sin_programar=sin_programar, vista=vista, ref=ref, desde=desde, hasta=hasta, asigna=asigna,
                           adelantar=adelantar, adel_de=adel_de, antiguos=antiguos, consol=productos_de_ordenes,
                           arrastre_dias=int(__import__("app.services.core", fromlist=["x"]).param("picking_arrastre_dias", 1) or 0),
                           clientes=clientes, cliente=cli, grupos=grupos, secciones=secciones,
                           usuarios=pk.users_by_id(), almacen=wh, personal=personal, personal_ab=lambda w, tks: pk.staff_para(w, [x.order for x in tks]),
                           almacenes=list(db().execute(select(Warehouse).order_by(Warehouse.prioridad)).scalars()),
                           timedelta=timedelta)


def _estado_tarea(t):
    """V245: estado de una OV en el avance del picking (V246: la regla vive en picking_informe)."""
    from ..services.picking_informe import estado_tarea
    return estado_tarea(t)


def _tablero_picking(tareas):
    """V203: cuadro de la programación: una fila por despacho del cliente (cliente, fecha de despacho y almacén) con su
    avance, quién está asignado, cuántas OV sin asignar y su estado; primero los atrasados, luego hoy, mañana y así."""
    from datetime import date as _d
    from ..services.picking_validacion import _objetivo
    hoy = _d.today()
    # V224/V225/V228: «solo por el día actual, por mañana y los próximos cercanos del mes»: de hoy a N días
    # («picking_avance_dias», 7) sin pasar del fin de mes; mañana siempre
    from calendar import monthrange as _mr
    from ..services.core import param as _param
    fin_mes = hoy.replace(day=_mr(hoy.year, hoy.month)[1])
    tope = max(min(hoy + __import__("datetime").timedelta(days=int(_param("picking_avance_dias", 7) or 7)), fin_mes),
               hoy + __import__("datetime").timedelta(days=1))
    grupos = {}
    for t in tareas:
        f0 = t.order.fecha_compromiso
        # revisión 30-dic: un despacho del mes siguiente cuyo picking toca dentro del periodo (p. ej. despacho el 2-ene,
        # picking el 31-dic por el feriado) también sale: antes se escondía hasta el cambio de mes
        fp = t.fecha
        if f0 and (f0 < hoy or f0 > tope) and not (fp and hoy <= fp <= tope and f0 >= hoy):
            continue
        k = (t.order.customer_id, t.order.fecha_compromiso, t.warehouse_code)
        gr = grupos.setdefault(k, {"cliente": t.order.customer, "fecha": t.order.fecha_compromiso, "almacen": t.warehouse_code,
                                   "tareas": {}})
        gr["tareas"][t.order_id] = t  # una por OV (la más reciente, p. ej. la del faltante)
    out = []
    for gr in grupos.values():
        ts = list(gr["tareas"].values())
        obj = hecho = 0.0
        n_lin = n_con = 0
        from ..services.picking_cliente import guiada as _g355
        for t in ts:
            if _g355(t.order):  # V355: la OV ya salió con su guía: cuenta como hecha en el avance (no como 0)
                q_ov = sum((l.cantidad or 0) for l in t.order.lines if l.activa)
                obj += q_ov
                hecho += q_ov
                continue
            for l in t.order.lines:
                if l.activa:
                    from ..services.picking_validacion import avance_linea as _al
                    ob, hh = _al(l)  # V356: lo picado o ya entregado frente a todo lo pedido
                    obj += ob
                    hecho += hh
                    if ob > 1e-9:  # V348: cuántos productos ya tienen algo picado
                        n_lin += 1
                        n_con += 1 if (l.preparado or 0) > 1e-9 else 0
        gr["lineas"], gr["lineas_con"] = n_lin, n_con
        # V236: el estado sigue al auxiliar y al validador: cerrado (por validar), validado, validado incompleto,
        # devuelto para corregir, reabierto (faltante o cambio de SAP) y cuántas validaciones lleva
        from ..services.picking import tasks_of as _tasks_of
        validaciones = sum(1 for t in ts for x in _tasks_of(t.order)
                           for v in [(x.validacion_final or {})] + list((x.validacion_final or {}).get("anteriores") or [])
                           if v.get("estado") in ("VALIDADO", "COINCIDE"))
        reabierto = any((len(_tasks_of(t.order)) > 1 or (t.validacion_final or {}).get("reabierto_sap"))
                        and t.estado != "LISTO" for t in ts)
        # V245: «en proceso solo es cuando están picando activamente»: si el auxiliar ya cerró (Todo listo) sale
        # «Cerrado completo / incompleto · por validar»; validado: «Completo · validado» o «Incompleto · validado»
        por_ov = [_estado_tarea(t) for t in ts]
        abiertos = [e for e in por_ov if e != "POR_PICAR"]
        if not abiertos:
            estado = "POR_PICAR"
        elif "DEVUELTO" in abiertos:
            estado = "DEVUELTO"
        elif "EN_PROCESO" in abiertos:
            estado = "EN_PROCESO"
        elif "POR_PICAR" in por_ov:  # V253: aún hay OV del despacho sin empezar (no está completo ni a tiempo)
            estado = "POR_PICAR"
        elif any(e.startswith("CERRADO") for e in abiertos):
            estado = "CERRADO_INCOMPLETO" if "CERRADO_INCOMPLETO" in abiertos or "VALIDADO_INCOMPLETO" in abiertos \
                else "CERRADO"
        elif all(e.startswith("VALIDADO") for e in abiertos):
            estado = "VALIDADO_INCOMPLETO" if "VALIDADO_INCOMPLETO" in abiertos else "VALIDADO"
        else:
            estado = "CERRADO"
        por_picar = sum(1 for e in por_ov if e == "POR_PICAR") if abiertos else 0
        asignados = sorted({i for t in ts for i in (t.asignados or [])})
        f = gr["fecha"]
        from ..services.picking_cliente import guiada as _guiada
        gr["guiadas"] = sum(1 for t in ts if _guiada(t.order))  # V280
        gr.update({"validaciones": validaciones, "reabierto": reabierto, "por_picar": por_picar,
                   "ovs": len(ts), "avance": round(100.0 * hecho / obj, 2) if obj else 100.0, "asignados": asignados,
                   "sin_asignar": sum(1 for t in ts if t.estado != "LISTO" and not t.asignados), "estado": estado,
                   "atrasado": bool(f and f < hoy and estado not in ("VALIDADO", "VALIDADO_INCOMPLETO")),
                   "cuando": "Atrasado" if f and f < hoy and estado not in ("VALIDADO", "VALIDADO_INCOMPLETO") else (
                       "Hoy" if f == hoy else ("Mañana" if f == hoy + __import__("datetime").timedelta(days=1)
                                               else (f"{f:%d/%m}" if f else "—")))})
        out.append(gr)
    out.sort(key=lambda g: (0 if g["atrasado"] else 1, g["fecha"] or _d.max, g["cliente"].nombre if g["cliente"] else ""))
    return out


def _despacho_completo(secciones, otros=()):
    """V178: las OV de un mismo despacho (cliente, fecha comprometida y almacén) que no aparecen en ninguna sección
    (asignadas a otra persona o agregadas después con otra fecha de picking) se suman a la tarjeta del despacho, como en
    el picking conjunto. Las que ya salen en otra sección (hoy, mañana, día anterior) se quedan donde están (V128) y lo
    ya picado no se arrastra."""
    from ..services import picking_cliente as pc
    vistos = {t.id for _, _, ts in secciones for t in ts} | {t.id for t in otros}
    claves, out = set(), []
    for titulo, clave, ts in secciones:
        nuevas = list(ts)
        for t in ts:
            k = (t.order.customer_id, t.order.fecha_compromiso, t.warehouse_code)
            if not t.order.customer_id or not t.order.fecha_compromiso or k in claves:
                continue
            claves.add(k)
            for x in pc.tareas(*k):
                if x.id not in vistos and x.estado != "LISTO" and _con_pendiente(x):
                    vistos.add(x.id)
                    nuevas.append(x)
        out.append((titulo, clave, nuevas))
    return out


def _repicar(cambios_sap):
    """V250: productos que volvieron a 0 por un cambio de la OV en SAP (V237) y aún no se marcan «visto»: en el picking
    salen resaltados y parpadeando (rojo y verde) para que el auxiliar los vea enseguida."""
    out = []
    for a in cambios_sap or []:
        d = a.detalle or {}
        quitados = {c["producto"] for c in d.get("cambios") or [] if c.get("tipo") == "QUITADO"}
        for p in d.get("repicar") or []:  # V253: solo lo que de verdad volvió a 0 (no con pre-guía ni lo quitado)
            if p not in out and p not in quitados:
                out.append(p)
    return out


def _con_pendiente(t):
    """V128: un picking listo se muestra (cliente «Picado»); uno sin terminar cuyas OV ya no tienen nada pendiente (ya
    se despacharon en SAP) no se muestra: era «Nada pendiente por preparar en estas OV»."""
    if t.order.estado in ("CANCELADA", "CERRADA", "RECHAZADA", "REGULARIZADA_CERRADA", "BORRADOR"):
        return False  # V250: la OV anulada o cerrada ya no se pica (lo picado se avisa para devolver al rack)
    if t.estado == "LISTO" or any(l.activa and (l.cantidad or 0) - (l.despachado or 0) > 1e-9 for l in t.order.lines):
        return True
    # V280: «a pesar que se haga la guía, igual debe aparecer en el listado de picking: debe salir guiado»
    from ..services.picking_cliente import guiada
    return guiada(t.order)


def _habil_atras(ref, n):
    """V128: el n-ésimo día hábil de Almacén antes de ref (n=1: el día hábil anterior)."""
    from datetime import timedelta
    from ..services.calendar import day_factor, holidays
    from ..services.dias_no_laborables import es_no_laborable
    fer, d = holidays(), ref
    for _ in range(max(n, 0)):
        d -= timedelta(days=1)
        for _ in range(30):
            if day_factor(d, fer) > 0 and not es_no_laborable("Almacén", d):
                break
            d -= timedelta(days=1)
    return d


def _solo_ver_picking():
    """V125: quien solo consulta el picking (Calidad) no registra ni asigna."""
    return "picking.ver" in g.perms and not ({"preparacion.registrar", "picking.asignar", "tareas.ejecutar"} & set(g.perms))


@bp.route("/picking/adelantar", methods=["POST"])
@perm_required("picking.asignar")
def picking_advance():
    """V115: trae a hoy el picking programado para otro día (a veces se pica un día antes)."""
    from ..models import PickingTask
    from ..services import picking as pk
    ids = [int(x) for x in request.form.getlist("tid") if str(x).isdigit()]
    ts = [t for t in (db().get(PickingTask, i) for i in ids) if t is not None]
    return act(lambda: pk.adelantar(g.user, ts, f_date("fecha")),
               lambda m: f"Picking adelantado: {len(m)} OV para el {m[0].fecha:%d/%m/%Y}.",
               url_for("alm.picking_schedule", fecha=(f_date("fecha") or __import__("datetime").date.today()).isoformat()))


@bp.route("/picking/preprogramar", methods=["POST"])
@perm_required("picking.asignar")
def picking_preschedule():
    """V87: programa el picking de una OV lista que no lo tenía (p. ej. OV de entrega de una factura de reserva)."""
    from ..models import SalesOrder
    from ..services import picking as pk
    o = db().get(SalesOrder, int(request.form.get("oid") or 0)) or abort(404)

    def _do():
        n = pk.preschedule(o, g.user)
        if not n:
            raise BusinessError("La OV no está lista para preparar o ya tiene su picking programado.")
        return n
    return act(_do, lambda n: f"Picking programado para la OV {o.numero} ({len(n)} almacén(es)).", url_for("alm.picking_schedule"))


@bp.route("/picking/<int:tid>", methods=["GET", "POST"])
@perm_required("preparacion.registrar", "picking.asignar", "tareas.ejecutar", "picking.ver")
def picking_task(tid):
    from ..models import PickingTask
    from ..services import picking as pk
    from ..services.distribution import save_upload
    from ..services import picking_validacion as pv
    t = db().get(PickingTask, tid) or abort(404)
    solo_ver = _solo_ver_picking()
    if "picking.asignar" not in g.perms and g.user.id not in (t.asignados or []) and "picking.ver" not in g.perms:
        abort(403)
    if request.method == "GET" and "picking.asignar" not in g.perms and not solo_ver and t.order.fecha_compromiso:
        # V164: el auxiliar pica todas las OV del cliente juntas, en una sola pantalla
        return redirect(url_for("alm.picking_customer", cid=t.order.customer_id, fecha=t.order.fecha_compromiso.isoformat(),
                                almacen=t.warehouse_code) + "#formato")
    if request.method == "POST":
        if solo_ver:
            abort(403)
        f = request.form
        acc = f.get("accion")
        up = current_app.config["UPLOAD_DIR"]
        fn = {
            # V17: filas «+» (persona y si reporta en el sistema)
            "asignar": lambda: pk.assign(t, g.user, f.getlist("persona") if f.getlist("persona") else
                                         (f.getlist("grupo") if f.get("modo") == "grupo" else f.getlist("user_id")),
                                         f_date("fecha"), f.get("comentario", ""),
                                         [p for p, r in zip(f.getlist("persona"), f.getlist("reporta")) if r == "1"]),
            "iniciar": lambda: pk.start(t, g.user, save_upload(request.files.get("foto"), up, f"picking{t.id}_ini")),
            # obs. demo v0.7: el auxiliar solo llena «Despachado und»; lote, fechas y bultos salen del stock reservado
            "registrar": lambda: pk.record(t, g.user, f.get("line_id"), f_float("cantidad", True), f.get("lote", ""),
                                           *_fechas_sticker(f), bultos=f_float("bultos")),  # V240  # V18: los bultos los completa quien hace el picking
            "cambiar_lote": lambda: pk.change_lot(t, g.user, f.get("reservation_id"), f.get("lot_id"), f_float("cantidad"),
                                                  f.get("motivo", ""), f.get("observacion", "")),
            "agregar_lote": lambda: pk.add_lot(t, g.user, f.get("line_id"), f.get("lot_id"), f_float("cantidad"),
                                               f.get("observacion", "")),
            # V177: lote del sticker que no está en SAP ni en el módulo (por liquidar en SAP)
            "anotar_sticker": lambda: __import__("app.services.lote_por_liquidar", fromlist=["x"]).anotar(
                t, g.user, next((l for l in t.order.lines if str(l.id) == f.get("line_id", "")), None), f.get("lote", ""),
                f_date("fp"), f_date("fv"), f_float("cantidad"), f.get("observacion", "")),
            "listo": lambda: pk.finish(t, g.user, save_upload(request.files.get("foto"), up, f"picking{t.id}_fin"),
                                       f.get("observacion", ""), f.get("declarado") or None),
            # V18: la validación de la planificación también desde esta misma pantalla
            "validar_plan": lambda: __import__("app.services.orders", fromlist=["x"]).validate_picking_plan(t.order, g.user),
            # V157: validación final de lo picado (cuando no coincide con lo asignado)
            "validar_final": lambda: pv.validar(t, g.user, f_date("fecha_saldo"), f.get("comentario", ""),
                                                faltante=f.get("modo") == "FALTANTE", fecha_faltante=f_date("fecha_faltante")),
            "devolver": lambda: pv.devolver(t, g.user, f.get("motivo", "")),
            # V181: quien valida corrige al final lo picado (lote y cantidad)
            "corregir_picado": lambda: __import__("app.services.picking_correccion", fromlist=["x"]).corregir(
                t, g.user, f.get("record_id"), f.get("lote", ""), f.get("cantidad"), f.get("motivo", ""),
                f_date("fp"), f_date("fv")),
            # V195: el auxiliar pide corregir lo ya guardado; lo autoriza el líder u otro responsable
            "solicitar_correccion": lambda: __import__("app.services.picking_correccion", fromlist=["x"]).solicitar(
                t, g.user, f.get("record_id"), f.get("lote", ""), f.get("cantidad"), f_date("fp"), f_date("fv"),
                f.get("motivo", "")),
            "resolver_correccion": lambda: __import__("app.services.picking_correccion", fromlist=["x"]).resolver(
                t, g.user, f.get("sol_id"), f.get("aprobar") == "1", f.get("comentario", "")),
            "reprogramar": lambda: pv.reprogramar(t, g.user, f_date("fecha"), f.get("motivo", "")),
        }.get(acc) or abort(400)
        destino = url_for("alm.picking_task", tid=tid) + ("#formato" if acc in ("iniciar", "registrar", "cambiar_lote", "agregar_lote", "anotar_sticker") else "")
        volver = f.get("volver") or ""
        if volver.startswith("/") and not volver.startswith("//"):  # V164: desde la pantalla conjunta del cliente
            destino = volver
        msg = {"iniciar": "Picking iniciado: complete el formato de control de despacho.", "cambiar_lote": "Lote cambiado: formato y stock actualizados.",
               "listo": "Listo: lo picado queda por validar por el Líder Operativo antes de pasar al despacho.",
               "validar_final": "Picking validado: pasa al despacho.", "devolver": "Devuelto a los auxiliares para corregir.",
               "reprogramar": "OV reprogramada: se avisó al ejecutivo.",
               "corregir_picado": "Corrección guardada: se ajustaron la reserva, lo picado y la pre-guía.",
               "solicitar_correccion": "Corrección solicitada: le llega al Líder Operativo y a los responsables para autorizarla.",
               "resolver_correccion": "Solicitud resuelta.",
               "agregar_lote": "Lote adicional agregado: complete lo picado de ese lote.",
               "anotar_sticker": "Lote anotado como picado: se avisó a Operaciones, Logística y Producción para "
                                 "liquidarlo o trasladarlo en SAP. La guía espera hasta que SAP lo traiga.",
               "asignar": "Asignación guardada."}.get(acc, "Picking actualizado.")
        return act(fn, msg, destino)
    from ..models import PickingRecord
    from ..services.stock import line_reserved
    recs = list(db().execute(select(PickingRecord).where(PickingRecord.task_id == t.id).order_by(PickingRecord.id)).scalars())
    from collections import Counter
    from ..services.stock import free_qty
    plan = pk.schedule(g.user, t.fecha, t.fecha, t.warehouse_code) if "picking.asignar" in g.perms else []
    carga = Counter(i for x in plan for i in (x.asignados or []))
    from ..services.orders import order_weight_kg
    from ..services.core import param as _param
    kg_t = order_weight_kg(t.order, "solicitado")[0] or 0
    por_p = float(_param("picking_kg_por_persona", 3000) or 0)
    sugeridos = {"kg": kg_t, "personas": max(1, int(-(-kg_t // por_p)))} if por_p and kg_t else None
    lineas_esc, foto_ok, formatos = _datos_escaneo(t)  # V155: el escaneo va dentro del paso 2
    stk = _sticker([t], url_for("alm.picking_task", tid=t.id), "")  # V177
    from ..services import picking_correccion as pcorr
    ok_corr, por_corr = pcorr.puede_corregir(t)

    lotes_corr_rec = lambda line, actual="": _lotes_corr_rec(t, line, actual)  # V377: compartido
    cambios_sap = __import__("app.services.ov_cambios_sap", fromlist=["x"]).pendientes([t.order])  # V205
    return render_template("picking_task.html", cambios_sap=cambios_sap, repicar=_repicar(cambios_sap), stk=stk, corr={"ok": ok_corr, "motivo": por_corr},
                           lotes_corr=lotes_corr_rec, t=t, o=t.order, usuarios=pk.users_by_id(), personal=pk.staff_tarea(t),
                           sugeridos=sugeridos, lineas=lineas_esc, foto_ok=foto_ok, formatos=formatos,
                           recs=recs, line_reserved=line_reserved, plan=plan, carga=carga, motivos=pk.MOTIVOS_CAMBIO_LOTE,
                           opciones_lote=lambda l: pk.lot_options(t, l, todos=True), free=free_qty,
                           falta_reservar=lambda l: pk.falta_reservar(t, l),
                           etiquetas=__import__("app.services.etiquetas", fromlist=["x"]).para_orden(t.order),
                           hoy=__import__("datetime").date.today(),
                           avance=__import__("app.services.picking_validacion", fromlist=["x"]).avance(t.order),
                           comparar=__import__("app.services.picking_validacion", fromlist=["x"]).comparar)


def presentacion_de(descripcion):
    """V199: presentación y marca del producto (p. ej. «5 KG» · «COSECHA ANDINA») para que en MANUAL no se confundan
    5 KG con 500 G: se muestra en grande y se confirma al registrar."""
    from ..services.uploads import parse_presentation
    pres, kg = parse_presentation(descripcion or "")
    partes = [x.strip() for x in (descripcion or "").split(" - ") if x.strip()]
    marca = partes[-1] if len(partes) > 1 else ""
    from ..services.logos_marca import logo_de
    return {"txt": pres or "", "kg": kg or 0, "marca": marca, "logo": logo_de(marca),  # V210: logo de la marca
            "cls": "v199-grande" if (kg or 0) >= 1 else ("v199-chica" if kg else "")}


def _tareas_marcadas(ts, f):
    """V202: en «Asignar» se marcan las OV que van a esta(s) persona(s)."""
    if not f.get("con_tid"):
        return ts
    sel = [t for t in ts if str(t.id) in f.getlist("tid")]
    if not sel:
        raise BusinessError("Marque al menos una OV para asignar.")
    return sel


def _registros_para_corregir(ts):
    """V195: lo ya guardado de estas OV que el auxiliar puede pedir corregir (mientras se puede corregir)."""
    from ..models import PickingRecord
    from ..services.picking import _es_asignado
    from ..services.picking_correccion import puede_corregir
    if _solo_ver_picking():
        return []
    out = []
    for t in ts:
        if not _es_asignado(t, g.user) or not puede_corregir(t)[0]:
            continue
        pend = {x.get("record_id") for x in t.solicitudes or [] if x.get("estado") == "PENDIENTE"}
        for r in db().execute(select(PickingRecord).where(PickingRecord.task_id == t.id).order_by(PickingRecord.id)).scalars():
            out.append((r, t, r.id in pend))
    return out


def _sticker(ts, accion, volver, consolidado=False):
    """V177: productos con algo por picar, para anotar el lote del sticker que no está en el sistema."""
    from ..services.picking_validacion import por_validar
    if _solo_ver_picking():
        return None
    abiertas = [t for t in ts if t.estado == "EN_PROCESO" and not por_validar(t)]
    if not abiertas:
        return None
    productos, vistos = [], {}
    for t in abiertas:
        for l in t.order.lines:
            falta = max((l.cantidad or 0) - (l.despachado or 0) - (l.preparado or 0), 0)
            if not l.activa or falta <= 1e-9:
                continue
            if consolidado and l.product_code in vistos:
                vistos[l.product_code]["falta"] = round(vistos[l.product_code]["falta"] + falta, 6)
                continue
            p = {"valor": l.product_code if consolidado else l.id, "sku": l.product_code, "falta": round(falta, 6),
                 "texto": f"{l.product_code} {l.product.descripcion if l.product else ''}".strip()}
            vistos[l.product_code] = p
            productos.append(p)
    if not productos:
        return None
    return {"productos": productos, "campo": "producto" if consolidado else "line_id", "accion": accion, "volver": volver,
            "almacen": abiertas[0].warehouse_code,  # V218: «¿No encuentra el lote en ALM-001?»
            "check": url_for("alm.picking_find_lot", tid=abiertas[0].id)}


def _lotes_picados_fuera(vts, filas):
    """V350: «lo que es verdad es lo del escaneo (166047NH × 28 · 344047NH × 288)»: la vista manual arma sus filas con los
    lotes reservados; un lote picado que no estaba reservado no salía. Se agrega una fila (solo para ver) por cada lote
    realmente picado que no tenga fila, con lo picado y quién lo picó."""
    from ..models import PickingRecord
    from ..services import lotes as _lotes
    ya = {(f["producto"], (f["lote"] or "").strip().upper()) for f in filas}
    lineas = {l.id: (t, l) for t in vts for l in t.order.lines if l.activa}
    if not lineas:
        return []
    extra = {}
    for r in db().execute(select(PickingRecord).where(PickingRecord.line_id.in_(list(lineas)))).scalars():
        t, l = lineas[r.line_id]
        clave = (l.product_code, (r.lote or "").strip().upper())
        if clave in ya or any(p == clave[0] and _lotes.misma(x, clave[1]) for p, x in ya):
            continue
        f = extra.setdefault(clave, {"producto": l.product_code, "descripcion": (l.product.descripcion if l.product else ""),
                                     "lote": r.lote, "fp": r.fecha_produccion, "fv": r.fecha_venc, "ubicacion": "",
                                     "total": 0.0, "bultos": None, "hecho": 0.0, "pendiente": 0.0, "quien": {},
                                     "detalle": [], "variantes": [], "fechas_sticker": {}, "picado_fuera": True})
        f["total"] += r.cantidad or 0
        f["hecho"] += r.cantidad or 0
        if r.user is not None:
            f["quien"][r.user.nombre] = f["quien"].get(r.user.nombre, 0) + (r.cantidad or 0)
        d = next((x for x in f["detalle"] if x["ov"] == t.order.numero), None)
        if d is None:
            f["detalle"].append({"ov": t.order.numero, "cantidad": 0.0, "hecho": 0.0})
            d = f["detalle"][-1]
        d["cantidad"] += r.cantidad or 0
        d["hecho"] += r.cantidad or 0
    return sorted(extra.values(), key=lambda f: (f["producto"], f["lote"] or ""))


def _completar_guiada(ts, f, back):
    """V318/V363: «Completar lo que falta» de una OV ya guiada en SAP (picking normal y por peso)."""
    from ..services import picking_cliente as pc
    tc = next((t for t in ts if str(t.id) == f.get("tid", "")), None) or abort(404)
    return act(lambda: pc.completar_guiada(g.user, tc), "Listo: ya puedes picar lo que falta de esa OV.",
               back + f"?ov={tc.id}")


def _lotes_corr(t, line):  # V181: lotes para corregir: los de la línea y los demás del producto en el almacén
    from ..services import picking as pk
    out, vistos = [], set()
    for r in line.reservations:
        if r.estado == "ACTIVA" and r.lot is not None and r.lot.warehouse_code == t.warehouse_code and r.lot.id not in vistos:
            vistos.add(r.lot.id)
            out.append({"lote": r.lot.lote, "fp": r.lot.fecha_fab, "fv": r.lot.fecha_venc, "libre": None, "ok": True,
                        "motivo": "", "actual": False})
    for x in pk.lot_options(t, line, todos=True):
        if x["lot"].id not in vistos:
            vistos.add(x["lot"].id)
            out.append({"lote": x["lot"].lote, "fp": x["lot"].fecha_fab, "fv": x["lot"].fecha_venc, "libre": x["libre"],
                        "ok": x["ok"], "motivo": x["motivo"], "actual": False})
    return out


def _lotes_corr_rec(t, line, actual=""):
    xs = _lotes_corr(t, line)
    for x in xs:
        x["actual"] = __import__("app.services.lotes", fromlist=["x"]).misma(x["lote"], actual)
    if actual and not any(x["actual"] for x in xs):
        xs.insert(0, {"lote": actual, "fp": None, "fv": None, "libre": None, "ok": True, "motivo": "", "actual": True})
    return xs


def _picado_de(t):
    """V331: «el líder quiere el resumen de lo que realmente picaron, al costado y en color, para agilizar; los cambios en
    otra parte». Por producto: pedido, picado (de este picking) y sus lotes con cantidad y fechas."""
    from collections import OrderedDict
    from ..models import PickingRecord
    recs = list(db().execute(select(PickingRecord).where(PickingRecord.task_id == t.id)
                             .order_by(PickingRecord.id)).scalars())
    if not recs:
        recs = list(db().execute(select(PickingRecord).where(PickingRecord.order_id == t.order_id)
                                 .order_by(PickingRecord.id)).scalars())
    lineas = {l.id: l for l in t.order.lines}
    out = OrderedDict()
    for l in t.order.lines:
        if l.activa:
            out[l.id] = {"code": l.product_code, "desc": (l.product.descripcion if l.product else "")[:45],
                         "pedido": l.cantidad or 0, "despachado": l.despachado or 0, "_l": l,  # V356: todo lo pedido
                         "picado": 0.0, "lotes": OrderedDict()}
    for r in recs:
        x = out.get(r.line_id)
        if x is None:
            continue
        x["picado"] += r.cantidad or 0
        x.setdefault("recs", []).append(r)  # V377: para corregir con el lápiz
        if r.user is not None:  # V366: quién picó (dos auxiliares en la misma OV: cada uno con lo suyo)
            x.setdefault("quien", {})[r.user.nombre] = x.setdefault("quien", {}).get(r.user.nombre, 0) + (r.cantidad or 0)
        lt = x["lotes"].setdefault(r.lote, {"lote": r.lote, "cantidad": 0.0, "fv": r.fecha_venc})
        lt["cantidad"] += r.cantidad or 0
    for x in out.values():
        x["lotes"] = list(x["lotes"].values())
        _ob, hecho = __import__("app.services.picking_validacion", fromlist=["x"]).avance_linea(x["_l"])  # V356
        x["estado"] = "ok" if hecho >= _ob - 1e-6 else ("parcial" if hecho > 0 else "nada")
    return list(out.values())


@bp.route("/picking/cliente/<int:cid>/<fecha>/<almacen>", methods=["GET", "POST"])
@perm_required("preparacion.registrar", "picking.asignar", "tareas.ejecutar", "picking.ver")
def picking_customer(cid, fecha, almacen):
    """V43: un solo picking para todas las OV de un cliente con el mismo despacho (fecha y almacén)."""
    from datetime import date as _date
    from ..models import Customer
    from ..services import picking as pk
    from ..services import picking_cliente as pc
    from ..services.distribution import save_upload
    try:
        dia = _date.fromisoformat(fecha)
    except ValueError:
        abort(404)
    cli = db().get(Customer, cid) or abort(404)
    ts = pc.tareas(cid, dia, almacen)
    guiadas_fuera = pc.tareas_guiadas(cid, dia, almacen)  # V280: las ya despachadas con su guía también se ven
    if not ts:
        if guiadas_fuera and request.method == "GET":
            from flask import flash
            # V319: por qué no deja abrir: lo pedido, despachado y picado de cada OV guiada (si SAP la cerró, lo pedido
            # ya es igual a lo entregado y no queda saldo)
            det = []
            for tg in guiadas_fuera:
                o = tg.order
                ped = sum(l.cantidad or 0 for l in o.lines if l.activa)
                desp = sum(l.despachado or 0 for l in o.lines if l.activa)
                prep = sum(l.preparado or 0 for l in o.lines if l.activa)
                det.append(f"OV {o.numero}: {o.estado.lower().replace('_', ' ')} · pedido {ped:,.0f} · despachado "
                           f"{desp:,.0f} · picado {prep:,.0f}")
            flash(f"Todas las OV de este despacho ({len(guiadas_fuera)}) ya están guiadas ✅. " + "; ".join(det)
                  + ". Si a una aún le falta y aquí sale despachado igual a lo pedido, en SAP le cerraron el saldo.", "ok")
            return redirect(url_for("alm.picking_schedule"))
        abort(404)
    asigna = "picking.asignar" in g.perms
    if not asigna and not any(g.user.id in (t.asignados or []) for t in ts) and "picking.ver" not in g.perms:
        abort(403)
    if request.method == "POST" and _solo_ver_picking():
        abort(403)
    if not _solo_ver_picking() and pc.unir_nuevas(g.user, ts):  # V178: OV que llegaron con el picking ya iniciado
        db().commit()
    if request.method == "GET" and not _solo_ver_picking() and \
            any([pk.reanudar(x, g.user) for x in ts]):  # V231: lo que falta de un picking ya empezado: sin otra foto
        db().commit()
    # V264: en el almacén de materia prima y granel (1524) el auxiliar pica por peso, con calculadora (ALM-001 sigue igual)
    from ..services import picking_peso as ppeso
    # V284: para TODOS (también supervisión y quien asigna), salvo que pidan la pantalla normal (?modo=clasico)
    if request.method == "GET" and request.args.get("modo") != "clasico" and ppeso.es_almacen_peso(almacen):
        return redirect(url_for("alm.picking_weight", cid=cid, fecha=fecha, almacen=almacen))
    back = url_for("alm.picking_customer", cid=cid, fecha=fecha, almacen=almacen)
    # V180: al tocar una OV de «OV incluidas» se ve y se pica solo esa OV (primero el total, luego por OV)
    sel = next((t for t in ts if str(t.id) == (request.args.get("ov") or "")), None)
    vts = [sel] if sel is not None else ts
    back_v = back + (f"?ov={sel.id}" if sel is not None else "")
    sep = "&" if sel is not None else "?"
    if request.method == "POST":
        f = request.form
        up = current_app.config["UPLOAD_DIR"]
        acc = f.get("accion")
        if acc == "corregir_picado":  # V377: el líder corrige lo picado desde «Por validar» (lápiz por producto)
            tc = next((t for t in ts if str(t.id) == f.get("tid", "")), None) or abort(404)
            return act(lambda: __import__("app.services.picking_correccion", fromlist=["x"]).corregir(
                tc, g.user, f.get("record_id"), f.get("lote", ""), f.get("cantidad"), f.get("motivo", ""),
                f_date("fp"), f_date("fv")),
                "Corrección guardada: se ajustaron la reserva, lo picado y la pre-guía.", back_v + "#por-validar")
        if acc == "completar":  # V363 (V382: el mismo manejo que en 1524)
            return _completar_guiada(ts, f, back)
        fn = {
            "validar_plan": lambda: pc.validar_plan(g.user, ts),
            # V202: solo las OV marcadas (cada grupo de OV a su auxiliar)
            "asignar": lambda: pc.asignar(g.user, _tareas_marcadas(ts, f), f.getlist("persona"), None,
                                          f.get("comentario", ""), f.getlist("reporta")),
            "iniciar": lambda: pc.iniciar(g.user, ts, save_upload(request.files.get("foto"), up, f"pickcli{cid}_ini")),
            "registrar": lambda: pc.registrar(g.user, vts, f.get("producto", ""), f.get("lote", ""), f_float("cantidad", True),
                                              f_float("bultos"), *_fechas_sticker(f)),  # V228/V240: fechas del sticker
            # V209: lo que no tiene lote recomendado, con el lote que eligió el auxiliar
            "registrar_sin_lote": lambda: pc.registrar_sin_lote(g.user, vts, f.get("producto", ""),
                                                                f.get("lote_otro") or f.get("lote", "").split("|")[0],
                                                                f_float("cantidad", True), f_float("bultos"),
                                                                *_fechas_sticker(f, "lote")),  # V240
            # V229: casuísticas del picking (no hay en físico, sobrante, otra ubicación)
            "no_hay": lambda: __import__("app.services.picking_casos", fromlist=["x"]).no_hay(
                g.user, __import__("app.services.picking_casos", fromlist=["x"]).tarea_de(vts, f.get("producto", "")),
                f.get("producto", ""), f.get("lote", ""), f.get("nota", "")),
            "sobrante": lambda: __import__("app.services.picking_casos", fromlist=["x"]).sobrante(
                g.user, __import__("app.services.picking_casos", fromlist=["x"]).tarea_de(vts, f.get("producto", "")),
                f.get("producto", ""), f.get("lote", ""), f_float("cantidad"), f.get("nota", "")),
            "ilegible": lambda: __import__("app.services.picking_casos", fromlist=["x"]).ilegible(  # V230
                g.user, __import__("app.services.picking_casos", fromlist=["x"]).tarea_de(vts, f.get("producto", "")),
                f.get("producto", ""), f_float("cantidad"), f.get("nota", "")),
            "ubicacion_real": lambda: __import__("app.services.picking_casos", fromlist=["x"]).ubicacion_real(
                g.user, __import__("app.services.picking_casos", fromlist=["x"]).tarea_de(vts, f.get("producto", "")),
                f.get("producto", ""), f.get("lote", ""), f.get("ubicacion", "")),
            # V250: «Todo listo» cierra la OV que se está viendo (o, en «Total», las de esta persona)
            "listo": lambda: pc.finalizar(g.user, vts, save_upload(request.files.get("foto"), up, f"pickcli{cid}_fin"),
                                          f.get("observacion", ""), f.get("falta") == "1"),
            "anotar_sticker": lambda: pc.anotar_sticker(g.user, vts, f.get("producto", ""), f.get("lote", ""), f_date("fp"),
                                                        f_date("fv"), f_float("cantidad"), f.get("observacion", "")),
            # V196: validar o devolver todo el despacho del cliente de una vez
            "validar_todas": lambda: pc.validar_todas(g.user, ts, f.get("modo") != "SALDO", f_date("fecha_faltante"),
                                                      f_date("fecha_saldo"), f.get("comentario", "")),
            "devolver_todas": lambda: pc.devolver_todas(g.user, ts, f.get("motivo", "")),
        }.get(acc) or abort(400)
        msg = {"validar_plan": "Planificación validada para todas las OV.", "asignar": "Asignación guardada para todas las OV.", "iniciar": "Picking iniciado para todas las OV.",
               "registrar": "Registrado y repartido entre las OV.",
               "registrar_sin_lote": "Registrado con el lote elegido y repartido entre las OV.",
               "no_hay": "Registrado que no hay el lote en físico: se avisó a Inventarios.",
               "sobrante": "Sobrante registrado: queda la tarea de devolverlo a su ubicación.",
               "ubicacion_real": "Ubicación del lote actualizada.",
               "ilegible": "Registrado: separado a un costado para desmontaje (no se picó). Complete con otro lote.",
               "anotar_sticker": "Lote anotado como picado y repartido entre las OV: se avisó para liquidarlo o "
                                 "trasladarlo en SAP. La guía espera hasta que SAP lo traiga.",
               "validar_todas": "Despacho validado: las OV pasan al despacho y se generan sus pre-guías.",
               "devolver_todas": "Devuelto a los auxiliares para corregir.",
               "listo": "Listo: las OV quedan por validar por el Líder Operativo antes de pasar al despacho."}[acc]
        volver = f.get("volver") or ""
        dest = volver if volver.startswith("/") and not volver.startswith("//") else back_v + (
            sep + "modo=manual#formato" if acc in ("registrar", "registrar_sin_lote", "anotar_sticker", "no_hay", "sobrante",
                                                  "ubicacion_real", "ilegible") else ("#formato" if acc == "iniciar" else ""))
        return act(fn, msg, dest)  # V115: la asignación desde la lista de clientes vuelve a la lista
    filas = pc.consolidado(vts)
    from ..services.orders import prep_progress
    lineas_esc, foto_ok, formatos = _datos_escaneo_cliente(vts, filas, back_v)  # V164: escaneo de todas las OV juntas
    filas = filas + _lotes_picados_fuera(vts, filas)  # V350: también los lotes realmente picados que no estaban reservados

    def otro_lote(f):
        """V165: para completar una fila con otro lote del mismo producto: la OV y la reserva donde se cambia, lo que falta
        de esa reserva y los lotes que se pueden usar."""
        from ..services import lotes as _lotes
        for d in f["detalle"]:
            if d["cantidad"] - d["hecho"] <= 1e-9:
                continue
            tk = d["tarea"]
            line = next((l for l in tk.order.lines if l.id == d["line_id"]), None)
            r = next((r for r in (line.reservations if line else []) if r.estado == "ACTIVA" and r.lot is not None
                      and _lotes.misma(r.lot.lote, f["lote"])), None)
            if r is None:
                continue
            alt = [x for x in pk.lot_options(tk, line, todos=True) if x["lot"].id != r.lot_id]
            return {"tid": tk.id, "ov": tk.order.numero, "reservation_id": r.id, "pendiente": round(d["cantidad"] - d["hecho"], 6),
                    "alt": alt}
        return None
    stk = _sticker(vts, back_v, back_v + sep + "modo=manual#formato", consolidado=True)  # V177
    mis_recs = _registros_para_corregir(vts)  # V195
    prod_tot = {x["sku"]: {"picado": round(x.get("picado") or 0, 6), "pedido": round(x.get("pedido") or 0, 6),
                           "guiado_sap": bool(x.get("guiado_sap"))}
                for x in lineas_esc}  # V199: total picado del producto (todos los lotes, escaneo y manual)
    for _code, _d in prod_tot.items():  # V349: completo en CADA OV (no solo la suma)
        _ls = [l for t in vts for l in t.order.lines if l.activa and l.product_code == _code]
        _d["completo"] = bool(_ls) and all((l.preparado or 0) >= max((l.cantidad or 0) - (l.despachado or 0), 0) - 1e-6
                                            for l in _ls)
    cambios_sap = __import__("app.services.ov_cambios_sap", fromlist=["x"]).pendientes([x.order for x in ts])  # V205
    return render_template("picking_cliente.html", lotes_corr_rec=_lotes_corr_rec,
                           puede_corregir=__import__("app.services.picking_correccion", fromlist=["x"]).puede_corregir,
                           pendiente_linea=pc.pendiente_linea, saldo_guiada=pc.saldo_guiada, picado_de=_picado_de, guiadas_fuera=guiadas_fuera, es_guiada=pc.guiada, cambios_sap=cambios_sap, repicar=_repicar(cambios_sap), stk=stk, mis_recs=mis_recs, prod_tot=prod_tot, presentacion=presentacion_de, hoy=_date.today(), cli=cli, dia=dia, almacen=almacen, ts=ts, filas=filas, sin_lote=pc.sin_lote(vts),
                           t=ts[0], lineas=lineas_esc, foto_ok=foto_ok, formatos=formatos, motivos=pk.MOTIVOS_CAMBIO_LOTE,
                           esc_sumar=url_for("alm.picking_customer_scan", cid=cid, fecha=fecha, almacen=almacen,
                                             **({"ov": sel.id} if sel is not None else {})),
                           esc_clave=f"c{cid}-{fecha}-{almacen}" + (f"-ov{sel.id}" if sel is not None else ""),
                           sel=sel, back=back,
                           otro_lote=otro_lote, volver_url=back_v + sep + "modo=manual#formato",
                           res=pc.resumen(ts), asigna=asigna, personal=pk.staff_para(almacen, [t.order for t in ts]), usuarios=pk.users_by_id(),
                           avance={t.id: __import__("app.services.picking_validacion", fromlist=["x"]).avance(t.order) for t in ts})


@bp.route("/picking/formato")
@perm_required("preparacion.registrar", "picking.asignar", "tareas.ejecutar", "picking.ver")
def picking_format():
    """Formato 'Seguimiento de control de despacho de producto terminado' generado por el sistema."""
    from datetime import date
    from ..models import PickingTask
    from ..services import picking as pk
    tid = request.args.get("tid")
    if tid:
        t = db().get(PickingTask, int(tid)) or abort(404)
        tareas = [t]
        fecha = t.fecha
    else:
        try:
            fecha = date.fromisoformat(request.args.get("fecha") or date.today().isoformat())
        except ValueError:
            fecha = date.today()
        tareas = pk.schedule(g.user, fecha, fecha, request.args.get("almacen") or None,
                             solo_mios="picking.asignar" not in g.perms and "picking.ver" not in g.perms)
    usuarios = pk.users_by_id()
    encargados = sorted({usuarios[i].nombre for t in tareas for i in (t.asignados or []) if i in usuarios})
    return render_template("picking_format.html", filas=pk.format_rows(tareas), fecha=fecha, encargados=encargados, tareas=tareas,
                           almacenes=sorted({t.warehouse_code for t in tareas}), generado=datetime.now())


# ------------------- ingresos a almacén (ronda UX 24-oct-2026, sección 5) -------------------
@bp.route("/ingresos")
@perm_required("ingresos.ver")
def entries():
    """Ingresos de producto a almacén (liquidaciones de PT recibidas o por recibir) con su estado y motivo de observación."""
    from datetime import date, timedelta
    from ..models import Liquidation
    from .common import f_date
    desde = f_date("desde") or date.today() - timedelta(days=15)
    q = select(Liquidation).where(Liquidation.fecha >= desde).order_by(Liquidation.fecha.desc(), Liquidation.id.desc())
    estado = request.args.get("estado", "")
    rows = [l for l in db().execute(q.limit(300)).scalars() if not estado or l.estado == estado]
    return render_template("entries.html", rows=paginate(rows), desde=desde, estado=estado,
                           estados=["REGISTRADA", "BLOQUEADA", "RECIBIDA_COMPLETA", "RECIBIDA_FALTANTE", "RECIBIDA_SOBRANTE"])


# ------------------- conexión SAP Service Layer (ronda 26-oct-2026) -------------------
@bp.route("/cargas/sap", methods=["GET", "POST"])
@perm_required("stock.cargar", "ov.importar", "config.editar", "produccion.liquidar", "distribucion.documentos", "precios.editar",
               "clientes.canales")
def sap_sync():
    """Traer datos de SAP (solo lectura) y pasarlos por el flujo de cargas: validación, revisión y autorización."""
    from flask import current_app
    from ..services import sap_sl
    from ..services.uploads import SPECS
    if request.method == "POST":
        if request.form.get("accion") == "probar":
            return act(lambda: sap_sl.test_connection(), lambda r: f"Conexión con SAP correcta (versión {r['version'] or '-'}).",
                       url_for("alm.sap_sync"))
        if request.form.get("accion") == "canales_clientes":  # V148: solo lectura: ¿SAP guarda el canal del cliente?
            if not g.perms & {"precios.editar", "config.editar", "clientes.canales"}:
                abort(403)
            return act(lambda: sap_sl.canales_clientes(), lambda r: f"Se revisaron {r['muestra']} clientes de SAP.",
                       url_for("alm.sap_sync"))
        if request.form.get("accion") == "listas_precios":  # V139: solo lectura, para ver si el precio mínimo está en SAP
            if not g.perms & {"precios.editar", "config.editar"}:
                abort(403)
            return act(lambda: sap_sl.listas_precios(), lambda r: f"Se leyeron {len(r['listas'])} listas de precios de SAP "
                       f"(muestra de {r['muestra']} artículos).", url_for("alm.sap_sync"))
        tipo = request.form.get("tipo", "")
        if tipo == "FACTURAS":
            if "facturas.cargar" not in g.perms:
                abort(403)
        elif tipo == "SERVICIOS":
            if not g.perms & {"ov.importar", "produccion.liquidar", "distribucion.ver", "ov.ver"}:
                abort(403)
        elif tipo == "ORDENES":  # V29: órdenes de venta y de servicio del periodo (demanda)
            if not g.perms & {"ov.importar", "ov.ver", "demanda.analisis", "dashboard.ver"}:
                abort(403)
        elif tipo == "ACTUALIZAR":  # V31: «Actualizar con SAP» desde la barra superior
            if not g.perms & {"ov.ver", "ov.importar", "stock.ver", "distribucion.ver", "produccion.ver", "facturas.cargar"}:
                abort(403)
        elif tipo == "RESERVAS":  # V30: facturas de reserva sin entrega
            if not g.perms & {"facturas_reserva.ver", "facturas_reserva.aprobar"}:
                abort(403)
        elif tipo == "BALANCE_OF":  # V29: balance de peso de las órdenes de fabricación
            if not g.perms & {"produccion.ver", "produccion.liquidar"}:
                abort(403)
        elif tipo not in sap_sl.TIPOS_SAP or SPECS[tipo]["perm"] not in g.perms:
            abort(403)
        # 10-nov-2026: se trae en segundo plano; la pantalla se actualiza sola y muestra la carga al terminar
        app_obj = current_app._get_current_object()
        volver = request.form.get("volver", "")
        volver = volver if volver.startswith("/") and not volver.startswith("//") else url_for("alm.sap_sync")
        nombre = sap_sl.TIPOS_SAP.get(tipo) or sap_sl.EXTRAS.get(tipo, tipo)
        from ..services import sap_vigia
        if tipo == "ACTUALIZAR" and sap_vigia.vivo():  # V32: lo atiende el vigilante de SAP en segundos
            if sap_sl.job_state("ACTUALIZAR").get("estado") == "EN_CURSO":
                return act(lambda: None, "Ya se está actualizando con SAP; en unos segundos se ve el resultado.", volver)
            return act(lambda: sap_vigia.pedir_actualizacion(g.user),
                       "Actualizando con SAP: se trae solo lo que cambió; en unos segundos se ve el resultado.", volver)
        return act(lambda: sap_sl.sync_background(app_obj, tipo, g.user, current_app.config["UPLOAD_DIR"]),
                   f"Trayendo {nombre.lower()} de SAP… puede tardar unos minutos; esta página se actualiza sola.", volver)
    tipos = [(t, n) for t, n in sap_sl.TIPOS_SAP.items() if SPECS[t]["perm"] in g.perms]
    ult = {t: db().execute(select(UploadBatch).where(UploadBatch.archivo.like(f"SAP_SL_{t}_%"))
                           .order_by(UploadBatch.id.desc())).scalars().first() for t, _ in tipos}
    cfg = sap_sl.config()
    from ..models import SalesOrder
    ovs = list(db().execute(select(SalesOrder).where(SalesOrder.origen == "MODULO", SalesOrder.estado != "BORRADOR")
                            .order_by(SalesOrder.id.desc()).limit(500)).scalars())
    trabajos = {t: sap_sl.job_state(t) for t, _ in tipos}
    if "facturas.cargar" in g.perms:
        trabajos["FACTURAS"] = sap_sl.job_state("FACTURAS")
    return render_template("sap_sync.html", tipos=tipos, ult=ult, configurado=sap_sl.configured(), trabajos=trabajos,
                           en_curso=any(j.get("estado") == "EN_CURSO" for j in trabajos.values()),
                           ver_facturas="facturas.cargar" in g.perms,
                           url=cfg["url"], empresa=cfg["company"], estado=sap_sl.connection_state(),
                           cola=[o for o in ovs if sap_sl.pending_action(o)],
                           conflictos=[o for o in ovs if (o.sap_envio or {}).get("conflicto")],
                           ver_precios=bool(g.perms & {"precios.editar", "config.editar"}),
                           listas_precios=__import__("app.services.core", fromlist=["x"]).param("sap_listas_precios", {}) or {},
                           ver_canales="clientes.canales" in g.perms or bool(g.perms & {"precios.editar", "config.editar"}),
                           canales_sap=__import__("app.services.core", fromlist=["x"]).param("sap_canales_clientes", {}) or {})


@bp.route("/conteos/<int:cid>/excel")
@perm_required("stock.conteo", "stock.ver")
def count_excel(cid):
    """V15: diferencias del conteo físico para que SAP registre el ajuste (recuento de inventario)."""
    import io
    from flask import send_file
    from openpyxl import Workbook
    from openpyxl.styles import Font
    c = db().get(PhysicalCount, cid) or abort(404)
    wb = Workbook()
    ws = wb.active
    ws.title = f"Conteo {c.id}"
    ws.append([f"Conteo físico #{c.id} · almacén {c.warehouse_code} · {c.fecha:%d/%m/%Y} · {c.estado}"])
    ws.append(["Almacén", "Código", "Descripción", "Lote", "Cantidad SAP", "Conteo físico", "Recuento", "Diferencia",
               "Ajuste en SAP", "Comentario"])
    for c2 in ws[2]:
        c2.font = Font(bold=True)
    for ln in sorted(c.lines, key=lambda x: (x.product_code, x.lote)):
        fis = ln.fisico if ln.fisico is not None else None
        dif = round((fis or 0) - (ln.sap or 0), 4) if fis is not None else None
        p = db().get(Product, ln.product_code)
        ws.append([c.warehouse_code, ln.product_code, p.descripcion if p else "", ln.lote, ln.sap, fis, ln.recuento, dif,
                   ("Entrada" if dif and dif > 0 else "Salida" if dif and dif < 0 else "") if dif is not None else "sin contar",
                   ln.comentario])
    ws.freeze_panes = "A3"
    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return send_file(out, as_attachment=True, download_name=f"conteo_{c.id}_{c.warehouse_code}.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@bp.route("/cargas/sap/despachos")
@perm_required("ov.ver", "distribucion.ver", "stock.cargar", "ov.importar")
def sap_dispatch_check():
    """V26: OV abiertas de SAP frente a sus guías de SAP: despachos completos, incompletos o sin despacho."""
    from flask import Response
    from ..services import despachos_sap as ds
    clase = request.args.get("clase", "VENTA")
    clase = clase if clase in ("VENTA", "SERVICIO", "TODAS") else "VENTA"
    # V31: con el historial de SAP (desde julio) se ven las órdenes abiertas y cerradas, por mes
    from ..services import sap_v31
    mes = request.args.get("mes", "")
    situacion = request.args.get("sit", "ABIERTAS")
    situacion = situacion if situacion in ("ABIERTAS", "CERRADAS", "TODAS") else "ABIERTAS"
    if sap_v31.tiene_historial():
        from .common import _rango_lista
        f_desde, f_hasta, _orden = _rango_lista()  # V33: un solo filtro de fechas (emisión): desde/hasta o mes
        res = ds.conciliar_historial(mes if len(mes) == 7 else "", None if clase == "TODAS" else clase, situacion,
                                     f_desde, f_hasta)
    else:
        res = ds.conciliar(clase=None if clase == "TODAS" else clase)
    if request.args.get("salida") == "xlsx":
        return Response(ds.excel(res), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": "attachment; filename=ov_vs_guias_sap.xlsx"})
    estado = request.args.get("estado", "")
    filas = [f for f in res["filas"] if not estado or f["estado"] == estado or (estado == "ALERTA" and f["alertas"])]
    por_cliente = []
    if request.args.get("vista") == "cliente":  # V43: primero los clientes; al entrar, sus órdenes
        from collections import Counter, defaultdict
        gr = defaultdict(list)
        for f in filas:
            gr[f["cliente"] or "(sin cliente)"].append(f)
        por_cliente = sorted(({"cliente": c, "n": len(fs), "estados": Counter(f["estado"] for f in fs),
                               "alertas": sum(1 for f in fs if f["alertas"])} for c, fs in gr.items()),
                             key=lambda x: (-x["estados"].get("PARCIAL", 0) - x["estados"].get("SIN_DESPACHO", 0), x["cliente"]))
    from .common import paginate
    filas = paginate(filas)  # V32: listas largas con paginador
    from ..services import sap_sl
    job = sap_sl.job_state("SERVICIOS")
    from ..services.core import param
    return render_template("sap_despachos.html", res=res, filas=filas, estado=estado, job=job, clase=clase,
                           vista=request.args.get("vista", ""), por_cliente=por_cliente,
                           mes=mes, sit=situacion, meses=ds.meses_historial(), job_hist=sap_sl.job_state("ORDENES"),
                           series_servicio=param("sap_series_orden_servicio", []) or [],
                           configurado=sap_sl.configured())


# ------------------------------------------------------------------ V66: marcha blanca de almacén
@bp.route("/ov-cambio-sap/<int:aid>/visto", methods=["POST"])
@perm_required("picking.validar_final", "picking.asignar")
def ov_cambio_sap_visto(aid):
    """V205: quien valida marca como visto el cambio de SAP en una OV con el picking iniciado."""
    from ..services import ov_cambios_sap as ocs
    volver = request.form.get("volver") or ""
    dest = volver if volver.startswith("/") and not volver.startswith("//") else url_for("alm.ov_cambios_sap")
    return act(lambda: ocs.marcar_visto(g.user, aid), "Cambio marcado como visto.", dest)


@bp.route("/cambios-sap-ov")
@perm_required("ov.ver", "picking.validar_final", "almacen.consolidado")
def ov_cambios_sap():
    """V205: reporte de lo que Comercial cambió en SAP en las OV."""
    from ..services import ov_cambios_sap as ocs
    desde, hasta, q = f_date("desde"), f_date("hasta"), (request.args.get("q") or "").strip()
    filas = ocs.reporte(desde, hasta, q)
    if request.args.get("excel"):
        import io
        from flask import send_file
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Cambios de SAP en OV"
        ws.append(["Fecha", "OV", "Cliente", "Despacho", "Producto", "Cambio", "Antes", "Después", "Devolver al rack",
                   "Picking iniciado", "Visto por"])
        for f in filas:
            ws.append([f["ts"].strftime("%d/%m/%Y %H:%M"), f["ov"], f["cliente"], f["despacho"], f["producto"], f["tipo"],
                       f["antes"], f["despues"], f.get("devolver") or 0, "Sí" if f["picking"] else "No", f["visto"]])
        buf = io.BytesIO()
        wb.save(buf)
        return send_file(io.BytesIO(buf.getvalue()), as_attachment=True, download_name="cambios_sap_ov.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    return render_template("v205_cambios_sap.html", filas=filas, desde=desde, hasta=hasta, q=q,
                           nuevas=ocs.ov_nuevas(desde, hasta, q))  # V389: también las OV nuevas


@bp.route("/pendiente-producto")
@perm_required("almacen.consolidado", "produccion.ver", "ov.ver", "stock.ver")
def pending_by_product():
    """V197: por producto, lo pendiente por despachar, lo picado, el stock libre, lo en producción y lo que falta producir,
    con el detalle por cliente y OV."""
    from ..services import pendiente_producto as pp
    hasta = f_date("hasta")
    grupo = (request.args.get("grupo") or "").strip().upper()
    q = (request.args.get("q") or "").strip()
    cliente = (request.args.get("cliente") or "").strip()  # V208
    filas = pp.calcular(hasta, grupo if grupo in pp.GRUPOS else "", q, cliente)
    grupos_res, total = pp.resumen(filas)  # V200
    marcas_res = pp.por_marca(filas)  # V215
    comps, hay_bom = pp.componentes(filas)
    if request.args.get("excel"):
        import io
        from flask import send_file
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Por producto"
        ws.append(["Grupo", "Código", "Descripción", "Pedido sin despachar", "Ya picado", "Pendiente (sin lo picado)",
                   "Stock libre", "Programado (producción)", "En proceso ahora (partes)",
                   "Partes terminados sin liquidar (no se descuentan)", "A producir", "Valorizado S/", "Valorizado US$",
                   "Clientes"])
        for f in filas:
            ws.append([f["grupo"], f["codigo"], f["descripcion"], f["pendiente"], f["picado"], f["por_picar"], f["libre"],
                       f["en_produccion"], f["en_partes"], f["partes_terminados"], f["a_producir"],
                       f["valor"].get("SOLES", 0), f["valor"].get("DOLARES", 0),
                       "; ".join(f"{x['cliente']}: {x['por_picar']:g}" for x in f["por_cliente"])])
        wg = wb.create_sheet("Por grupo")
        wg.append(["Grupo", "Productos", "Pendiente", "Picado", "A producir", "kg pendiente", "kg a producir",
                   "Valorizado S/", "Valorizado US$"])
        for gr in grupos_res:
            wg.append([gr["grupo"], gr["productos"], gr["pendiente"], gr["picado"], gr["a_producir"], gr["kg_pendiente"],
                       gr["kg_a_producir"], gr["valor"].get("SOLES", 0), gr["valor"].get("DOLARES", 0)])
        wm = wb.create_sheet("Por marca y cliente")  # V215
        wm.append(["Marca", "Cliente", "OV", "Productos", "kg pendiente", "kg ya picado", "Valorizado S/", "Valorizado US$"])
        for m in marcas_res:
            wm.append([m["marca"], "SUBTOTAL", "", m["productos"], m["kg_por_picar"], m["kg_picado"],
                       m["valor"].get("SOLES", 0), m["valor"].get("DOLARES", 0)])
            for c in m["clientes"]:
                wm.append([m["marca"], c["cliente"], c["ovs"], c["productos"], c["kg_por_picar"], c["kg_picado"],
                           c["valor"].get("SOLES", 0), c["valor"].get("DOLARES", 0)])
        wc = wb.create_sheet("GR y MP necesarios")
        wc.append(["Grupo", "Componente", "Descripción", "Necesario", "Stock libre", "Falta", "UM", "Para", "Cálculo (kg y merma)"])
        for x in comps:
            wc.append([x["grupo"], x["codigo"], x["descripcion"], x["necesario"], x["libre"], x["falta"], x["um"],
                       ", ".join(x["para"]), " · ".join(x.get("merma") or [])])
        wd = wb.create_sheet("Detalle por cliente")
        wd.append(["Código", "Cliente", "OV", "Fecha de despacho", "Pedido", "Despachado", "Picado", "Pendiente",
                   "Pendiente sin lo picado"])
        for f in filas:
            for d in f["detalle"]:
                wd.append([f["codigo"], d["cliente"], d["ov"], d["fecha"], d["pedido"], d["despachado"], d["picado"],
                           d["pendiente"], d["por_picar"]])
        buf = io.BytesIO()
        wb.save(buf)
        return send_file(io.BytesIO(buf.getvalue()), as_attachment=True, download_name="pendiente_por_producto.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    from ..models import now as _now
    return render_template("v197_pendiente_producto.html", filas=filas, hasta=hasta, grupo=grupo, q=q, grupos=pp.GRUPOS,
                           cliente=cliente, marcas_res=marcas_res,
                           grupos_res=grupos_res, total=total, comps=comps, hay_bom=hay_bom, ahora=_now(),
                           tot={k: sum(f[k] for f in filas) for k in ("pendiente", "picado", "por_picar", "a_producir",
                                                                      "partes_terminados")})


@bp.route("/1524/produccion")
@perm_required("stock.ver", "produccion.materiales_plan", "picking.ver")
def mp_production():
    """V264: lo que Producción pide al almacén de materia prima (1524) y lo que hay que recibir y acomodar."""
    from ..services import almacen_1524 as a15
    from .common import f_date
    d = a15.resumen(g.user, request.args.get("almacen") or None, f_date("desde"), f_date("hasta"))
    if d is None:
        abort(404)
    return render_template("v264_1524_produccion.html", d=d, almacenes=a15.almacenes_mp())


@bp.route("/consolidado")
@perm_required("almacen.consolidado", "picking.ver")
def consolidated():
    """Consolidado del picking por sede, fecha, cliente, producto y almacén (como la tabla dinámica de Almacén), en
    pantalla, PDF y Excel."""
    import io
    from flask import send_file
    from ..models import Customer
    from ..services import almacen_v66 as av
    a = request.args
    # V128: «no debería decir desde hasta, solo filtro de fecha de despacho» (un día; desde/hasta siguen valiendo en enlaces)
    dia = f_date("fecha")
    d = av.consolidado(dia or f_date("desde") or date.today(), dia or f_date("hasta") or (None if f_date("desde") else date.today()),
                       a.get("cliente") or None, a.get("producto", ""),
                       a.get("almacen", ""), a.get("sede", ""), a.get("agrupar", "cliente"),
                       tipos=av.tipos_de_usuario(g.user))  # V258: el personal de 1524 solo ve GR, MP e insumos
    fmt = a.get("formato", "")
    if fmt in ("pdf", "xlsx"):
        cols, filas = av.tabla_pdf(d)
        titulo = (f"Consolidado del picking – despacho {d['desde']:%d/%m/%Y}" if d["desde"] == d["hasta"] else
                  f"Consolidado del picking {d['desde']:%d/%m/%Y} – {d['hasta']:%d/%m/%Y}")
        if fmt == "pdf":
            from ..services import pdfreport
            data = pdfreport.table_pdf(titulo, cols, filas, [f"{d['n_ovs']} OV · {d['kg']:,.2f} kg por preparar. "
                                                             f"Agrupado por {d['agrupar']}."])
            return send_file(io.BytesIO(data), as_attachment=True, download_name="consolidado_picking.pdf",
                             mimetype="application/pdf")
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Consolidado"
        ws.append(cols)
        for f in filas:
            ws.append(f)
        buf = io.BytesIO()
        wb.save(buf)
        return send_file(io.BytesIO(buf.getvalue()), as_attachment=True, download_name="consolidado_picking.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    clientes = list(db().execute(select(Customer).order_by(Customer.nombre)).scalars())
    almacenes = list(db().execute(select(Warehouse).where(Warehouse.habilitado.is_(True)).order_by(Warehouse.code)).scalars())
    return render_template("v66_consolidado.html", d=d, f=a, clientes=clientes, almacenes=almacenes,
                           estados_pedido=__import__("app.services.picking", fromlist=["x"]).ESTADO_PEDIDO,
                           asignar=_asignar_consolidado(d) if "picking.asignar" in g.perms else {})


def _asignar_consolidado(d):
    """V153/V154: «en el consolidado de picking un botón para asignar auxiliares de picking como el modal… en todos»:
    por cada cliente y fecha, sus OV, los almacenes del picking (tareas o reservas), quiénes ya están asignados y el
    personal que se puede asignar. Las OV sin tarea ni reserva piden el almacén del picking."""
    from collections import OrderedDict
    from ..services import picking as pk
    if d.get("agrupar") != "cliente":
        return {}
    por_numero = {f["o"].numero: f["o"] for f in d["filas"]}
    defecto = (g.user.almacen or "").strip() or "ALM-001"
    out = {}
    for i, gr in enumerate(d["grupos"]):
        ords = [por_numero[n] for n in sorted(gr["ovs"]) if n in por_numero]
        if not ords:
            continue
        whs, ya, pend, sin_alm, hicieron = [], [], 0, False, []
        for o in ords:
            ts = pk.tasks_of(o)
            for t in ts:
                if t.warehouse_code not in whs:
                    whs.append(t.warehouse_code)
                hicieron += [x for x in (t.asignados or []) if x not in hicieron]  # V238: también quien ya terminó
                if t.estado != "LISTO":
                    pend += 1
                    ya += [x for x in (t.asignados or []) if x not in ya]
            if not ts:
                rw = pk._warehouses(o)
                whs += [w for w in rw if w not in whs]
                sin_alm = sin_alm or not rw
                pend += 1
        personal = OrderedDict((w, pk.staff_para(w, ords)) for w in (whs or [defecto]))  # V373: AB, ambos almacenes
        if sin_alm and defecto not in personal:
            personal[defecto] = pk.staff_para(defecto, ords)
        out[i] = {"cid": ords[0].customer_id, "fecha": gr["clave"][1], "ovs": [o.numero for o in ords],
                  "sin_asignar": [o.numero for o in ords if pk.sin_asignar(o)],  # V189: botón en color de alerta
                  "por_validar": [o.numero for o in ords if pk.por_validar_lider(o)],  # V220
                  "personal": personal, "ya": ya, "pendientes": pend, "sin_almacen": sin_alm, "defecto": defecto,
                  "hicieron": hicieron, "estado": pk.estado_pedido(ords)}  # V238
    return out


@bp.route("/consolidado/asignar-automatico", methods=["POST"])
@perm_required("picking.asignar")
def consolidated_auto_assign():
    """V189: «un botón donde mandar asignar automáticamente los pedidos… solo asigna para la fecha donde está situado»."""
    from ..services import almacen_v66 as av
    from ..services import picking as pk
    f = request.form
    dia = f_date("fecha") or date.today()
    d = av.consolidado(dia, dia, f.get("cliente") or None, f.get("producto", ""), f.get("almacen", ""), f.get("sede", ""),
                       "cliente", tipos=av.tipos_de_usuario(g.user))  # V258
    por_numero = {x["o"].numero: x["o"] for x in d["filas"]}
    grupos = [[por_numero[n] for n in sorted(gr["ovs"]) if n in por_numero] for gr in d["grupos"]]
    volver = f.get("volver") or ""
    dest = volver if volver.startswith("/") and not volver.startswith("//") else url_for("alm.consolidated", fecha=dia.isoformat())
    return act(lambda: pk.asignar_automatico(g.user, [x for x in grupos if x], f.get("almacen", "")),
               lambda r: f"Asignación automática del {dia:%d/%m/%Y}: {r['asignadas']} OV asignada(s)."
               + (f" Sin personal en turno para: {', '.join(r['sin_personal'])}." if r["sin_personal"] else ""), dest)


@bp.route("/consolidado/asignar", methods=["POST"])
@perm_required("picking.asignar")
def consolidated_assign():
    """V154: asigna el picking de las OV de un cliente desde el consolidado (crea la tarea si aún no tiene)."""
    from ..models import SalesOrder
    from ..services import picking as pk
    f = request.form
    ords = [o for o in (db().execute(select(SalesOrder).where(SalesOrder.numero == n)).scalars().first()
                        for n in f.getlist("ov")) if o is not None]
    volver = f.get("volver") or ""
    dest = volver if volver.startswith("/") and not volver.startswith("//") else url_for("alm.consolidated")
    if not ords:  # V202
        return act(lambda: (_ for _ in ()).throw(BusinessError("Marque al menos una OV para asignar.")), "", dest)
    return act(lambda: pk.asignar_consolidado(g.user, ords, f.getlist("persona"), f.get("almacen", "")),
               lambda r: f"Picking asignado ({r['tareas']} tarea(s)" + (f", {r['creadas']} nueva(s)" if r["creadas"] else "")
               + ").", dest)


@bp.route("/pedidos-ultima-hora", methods=["GET", "POST"])
@perm_required("almacen.validar_ov_tardia")
def late_orders():
    from ..models import SalesOrder
    from ..services import almacen_v66 as av
    if request.method == "POST":
        o = db().get(SalesOrder, int(request.form.get("oid") or 0)) or abort(404)
        aprobar = request.form.get("aprobar") == "1"
        return act(lambda: av.validar(g.user, o, aprobar, request.form.get("comentario", "")),
                   "Pedido validado: ya se puede preparar." if aprobar else "Pedido observado: se avisó a Comercial.",
                   url_for("alm.late_orders"))
    return render_template("v66_ultima_hora.html", rows=av.por_validar())


# ------------------------------------------------------------------ V70: semáforo de inventarios y rotación
@bp.route("/semaforo", methods=["GET", "POST"])
@login_required
def stock_light():
    """Semáforo de inventarios: lo ven todos los perfiles. V130: el modelo de Gerencia por lote (por stock = tiempo en
    almacén, y por vencimiento) y la capacidad por almacén; el de abastecimiento (cobertura de OV) sigue en su pestaña."""
    from ..services import semaforo as sem
    a = request.args
    vista = a.get("vista") or ("abastecimiento" if any(a.get(k) for k in ("estado", "familia", "tipo")) else "stock")
    if vista in ("stock", "vencimiento", "capacidad") or request.method == "POST":
        return _semaforo_lotes(vista)
    d = sem.semaforo(familia=a.get("familia", ""), q=(a.get("q") or "").strip(), tipo=a.get("tipo", ""))
    estado = a.get("estado", "")
    filas = [f for f in d["filas"] if not estado or f["estado"] == estado]
    if a.get("formato") == "xlsx":
        import io
        from flask import send_file
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Semaforo"
        ws.append(["Estado", "Familia", "Código", "Descripción", "Tipo", "UM", "Stock", "OV abiertas", "OV vencidas", "Llegadas",
                   "Saldo", "Venta mensual", "Stock de seguridad", "Plazo días", "Cobertura días", "Sin stock el", "Próx. llegada",
                   "Compra/producción mínima", "Saldo kg"])
        for f in filas:
            ws.append([sem.NOMBRE[f["estado"]], f["familia"], f["code"], f["descripcion"], f["tipo"], f["um"], f["stock"], f["ov"],
                       f["ov_vencidas"], f["llegadas"], f["saldo"], f["venta_mes"], f["seguridad"], f["plazo_dias"],
                       f["cobertura_dias"], f["sin_stock"], f["proxima_llegada"], f["compra_minima"], f["kg"]["saldo"]])
        buf = io.BytesIO()
        wb.save(buf)
        return send_file(io.BytesIO(buf.getvalue()), as_attachment=True, download_name=f"semaforo_{date.today():%Y%m%d}.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    return render_template("v70_semaforo.html", d=d, filas=paginate(filas, 60), f=a, nombre=sem.NOMBRE, vista="abastecimiento")


def _semaforo_lotes(vista):
    """V130: semáforo por lote (stock / vencimiento) y capacidad por almacén, en pantalla y Excel."""
    from ..services import semaforo_lotes as sl
    a = request.args
    alcance = a.get("alcance") or "EXTERNOS"
    if request.method == "POST":
        f = request.form
        return act(lambda: sl.guardar_capacidad(g.user, f.get("code", ""), f_float("capacidad"), f.get("tipo", ""),
                                                f.get("observacion", "")),
                   "Capacidad del almacén guardada.", url_for("alm.stock_light", vista="capacidad", alcance=alcance))
    con_costo = "costos.ver" in g.perms
    almacenes = list(db().execute(select(Warehouse).where(Warehouse.habilitado.is_(True)).order_by(Warehouse.code)).scalars())
    cap = sl.capacidad(alcance)
    d = sl.lotes(vista if vista != "capacidad" else "stock", alcance, a.get("q", ""), a.get("nivel", ""), con_costo=con_costo,
                 ver_cero=a.get("ceros") == "1")  # V167: los lotes en cero van ocultos
    if a.get("formato") == "xlsx":  # V131: el mismo formato del modelo de Gerencia (semáforo + capacidad por almacén)
        import io
        from flask import send_file
        return send_file(io.BytesIO(sl.excel_gerencia(d, cap, con_costo)), as_attachment=True,
                         download_name=f"SEMAFORO_DE_INVENTARIO_{date.today():%Y%m%d}.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if vista == "capacidad":
        return render_template("v130_semaforo_lotes.html", vista=vista, cap=cap, f=a, alcance=alcance,
                               almacenes=almacenes, puede_cap=bool({"config.editar", "almacen.capacidad"} & set(g.perms)))
    return render_template("v130_semaforo_lotes.html", vista=vista, d=d, filas=paginate(d["filas"], 80), f=a,
                           alcance=alcance, almacenes=almacenes, con_costo=con_costo, niveles=sl.NIVELES)


@bp.route("/rotacion-analisis")
@perm_required("stock.ver", "rotacion.ver", "tablero.empresa", "demanda.ver")
def rotation_analysis():
    """Cómo ha rotado una familia: venta mensual vs el año anterior, picos, presentaciones preferidas, clientes
    habituales y ocasionales, y el stock de seguridad que debería tener."""
    from ..services import charts
    from ..services import semaforo as sem
    a = request.args
    d = sem.rotacion(a.get("familia", ""), code=(a.get("code") or "").strip().upper())
    etiquetas = [m[5:] + "/" + m[2:4] for m in d["meses"]]
    graf = charts.columns(etiquetas, [("Últimos 12 meses (kg)", d["serie"]), ("Año anterior (kg)", d["serie_ant"])], "kg",
                          title="Venta mensual en kg")
    return render_template("v70_rotacion.html", d=d, graf=graf, f=a)


@bp.route("/indicadores")
@perm_required("almacen.indicadores")
def indicators():
    """V70: indicadores de pedidos y operación de Almacén (Líder, Asistente, Supervisor y Coordinador)."""
    from ..services import indicadores_almacen as ia
    return render_template("v70_indicadores.html", d=ia.tablero())


@bp.route("/carga", methods=["GET", "POST"])
@perm_required("picking.asignar", "distribucion.carga", "distribucion.ver", "distribucion.entrega", "tareas.ejecutar",
               "distribucion.programar")
def loading():
    """V70: aviso de carga. El chofer avisa que la unidad está lista (limpia y dentro del almacén 1560 o 1524); al
    almacén que corresponde le llega la alerta; Almacén responde a quién asignó el traslado y la carga y sube las
    fotos del antes y el después y el video."""
    from ..models import Route, User
    from ..services import carga_v70 as cv
    from ..services.distribution import save_evidences
    if request.method == "GET" and g.user.role_code == "CONDUCTOR":  # V143: el chofer usa una sola pantalla
        return redirect(url_for("dist.my_route"))
    if request.method == "POST":
        f = request.form
        r = db().get(Route, int(f.get("rid") or 0)) or abort(404)
        acc = f.get("accion")
        back = url_for("alm.loading") + f"#ruta{r.id}"
        if acc == "lista":
            return act(lambda: cv.unidad_lista(g.user, r, f.get("limpia") == "1", f.get("ubicacion"), f.get("otra", ""),
                                               f.get("nota", "")),
                       "Aviso enviado: Almacén recibió la alerta para trasladar y cargar.", back)
        if acc == "responder":
            return act(lambda: cv.responder(g.user, r, f.getlist("asignados"), f.get("nota", "")),
                       "Respuesta enviada al chofer: traslado y carga iniciados.", back)
        if acc == "novedad":
            return act(lambda: cv.reportar_novedad(g.user, r, f.get("tipo"), f.get("cantidad"), f.get("order_line_id"),
                                                   f.get("producto", ""), f.get("nota", "")),
                       "Novedad reportada: Almacén recibió la alerta; la salida espera a que se resuelva.", back)
        if acc == "resolver_novedad":
            return act(lambda: cv.resolver_novedad(g.user, r, f.get("n"), f.get("nota", "")), "Novedad resuelta.", back)
        if acc == "obs_calidad":  # V74: observación de calidad del producto (Calidad aprueba la salida)
            return act(lambda: cv.reportar_obs_calidad(g.user, r, f.get("texto", ""), f.get("ov", "")),
                       "Observación enviada a Calidad: la unidad sale cuando Calidad la apruebe.", back)
        if acc == "obs_calidad_decision":
            return act(lambda: cv.resolver_obs_calidad(g.user, r, f.get("n"), f.get("decision") == "aprueba", f.get("nota", "")),
                       "Decisión de Calidad registrada.", back)
        if acc == "evidencia":
            def _ev():
                arch = save_evidences(request.files.getlist("archivos"), current_app.config["UPLOAD_DIR"],
                                      f"carga{r.id}_{f.get('etapa', '')}", videos=True)
                return cv.subir_evidencia(g.user, r, f.get("etapa"), arch, f.get("nota", ""))
            return act(_ev, "Evidencia de la carga guardada.", back)
        abort(400)
    rutas = cv.de_hoy()
    personal = list(db().execute(select(User).where(User.activo.is_(True)).order_by(User.nombre)).scalars())
    personal = [u for u in personal if u.role_code in ("AUX_ALMACEN", "MONTACARGUISTA", "LIDER_ALMACEN", "ASIST_ALMACEN",
                                                       "SUPERV_ALMACEN", "AUX_DESPACHO")]
    from ..services.ov_sap import guias_de
    guias = guias_de([st.order for r in rutas for st in r.stops])
    from ..services.ruta_chofer_v73 import certificados_de
    from ..services import ruta_chofer_v73 as _rc  # V99: cada ruta con la misma vista de «Mi ruta» (ruta de práctica)
    vistas = {r.id: _rc.vista_ruta(r, g.user) for r in rutas}
    return render_template("v70_carga.html", vistas=vistas, pasos=_rc.PASOS, rutas=rutas, personal=personal, cv=cv, etapas=cv.ETAPAS, guias=guias,
                           certs_ov=certificados_de(rutas),
                           es_chofer=lambda r: r.driver is not None and r.driver.user_id == g.user.id)


@bp.route("/fuera-horario", methods=["GET", "POST"])
@perm_required("ov.aprobar_fuera_horario", "ov.decision_gg", "ov.crear", "ov.modificar", "almacen.validar_ov_tardia",
               "almacen.indicadores")
def out_of_hours():
    """V70: OV ingresadas fuera del horario: solicitud de Comercial, aprobación del Jefe de Operaciones, elevación a
    Gerencia General y lista para Almacén."""
    from ..models import SalesOrder
    from ..services import fuera_horario as fh
    if request.method == "POST":
        f = request.form
        o = db().get(SalesOrder, int(f.get("oid") or 0)) or abort(404)
        acc = f.get("accion")
        c = f.get("comentario", "")
        back = url_for("alm.out_of_hours")
        fns = {"solicitar": lambda: fh.solicitar(g.user, o, c),
               "aprobar": lambda: fh.decidir_jo(g.user, o, True, c), "desestimar": lambda: fh.decidir_jo(g.user, o, False, c),
               "elevar": lambda: fh.elevar(g.user, o, c),
               "aprobar_gg": lambda: fh.decidir_gg(g.user, o, True, c), "rechazar_gg": lambda: fh.decidir_gg(g.user, o, False, c)}
        if acc not in fns:
            abort(400)
        return act(fns[acc], f"OV {o.numero}: listo.", back)
    return render_template("v70_fuera_horario.html", d=fh.listado(), nombre=fh.NOMBRE)


# ------------------------------------------------------------------ V82: desembalaje de PT
@bp.route("/desembalajes", methods=["GET", "POST"])
@perm_required("desembalaje.registrar", "desembalaje.ejecutar", "calidad.liberar", "stock.ver")
def unpackings():
    """Registro de lo que se desembala (PT que vuelve a proceso) con sus lotes de origen y el lote resultante."""
    from ..models import Unpacking
    from ..services import desembalaje as dsb
    if request.method == "POST":
        f = request.form
        holder = {}

        def _reg():
            holder["u"] = dsb.registrar(g.user, f.get("motivo", ""), list(zip(f.getlist("d_lot"), f.getlist("d_cant"))),
                                        f.get("producto_destino", ""), f.get("warehouse_destino", ""), f.get("detalle", ""),
                                        f.get("ov", ""))
        resp = act(_reg, "Desembalaje registrado.", url_for("alm.unpackings"))
        if holder.get("u") is not None and holder["u"].id:
            return redirect(url_for("alm.unpacking_detail", uid=holder["u"].id))
        return resp
    est = request.args.get("estado", "")
    q = select(Unpacking).order_by(Unpacking.id.desc())
    if est:
        q = q.where(Unpacking.estado == est)
    rows = list(db().execute(q).scalars())
    whs = list(db().execute(select(Warehouse).where(Warehouse.habilitado.is_(True)).order_by(Warehouse.prioridad)).scalars())
    pts = [{"c": p.code, "d": p.descripcion or ""} for p in db().execute(select(Product).where(Product.tipo == "PT")
                                                                        .order_by(Product.code)).scalars()]
    dests = list(db().execute(select(Product).where(Product.tipo.in_(("GR", "MP"))).order_by(Product.code)).scalars())
    return render_template("v82_desembalajes.html", rows=rows, motivos=dsb.MOTIVOS, estados=dsb.ESTADOS, whs=whs,
                           pts=pts, dests=dests, est=est)


@bp.route("/desembalajes/lotes")
@perm_required("desembalaje.registrar")
def unpacking_lots():
    """Lotes de un PT en todos los almacenes, con lo que se puede desembalar y la sugerencia de granel o MP (receta)."""
    from flask import jsonify
    from ..services import desembalaje as dsb
    from ..services.parte import insumos_sugeridos
    from ..services.stock import free_qty
    from ..services.v30 import ubicaciones_de
    code = (request.args.get("producto") or "").split(" ")[0].strip().upper()
    out = []
    for l in db().execute(select(StockLot).where(StockLot.product_code == code, StockLot.cantidad > 0)
                          .order_by(StockLot.warehouse_code, StockLot.lote)).scalars():
        libre = free_qty(l) if l.estado == "DISPONIBLE" else max(l.cantidad - dsb.retenido(l), 0)
        out.append({"id": l.id, "lote": l.lote, "almacen": l.warehouse_code, "estado": l.estado, "cantidad": l.cantidad,
                    "libre": round(libre, 3), "vence": l.fecha_venc.isoformat() if l.fecha_venc else "",
                    "ubicacion": " · ".join(x["ubicacion"] for x in ubicaciones_de(l))})
    sug = insumos_sugeridos(code) or []
    return jsonify({"lotes": out, "sugerencia": [{"code": x.get("code"), "descripcion": x.get("descripcion", "")}
                                                 for x in sug if isinstance(x, dict)][:3]})


@bp.route("/desembalajes/<int:uid>", methods=["GET", "POST"])
@perm_required("desembalaje.registrar", "desembalaje.ejecutar", "calidad.liberar", "stock.ver")
def unpacking_detail(uid):
    from ..models import Unpacking
    from ..services import desembalaje as dsb
    u = db().get(Unpacking, uid) or abort(404)
    back = url_for("alm.unpacking_detail", uid=uid)
    if request.method == "POST":
        f = request.form
        acc = f.get("accion")
        if acc == "calidad":
            return act(lambda: dsb.decidir_calidad(g.user, u, f.get("aprobar") == "1", f.get("comentario", "")),
                       "Decisión de Calidad registrada.", back)
        if acc == "ejecutar":
            return act(lambda: dsb.ejecutar(g.user, u, f.get("kg"), f.get("lote", ""), f.get("merma"), f.get("empaque", ""),
                                            f.get("observacion", "")),
                       lambda l: f"Desembalaje registrado: lote {l.lote} de {l.product_code} pendiente de liberación de Calidad.",
                       back)
        if acc == "anular":
            return act(lambda: dsb.anular(g.user, u, f.get("motivo", "")), "Desembalaje anulado.", back)
    return render_template("v82_desembalaje.html", u=u, motivos=dsb.MOTIVOS, estados=dsb.ESTADOS,
                           dest=db().get(Product, u.producto_destino))


# ------------------------------------------------------------------ V86: etiqueta del lote con código de barras y picking con escaneo
@bp.route("/lote/<int:lot_id>/etiqueta")
@perm_required("stock.ver", "preparacion.registrar", "calidad.ver")
def lot_label(lot_id):
    """Etiqueta imprimible del lote con su código de barras (SKU|LOTE) para escanearla en el picking."""
    from ..models import StockLot
    from ..services import codigo_barras as cb
    lot = db().get(StockLot, lot_id) or abort(404)
    copias = max(1, min(request.args.get("copias", 1, type=int) or 1, 50))
    try:
        codigo = cb.svg(cb.contenido_lote(lot))
    except ValueError as e:
        from flask import flash  # (faltaba: un lote con datos que no caben en el código daba error 500)
        flash(f"No se puede generar el código de barras: {e}", "error")
        return redirect(url_for("alm.stock"))
    return render_template("v86_etiqueta_lote.html", lot=lot, codigo=codigo, copias=copias)


@bp.route("/picking/<int:tid>/escanear")
@perm_required("preparacion.registrar", "picking.asignar", "tareas.ejecutar")
def picking_scan(tid):
    """Picking con escaneo: la cámara del celular (o una pistola lectora) lee la etiqueta del lote; el módulo valida que
    el producto y el lote sean los de la OV y registra lo picado en el mismo formato del picking."""
    from ..models import PickingTask
    from ..services import picking as pk
    t = db().get(PickingTask, tid) or abort(404)
    if "picking.asignar" not in g.perms and g.user.id not in (t.asignados or []):
        abort(403)
    lineas, foto_ok, formatos = _datos_escaneo(t)
    return render_template("v86_picking_escaneo.html", t=t, o=t.order, lineas=lineas, foto_ok=foto_ok, formatos=formatos,
                           motivos=pk.MOTIVOS_CAMBIO_LOTE)


@bp.route("/picking/<int:tid>/buscar-lote")
@perm_required("preparacion.registrar", "picking.asignar", "tareas.ejecutar", "picking.ver")
def picking_find_lot(tid):
    """V157: al escanear un lote (o un código) que no es de esta OV: de qué producto es, para avisar en grande que se
    está picando otra presentación. Solo lectura."""
    from ..models import PickingTask, Product, StockLot
    from sqlalchemy import func
    t = db().get(PickingTask, tid) or abort(404)
    if "picking.asignar" not in g.perms and g.user.id not in (t.asignados or []) and "picking.ver" not in g.perms:
        abort(403)
    lote = (request.args.get("lote") or "").strip().upper()[:60]
    sku = (request.args.get("sku") or "").strip().upper()[:40]
    ean = "".join(ch for ch in (request.args.get("ean") or "") if ch.isdigit())[:14]
    out = {"lotes": [], "producto": None, "ean": None}
    if ean:  # V159: de qué producto es un EAN-13 / EAN-14 (tabla GS1 ↔ SAP de Configuración)
        from ..models import ProductGTIN
        gt = db().get(ProductGTIN, ean) or next((x for x in db().execute(select(ProductGTIN)).scalars()
                                                 if x.gtin.lstrip("0") == ean.lstrip("0")), None)
        if gt is not None:
            p = db().get(Product, gt.product_code) if gt.product_code else None
            out["ean"] = {"gtin": gt.gtin, "tipo": gt.tipo, "sku": gt.product_code,
                          "descripcion": p.descripcion if p else f"{gt.marca} {gt.descripcion} {gt.contenido} {gt.unidad}".strip()}
        if (gt is None or not gt.product_code) and len(ean) >= 8:  # V228: EAN no registrado: avisa a Sistemas
            from ..services import alerts as _al
            pedidos = ", ".join(sorted({l.product_code for l in t.order.lines if l.activa}))[:200]
            _al.emit("PICKING_EAN_NO_REGISTRADO", f"EAN no registrado: {ean}",
                     f"{g.user.nombre} escaneó el código {ean} en el picking de la OV {t.order.numero} "
                     f"({t.order.customer.nombre if t.order.customer else '-'}), que pide {pedidos}. "
                     + ("Está en la tabla GS1 sin código SAP. " if gt is not None else "No está en la tabla GS1 ↔ SAP. ")
                     + "Regístrelo (Configuración → tabla GS1) para que no vuelva a pasar.",
                     "PickingTask", t.id, creado_por=g.user, dedup_key=f"EAN_NOREG:{ean}")
            db().commit()
            out["avisado_sistemas"] = True
    if lote:
        for x in db().execute(select(StockLot).where(func.upper(StockLot.lote) == lote, StockLot.cantidad > 0)
                              .order_by(StockLot.id).limit(10)).scalars():
            out["lotes"].append({"sku": x.product_code, "descripcion": x.product.descripcion if x.product else "",
                                 "lote": x.lote, "almacen": x.warehouse_code, "estado": x.estado})
    if sku:
        p = db().get(Product, sku)
        if p is not None:
            out["producto"] = {"sku": p.code, "descripcion": p.descripcion}
    if lote and request.args.get("sticker"):  # V177: ¿el lote del sticker está en el sistema para este producto?
        from ..services import lote_por_liquidar as lpl
        from ..services import lotes as _lotes
        prod = (request.args.get("producto") or "").strip()
        x = lpl.en_sistema(prod, t.warehouse_code, lote)
        out["en_sistema"] = {"lote": x.lote, "estado": x.estado, "cantidad": x.cantidad,  # V247: sus fechas de SAP
                             "fp": x.fecha_fab.strftime("%d/%m/%Y") if x.fecha_fab else "",
                             "fv": x.fecha_venc.strftime("%d/%m/%Y") if x.fecha_venc else ""} if x is not None else None
        if x is not None:  # V226: está en SAP, pero ya no queda stock de SAP para esta OV: se anota lo que excede
            from ..services.picking_cliente import _lineas_producto
            lineas_p = [l for tt, l in _lineas_producto([t], prod)] or [l for l in t.order.lines if l.product_code == prod]
            disp = sum(lpl.disponible_en(t, l, x) for l in lineas_p)
            if disp <= 1e-9:
                out["falta_stock"] = {"lote": x.lote, "sap": x.cantidad, "almacen": t.warehouse_code,
                                      "fp": x.fecha_fab.isoformat() if x.fecha_fab else "",
                                      "fv": x.fecha_venc.isoformat() if x.fecha_venc else ""}
                out["en_sistema"] = None
            else:
                out["en_sistema"]["disponible"] = disp
        o2 = lpl.en_otro_almacen(prod, t.warehouse_code, lote) if x is None else None  # V218
        if o2 is not None:
            from ..models import Warehouse as _W
            w2 = db().get(_W, o2.warehouse_code)
            out["en_otro_almacen"] = {"lote": o2.lote, "almacen": o2.warehouse_code, "nombre": w2.nombre if w2 else "",
                                      "cantidad": o2.cantidad, "destino": t.warehouse_code,
                                      "fp": o2.fecha_fab.isoformat() if o2.fecha_fab else "",
                                      "fv": o2.fecha_venc.isoformat() if o2.fecha_venc else ""}
        ya = next((y for y in db().execute(select(StockLot).where(StockLot.product_code == prod,
                                                                  StockLot.warehouse_code == t.warehouse_code,
                                                                  StockLot.estado == lpl.ESTADO)).scalars()
                   if _lotes.misma(y.lote, lote)), None)
        out["anotado"] = {"lote": ya.lote, "fp": ya.fecha_fab.isoformat() if ya.fecha_fab else "",
                          "fv": ya.fecha_venc.isoformat() if ya.fecha_venc else ""} if ya is not None else None
    return out


def _quien_pico(recs, line_id):
    """V194: «que figure qué usuario picó cada SKU» (a veces el mismo picking es de varios): cantidad por persona."""
    out = {}
    for rec in recs:
        if rec.line_id == line_id and rec.user is not None:
            out[rec.user.nombre] = round(out.get(rec.user.nombre, 0) + (rec.cantidad or 0), 6)
    return {k: v for k, v in out.items() if v > 1e-9}


def _datos_escaneo(t):
    """V155: lo que necesita el escaneo (también dentro del paso 2 del picking): líneas de la OV con sus lotes
    reservados y válidos y sus EAN, y si está configurada la lectura de la etiqueta con foto."""
    from ..models import PickingRecord
    from ..services import picking as pk
    recs = list(db().execute(select(PickingRecord).where(PickingRecord.order_id == t.order_id)).scalars())  # V187
    lineas = []
    for l in t.order.lines:
        if not l.activa:
            continue
        lotes = sorted({r.lot.lote for r in l.reservations if r.estado == "ACTIVA" and r.lot is not None})
        opciones = pk.lot_options(t, l, todos=True)
        validos = sorted({x["lot"].lote for x in opciones if x.get("ok")})
        # V155: FP, FV y condición de cada lote del producto, para comparar con lo que se lee del sticker
        info = {}
        for r in l.reservations:
            if r.estado == "ACTIVA" and r.lot is not None:
                info[r.lot.lote] = {"fp": _iso(r.lot.fecha_fab), "fv": _iso(r.lot.fecha_venc), "estado": "RESERVADO",
                                    "motivo": ""}
        for x in opciones:
            info.setdefault(x["lot"].lote, {"fp": _iso(x["lot"].fecha_fab), "fv": _iso(x["lot"].fecha_venc),
                                            "estado": "VALIDO" if x.get("ok") else "NO", "motivo": x.get("motivo") or ""})
        for x in opciones:  # V157: el id del lote, para «Cambiar de lote» desde el escaneo
            info[x["lot"].lote]["lot_id"] = x["lot"].id
        for r in l.reservations:  # V240: el mismo lote con varias FP/FV en SAP: se elige la del sticker
            if r.estado == "ACTIVA" and r.lot is not None and r.lot.variantes and r.lot.lote in info:
                info[r.lot.lote]["variantes"] = list(r.lot.variantes)
        for x in opciones:
            if x["lot"].variantes and x["lot"].lote in info:
                info[x["lot"].lote]["variantes"] = list(x["lot"].variantes)
        # V157: reservas de este almacén con lo que falta picar de cada una (para cambiar de lote desde el escaneo)
        hechos = {}
        for rec in recs:
            if rec.line_id == l.id:
                hechos[rec.lote.upper()] = hechos.get(rec.lote.upper(), 0) + (rec.cantidad or 0)
        picados = {}  # V171: lo picado por lote (se muestra debajo de la barra)
        for rec in recs:
            if rec.line_id == l.id:
                picados[rec.lote] = round(picados.get(rec.lote, 0) + (rec.cantidad or 0), 6)
        reservas = [{"id": r.id, "lote": r.lot.lote, "pendiente": round(max((r.cantidad or 0) - hechos.get(r.lot.lote.upper(), 0), 0), 6)}
                    for r in l.reservations if r.estado == "ACTIVA" and r.lot is not None and r.lot.warehouse_code == t.warehouse_code]
        # V159: ubicación de cada lote (para elegir el lote del sticker después de escanear el EAN)
        from ..services.picking_cliente import _ubic
        lotes_obj = {r.lot.lote: r.lot for r in l.reservations if r.estado == "ACTIVA" and r.lot is not None}
        lotes_obj.update({x["lot"].lote: x["lot"] for x in opciones})
        for k, lo in lotes_obj.items():
            if k in info:
                info[k]["ubicacion"] = _ubic(lo)
                info[k]["stock"] = lo.cantidad
        lineas.append({"id": l.id, "sku": l.product_code, "descripcion": l.product.descripcion if l.product else "",
                       "pedido": __import__("app.services.picking_validacion", fromlist=["x"])._objetivo(l),
                       "picado": l.preparado or 0, "reservados": lotes, "validos": validos,
                       "lotes_info": info, "reservas": reservas, "picados": picados,
                       "quien": _quien_pico(recs, l.id),  # V194: qué usuario picó cada SKU
                       # V199: lo picado de este producto, para editarlo o eliminarlo (solo de picking en proceso)
                       "registros": [{"id": rec.id, "lote": rec.lote, "cantidad": rec.cantidad, "ov": t.order.numero,
                                      "quien": rec.user.nombre if rec.user else ""}
                                     for rec in recs if rec.line_id == l.id and rec.task_id == t.id],
                       "upb": (l.product.unidades_por_bulto if l.product else None) or None})
    from ..services import etiquetas_rf as et  # V116: el EAN de cada producto (tabla GS1) y la lectura de la etiqueta con foto
    gt = et.gtins_de({x["sku"] for x in lineas})
    und = et.unidades_por_codigo({x["sku"] for x in lineas})  # V163: cuánto suma cada escaneo
    for x in lineas:
        x["gtins"] = gt.get(x["sku"], [])
        x["por_codigo"] = und.get(x["sku"], {})
    return lineas, et.configurado(), et.FORMATOS


def _iso(d):
    return d.isoformat() if d else ""


def _lineas_escaneo(t):
    from ..services import etiquetas_rf as et
    from ..services import picking as pk
    lineas = []
    for l in t.order.lines:
        if not l.activa:
            continue
        lineas.append({"id": l.id, "sku": l.product_code, "descripcion": l.product.descripcion if l.product else "",
                       "reservados": sorted({r.lot.lote for r in l.reservations if r.estado == "ACTIVA" and r.lot is not None}),
                       "validos": sorted({x["lot"].lote for x in pk.lot_options(t, l, todos=True) if x.get("ok")})})
    gt = et.gtins_de({x["sku"] for x in lineas})
    for x in lineas:
        x["gtins"] = gt.get(x["sku"], [])
    return lineas


@bp.route("/picking/cliente/<int:cid>/<fecha>/<almacen>/peso", methods=["GET", "POST"])
@perm_required("preparacion.registrar", "picking.asignar", "tareas.ejecutar", "picking.ver")
def picking_weight(cid, fecha, almacen):
    """V264: picking por peso del almacén de materia prima y granel (1524): lote de SAP + calculadora de sacos."""
    from datetime import date as _date
    from ..models import Customer, PickingRecord
    from ..services import picking_cliente as pc
    from ..services import picking_peso as ppeso
    try:
        dia = _date.fromisoformat(fecha)
    except ValueError:
        abort(404)
    cli = db().get(Customer, cid) or abort(404)
    if not ppeso.es_almacen_peso(almacen):
        return redirect(url_for("alm.picking_customer", cid=cid, fecha=fecha, almacen=almacen))
    ts = pc.tareas(cid, dia, almacen)
    if not ts:
        abort(404)
    if "picking.asignar" not in g.perms and not any(g.user.id in (t.asignados or []) for t in ts) and "picking.ver" not in g.perms:
        abort(403)
    back = url_for("alm.picking_weight", cid=cid, fecha=fecha, almacen=almacen)
    # V288: «también puede picar por OV»: ?ov=<tarea> muestra y registra solo esa OV
    sel = next((t for t in ts if str(t.id) == (request.values.get("ov") or "")), None)
    vts = [sel] if sel is not None else ts
    back_v = back + (f"?ov={sel.id}" if sel is not None else "")
    if request.method == "POST":
        if _solo_ver_picking():
            abort(403)
        f = request.form
        if f.get("accion") == "completar":  # V318: completar la OV ya guiada que aún tiene saldo
            return _completar_guiada(ts, f, back)
        if f.get("accion") == "anotar":  # V372: no hay stock en SAP en el almacén: se anota (como en el picking normal)
            return act(lambda: pc.anotar_sticker(g.user, vts, f.get("producto", ""), f.get("lote", ""), f_date("fp"),
                                                 f_date("fv"), f_float("cantidad"), "Sin stock en SAP en el almacén"),
                       "Anotado: se avisa para regularizarlo en SAP.", back_v + "#p-" + f.get("producto", ""))
        if f.get("accion") == "cantidad":  # V371: AB y lo que no es MP/GR: solo la cantidad
            return act(lambda: ppeso.registrar_cantidad(g.user, vts, f.get("producto", ""), f_float("cantidad")),
                       lambda q: f"Guardado: {q:g} picado de {f.get('producto', '')}.",
                       back_v + "#p-" + f.get("producto", ""))
        if f.get("accion") != "peso":
            abort(400)
        return act(lambda: ppeso.registrar(g.user, vts, f.get("producto", ""), f.get("lot_id"), f_float("kg"),
                                           f_float("sacos"), f_date("fp"), f_date("fv"),
                                           f.get("lote_txt")),
                   lambda q: f"Guardado: {q:g} picado de {f.get('producto', '')}.", back_v + "#p-" + f.get("producto", ""))
    recs = list(db().execute(select(PickingRecord).where(PickingRecord.task_id.in_([t.id for t in vts]))
                             .order_by(PickingRecord.id)).scalars())
    from ..services.picking_cliente import guiada as _guiada
    return render_template("v264_picking_peso.html", con_calculadora=ppeso.con_calculadora, cli=cli, dia=dia, almacen=almacen, ts=ts, res=pc.resumen(ts),
                           prods=ppeso.productos(vts), recs=recs, back=back, sel=sel, back_v=back_v, guiada=_guiada, saldo_guiada=pc.saldo_guiada,
                           avance={t.id: __import__("app.services.picking_validacion", fromlist=["x"]).avance(t.order) for t in ts},
                           url_cliente=url_for("alm.picking_customer", cid=cid, fecha=fecha, almacen=almacen),
                           solo_ver=_solo_ver_picking(), asignado=any(g.user.id in (t.asignados or []) for t in ts))


@bp.route("/picking/cliente/<int:cid>/<fecha>/<almacen>/escaneo", methods=["POST"])
@perm_required("preparacion.registrar", "picking.asignar", "tareas.ejecutar")
def picking_customer_scan(cid, fecha, almacen):
    """V164: cada escaneo de la pantalla conjunta del cliente suma (o se quita) y se reparte entre sus OV."""
    from datetime import date as _date
    from flask import jsonify
    from ..services import picking_cliente as pc
    try:
        dia = _date.fromisoformat(fecha)
    except ValueError:
        abort(404)
    ts = pc.tareas(cid, dia, almacen)
    if not ts:
        abort(404)
    if "picking.asignar" not in g.perms and not any(g.user.id in (t.asignados or []) for t in ts):
        abort(403)
    if _solo_ver_picking():
        abort(403)
    f = request.form
    try:
        pc.unir_nuevas(g.user, ts)  # V178
        sel = [t for t in ts if str(t.id) == (request.args.get("ov") or "")]  # V180: picking de una sola OV
        ts = sel or ts
        if f.get("accion") == "quitar":
            r = pc.escaneo_quitar(g.user, ts, f.get("line_id", ""), f.get("lote", ""), f_float("unidades", True))
        else:  # V240: FP/FV del sticker cuando el lote tiene varias en SAP
            if f.get("variante_elegida") == "1" and not f.get("fp") and not f.get("fv"):
                g.variante_sin_fechas = True  # V253
            r = pc.escaneo_sumar(g.user, ts, f.get("line_id", ""), f.get("lote", ""), f_float("unidades", True),
                                 f_date("fp"), f_date("fv"))
        db().commit()
        return jsonify(r)
    except BusinessError as e:
        db().rollback()
        return jsonify({"ok": False, "error": str(e)}), 400


def _fechas_sticker(f, campo="variante"):
    """V228/V240: FP y FV del sticker: las escritas a mano o, si no, la variante elegida del lote («FP|FV» o
    «LOTE|FP|FV»)."""
    fp, fv = f_date("fp"), f_date("fv")
    partes = (f.get(campo) or "").split("|")
    if len(partes) >= 2 and not fp and not fv:
        from ..services.picking import _d
        fp, fv = _d(partes[-2]), _d(partes[-1])
        if not partes[-2].strip() and not partes[-1].strip():
            g.variante_sin_fechas = True  # V253: eligió la parte del lote sin fechas en SAP
    return fp, fv


def _datos_escaneo_cliente(ts, filas, volver):
    """V164: los datos del escaneo por producto para todas las OV del cliente (lo reservado en este almacén)."""
    por = {}
    foto_ok, formatos = False, {}
    for t in ts:
        lineas, foto_ok, formatos = _datos_escaneo(t)
        for l in lineas:
            x = por.setdefault(l["sku"], {"id": l["sku"], "sku": l["sku"], "descripcion": l["descripcion"], "pedido": 0.0,
                                          "picado": 0.0, "reservados": [], "validos": [], "lotes_info": {}, "reservas": [],
                                          "upb": l.get("upb"), "gtins": l.get("gtins", []), "por_codigo": l.get("por_codigo", {})})
            for k, v in (l.get("lotes_info") or {}).items():
                if k not in x["lotes_info"] or v.get("estado") == "RESERVADO":
                    x["lotes_info"][k] = v
            x["reservados"] = sorted(set(x["reservados"]) | set(l.get("reservados", [])))
            x["validos"] = sorted(set(x["validos"]) | set(l.get("validos", [])))
            for r in l.get("reservas", []):
                x["reservas"].append(dict(r, url=url_for("alm.picking_task", tid=t.id), volver=volver + "#formato"))
            x.setdefault("picados", {})
            for k, v in (l.get("picados") or {}).items():
                x["picados"][k] = round(x["picados"].get(k, 0) + v, 6)
            x.setdefault("registros", [])  # V199
            x["registros"] += l.get("registros", [])
            x.setdefault("quien", {})  # V194
            for k, v in (l.get("quien") or {}).items():
                x["quien"][k] = round(x["quien"].get(k, 0) + v, 6)
    from ..services.picking_validacion import _objetivo  # V169: lo pedido (la reserva sigue a lo picado)
    for t in ts:
        for l in t.order.lines:
            if l.activa and l.product_code in por:
                ob = _objetivo(l)
                if ob <= 1e-9 and (l.preparado or 0) > 1e-9 and (l.despachado or 0) > 1e-9:
                    # V354: «28 de 0»: la OV ya tiene guía en SAP por lo picado (lo entregado se resta de lo pedido);
                    # lo picado que ya salió cuenta también en lo pedido → «28 de 28»
                    ob = min(l.preparado or 0, l.cantidad or 0)
                    por[l.product_code]["guiado_sap"] = True
                por[l.product_code]["pedido"] += ob
                por[l.product_code]["picado"] += l.preparado or 0
                po = por[l.product_code].setdefault("por_ov", {})  # V178: cuánto se picó de cada OV
                po[t.order.numero] = round(po.get(t.order.numero, 0) + (l.preparado or 0), 6)
    return list(por.values()), foto_ok, formatos


@bp.route("/picking/registro/<int:rid>/editar", methods=["POST"])
@perm_required("preparacion.registrar", "picking.asignar", "tareas.ejecutar")
def picking_record_edit(rid):
    """V199: el auxiliar edita (lote y cantidad) o elimina (cantidad 0) lo que ya picó, mientras pica."""
    from flask import jsonify
    from ..models import PickingRecord, PickingTask
    from ..services import picking_correccion as pcorr
    rec = db().get(PickingRecord, rid) or abort(404)
    t = db().get(PickingTask, rec.task_id) if rec.task_id else None
    if t is None:
        abort(404)
    if _solo_ver_picking():
        abort(403)
    f = request.form
    try:
        pcorr.editar_auxiliar(t, g.user, rid, f.get("lote", ""), f.get("cantidad"))
        db().commit()
        return jsonify({"ok": True})
    except BusinessError as e:
        db().rollback()
        return jsonify({"ok": False, "error": str(e)}), 400


@bp.route("/picking/<int:tid>/escaneo", methods=["POST"])
@perm_required("preparacion.registrar", "picking.asignar", "tareas.ejecutar")
def picking_scan_add(tid):
    """V163: cada escaneo suma (o el último se quita) al lote confirmado, como en el supermercado. Devuelve el avance."""
    from flask import jsonify
    from ..models import PickingTask
    from ..services import picking as pk
    t = db().get(PickingTask, tid) or abort(404)
    if "picking.asignar" not in g.perms and g.user.id not in (t.asignados or []):
        abort(403)
    if _solo_ver_picking():
        abort(403)
    f = request.form
    try:
        if f.get("accion") == "quitar":
            r = pk.escaneo_quitar(t, g.user, f.get("line_id"), f.get("lote", ""), f_float("unidades", True))
        else:  # V240: FP/FV del sticker cuando el lote tiene varias en SAP
            if f.get("variante_elegida") == "1" and not f.get("fp") and not f.get("fv"):
                g.variante_sin_fechas = True  # V253
            r = pk.escaneo_sumar(t, g.user, f.get("line_id"), f.get("lote", ""), f_float("unidades", True),
                                 f_date("fp"), f_date("fv"))
        db().commit()
        return jsonify(r)
    except BusinessError as e:
        db().rollback()
        return jsonify({"ok": False, "error": str(e)}), 400


@bp.route("/picking/<int:tid>/leer-etiqueta", methods=["POST"])
@perm_required("preparacion.registrar", "picking.asignar", "tareas.ejecutar")
def picking_read_label(tid):
    """V116: lee con una foto la etiqueta (PT unidad, PT paquete o GR/MP) y devuelve lo leído emparejado con la OV, para
    que la persona lo valide antes de registrar (no registra nada)."""
    from flask import jsonify
    from ..models import PickingTask
    from ..services import etiquetas_rf as et
    t = db().get(PickingTask, tid) or abort(404)
    if "picking.asignar" not in g.perms and g.user.id not in (t.asignados or []):
        abort(403)
    arch = request.files.get("foto")
    if arch is None or not arch.filename:
        return jsonify({"ok": False, "error": "Tome la foto de la etiqueta."}), 400
    ext = os.path.splitext(arch.filename)[1].lower() or ".jpg"
    import tempfile
    fd, path = tempfile.mkstemp(suffix=ext if ext in et.TIPOS else ".jpg")
    os.close(fd)
    try:
        arch.save(path)
        r = et.leer(path, request.form.get("formato", ""), _lineas_escaneo(t))
        return jsonify({"ok": True, **r})
    except BusinessError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


# ------------------------------------------------------------------ V88: probar el escaneo (celular o pistola RF)
_RF_PERMS = ("stock.ver", "preparacion.registrar", "picking.asignar", "tareas.ejecutar", "calidad.ver", "produccion.ver")
RF_DEMO = "PRUEBA-RF|LOTE-PRUEBA-01"  # código ficticio de la etiqueta de práctica


@bp.route("/escaneo-prueba")
@perm_required(*_RF_PERMS)
def scan_practice():
    """V88: «quiero poder probar lo del celular escanear como RF». Página de práctica: se escanea con la cámara del
    celular o con una pistola lectora (RF, que escribe el código y Enter) y el módulo dice qué es lo leído (producto,
    lote, almacén, ubicación, estado). No registra nada: sirve para probar el equipo y capacitar antes del picking."""
    from ..services import codigo_barras as cb
    lotes = list(db().execute(select(StockLot).where(StockLot.cantidad > 0).order_by(StockLot.id.desc()).limit(8)).scalars())
    return render_template("v88_escaneo_prueba.html", demo=RF_DEMO, demo_svg=cb.svg(RF_DEMO), lotes=lotes)


@bp.route("/escaneo-prueba/leer")
@perm_required(*_RF_PERMS)
def scan_practice_read():
    """Qué es el código leído (solo consulta, JSON)."""
    from flask import jsonify
    from ..services import codigo_barras as cb
    from ..services.v30 import ubicaciones_de
    texto = (request.args.get("codigo") or "").strip()[:120]
    if not texto:
        return jsonify({"ok": False, "mensaje": "No se leyó ningún código."})
    if texto.upper() == RF_DEMO:
        return jsonify({"ok": True, "demo": True, "mensaje": "✓ Etiqueta de práctica leída correctamente: el equipo "
                                                                "escanea bien. (Código ficticio: no es un lote real.)"})
    sku, lote = cb.leer(texto)
    p = db().get(Product, sku) if sku else None
    if p is None:
        from ..models import ProductGTIN  # EAN/GTIN del producto (Excel GS1)
        gt = db().get(ProductGTIN, texto) if texto.isdigit() else None
        ean = db().get(Product, gt.product_code) if gt is not None else None
        if ean is None:
            return jsonify({"ok": False, "mensaje": f"✗ «{texto}» no es un producto del maestro. Las etiquetas del lote "
                                                    "llevan «SKU|LOTE»."})
        p, lote = ean, ""
    out = {"ok": True, "sku": p.code, "descripcion": p.descripcion, "tipo": p.tipo or "", "lote": lote, "lotes": []}
    if not lote:
        out["mensaje"] = f"✓ Producto {p.code} · {p.descripcion}. La etiqueta no trae el lote (en el picking se pide el lote)."
        return jsonify(out)
    norm = lambda s: "".join(ch for ch in str(s).upper() if ch.isalnum())  # noqa: E731
    ls = [l for l in db().execute(select(StockLot).where(StockLot.product_code == p.code)).scalars()
          if norm(l.lote) == norm(lote)]
    for l in ls:
        out["lotes"].append({"almacen": l.warehouse_code, "cantidad": l.cantidad, "estado": ESTADOS_LABEL.get(l.estado, l.estado),
                             "fv": l.fecha_venc.strftime("%d/%m/%Y") if l.fecha_venc else "",
                             "ubicaciones": ", ".join(u["ubicacion"] + (f" ({u['cantidad']:g})" if u["cantidad"] else "")
                                                      for u in ubicaciones_de(l))})
    if ls:
        out["mensaje"] = f"✓ {p.code} · lote {lote}: {len(ls)} registro(s) en el módulo."
    else:
        out["ok"] = False
        out["mensaje"] = f"⚠ {p.code} existe, pero el lote {lote} no está en el inventario del módulo."
    return jsonify(out)


# ------------------------------------------------------------------ V133: informe de recepción de contenedores
@bp.route("/contenedores")
@perm_required("contenedores.registrar")
def containers():
    """Informes de recepción de contenedores (CP-LOG-001): lista con filtros y relación en Excel."""
    from ..services import contenedores as cs
    a = request.args
    filas = cs.listar(f_date("desde"), f_date("hasta"), a.get("q", ""), a.get("almacen", ""))
    if a.get("formato") == "xlsx":
        import io
        from flask import send_file
        return send_file(io.BytesIO(cs.excel_lista(filas)), as_attachment=True,
                         download_name=f"contenedores_{date.today():%Y%m%d}.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    almacenes = list(db().execute(select(Warehouse).where(Warehouse.habilitado.is_(True)).order_by(Warehouse.code)).scalars())
    return render_template("v133_contenedores.html", filas=paginate(filas, 40), f=a, almacenes=almacenes,
                           resumen=cs.resumen)


@bp.route("/contenedores/nuevo", methods=["GET", "POST"])
@bp.route("/contenedores/<int:cid>", methods=["GET", "POST"])
@perm_required("contenedores.registrar")
def container_form(cid=None):
    """Registrar o completar el informe de recepción de un contenedor (mismo orden que el formato CP-LOG-001)."""
    from ..models import ContainerReport
    from ..services import contenedores as cs
    from ..services.distribution import save_upload
    r = db().get(ContainerReport, cid) if cid else None
    if cid and r is None:
        abort(404)
    if request.method == "POST":
        up = current_app.config["UPLOAD_DIR"]

        def _do():
            fotos = [save_upload(fs, up, "contenedor") for fs in request.files.getlist("fotos") if fs and fs.filename]
            return cs.guardar(g.user, request.form, fotos, r)
        return act(_do, lambda x: f"Informe de contenedor N° {x.numero} guardado.", request.full_path,
                   lambda x: url_for("alm.container_form", cid=x.id))
    almacenes = list(db().execute(select(Warehouse).where(Warehouse.habilitado.is_(True)).order_by(Warehouse.code)).scalars())
    return render_template("v133_contenedor.html", r=r or cs.nuevo_vacio(g.user), nuevo=r is None,
                           res=cs.resumen(r) if r else None, almacenes=almacenes, clientes_cont=cs.clientes())


@bp.route("/contenedores/<int:cid>/excel")
@perm_required("contenedores.registrar")
def container_excel(cid):
    """El informe en Excel con el diseño del formato CP-LOG-001."""
    import io
    from flask import send_file
    from ..models import ContainerReport
    from ..services import contenedores as cs
    r = db().get(ContainerReport, cid) or abort(404)
    data = cs.excel(r, current_app.config["UPLOAD_DIR"], current_app.static_folder)
    return send_file(io.BytesIO(data), as_attachment=True,
                     download_name=f"INFORME_CONTENEDOR_{r.numero.replace(' ', '')}_{r.fecha:%Y%m%d}.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ------------------- V141: informe de trabajos de externos – estiba (CP-LOG-002) -------------------
def _almacenes_habilitados():
    return list(db().execute(select(Warehouse).where(Warehouse.habilitado.is_(True)).order_by(Warehouse.code)).scalars())


@bp.route("/estibas")
@perm_required("estibas.registrar")
def estibas():
    """Informes de estiba (CP-LOG-002): lista con filtros, totales y relación en Excel."""
    from ..services import estibas as es
    a = request.args
    filas = es.listar(f_date("desde"), f_date("hasta"), a.get("q", ""), a.get("estado", ""), a.get("almacen", ""))
    if a.get("formato") == "pdf":  # V144
        import io
        from flask import send_file
        return send_file(io.BytesIO(es.pdf_lista(filas)), as_attachment=True,
                         download_name=f"estibas_{date.today():%Y%m%d}.pdf", mimetype="application/pdf")
    if a.get("formato") == "xlsx":
        import io
        from flask import send_file
        return send_file(io.BytesIO(es.excel_lista(filas)), as_attachment=True,
                         download_name=f"estibas_{date.today():%Y%m%d}.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    calc = {r.id: es.calculo(r) for r in filas}
    tot = {"tn": round(sum((c["tn"] or 0) for c in calc.values()), 3),
           "total": round(sum((c["total"] or 0) for r, c in zip(filas, calc.values()) if r.estado != "ANULADO"), 2)}
    return render_template("v141_estibas.html", filas=paginate(filas, 40), f=a, almacenes=_almacenes_habilitados(),
                           calc=calc, tot=tot, listas=es.listas(), lineas_de=es.lineas_de)


@bp.route("/estibas/nuevo", methods=["GET", "POST"])
@bp.route("/estibas/<int:eid>", methods=["GET", "POST"])
@perm_required("estibas.registrar")
def estiba_form(eid=None):
    """Registrar o editar un informe de estiba con los 19 campos del formato."""
    from ..models import EstibaReport
    from ..services import estibas as es
    r = db().get(EstibaReport, eid) if eid else None
    if eid and r is None:
        abort(404)
    if request.method == "POST":
        return act(lambda: es.guardar(g.user, request.form, r), lambda x: f"Informe de estiba N° {x.numero} guardado.",
                   request.full_path, lambda x: url_for("alm.estiba_form", eid=x.id))
    r = r or es.nuevo_vacio(g.user)
    return render_template("v141_estiba.html", r=r, nuevo=eid is None, calc=es.calculo(r), listas=es.listas(),
                           lineas=es.lineas_de(r),
                           almacenes=_almacenes_habilitados())


@bp.route("/estibas/<int:eid>/excel")
@perm_required("estibas.registrar")
def estiba_excel(eid):
    """El informe en Excel con el diseño del formato CP-LOG-002."""
    import io
    from flask import send_file
    from ..models import EstibaReport
    from ..services import estibas as es
    r = db().get(EstibaReport, eid) or abort(404)
    return send_file(io.BytesIO(es.excel(r, current_app.static_folder)), as_attachment=True,
                     download_name=f"INFORME_ESTIBA_{r.numero.replace(' ', '')}_{r.fecha:%Y%m%d}.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@bp.route("/estibas/<int:eid>/pdf")
@perm_required("estibas.registrar")
def estiba_pdf(eid):
    """V144: el informe de estiba en PDF con el diseño del formato CP-LOG-002."""
    import io
    from flask import send_file
    from ..models import EstibaReport
    from ..services import estibas as es
    r = db().get(EstibaReport, eid) or abort(404)
    return send_file(io.BytesIO(es.pdf(r, current_app.static_folder)), as_attachment=True,
                     download_name=f"INFORME_ESTIBA_{r.numero.replace(' ', '')}_{r.fecha:%Y%m%d}.pdf",
                     mimetype="application/pdf")


@bp.route("/picking/cliente/<int:cid>/<fecha>/<almacen>/avanzado", methods=["GET", "POST"])
@perm_required("picking.avanzado")
def picking_advanced(cid, fecha, almacen):
    """V404: picking avanzado recomendado (Líder Operativo, Asistente y Supervisores de Almacén): todo propuesto al 100 %
    con los lotes recomendados; solo se edita lo que la hoja física dice distinto y se confirma con su foto."""
    from datetime import date as _date
    from ..models import Customer
    from ..services import picking_avanzado as pav
    from ..services import picking_cliente as pc
    from ..services.distribution import save_upload  # (revisión 30-dic: faltaba; el «Confirmar» fallaba)
    try:
        dia = _date.fromisoformat(fecha)
    except ValueError:
        abort(404)
    cli = db().get(Customer, cid) or abort(404)
    ts = pc.tareas(cid, dia, almacen)
    if not ts:
        abort(404)
    cliente_url = url_for("alm.picking_customer", cid=cid, fecha=fecha, almacen=almacen)
    if request.method == "POST":
        foto = save_upload(request.files.get("foto"), current_app.config["UPLOAD_DIR"], f"pickav{cid}")
        return act(lambda: pav.confirmar(g.user, ts, request.form, foto),
                   lambda r: (f"Picking confirmado: {r['filas']} producto(s), {r['editadas']} editado(s)."
                              + (" Pasó a la pre-guía." if r["validadas"] and not r["incompleto"] else
                                 " Quedó incompleto: decida el saldo en «Por validar».")),
                   cliente_url)
    filas = pav.propuesta([t for t in ts if t.estado != "LISTO"])
    return render_template("v404_picking_avanzado.html", cli=cli, dia=dia, almacen=almacen, ts=ts, filas=filas,
                           cliente_url=cliente_url)
