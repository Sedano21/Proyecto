"""V24 (06-nov-2026): compras nacionales (consolidado y cotizaciones), seguimiento de importaciones, costos y
presupuestos, tablero «Cómo va la empresa» e informe consolidado de reposición."""
import io
import os
from datetime import date

from flask import Blueprint, Response, abort, current_app, g, render_template, request, send_file, url_for
from sqlalchemy import select

from ..db import db
from ..models import Customer, ImportFollowup, Product, SupplierQuote
from ..services import compras_v24 as cv
from ..services import costos_v24 as cos
from ..services import empresa_v24 as emp
from ..services import importaciones_v24 as imp
from ..services import tipo_cambio as tcs
from ..services.core import BusinessError
from .common import act, f_date, f_float, perm_required

bp = Blueprint("v24", __name__, url_prefix="/gestion")


def _up():
    return current_app.config["UPLOAD_DIR"]


def _archivo(campo, prefijo):
    from ..services.finance import save_document
    fa = request.files.get(campo)
    if not fa or not fa.filename:
        return ""
    return save_document(fa, _up(), prefijo)


def _descarga(html, titulo, nombre):
    from ..services import pdfreport
    f = request.args.get("formato")
    if f == "pdf":
        return send_file(io.BytesIO(pdfreport.html_to_pdf(html, titulo)), mimetype="application/pdf", as_attachment=True,
                         download_name=f"{nombre}_{date.today():%Y%m%d}.pdf")
    if f == "xlsx":
        return send_file(io.BytesIO(pdfreport.html_to_xlsx(html, titulo)), as_attachment=True,
                         download_name=f"{nombre}_{date.today():%Y%m%d}.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    return html


# ------------------------------------------------------------------ compras nacionales
@bp.route("/compras-nacionales", methods=["GET", "POST"])
@perm_required("compras.consolidado", "compras.cotizar", "compras.solicitar")
def purchases():
    back = url_for("v24.purchases", producto=request.args.get("producto", ""))
    if request.method == "POST":
        f = request.form
        acc = f.get("accion")
        if acc == "solicitud":
            return act(lambda: cv.create(g.user, (f.get("product_code") or "").strip().upper(), f_float("cantidad", True),
                                         f_date("fecha_necesidad"), f.get("ov", "").strip(), f.get("customer_id") or None,
                                         f.get("motivo_tipo", ""), f.get("motivo", ""), f.get("centro_costo", "")),
                       lambda r: f"Solicitud #{r.id} registrada.", back)
        if acc == "cotizaciones":
            code = (f.get("product_code") or "").strip().upper()
            reqs = f.getlist("request_ids")

            def _guardar():
                filas = []
                provs = f.getlist("proveedor")
                for i, prov in enumerate(provs):
                    if not (prov or "").strip():
                        continue
                    datos = {k: (f.getlist(k)[i] if i < len(f.getlist(k)) else "") for k in
                             ("origen", "proveedor", "fecha_entrega", "calidad", "precio", "moneda", "um", "cantidad", "observacion")}
                    datos["request_ids"] = reqs
                    arch = ""
                    fa = request.files.getlist("archivo")
                    if i < len(fa) and fa[i] and fa[i].filename:
                        from ..services.finance import save_document
                        arch = save_document(fa[i], _up(), f"cotizacion_{code}")
                    filas.append(cv.add_quote(g.user, code, datos, arch))
                if not filas:
                    raise BusinessError("Registre al menos un proveedor.")
                return filas
            return act(_guardar, lambda fs: f"{len(fs)} cotización(es) registrada(s)." +
                       ("".join(f" ⚠ {q.proveedor}: {c['alerta']}" for q, c in fs if c["alerta"])), back)
        if acc == "elegir":
            q = db().get(SupplierQuote, int(f.get("quote_id") or 0)) or abort(404)
            return act(lambda: cv.choose(g.user, q), "Cotización elegida: se pasó a la(s) solicitud(es).", back)
        abort(400)
    prod = request.args.get("producto") or None
    from ..services import compras_ov  # V53: antes de mostrar lo que falta comprar, se quita lo ya atendido
    if compras_ov.revisar(g.user)["ajustadas"]:
        db().commit()
    d = cv.consolidado(prod)
    comps = {q.id: cv.comparar(q) for p in d for q in p["cotizaciones"]}
    prods = list(db().execute(select(Product).order_by(Product.code)).scalars())
    clientes = list(db().execute(select(Customer).where(Customer.es_prospecto.is_(False)).order_by(Customer.nombre)).scalars())
    return render_template("v24_compras.html", d=d, comps=comps, prods=prods, clientes=clientes, motivos=cv.MOTIVOS,
                           puede_cotizar=cv.puede_cotizar(g.user), prod=prod or "", hoy=date.today(),
                           historial={p["code"]: cv.historial(p["code"]) for p in d})


# ------------------------------------------------------------------ importaciones
@bp.route("/importaciones", methods=["GET", "POST"])
@perm_required("importaciones.ver", "importaciones.seguimiento", "importaciones.calidad")
def imports():
    back = url_for("v24.imports")
    if request.method == "POST":
        f = request.form
        acc = f.get("accion")
        fila = db().get(ImportFollowup, int(f.get("id") or 0)) if f.get("id") else None
        if acc == "guardar":
            datos = dict(f)
            datos["retiro_real"] = f.get("retiro_real", "")
            arch = _archivo("contrato_archivo", "contrato_importacion")
            if arch:
                datos["contrato_archivo"] = arch
            return act(lambda: imp.save(g.user, datos, fila), lambda x: f"Importación {x.contrato} guardada.", back)
        if fila is None and acc in ("gasto", "incidencia"):
            abort(404)
        if acc == "gasto":
            return act(lambda: imp.add_expense(g.user, fila, f.get("tipo"), f.get("monto"), f.get("moneda", "USD"),
                                               f.get("detalle", ""), _archivo("archivo", f"gasto_imp_{fila.id}")),
                       "Gasto registrado.", back)
        if acc == "retraso":  # V28: retraso de SENASA, BL, naviera o retiro con motivo y fecha modificada
            return act(lambda: imp.register_delay(g.user, fila, f.get("campo"), f.get("motivo", ""), f.get("fecha_nueva")),
                       "Retraso registrado: se avisó a Gerencia Adjunta e Importaciones.", back)
        if acc == "incidencia":
            return act(lambda: imp.add_incident(g.user, fila, f.get("tipo", ""), f.get("detalle", "")),
                       "Inconveniente reportado: se avisó a Gerencia Adjunta e Importaciones.", back)
        if acc == "documento":  # V25: certificados, packing list y otros documentos de la importación
            if fila is None:
                abort(404)
            return act(lambda: imp.add_document(g.user, fila, f.get("tipo"), _archivo("archivo", f"doc_imp_{fila.id}"),
                                                f.get("nombre", ""), f.get("nota", "")),
                       "Documento guardado.", back)
        if acc == "informe_pdf":  # V25: Calidad sube el informe de recepción en PDF
            if fila is None:
                abort(404)
            return act(lambda: imp.upload_quality_report(g.user, fila, _archivo("archivo", f"informe_recepcion_{fila.id}"),
                                                         f.get("nota", "")),
                       "Informe de recepción guardado; se avisó a Importaciones.", back)
        if acc == "excel":
            def _cargar():
                ruta = _archivo("archivo", "seguimiento_importaciones")
                if not ruta:
                    raise BusinessError("Adjunte el Excel.")
                return imp.import_excel(g.user, os.path.join(_up(), ruta))
            return act(_cargar, lambda r: f"Cuadro cargado: {r[0]} nuevas, {r[1]} actualizadas.", back)
        abort(400)
    if request.args.get("salida") == "plantilla":  # V69: plantilla con las columnas que lee la carga desde Excel
        return Response(imp.plantilla(), headers={"Content-Disposition": "attachment; filename=plantilla_seguimiento_importaciones.xlsx"},
                        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if request.args.get("salida") == "xlsx":
        return Response(imp.excel(), headers={"Content-Disposition": f"attachment; filename=importaciones_{date.today():%Y%m%d}.xlsx"},
                        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    return render_template("v24_importaciones.html", campos_retraso=imp.CAMPOS_RETRASO, d=imp.board(incluir_cerradas=request.args.get("todas") == "1"),
                           precios=imp.precios_importado_vs_nacional(), tipos_gasto=imp.TIPOS_GASTO, estados=imp.ESTADOS,
                           puede=("importaciones.seguimiento" in g.perms), hoy=date.today(), tipos_doc=imp.TIPOS_DOC,
                           faltan=imp.missing_documents,
                           calidad=("calidad.registrar" in g.perms and ("importaciones.calidad" in g.perms
                                                                       or "importaciones.seguimiento" in g.perms)))


# ------------------------------------------------------------------ V87: base de importaciones (reporte RE001)
@bp.route("/importaciones/base", methods=["GET", "POST"])
@perm_required("importaciones.ver", "importaciones.seguimiento", "importaciones.calidad")
def imports_base():
    """Base de importaciones con todas las columnas del Excel RE001 (BD-IMPO) y sus reportes: llegadas, prioridades de
    pago, PFI por vencer, retiros, contabilidad y por proveedor o ítem."""
    from ..services import importaciones_bd as ib
    tab = request.args.get("tab", "resumen")
    if request.method == "POST":
        def _cargar():
            ruta = _archivo("archivo", "reporte_importacion")
            if not ruta:
                raise BusinessError("Adjunte el Excel del reporte de importación (hoja BD-IMPO).")
            return ib.importar(g.user, os.path.join(_up(), ruta), request.files.get("archivo").filename)
        return act(_cargar, lambda r: f"Reporte cargado: {r['filas']} fila(s) de BD-IMPO ({r['nuevos']} nuevas, "
                   f"{r['actualizados']} actualizadas), {r['retiros']} retiro(s) y {r['multas']} multa(s) SENASA"
                   + (f" ({r['multas_sin_contrato']} sin contrato en la base)" if r["multas_sin_contrato"] else "") + ".",
                   url_for("v24.imports_base"))
    rows = ib.filas(request.args.get("estado", ""), request.args.get("q", ""), request.args.get("proveedor", ""),
                    request.args.get("item", ""))
    if request.args.get("salida") == "xlsx":
        return Response(ib.excel(rows), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f"attachment; filename=BD-IMPO_{date.today():%Y%m%d}.xlsx"})
    todas = ib.filas()
    ctx = {"tab": tab, "res": ib.resumen(rows), "q": request.args.get("q", ""), "estado": request.args.get("estado", ""),
           "proveedor": request.args.get("proveedor", ""), "item": request.args.get("item", ""),
           "proveedores": sorted({f.proveedor for f in todas if f.proveedor}), "items": sorted({f.item for f in todas if f.item}),
           "puede": "importaciones.seguimiento" in g.perms, "etiqueta": ib.ETIQUETA, "columnas": ib.COLUMNAS,
           "estados": imp.ESTADOS, "hoy": date.today()}
    if tab == "base":
        ctx["rows"] = rows
    elif tab == "llegadas":
        ctx["llegadas"] = ib.llegadas(rows)
    elif tab == "pagos":
        ctx["pagos"] = ib.prioridades_pago(rows)
    elif tab == "pfi":
        ctx["pfi"] = ib.pfi_por_vencer(rows, dias=int(request.args.get("dias") or 60))
    elif tab == "retiros":
        ctx["ret"] = ib.retiros(rows)
    elif tab == "contabilidad":
        ctx["cont"] = ib.contabilidad(rows)
    else:
        ctx["por_proveedor"] = ib.agrupar(rows, "proveedor")[:15]
        ctx["por_item"] = ib.agrupar(rows, "item")[:15]
        ctx["por_mes"] = ib.agrupar(rows, "mes_llegada")
    return render_template("v87_importaciones_base.html", **ctx)


# ------------------------------------------------------------------ V86: capacitación de Costos y Presupuestos
@bp.route("/costos/analisis-v86")
@perm_required("costos.gestionar", "costos.analisis")
def costs_v86():
    from flask import Response
    from ..services import costos_v86 as cv
    from ..services.core import param
    hoy = date.today()
    desde, hasta = f_date("desde") or hoy.replace(day=1), f_date("hasta") or hoy
    tab = request.args.get("tab", "ventas")
    if request.args.get("salida") == "xlsx":
        return Response(cv.excel(desde, hasta), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f"attachment; filename=ventas_con_costo_{desde:%Y%m%d}_{hasta:%Y%m%d}.xlsx"})
    ctx = {"tab": tab, "desde": desde, "hasta": hasta, "pcts": cv.pcts(), "q": request.args.get("q", "")}
    if tab == "precios":
        ctx["precios"] = cv.precios_minimos(request.args.get("q", ""), request.args.get("tipo", ""))
    elif tab == "muestras":
        ctx["muestras"] = cv.muestras(desde, hasta)
    elif tab == "auditoria":
        ctx["aud"] = cv.auditoria_stock(request.args.get("sku", ""), f_date("desde"), f_date("hasta")) if request.args.get("sku") else None
        ctx["sku"] = request.args.get("sku", "")
    elif tab == "of":
        ctx["of"] = param("costos_of_ultimo", {}) or {}
        ctx["alm"] = param("of_almacen_produccion", "")
    else:
        ctx["ventas"] = cv.ventas_con_costo(desde, hasta)
    return render_template("v86_costos.html", **ctx)


# ------------------------------------------------------------------ costos y presupuestos
@bp.route("/costos", methods=["GET", "POST"])
@perm_required("costos.gestionar", "costos.analisis")
def costs():
    back = url_for("v24.costs")
    if request.method == "POST":
        f = request.form
        acc = f.get("accion")
        if acc == "costo":
            if "costos.gestionar" not in g.perms:
                abort(403)
            return act(lambda: cos.guardar_costo(g.user, f.get("product_code"), f_float("costo", True), f.get("unidad", "KG")),
                       "Costo actualizado.", back)
        if acc == "excel":
            if "costos.gestionar" not in g.perms:
                abort(403)

            def _cargar():
                ruta = _archivo("archivo", "costo_empresa")
                if not ruta:
                    raise BusinessError("Adjunte el Excel de costos.")
                return cos.import_excel(g.user, os.path.join(_up(), ruta))
            return act(_cargar, lambda r: f"Costos leídos: {r['leidos']} ({r['costos_nuevos']} nuevos, {r['costos_modificados']} "
                       "cambiaron)." + (f" Códigos que no existen en el catálogo: {', '.join(r['omitidos'][:10])}"
                                        + ("…" if len(r['omitidos']) > 10 else "") + "." if r["omitidos"] else ""), back)
        if acc == "tc":
            return act(lambda: tcs.manual(g.user, f_date("fecha") or date.today(), f_float("compra", True), f_float("venta", True)),
                       "Tipo de cambio registrado.", back)
        if acc == "tc_sunat":
            def _sunat():
                r = tcs.actualizar()
                if r is None:
                    raise BusinessError("No se pudo leer el tipo de cambio de SUNAT (sin conexión). Regístrelo a mano.")
                return r
            return act(_sunat, lambda r: f"Tipo de cambio SUNAT {r.fecha:%d/%m/%Y}: compra {r.compra} · venta {r.venta}.", back)
        abort(400)
    d = cos.analisis(dias=int(request.args.get("dias") or 30))
    prods = list(db().execute(select(Product).order_by(Product.code)).scalars())
    html = render_template("v24_costos.html", d=d, prods=prods, puede="costos.gestionar" in g.perms, hoy=date.today(),
                           tc=tcs.ultimo())
    return _descarga(html, "Costos, reposición y precios", "costos_reposicion")


# ------------------------------------------------------------------ tablero de la empresa
@bp.route("/empresa", methods=["GET", "POST"])
@perm_required("tablero.empresa", "finanzas.necesidad_semanal")
def company():
    from ..services import charts
    from ..services import ingresos_semana as ing
    if request.method == "POST":  # V25: Administración y Finanzas registra lo que necesita ingresar la empresa en la semana
        f = request.form
        return act(lambda: ing.registrar(g.user, f_date("semana"), f.get("monto"), f.get("nota", ""), f.get("motivo", "")),
                   lambda r: f"Necesidad de la semana del {r.semana:%d/%m} registrada: S/ {r.monto:,.0f}.", url_for("v24.company"))
    canal = (request.args.get("canal") or "").strip()  # V30: por canal o en general
    d = emp.tablero(ver_costos="costos.analisis" in g.perms or "costos.ver" in g.perms, canal=canal)
    sem = d["graficos"]["semanas"]
    graf = {"venta": charts.columns([x[0] for x in sem], [("Venta S/", [x[1] for x in sem])], "S/", title="Venta por semana"),
            "otif": charts.line([("OTIF %", [(x[0], x[2]) for x in sem])], "%", title="OTIF por semana"),
            "cobranza": charts.bars(d["graficos"]["cobranza"], "S/", title="Deuda vencida por antigüedad (días)", color=7)}
    sem = ing.semanas()
    graf["semanal"] = charts.columns([f"{x['semana']:%d/%m}" for x in sem],
                                     [("Venta S/", [x["venta"] for x in sem]), ("Necesita S/", [x["necesidad"] or 0 for x in sem]),
                                      ("Meta S/", [x["meta"] or 0 for x in sem])], "S/", title="Venta vs lo que necesita la empresa y la meta")
    html = render_template("v24_empresa.html", canal=canal, d=d, graf=graf, semanas=sem, puede_nec="finanzas.necesidad_semanal" in g.perms,
                           lunes=ing.lunes(date.today()), ver_costos=("costos.ver" in g.perms or "costos.analisis" in g.perms))
    return _descarga(html, "Cómo va la empresa", "como_va_la_empresa")


@bp.route("/reposicion", methods=["GET", "POST"])
@perm_required("tablero.empresa", "compras.ver", "compras.consolidado")
def replenishment():
    from ..services import analisis_reposicion as ar
    if request.method == "POST":  # V69: análisis adjuntos (fichas, presentaciones, Excel)
        f = request.form
        back = url_for("v24.replenishment")
        if f.get("accion") == "retirar":
            from ..models import ReplenishmentAnalysis
            a = db().get(ReplenishmentAnalysis, int(f.get("aid") or 0)) or abort(404)
            return act(lambda: ar.retirar(g.user, a), "Análisis retirado.", back)

        def _subir():
            ar._puede(g.user)
            return ar.registrar(g.user, f.get("titulo"), ar.guardar_archivos(request.files.getlist("archivos"),
                                                                             current_app.config["UPLOAD_DIR"]),
                                f.get("familia", ""), f.get("comentario", ""))
        return act(_subir, lambda a: f"Análisis «{a.titulo}» adjuntado ({len(a.archivos)} archivo(s)).", back)
    html = render_template("v24_reposicion.html", d=emp.reposicion(), analisis=ar.vigentes())
    return _descarga(html, "Informe de reposición", "informe_reposicion")


# ------------------------------------------------------------------ rendiciones, movilidad y centros de costo
@bp.route("/rendiciones", methods=["GET", "POST"])
@perm_required("compras.rendiciones", "centros_costo.cargar", "finanzas.gastos_areas")
def expenses():
    from ..services import centros_costo as cc
    back = url_for("v24.expenses")
    if request.method == "POST":
        f = request.form
        if f.get("accion") == "gasto":
            return act(lambda: cc.registrar_gasto(g.user, f, _archivo("archivo", "rendicion")),
                       lambda e: f"{cc.TIPOS_GASTO[e.tipo]} registrada (S/ {e.monto:,.2f}).", back)
        if f.get("accion") == "centros":
            def _cargar():
                ruta = _archivo("archivo", "centros_costo")
                if not ruta:
                    raise BusinessError("Adjunte el Excel de centros de costo.")
                return cc.import_excel(g.user, os.path.join(_up(), ruta))
            return act(_cargar, lambda r: f"Centros de costo: {r[0]} nuevos, {r[1]} actualizados.", back)
        abort(400)
    desde = f_date("desde") or date.today().replace(day=1)
    hasta = f_date("hasta") or date.today()
    return render_template("v24_rendiciones.html", gastos=cc.gastos(desde, hasta), centros=cc.lista(), tipos=cc.TIPOS_GASTO,
                           resumen=cc.resumen_por_centro(desde, hasta), desde=desde, hasta=hasta, etiqueta=cc.etiqueta,
                           puede="compras.rendiciones" in g.perms, carga="centros_costo.cargar" in g.perms)


# ------------------------------------------------------------------ margen bruto (metodología de los cierres MB)
@bp.route("/margen-bruto")
@perm_required("costos.analisis", "costos.gestionar", "costos.ver")
def gross_margin():
    from ..services import charts
    from ..services import margen_bruto as mb
    hoy = date.today()
    desde = f_date("desde") or hoy.replace(day=1)
    hasta = f_date("hasta") or hoy
    canal = request.args.get("canal", "")
    d = mb.calcular(desde, hasta, canal)
    ev = mb.evolucion(hasta=hasta)
    if request.args.get("salida") == "xlsx":
        return Response(mb.excel(d, ev), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f"attachment; filename=margen_bruto_{desde:%Y%m%d}_{hasta:%Y%m%d}.xlsx"})
    series = [(f["canal"], [(n, v) for n, t, v in zip(ev["columnas"], ev["tipos"], f["valores"]) if t == "S" and v is not None])
              for f in ev["filas"]]
    graf = {"canal": charts.bars([(c["nombre"], c["margen"]) for c in d["canal"]], "S/", title="Margen bruto por canal"),
            "ev": charts.line([s for s in series if s[1]], "%", title="% MB semanal por canal") if any(s[1] for s in series) else ""}
    html = render_template("v24_margen.html", d=d, ev=ev, proy=mb.proyeccion(d), graf=graf,
                           canales=sorted({c["nombre"] for c in mb.calcular(desde, hasta)["canal"]}))
    return _descarga(html, "Margen bruto", "margen_bruto")


@bp.route("/compras-sap")
@perm_required("tablero.empresa", "compras.ver", "compras.consolidado")
def compras_sap():
    """V55: órdenes de compra de SAP del periodo: valor, lo recibido y lo que falta, por proveedor, producto y orden."""
    from ..services.compras_sap import resumen
    hoy = date.today()
    desde, hasta = f_date("desde") or hoy.replace(day=1), f_date("hasta") or hoy
    from .common import paginate
    d = resumen(desde, hasta)
    ver = request.args.get("ver", "ordenes")
    ver = ver if ver in ("ordenes", "proveedores", "productos") else "ordenes"
    return render_template("v55_compras_sap.html", d=d, desde=desde, hasta=hasta, ver=ver,
                           lista=paginate(d[ver], 40) if d else None)


@bp.route("/facturacion-sap")
@perm_required("tablero.empresa", "finanzas.ver", "facturas.cargar", "facturacion.cargar")
def facturacion_sap():
    """V55: detalle de la facturación del mes (SAP): facturas − notas de crédito = neto, por documento y por cliente."""
    from ..services.facturacion_sap import detalle
    from .common import paginate
    hoy = date.today()
    desde, hasta = f_date("desde") or hoy.replace(day=1), f_date("hasta") or hoy
    ver = request.args.get("ver", "clientes")
    tipo = {"facturas": "FACTURA", "notas": "NOTA_CREDITO"}.get(ver, "")
    d = detalle(desde, hasta, tipo)
    return render_template("v55_facturacion_sap.html", d=d, desde=desde, hasta=hasta, ver=ver,
                           lista=paginate(d["docs"], 50) if ver in ("facturas", "notas", "todos") else None,
                           clientes=paginate(d["clientes"], 40))


@bp.route("/ov-mes-sap")
@perm_required("tablero.empresa", "ov.ver")
def ov_mes_sap():
    """V55: OV de SAP con despacho en el periodo (lo que suma la tarjeta «OV con despacho en el mes»)."""
    from ..services.comercial_v23 import fin_de_mes
    from ..services.facturacion_sap import ov_del_periodo, ov_detalle
    from .common import paginate
    hoy = date.today()
    desde, hasta = f_date("desde") or hoy.replace(day=1), f_date("hasta") or fin_de_mes(hoy.replace(day=1))
    filas = ov_detalle(desde, hasta)
    q = (request.args.get("q") or "").strip().upper()
    if q:
        filas = [f for f in filas if q in f["docnum"] or q in (f["cliente"] or "").upper()]
    return render_template("v55_ov_mes_sap.html", r=ov_del_periodo(desde, hasta), filas=paginate(filas, 50), desde=desde,
                           hasta=hasta, q=q)


@bp.route("/por-despachar")
@perm_required("tablero.empresa", "ov.ver")
def por_despachar():
    """V69: detalle de lo que falta despachar de las OV abiertas de SAP (vencido / en plazo)."""
    from ..services.por_despachar import calcular
    from .common import paginate
    canal = (request.args.get("canal") or "").strip()
    d = calcular(canal=canal)
    tipo = request.args.get("tipo") or "VENCIDO"
    filas = [o for o in (d["ovs"] if d else []) if o["tipo"] == tipo]
    q = (request.args.get("q") or "").strip().upper()
    if q:
        filas = [o for o in filas if q in o["docnum"] or q in (o["cliente"] or "").upper()]
    html = render_template("v69_por_despachar.html", d=d, tipo=tipo, filas=paginate(filas, 50), q=q, canal=canal)
    return _descarga(html, "Por despachar", "por_despachar")


@bp.route("/entregado-sap")
@perm_required("tablero.empresa", "ov.ver", "finanzas.ver", "facturacion.cargar")
def entregado_sap():
    """V58: lo entregado (guías de SAP) en el periodo, valorizado con SAP, por guía y por cliente."""
    from collections import defaultdict
    from ..services.facturacion_sap import entregado, entregado_detalle
    from .common import paginate
    hoy = date.today()
    desde, hasta = f_date("desde") or hoy.replace(day=1), f_date("hasta") or hoy
    filas = entregado_detalle(desde, hasta)
    q = (request.args.get("q") or "").strip().upper()
    tipo = request.args.get("tipo", "")
    if q:
        filas = [f for f in filas if q in (f["guia"] or "").upper() or q in (f["ov"] or "") or q in (f["cliente"] or "").upper()]
    if tipo:
        filas = [f for f in filas if f["tipo"] == tipo]
    ver = request.args.get("ver", "guias")
    por_cli = defaultdict(lambda: {"valor": 0.0, "guias": 0, "ovs": set()})
    for f in filas:
        c = por_cli[f["cliente"]]
        c["valor"] += f["valor"]
        c["guias"] += 1
        if f["ov"]:
            c["ovs"].add(f["ov"])
    clientes = sorted(({"cliente": k, "valor": v["valor"], "guias": v["guias"], "ovs": len(v["ovs"])} for k, v in por_cli.items()),
                      key=lambda x: -x["valor"])
    return render_template("v58_entregado_sap.html", r=entregado(desde, hasta), desde=desde, hasta=hasta, q=q, tipo=tipo,
                           ver=ver, total_filtro=sum(f["valor"] for f in filas),
                           lista=paginate(clientes if ver == "clientes" else filas, 40))


@bp.route("/abastecimiento")
@perm_required("compras.ver", "importaciones.ver", "compras.consolidado")
def abastecimiento():
    """V59: cuándo se quiebra el stock de lo que se compra (OV por fecha y OC por ingresar), de dónde conviene traerlo y
    lo que ya está registrado en SAP como ingreso."""
    from ..services import abastecimiento as ab
    from .common import paginate
    ver = request.args.get("ver", "plan")
    origen = request.args.get("origen")
    origen = ab.origen_por_rol(g.user) if origen is None else origen
    q = (request.args.get("q") or "").strip()
    if ver == "plan":  # V60: motor de reposición por grano (método del Excel Maestro de Abastecimiento)
        from ..services import plan_granos as pg
        filas = pg.tablero(origen=origen, q=q)
        return render_template("v60_plan_granos.html", ver=ver, origen=origen, q=q, filas=filas, hoy=date.today(),
                               hay_sap=ab.hay_compras_sap())
    if ver in ("pendientes", "ingresados"):
        hoy = date.today()
        desde = f_date("desde") or hoy.replace(day=1)
        hasta = f_date("hasta") or hoy
        filas = ab.ingresos(desde, hasta, origen, q, ver)
        return render_template("v59_abastecimiento.html", ver=ver, origen=origen, q=q, desde=desde, hasta=hasta,
                               lista=paginate(filas, 40), hay_sap=ab.hay_compras_sap())
    todos = request.args.get("todos") == "1"
    filas = ab.tablero(origen=origen, q=q, solo_riesgo=not todos)
    return render_template("v59_abastecimiento.html", ver="quiebre", origen=origen, q=q, todos=todos,
                           lista=paginate(filas, 25), hay_sap=ab.hay_compras_sap(), responsables=ab.RESPONSABLE)


@bp.route("/abastecimiento/grano")
@perm_required("compras.ver", "importaciones.ver", "compras.consolidado")
def abastecimiento_grano():
    """V60: un grano explicado: OV abiertas, demanda del horizonte por cliente, cálculo de la compra, destino y clientes."""
    from ..services import plan_granos as pg
    nombre = pg._norm(request.args.get("g", ""))
    r = pg.calcular().get(nombre) or abort(404)
    return render_template("v60_grano.html", r=r, hoy=date.today())


# ------------------------------------------------------------------ V221: rastreo de navieras por BL
@bp.route("/importaciones/rastreo", methods=["GET", "POST"])
@perm_required("importaciones.ver", "importaciones.seguimiento", "importaciones.gestionar")
def imports_tracking():
    from ..services import navieras as nv
    back = url_for("v24.imports_tracking")
    if request.method == "POST":
        f = request.form
        acc = f.get("accion")
        if acc == "consultar":
            return act(lambda: nv.actualizar(forzar=True, user=g.user),
                       lambda r: f"Consulta hecha: {r['consultadas']} BL consultado(s), {r['cambios']} cambio(s) de ETA, "
                                 f"{r['roleos']} posible(s) roleo(s), {r['errores']} con error, {r['sin_conexion']} sin API "
                                 "(registrar a mano).", back)
        fila = db().get(ImportFollowup, int(f.get("id") or 0)) or abort(404)
        if acc == "datos":
            return act(lambda: nv.guardar_datos(g.user, fila, f.get("naviera"), f.get("bl"), f.get("nave", "")),
                       "Naviera y BL guardados.", back)
        if acc == "eta":
            return act(lambda: nv.registrar_manual(g.user, fila, f_date("eta"), f.get("nave", ""), f.get("nota", "")),
                       lambda r: "ETA registrada." + (" Cambió la fecha: se avisó." if r["cambio_eta"] else "")
                                 + (" Cambió la nave (posible roleo): se avisó." if r["roleo"] else ""), back)
        abort(400)
    return render_template("v221_rastreo.html", filas=nv.tablero(), navieras=nv.NAVIERAS,
                           conectadas={k: nv.conectada(k) for k in nv.NAVIERAS},
                           puede="importaciones.gestionar" in g.perms,
                           horas=__import__("app.services.core", fromlist=["x"]).param("navieras_horas_consulta", 12))


@bp.route("/indicadores-comerciales")
@perm_required("tablero.empresa", "objetivos.ver")
def commercial_indicators():
    """V307: atrasado, pendiente, perdido, fill rate y OTIF como los calcula Comercial: Mayoristas (GR y MP) y Demás canales
    (MQ y PT), con detalle por canal, cliente y ejecutivo de venta (clic) y las OV de cada uno."""
    from ..services import indicadores_comerciales as ic
    d = ic.calcular(f_date("desde"), f_date("hasta"))
    grupo = request.args.get("grupo") if request.args.get("grupo") in ("MAYORISTAS", "DEMAS", "TOTAL") else "TOTAL"
    ver = request.args.get("ver") if request.args.get("ver") in ("canal", "cliente", "ejecutivo") else "canal"
    nombre = request.args.get("nombre") or ""
    tipo = request.args.get("tipo") if request.args.get("tipo") in ("atrasado", "pendiente", "perdido") else ""
    ovs = [x for x in d["ovs"] if (grupo == "TOTAL" or x["grupo"] == grupo) and (not nombre or x[ver] == nombre)
           and (x[tipo] if tipo else (x["atrasado"] or x["pendiente"] or x["perdido"] or x["en_fill"] or x["en_otif"]))] \
        if (nombre or tipo) else []
    if tipo:  # V320: al tocar «Pedidos atrasados» (o pendientes / perdido), la lista de esas OV
        ovs.sort(key=lambda x: -x[tipo])
    return render_template("v307_indicadores_comerciales.html", d=d, grupo=grupo, ver=ver, nombre=nombre, ovs=ovs, tipo=tipo)


@bp.route("/despachado-sin-facturar")
@perm_required("tablero.empresa", "objetivos.ver")
def dispatched_not_invoiced():
    """V320: guías del mes aún sin factura en SAP (explica por qué lo despachado es mayor que lo facturado)."""
    from ..services import facturacion_sap as fs
    hoy = date.today()
    desde, hasta = f_date("desde") or hoy.replace(day=1), f_date("hasta") or hoy
    filas = fs.sin_facturar(desde, hasta)
    return render_template("v320_sin_facturar.html", filas=filas, desde=desde, hasta=hasta,
                           total=round(sum(x["sin_igv"] for x in filas), 2), c=fs.conciliacion(desde, hasta))
