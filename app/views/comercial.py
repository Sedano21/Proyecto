"""Vistas de Comercial (OV, decisiones ante faltantes) y preparación."""
from datetime import date, datetime, timedelta

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from sqlalchemy import select

from ..db import db
from ..models import AuditLog, Certificate, Customer, OVChangeRequest, OVDecision, Product, SalesOrder, User, Warehouse
from ..services import orders as osvc
from ..services import production as psvc
from ..services import purchasing as buysvc
from ..services import repack as rsvc
from ..services import transfers as tsvc
from ..services.core import BusinessError, param
from ..services.stock import alternatives_for_order, line_reserved, priority_key
from ..services import options as options_svc
from ..services.customer_conditions import by_product as cond_por_producto, for_customer as cond_for, penalty_estimate
from .common import act, f_bool, f_date, f_float, paginate, perm_required

bp = Blueprint("com", __name__, url_prefix="/ov")


def _verificar_sap(o):
    """V21: verificación previa con SAP (no crea nada)."""
    from ..services import sap_sl
    problemas, avisos = sap_sl.preflight_order(o)
    if problemas:
        raise BusinessError("Antes de enviar a SAP corrija: " + " · ".join(problemas))
    return "Verificación con SAP correcta: la OV se puede crear." + (" Avisos: " + " · ".join(avisos) if avisos else "")


def _lines_from_form():
    lines = []
    codes = request.form.getlist("product_code")
    qtys = request.form.getlist("cantidad")
    prices = request.form.getlist("precio_unitario")
    ums = request.form.getlist("um_venta")
    taxes = request.form.getlist("tax_code")  # V64: afecto o exonerado/inafecto al IGV por línea
    for i, code in enumerate(codes):
        code = (code or "").strip().upper().split(" ")[0]  # el combo muestra "CÓDIGO · descripción"
        if not code:
            if (qtys[i] if i < len(qtys) else "").strip() or (prices[i] if i < len(prices) else "").strip():
                raise BusinessError(f"Línea {i + 1}: indicó cantidad o precio pero falta el producto.")
            continue
        lines.append({"product_code": code, "cantidad": qtys[i] if i < len(qtys) else "",
                      "precio_unitario": prices[i] if i < len(prices) and prices[i] else 0,
                      "um_venta": ums[i] if i < len(ums) else "",
                      "tax_code": (taxes[i] if i < len(taxes) else "").strip().upper()[:10]})
    return lines


def _consolidado(rows):
    """V328: «cuando se busca, se debería poder ver consolidado: p. ej. 30/12, qué SKU y cada SKU con qué orden, completo,
    sin abrir orden por orden». Con los mismos filtros de la lista (buscador, fechas, almacén, estado), sin las anuladas:
    por fecha comprometida, cada SKU con su total y las OV que lo piden."""
    from collections import defaultdict
    from .common import _campo_fecha, _en_rango, _rango_lista, _valor_fecha, coincide
    from ..services.orders import kg_unidad
    from ..services.picking_cliente import pendiente_linea
    buscar = (request.args.get("buscar") or "").strip()
    if buscar:
        rows = [o for o in rows if coincide(o, buscar)]
    f_desde, f_hasta, _o = _rango_lista()
    campo = _campo_fecha(rows) if (f_desde or f_hasta) else None
    if campo:
        rows = [o for o in rows if _en_rango(_valor_fecha(o, campo), f_desde, f_hasta)]
    dias = defaultdict(lambda: defaultdict(lambda: {"cantidad": 0.0, "kg": 0.0, "ovs": [], "producto": None, "um": ""}))
    for o in rows:
        if o.estado in ("CANCELADA", "BORRADOR"):
            continue
        for ln in o.lines:
            if not ln.activa:
                continue
            x = dias[o.fecha_compromiso][ln.product_code]
            x["producto"] = ln.product
            x["um"] = x["um"] or (ln.product.um if ln.product is not None and hasattr(ln.product, "um") else "")
            x["cantidad"] += ln.cantidad or 0
            x["kg"] += (ln.cantidad or 0) * (kg_unidad(ln.product) or 0)
            # V422: «ver lo que ya se ha picado para el porcentaje de cumplimiento»: lo hecho de la línea con la misma regla
            # del picking (lo mayor entre lo picado y lo ya guiado en SAP, sin pasar lo pedido)
            hecho = (ln.cantidad or 0) - pendiente_linea(ln)
            x["picado"] = x.get("picado", 0.0) + hecho
            x["kg_picado"] = x.get("kg_picado", 0.0) + hecho * (kg_unidad(ln.product) or 0)
            x["ovs"].append({"o": o, "cantidad": ln.cantidad or 0, "preparado": ln.preparado or 0, "picado": hecho})
    # V422: «y si algo está en producción, para que Comercial se pueda adelantar»: lo programado o corriendo en
    # Producción de cada SKU (mismo cálculo que «Pendiente por producto»; es del producto, no de una fecha)
    from ..services.pendiente_producto import en_produccion
    prod = en_produccion({c for d in dias.values() for c in d})
    out = []
    for f in sorted(dias, key=lambda d: d or date.max):
        skus = sorted(({"code": c, **v, "en_produccion": max(prod.get(c, {}).get("programado", 0),
                                                              prod.get(c, {}).get("en_partes", 0))}
                       for c, v in dias[f].items()), key=lambda r: r["code"])
        for r in skus:
            r["pct"] = round(100 * r.get("picado", 0) / r["cantidad"]) if r["cantidad"] else None
        kg = sum(r["kg"] for r in skus)
        kg_p = sum(r.get("kg_picado", 0) for r in skus)
        out.append({"fecha": f, "skus": skus, "kg": round(kg, 1), "kg_picado": round(kg_p, 1),
                    "pct": round(100 * kg_p / kg) if kg else None,
                    "n_ov": len({ov["o"].id for r in skus for ov in r["ovs"]})})
    return out


@bp.route("/")
@perm_required("ov.ver")
def orders():
    q = select(SalesOrder)
    estado = request.args.get("estado")
    stock = request.args.get("estado_stock")
    if estado:
        q = q.where(SalesOrder.estado == estado)
    if stock:
        q = q.where(SalesOrder.estado_stock == stock)
    ent_d, ent_h = f_date("entrega_desde"), f_date("entrega_hasta")  # V75: OV con entrega en un rango (p. ej. el mes)
    if ent_d:
        q = q.where(SalesOrder.fecha_compromiso >= ent_d, SalesOrder.estado.notin_(("CANCELADA", "BORRADOR")))
    if ent_h:
        q = q.where(SalesOrder.fecha_compromiso <= ent_h)
    if g.user.role_code == "EJECUTIVO_VENTAS" and request.args.get("mias") != "0":
        q = q.where(osvc.clausula_vendedor(g.user.id))  # V64: también sus vendedores de SAP
    rows = sorted(db().execute(q).scalars(), key=priority_key)  # el orden por prioridad se calcula; luego se pagina
    if g.user.role_code == "EJECUTIVO_VENTAS" and request.args.get("mias") == "0":
        # V191: «los listados de OV se limitan por ejecutivo»: además de las suyas, solo las de clientes de su canal (sin
        # canal asignado, solo las suyas). Coordinador, Jefe, Gerencia y las demás áreas ven todo
        from ..services import canales_ejecutivo as _ce
        lim = _ce.canales_que_limitan(g.user)
        propias = set(db().execute(select(SalesOrder.id).where(osvc.clausula_vendedor(g.user.id))).scalars())
        rows = [o for o in rows if o.id in propias or (lim is not None and o.customer is not None
                                                        and _ce.canales_cliente(o.customer) & lim)]
    orden = request.args.get("orden", "")
    if orden == "emision":  # V64: por fecha de emisión (lo último ingresado primero)
        rows.sort(key=lambda o: (o.fecha_emision or date.min, o.creado_ts or datetime.min, o.id), reverse=True)
    # V86: almacén de despacho de cada OV según sus productos (PT → 1560; MP y granel → 1524)
    from ..services.carga_v70 import _clave_almacen
    alm = {o.id: sorted({_clave_almacen(l.product) for l in o.lines if l.activa}) for o in rows}
    conteo_alm = {}
    for o in rows:
        for a in alm[o.id]:
            conteo_alm[a] = conteo_alm.get(a, 0) + 1
    almacen = request.args.get("almacen", "")
    if almacen:
        rows = [o for o in rows if almacen in alm[o.id]]
    pend = list(db().execute(select(OVChangeRequest).where(OVChangeRequest.estado == "PENDIENTE")).scalars())
    pend = [r for r in pend if osvc.can_authorize_change(g.user, r.order) or r.solicitado_por == g.user.id]
    from ..services.stock import line_reserved
    vista = request.args.get("vista", "lista")
    por_cliente = []
    if vista == "cliente":  # V42: primero los clientes; al entrar, sus OV
        from collections import defaultdict as _dd
        gr = _dd(list)
        for o in rows:
            gr[o.customer].append(o)
        por_cliente = sorted(({"cliente": c, "ovs": ovs, "n": len(ovs),
                               "vencidas": sum(1 for o in ovs if o.fecha_compromiso and o.fecha_compromiso < date.today()
                                               and o.estado not in ("DESPACHADA", "ENTREGADA", "CANCELADA")),
                               "proxima": min([o.fecha_compromiso for o in ovs if o.fecha_compromiso] or [None])}
                              for c, ovs in gr.items()), key=lambda x: (x["proxima"] or date.max, x["cliente"].nombre if x["cliente"] else ""))
    consolidado = []
    if vista == "consolidado":
        consolidado = _consolidado(rows)
    elif vista != "cliente" and (request.args.get("buscar") or "").strip():
        # V358: «que se muestre el consolidado si son OV para la misma fecha»: al buscar, las fechas con 2 o más OV salen
        # consolidadas arriba de la lista
        consolidado = [d for d in _consolidado(rows) if d["n_ov"] >= 2]
    return render_template("ov_list.html", rows=paginate(rows), estado=estado or "", estado_stock=stock or "", pend=pend,
                           reservado=line_reserved, vista=vista, por_cliente=por_cliente, orden=orden, consolidado=consolidado,
                           dias_cons={d["fecha"] for d in consolidado if d["fecha"]}, hoy=date.today(),
                           alm=alm, conteo_alm=conteo_alm, almacen=almacen,
                           faltan_sap=__import__("app.services.ov_sap", fromlist=["x"]).faltan_en_modulo()
                           if g.user.role_code != "EJECUTIVO_VENTAS" else None)


@bp.route("/api/precio")
@perm_required("ov.crear", "ov.regularizar")
def price_check_api():
    """V7: aviso en vivo de precio bajo el precio base, solo para quien registra la OV."""
    from flask import jsonify
    from ..services.prices import check_line_price
    p = db().get(Product, (request.args.get("producto") or "").strip().upper().split(" ")[0])
    c = db().get(Customer, int(request.args.get("cliente") or 0))
    if p is None or c is None:
        return jsonify({"estado": "", "detalle": ""})
    try:
        precio = float(request.args.get("precio") or 0)
    except ValueError:
        precio = 0
    try:
        cantidad = float(request.args.get("cantidad") or 0) or None
    except ValueError:
        cantidad = None
    return jsonify(check_line_price(p, c, precio, request.args.get("um", ""), request.args.get("canal") or None, cantidad))


@bp.route("/carga-sap", methods=["GET", "POST"])
@perm_required("ov.importar")
def sap_excel_upload():
    """V8: OV desde las exportaciones de SAP: lista de pedidos (cabeceras) y detalle de cada OV."""
    import os
    from flask import current_app
    from ..services import sap_excel as sx
    back = url_for("com.sap_excel_upload")
    if request.method == "POST":
        def _guardar(fs):
            if not fs or not fs.filename.lower().endswith((".xlsx", ".xlsm")):
                raise BusinessError("Suba la exportación de SAP en Excel (.xlsx).")
            up = current_app.config["UPLOAD_DIR"]
            os.makedirs(up, exist_ok=True)
            path = os.path.join(up, f"sap_ov_{os.urandom(4).hex()}.xlsx")
            fs.save(path)
            return path

        def _procesar():
            out = {"cab": None, "creadas": [], "errores": []}
            for fs in request.files.getlist("archivos"):
                if not fs or not fs.filename:
                    continue
                path = _guardar(fs)
                tipo = sx.detect(path)
                if tipo == "CABECERAS":
                    out["cab"] = sx.import_headers(g.user, path)
                elif tipo == "DETALLE":
                    try:
                        out["creadas"].append(sx.import_detail(g.user, path, request.form.get("numero"), fs.filename).numero)
                    except BusinessError as e:
                        out["errores"].append(f"{fs.filename}: {e}")
                else:
                    out["errores"].append(f"{fs.filename}: no es una lista de pedidos ni un detalle de OV de SAP.")
            if out["cab"] is None and not out["creadas"] and not out["errores"]:
                raise BusinessError("Adjunte al menos un archivo.")
            if out["errores"] and not out["creadas"] and out["cab"] is None:
                raise BusinessError(" | ".join(out["errores"][:5]))
            return out

        def _msg(r):
            partes = []
            if r["cab"]:
                c = r["cab"]
                partes.append(f"Lista de pedidos: {c['nuevas']} nuevas, {c['actualizadas']} actualizadas, {c['sin_cambio']} sin "
                              f"cambio, {c['pendientes_detalle']} esperan su detalle, {c['cerradas_omitidas']} cerradas no "
                              f"importadas, {c['cerradas_en_modulo']} cerradas en el módulo.")
            if r["creadas"]:
                partes.append(f"OV creadas: {', '.join(r['creadas'])}.")
            if r["errores"]:
                partes.append("Con observaciones: " + " | ".join(r["errores"][:5]))
            return " ".join(partes)
        return act(_procesar, _msg, back)
    from ..models import SapOrderHeader
    recientes = list(db().execute(select(SapOrderHeader).where(SapOrderHeader.order_id.isnot(None))
                                  .order_by(SapOrderHeader.id.desc()).limit(30)).scalars())
    return render_template("sap_excel.html", pendientes=sx.pending_headers(), recientes=recientes)


@bp.route("/nueva", methods=["GET", "POST"])
@perm_required("ov.crear")
def order_new():
    # V30: los clientes excluidos por falta de movimiento no se ofrecen al registrar (se incluyen en Clientes sin movimiento)
    customers = list(db().execute(select(Customer).where(Customer.excluido.is_(False)).order_by(Customer.nombre)).scalars())
    from ..services import canales_ejecutivo as _ce
    customers = _ce.filtrar(g.user, customers)  # V148: solo los clientes de sus canales
    if request.method == "POST" and str(request.form.get("customer_id") or "").isdigit():
        _cli = db().get(Customer, int(request.form.get("customer_id")))
        if _cli is not None and not _ce.ve_cliente(g.user, _cli):
            abort(403)
    vendedores = list(db().execute(select(User).where(User.role_code == "EJECUTIVO_VENTAS")).scalars())
    products = list(db().execute(select(Product).where(__import__("app.services.orders", fromlist=["x"]).condicion_vendible()).order_by(Product.code)).scalars())
    if request.method == "POST":
        holder = {}

        def _do():
            fm = request.form
            c = db().get(Customer, int(fm.get("customer_id") or 0))
            if c is None:
                raise BusinessError("Cliente no válido.")
            sid = fm.get("site_id", "")
            if fm.get("modalidad_entrega") == "RECOJO":  # V17: el cliente recoge en el almacén de la empresa
                entrega = osvc.pickup_delivery()
            else:
                entrega = osvc.resolve_delivery(c, sid if sid not in ("", "OTRO", "FISCAL") else None, fm.get("lugar_otro", ""),
                                                fm.get("direccion", ""), fm.get("distrito", ""), fm.get("provincia", ""),
                                                guardar=True, user=g.user)
                if sid == "FISCAL" and not entrega["site_id"]:
                    entrega["lugar_entrega"] = "Dirección fiscal"
            from flask import current_app
            from ..services.core import param as _param
            from ..services.finance import save_document
            if _param("ov_estiba_obligatoria", True) and fm.get("requiere_estiba") not in ("0", "1"):
                raise BusinessError("Indique si la entrega requiere estiba (Sí o No): es obligatorio.")
            oc = save_document(request.files.get("oc_archivo"), current_app.config["UPLOAD_DIR"], "oc")
            o = osvc.create_order(g.user, None, fm.get("customer_id"),
                                  f_date("fecha_compromiso", True), _lines_from_form(), urgente=f_bool("urgente"),
                                  comentarios=fm.get("comentarios", ""), hora_cita=fm.get("hora_cita", ""),
                                  cita_confirmada=f_bool("cita_confirmada"), vendedor_id=fm.get("vendedor_id") or None,
                                  entrega=entrega, canal_precio=fm.get("canal_precio", ""),
                                  tipo_venta="Muestra comercial" if f_bool("muestra") else "", oc_archivo=oc,
                                  oc_numero=fm.get("oc_numero", ""), oc_total=f_float("oc_total"),
                                  requiere_auxiliar=f_bool("requiere_auxiliar"), requiere_estiba=f_bool("requiere_estiba"))
            holder["o"] = o
            return o
        resp = act(_do, lambda o: (f"OV {o.numero} guardada como BORRADOR (no se ejecuta todavía). "
                                   f"{(lambda t: t[:1].upper() + t[1:])(o.motivo_detencion.replace('Borrador: ', '')).rstrip('.')}." if o.estado == "BORRADOR" else
                                   f"OV {o.numero} registrada y evaluada: cobertura {o.cobertura_unidades}% unidades / "
                                   f"{o.cobertura_lineas}% líneas."), url_for("com.orders"))
        if "o" in holder and holder["o"].id:
            return redirect(url_for("com.order_detail", oid=holder["o"].id))
        return resp
    sitios = {c.id: {"fiscal": {"direccion": c.direccion, "distrito": c.distrito, "provincia": c.provincia},
                     "horario": c.horario_recepcion, "cita": c.requiere_cita,
                     "sitios": [{"id": x.id, "nombre": x.nombre, "direccion": x.direccion, "distrito": x.distrito,
                                 "provincia": x.provincia, "horario": x.horario_recepcion} for x in c.sites if x.activo]}
              for c in customers}
    granel = {p.code for p in products if osvc.kg_por_saco(p.code)}
    from ..services import prices as psvc
    from ..services.core import param
    canales = sorted(set(psvc.canales()) | set(param("lista_granel_canales", []) or []))
    canal_cliente = {c.id: psvc.channel_of(c) for c in customers}
    unidades = {p.code: osvc.unit_for(p) for p in products}
    from ..services.maestro_skus import sugerencias_estiba
    sug_est = sugerencias_estiba()  # V86: estiba sugerida por el historial del cliente (la persona confirma)
    estado_cli = {c.id: {"prospecto": c.es_prospecto, "condicion": c.condicion_estado, "auxiliar": bool(c.requiere_auxiliar),
                         "estiba": bool(c.requiere_estiba), "est_sug": sug_est.get(c.id, (None, ""))[0],
                         "est_motivo": sug_est.get(c.id, (None, ""))[1]} for c in customers}
    impuestos = osvc.tax_por_defecto()
    return render_template("ov_new.html", customers=customers, vendedores=vendedores, products=products, sitios=sitios,
                           horas=osvc.horas_cita(), granel=granel, canales=canales, canal_cliente=canal_cliente,
                           unidades=unidades, estado_cli=estado_cli, corte=param("hora_corte_ov_dia_siguiente", ""),
                           exigir_oc=param("exigir_oc_ov_modulo", True), impuestos=impuestos, tax_codes=osvc.tax_codes(),
                           tax_def=str(param("ov_tax_code_por_defecto", "IGV") or "IGV").upper(), igv_tasa=osvc.igv_tasa())


@bp.route("/<int:oid>")
@perm_required("ov.ver")
def order_detail(oid):
    o = db().get(SalesOrder, oid) or abort(404)
    from ..services.ov_sap import al_dia_vista
    al_dia_vista([o])  # V54: guías y cierre de SAP al momento
    ve_opciones = "ov.opciones" in g.perms  # Comercial ve solo el avance de su pedido (observaciones al demo v0.6)
    alts = alternatives_for_order(o) if ve_opciones and o.estado_stock in ("INCOMPLETA", "SIN_STOCK") and o.estado not in (
        "CANCELADA", "DESPACHADA", "ENTREGADA") else []
    whs = list(db().execute(select(Warehouse).order_by(Warehouse.prioridad)).scalars())
    reqs = list(db().execute(select(OVChangeRequest).where(OVChangeRequest.order_id == o.id).order_by(OVChangeRequest.id.desc())).scalars())
    decs = [d for d in db().execute(select(OVDecision).where(OVDecision.order_id == o.id).order_by(OVDecision.id.desc())).scalars()
            if ve_opciones or d.tipo not in ("ELECCION_OPCION", "USO_ALMACEN_ALTERNATIVO")]
    hist = list(db().execute(select(AuditLog).where(AuditLog.entidad == "SalesOrder", AuditLog.entidad_id == o.numero)
                             .order_by(AuditLog.id.desc()).limit(60)).scalars()) if "auditoria.ver" in g.perms else []
    certs = list(db().execute(select(Certificate).where(Certificate.order_id == o.id)).scalars())
    products = list(db().execute(select(Product).where(__import__("app.services.orders", fromlist=["x"]).condicion_vendible()).order_by(Product.code)).scalars())
    peso, sin_peso = osvc.order_weight_kg(o, "solicitado")
    saldos = list(db().execute(select(SalesOrder).where(SalesOrder.parent_id == o.id)).scalars())
    from ..models import ProductionRequest, PurchaseRequest, RepackRequest, Transfer
    from ..services.core import param
    presol = ([("Producción", x.id, x.product_code, x.cantidad, x.estado, url_for("prod.request_detail", rid=x.id))
               for x in db().execute(select(ProductionRequest).where(ProductionRequest.order_id == o.id)).scalars()] +
              [("Reempaque", x.id, x.producto_destino, x.cantidad_destino or x.cantidad, x.estado, url_for("alm.repack_detail", rid=x.id))
               for x in db().execute(select(RepackRequest).where(RepackRequest.order_id == o.id)).scalars()] +
              [("Traslado", x.id, x.lot.product_code, x.cantidad, x.estado, url_for("alm.transfers"))
               for x in db().execute(select(Transfer).where(Transfer.order_id == o.id)).scalars()] +
              [("Compra", x.id, x.product_code, x.cantidad, x.estado, url_for("buy.purchase_detail", pid=x.id))
               for x in db().execute(select(PurchaseRequest).where(PurchaseRequest.order_id == o.id)).scalars()])
    from ..models import RouteStop
    from ..services import commitment as cmsvc
    from ..services.finance import TIPOS_DOC_OV, order_documents
    paradas = list(db().execute(select(RouteStop).where(RouteStop.order_id == o.id).order_by(RouteStop.id)).scalars())
    from ..services import ov_sap
    guias_ov = ov_sap.guias_de([o]).get(o.id, [])  # V54: guías de SAP y del módulo de la OV
    facturas_sap = ov_sap.facturas_de([o]).get(o.id, [])  # V70: facturas y notas de crédito de SAP de la OV
    from ..services.prefacturas import de_la_orden as _pf_ov, total as _pf_total
    # V64: costo de la empresa al lado del precio para quien aprueba precios fuera de lista y ve costos
    costos_lineas = {}
    if "costos.ver" in g.perms and "ov.aprobar_precio" in g.perms:
        from ..services.costs import cost_for_line
        costos_lineas = {l.id: cost_for_line(l) for l in o.lines if l.activa}
    dias_atencion = (o.fecha_compromiso - o.fecha_emision).days if o.fecha_compromiso and o.fecha_emision else "-"
    return render_template("ov_detail.html", prefacturas=_pf_ov(o.id), tot=osvc.totales(o), tax_codes=osvc.tax_codes(),
                           costos_lineas=costos_lineas, dias_atencion=dias_atencion, causales=osvc.causales(), pf_total=_pf_total, guias_ov=guias_ov, facturas_sap=facturas_sap, motivo_det=ov_sap.motivo_detencion(o), o=o, sap_pendiente=__import__("app.services.sap_sl", fromlist=["x"]).pending_action(o), prioridades_gg=osvc.PRIORIDADES_GG, alts=alts, paradas=paradas, docs=order_documents(o), tipos_doc=TIPOS_DOC_OV,
                           comp_estados=cmsvc.ESTADOS, dias_prod=cmsvc.production_days(), whs=whs, reqs=reqs, decs=decs, hist=hist, certs=certs,
                           mapa=__import__("app.services.seguimiento_ov", fromlist=["x"]).pasos(o),
                           gestion=__import__("app.services.seguimiento_ov", fromlist=["x"]).historial(o),
                           products=products, line_reserved=line_reserved, monto=osvc.order_amount(o), peso=peso,
                           sin_peso=sin_peso, can_auth=osvc.can_authorize_change(g.user, o), prep=osvc.prep_progress(o),
                           saldos=saldos, aprobadores=osvc.partial_approvers(), pendientes_parcial=osvc.partial_pending_roles(o),
                           parcial_modo=str(param("parcial_modo", "CUALQUIERA")).upper(), presol=presol,
                           horas=osvc.horas_cita(), penal=penalty_estimate(o),
                           cumplimiento=__import__("app.services.seguimiento", fromlist=["x"]).customer_compliance(o.customer_id),
                           saldo_lineas=__import__("app.services.seguimiento", fromlist=["x"]).pending_lines(o),
                           vida=lambda lot: options_svc._vida(lot, o), seguimiento=options_svc.progress(o),
                           ve_opciones=ve_opciones, cond_prod=cond_por_producto(o),
                           hay_pendiente=o.estado not in ("CANCELADA", "DESPACHADA", "ENTREGADA") and any(
                               l.activa and l.cantidad - l.despachado - line_reserved(l) > 1e-9 for l in o.lines))


@bp.route("/<int:oid>/opciones", methods=["GET", "POST"])
@perm_required("ov.opciones")
def order_options(oid):
    """Opciones para atender la OV: información completa de la OV, todas las rutas evaluadas, la recomendación del
    sistema y la aprobación de cada pre-solicitud con el motivo de la elección (decisión del 14-oct)."""
    o = db().get(SalesOrder, oid) or abort(404)
    ev = options_svc.evaluate(o)
    if request.method == "POST" and request.form.get("accion") == "designar":
        return act(lambda: options_svc.delegate(o, g.user, request.form.get("user_id"), request.form.get("comentario", "")),
                   "Revisión designada.", url_for("com.order_options", oid=oid))
    if request.method == "POST":
        f = request.form
        resumen = {}
        for it in ev:
            if it["line"].product_code == f.get("producto"):
                resumen = {"recomendada": (it["recomendada"] or {}).get("nombre"), "porque": it["porque"],
                           "opciones": [{"ruta": x["nombre"], "cantidad": x["cantidad"], "plazo": x["plazo"],
                                         "cumple": x["cumple"], "viable": x["viable"]} for x in it["opciones"]]}
        return act(lambda: options_svc.decide(o, g.user, f.get("tipo"), f.get("id"), f.get("accion") == "aprobar",
                                              f.get("motivo", ""), resumen),
                   "Decisión registrada con su motivo.", url_for("com.order_options", oid=oid))
    from ..models import OVDecision
    decs = list(db().execute(select(OVDecision).where(OVDecision.order_id == o.id, OVDecision.tipo == "ELECCION_OPCION")
                             .order_by(OVDecision.id.desc())).scalars())
    from ..services import alerts as alert_svc
    return render_template("ov_options.html", o=o, ev=ev, penal=penalty_estimate(o), monto=osvc.order_amount(o),
                           decs=decs, cond=cond_for(o.customer), rutas=options_svc.RUTAS,
                           designables=alert_svc.assignable(g.user)[0], tarea=options_svc.review_task(o))


@bp.route("/<int:oid>/expediente")
@perm_required("ov.ver")
def order_file(oid):
    """Expediente de la OV (obs. demo v0.7, Coordinador de Distribución): OV, certificados, guía y factura juntos."""
    from ..models import RouteStop
    o = db().get(SalesOrder, oid) or abort(404)
    paradas = list(db().execute(select(RouteStop).where(RouteStop.order_id == o.id).order_by(RouteStop.id)).scalars())
    certs = list(db().execute(select(Certificate).where(Certificate.order_id == o.id, Certificate.estado != "ANULADO")).scalars())
    from ..services.ov_sap import facturas_de, guias_de, resumen_documentos
    gs, fs = guias_de([o]).get(o.id, []), facturas_de([o]).get(o.id, [])
    return render_template("ov_file.html", o=o, paradas=paradas, certs=certs, guias=gs, facturas=fs,
                           resumen=resumen_documentos(gs, fs))


@bp.route("/regularizacion", methods=["GET", "POST"])
@perm_required("ov.regularizar", "distribucion.documentos")
def regularization():
    """Regularización de OV: pedidos de fechas PASADAS que no se registraron a tiempo. Si la mercadería ya salió se
    descuenta del inventario (FEFO o lotes elegidos) y se cierra; si aún no se atiende, pasa al flujo normal con una
    fecha vigente. Con fecha de hoy o posterior se guarda como borrador observado (V7)."""
    if request.method == "POST":
        fm = request.form
        if fm.get("accion") in ("guia", "pedir_guia"):
            o = db().get(SalesOrder, int(fm.get("oid") or 0)) or abort(404)
            if fm["accion"] == "pedir_guia":
                return act(lambda: osvc.request_regularization_guide(o, g.user), "Se pidió la guía a Distribución.",
                           url_for("com.regularization"))
            from flask import current_app
            from ..services.distribution import save_upload
            return act(lambda: osvc.attach_regularization_guide(o, g.user, "", save_upload(
                request.files.get("guia_archivo"), current_app.config["UPLOAD_DIR"], f"guia_reg_{o.numero}")),
                "Guía adjuntada: ya se puede cerrar la regularización.", url_for("com.regularization"))
        if fm.get("accion") in ("liberar", "cerrar", "corregir_fecha"):
            o = db().get(SalesOrder, int(fm.get("oid") or 0)) or abort(404)
            if fm["accion"] == "liberar":
                return act(lambda: osvc.regularize_release(o, g.user, f_date("nueva_fecha", True), fm.get("comentario", "")),
                           f"OV {o.numero} pasó al flujo normal: se evaluó y reservó stock.", url_for("com.order_detail", oid=o.id))
            if fm["accion"] == "corregir_fecha":
                return act(lambda: osvc.regularize_fix_date(o, g.user, f_date("nueva_fecha", True)),
                           f"Fecha de la regularización {o.numero} corregida.", url_for("com.regularization"))
            ya_sap = f_bool("ya_descontado_sap")
            salidas = [{"line_id": li, "lot_id": lo, "cantidad": q} for li, lo, q in
                       zip(fm.getlist("sal_line"), fm.getlist("sal_lot"), fm.getlist("sal_qty")) if (q or "").strip()]
            return act(lambda: osvc.regularize_close(o, g.user, fm.get("comentario", ""), None if ya_sap else salidas,
                                                     descontar=not ya_sap),
                       f"OV {o.numero} cerrada: " + ("salida ya descontada en SAP." if ya_sap else
                                                     "se descontó la mercadería del inventario."),
                       url_for("com.regularization"))

        def _crear():
            c = db().get(Customer, int(fm.get("customer_id") or 0))
            if c is None:
                raise BusinessError("Cliente no válido.")
            if not fm.get("motivo", "").strip():
                raise BusinessError("Indique el motivo de la regularización.")
            return osvc.create_order(g.user, None, c.id, f_date("fecha_compromiso", True), _lines_from_form(),
                                     comentarios=fm.get("comentarios", ""), hora_cita=fm.get("hora_cita", ""),
                                     vendedor_id=fm.get("vendedor_id") or None, canal_precio=fm.get("canal_precio", ""),
                                     regularizacion=fm.get("motivo", ""))

        def _msg(o):
            if o.estado == "REGULARIZACION_OBSERVADA":
                flash("La regularización exige una fecha ANTERIOR a hoy. Se guardó como borrador: corrija la fecha abajo "
                      "o, si el pedido aún no se atiende, regístrelo como OV normal.", "warn")
                return f"Borrador {o.numero} guardado."
            return f"OV {o.numero} registrada como regularización: elija abajo qué pasó con la mercadería."
        return act(_crear, _msg, url_for("com.regularization"))
    rows = list(db().execute(select(SalesOrder).where(SalesOrder.estado.in_(
        ("REGULARIZACION_OBSERVADA", "REGULARIZADA", "REGULARIZADA_CERRADA"))).order_by(SalesOrder.id.desc())).scalars())
    salidas = {o.id: osvc.regularization_exits(o) for o in rows if o.estado == "REGULARIZADA"}
    customers = list(db().execute(select(Customer).order_by(Customer.nombre)).scalars())
    vendedores = list(db().execute(select(User).where(User.role_code == "EJECUTIVO_VENTAS")).scalars())
    products = list(db().execute(select(Product).where(__import__("app.services.orders", fromlist=["x"]).condicion_vendible()).order_by(Product.code)).scalars())
    return render_template("ov_regularization.html", rows=rows, customers=customers, vendedores=vendedores,
                           products=products, horas=osvc.horas_cita(), salidas=salidas,
                           ayer=date.today() - timedelta(days=1))


@bp.route("/<int:oid>/imprimir")
@perm_required("ov.ver")
def order_print(oid):
    """Formato de OV con los logos de Corporación Productiva, Cantaclaro y Cosecha Andina (foto del 13-oct)."""
    from ..services.documents import ov_document
    o = db().get(SalesOrder, oid) or abort(404)
    return render_template("ov_print.html", o=o, d=ov_document(o))


@bp.route("/<int:oid>/accion/<accion>", methods=["POST"])
@perm_required("ov.ver")
def order_action(oid, accion):
    o = db().get(SalesOrder, oid) or abort(404)
    back = url_for("com.order_detail", oid=oid)
    u = g.user
    f = request.form

    def changes():
        ch = {"fecha_compromiso": f_date("fecha_compromiso"), "urgente": f_bool("urgente"),
              "comentarios": f.get("comentarios"), "hora_cita": f.get("hora_cita"), "cita_confirmada": f_bool("cita_confirmada")}
        if "oc_total" in f:  # V64
            ch.update(oc_total=f_float("oc_total"), requiere_auxiliar=f_bool("requiere_auxiliar"),
                      requiere_estiba=f_bool("requiere_estiba"))
        lines = _lines_from_form()
        if lines:
            ch["lines"] = lines
        return ch

    actions = {
        "modificar": (lambda: osvc.modify_order(o, u, changes()), "OV modificada y reevaluada."),
        "solicitar": (lambda: osvc.request_change(o, u, changes(), f.get("motivo", "")), "Solicitud enviada para autorización."),
        "cancelar": (lambda: osvc.cancel_order(o, u, f.get("motivo", ""), f.get("causal") if "causal" in f else None),
                     "OV cancelada: reservas y ruta liberadas. No cuenta como pedido ni como venta."),
        "validar_carga": (lambda: __import__("app.services.carga_ov", fromlist=["x"]).validar(u, o),
                          "OV validada: se enviará a SAP."),
        "cerrar": (lambda: osvc.close_order(o, u, f.get("causal", ""), f.get("comentario", "")),
                   lambda r: "OV cerrada: " + ("el saldo se registró como venta perdida." if (o.cierre or {}).get("venta_perdida")
                                               else "sin venta perdida.")),
        "reevaluar": (lambda: __import__("app.services.stock", fromlist=["x"]).evaluate_order(o, u, "REEVALUACION"), "OV reevaluada."),
        "parcial_si": (lambda: osvc.decide_partial(o, u, True, f.get("comentario", ""), f_date("fecha_saldo")),
                       lambda r: "Despacho parcial aprobado; ruta programada. El saldo se reprogramará al salir el despacho." if o.decision_parcial == "APROBADA"
                       else "Aprobación registrada; falta: " + ", ".join(osvc.partial_pending_roles(o))),
        "parcial_no": (lambda: osvc.decide_partial(o, u, False, f.get("comentario", "")), "Despacho parcial rechazado."),
        "confirmar_precio": (lambda: __import__("app.services.prices", fromlist=["x"]).approve_price(o, u, f.get("comentario", "")),
                             "Precio confirmado: la OV queda liberada para preparación y despacho."),
        "renegociar": (lambda: osvc.renegotiate_date(o, u, f_date("nueva_fecha", True), f.get("comentario", "")), "Fecha renegociada; OV reevaluada."),
        "solicitar_gg": (lambda: osvc.request_gg_decision(o, u, f.get("justificacion", "")),
                         "Se pidió la decisión de Gerencia General; la OV sigue bloqueada."),
        "decision_gg": (lambda: osvc.decide_gg(o, u, f.get("aprobar") == "1", f.get("comentario", ""), f.get("prioridad", "NORMAL")),
                        "Decisión registrada."),
        "cambiar_producto": (lambda: osvc.change_product(o, u, f.get("line_id"), f.get("nuevo_codigo", "").strip().upper(),
                                                          f_float("cantidad", True), f.get("comentario", ""), f_float("precio")),
                             "Producto cambiado; OV reevaluada."),
        "traslado": (lambda: tsvc.request_transfer(u, f.get("lot_id"), f.get("destino"), f_float("cantidad", True), o,
                                                   f.get("observacion", "")), "Traslado solicitado (lo aprueba el Jefe o el Coordinador de Logística)."),
        "reempaque": (lambda: rsvc.request(u, f.get("tipo"), f.get("lot_id"), f_float("cantidad", True), f.get("producto_destino") or None,
                                           None, o, f.get("motivo", "")), "Solicitud de reempaque enviada a Calidad."),
        "produccion": (lambda: psvc.create_request(f.get("product_code"), f_float("cantidad", True), u, o, o.fecha_compromiso),
                       "Solicitud preliminar de producción creada (borrador para revisión de Almacén)."),
        "compra": (lambda: buysvc.create_request(u, f.get("product_code"), f_float("cantidad", True), o.fecha_compromiso, "OV", o),
                   "Solicitud de compra enviada a Compras."),
        # V10 (28-oct-2026): borrador fuera de corte y envío a SAP
        "registrar": (lambda: osvc.complete_draft(o, u), "OV registrada y evaluada."),
        "sap": (lambda: __import__("app.services.sap_sl", fromlist=["x"]).push_order_now(o, u),
                lambda r: f"OV enviada a SAP ({o.sap_docnum or r})." if r else "No se envió: revise el aviso de la OV."),
        "sap_verificar": (lambda: _verificar_sap(o), lambda r: r),
        "sap_forzar": (lambda: __import__("app.services.sap_sl", fromlist=["x"]).push_order_now(o, u, forzar=True),
                       lambda r: f"OV enviada a SAP ({o.sap_docnum or r})." if r else "No se envió: revise el aviso de la OV."),
        # ronda 23-oct-2026
        "oc": (lambda: osvc.attach_oc(o, u, _doc("oc"), f.get("oc_numero", "")),
               lambda r: "Orden de compra adjunta." + (" La OV quedó registrada y evaluada." if o.estado != "BORRADOR" else "")),
        "compromiso": (lambda: __import__("app.services.commitment", fromlist=["x"]).respond(
            o, u, f.get("cumple") == "1", f.get("motivo", ""), f_date("fecha_estimada")), "Respuesta registrada."),
        "cambio_fecha": (lambda: osvc.request_date_change(o, u, f_date("nueva_fecha", True), f.get("motivo", "")),
                         "Solicitud de cambio de fecha enviada a Comercial."),
        "documento": (lambda: __import__("app.services.finance", fromlist=["x"]).attach_to_order(
            o, u, f.get("tipo"), _doc("ovdoc"), f.get("nombre", ""), f.get("observacion", "")), "Documento agregado al expediente."),
        # V17: pago en el expediente, entrega por recojo en almacén y decisión sobre el saldo de un despacho incompleto
        "pago": (lambda: _pago(), "Pago agregado al expediente; Finanzas lo confirma."),
        "recojo": (lambda: __import__("app.services.seguimiento", fromlist=["x"]).register_pickup(
            o, u, f.get("receptor", ""), f.get("documento", ""), _doc("recojo") if request.files.get("archivo") else ""),
                   "Entrega registrada: el cliente recogió el pedido en almacén."),
        "saldo": (lambda: __import__("app.services.seguimiento", fromlist=["x"]).resolve_balance(
            db().get(SalesOrder, int(f.get("saldo_id") or 0)) or o, u, f.getlist("cerrar"), f_date("fecha_saldo"),
            f.get("motivo", "")), "Saldo actualizado: las líneas cerradas no se enviarán; las demás salen en la fecha indicada."),
        "nota_credito": (lambda: __import__("app.services.finance", fromlist=["x"]).request_credit_note(
            o, u, f.get("motivo", ""), f_float("monto")), "Nota de crédito solicitada a Facturación y Finanzas."),
    }

    def _doc(prefix):
        from flask import current_app
        from ..services.finance import save_document
        return save_document(request.files.get("archivo"), current_app.config["UPLOAD_DIR"], f"{prefix}_{o.numero}")

    def _pago():
        from ..services import finance as fin
        arch = _doc("pago")
        p = fin.report_payment(u, o.customer, f_date("fecha_pago", True), f.get("monto"), arch, None, f.get("medio", ""),
                               f.get("operacion", ""), f"OV {o.numero}. {f.get('observacion', '')}".strip())
        fin.attach_to_order(o, u, "PAGO", arch, f"Pago S/ {float(f.get('monto') or 0):,.2f} ({f.get('medio', '')})",
                            f"Comprobante enviado a Finanzas para su confirmación. {f.get('operacion', '')}".strip())
        return p
    if accion == "documento" and not ({"ov.modificar", "ov.crear", "distribucion.entrega", "calidad.registrar",
                                       "facturas.cargar", "nc.solicitar"} & g.perms):
        abort(403)
    if accion == "pago" and "pagos.reportar" not in g.perms:
        abort(403)
    if accion not in actions:
        abort(404)
    fn, msg = actions[accion]
    if f.get("volver") == "opciones":
        back = url_for("com.order_options", oid=oid)
    return act(fn, msg, back)


@bp.route("/solicitud/<int:rid>/<decision>", methods=["POST"])
@perm_required("ov.autorizar_modificacion")
def change_request(rid, decision):
    r = db().get(OVChangeRequest, rid) or abort(404)
    return act(lambda: osvc.resolve_change(r, g.user, decision == "aprobar", request.form.get("comentario", "")),
               "Solicitud resuelta.", url_for("com.order_detail", oid=r.order_id))


# ------------------------------- preparación -------------------------------
@bp.route("/preparacion")
@perm_required("preparacion.registrar", "ov.ver")
def preparation():
    queue = osvc.preparation_queue(con_picking=True)  # V179: también las OV con picking programado
    # V222: buscador por cliente (nombre o RUC) o número de OV (del módulo o de SAP)
    buscar = (request.args.get("q") or "").strip().upper()
    if buscar:
        queue = [o for o in queue if buscar in (o.numero or "").upper() or buscar in str(o.sap_docnum or "").upper()
                 or (o.customer is not None and (buscar in (o.customer.nombre or "").upper()
                                                 or buscar in (o.customer.ruc or "").upper()))]
    cortes = {}
    for o in queue:
        cortes.setdefault(o.corte or "Sin corte configurado", []).append(o)
    from ..services.core import param
    from ..services import facturas_reserva as frsvc
    from ..services.almacen_v66 import productos_de_ordenes
    return render_template("prep_list.html", buscar=request.args.get("q") or "", cortes=cortes, progress=__import__("app.services.picking_validacion", fromlist=["x"]).avance, consol=productos_de_ordenes, tiempos=param("tiempos_preparacion", {}),
                           peso=lambda o: osvc.order_weight_kg(o)[0], reservas=frsvc.por_preparar(),
                           puede_crear_fr=bool(g.perms & {"preparacion.registrar", "picking.asignar", "facturas_reserva.aprobar"}))


@bp.route("/preparacion/factura-reserva", methods=["POST"])
@perm_required("preparacion.registrar", "picking.asignar", "facturas_reserva.aprobar")
def reserve_invoice_to_order():
    """V87: la factura de reserva aprobada para la preprogramación pasa a OV de entrega (preparación y picking)."""
    from ..services import facturas_reserva as frsvc
    return act(lambda: frsvc.crear_ov_entrega(g.user, request.form.get("factura", "")),
               lambda o: f"OV de entrega {o.numero} creada: " + ("entró a preparación y al picking."
                                                                 if osvc.ready_for_preparation(o) else
                                                                 f"stock {o.estado_stock.lower()}, se prepara cuando se complete."),
               url_for("com.preparation"))


@bp.route("/preparacion/<int:oid>", methods=["GET", "POST"])
@perm_required("preparacion.registrar", "ov.ver")
def picking(oid):
    o = db().get(SalesOrder, oid) or abort(404)
    if request.method == "POST":
        acc = request.form.get("accion", "picking")
        back = url_for("com.picking", oid=oid)
        if acc == "validar_plan":
            return act(lambda: osvc.validate_picking_plan(o, g.user), "Planificación de picking validada.", back)
        if acc == "cambiar_lote":
            return act(lambda: osvc.reassign_pick_lot(o, g.user, request.form.get("reservation_id"), request.form.get("lot_id"),
                                                      request.form.get("cantidad") or None),
                       "Planificación modificada: lote cambiado.", back)
        return act(lambda: osvc.register_picking(o, g.user, request.form.get("line_id"), f_float("cantidad", True),
                                                 request.form.get("lote", "").strip()),
                   lambda p: f"Picking registrado. Avance {p}%.", back)
    # V18: el picking (iniciar con foto, registrar cantidad y lote, terminar con foto) se hace en una sola pantalla
    from ..models import PickingTask
    tareas = list(db().execute(select(PickingTask).where(PickingTask.order_id == o.id)).scalars())
    if len(tareas) == 1 and request.args.get("ver") != "plan":
        return redirect(url_for("alm.picking_task", tid=tareas[0].id))
    from ..services.stock import free_qty, lot_usable, lots_of, principal_warehouses
    candidatos = {}
    for l in o.lines:
        if l.activa:
            whs = [w.code for w in principal_warehouses(l.product)]
            candidatos[l.id] = [x for x in lots_of(l.product_code, whs)
                                if lot_usable(x, o.fecha_compromiso, o.customer)[0] and free_qty(x) > 0]
    return render_template("prep_detail.html", o=o, progress=osvc.prep_progress(o), line_reserved=line_reserved,
                           candidatos=candidatos, free=free_qty)


# ------------------------------ listas de precios (Q11) --------------------
@bp.route("/precios", methods=["GET", "POST"])
@perm_required("precios.ver", "precios.editar")
def prices():
    from ..models import PriceItem
    from ..services import prices as psvc
    if request.method == "POST" and request.form.get("accion") == "agregar":
        fm = request.form
        return act(lambda: psvc.add_item(g.user, fm.get("lista", "GENERAL"), fm.get("sku", ""), canal=fm.get("canal", ""),
                                         precio=f_float("precio"), precio_saco=f_float("precio_saco"), kg_saco=f_float("kg_saco"),
                                         motivo=fm.get("motivo", ""), cantidad_desde=f_float("cantidad_desde")),
                   "Precio mínimo agregado.", url_for("com.prices", lista=fm.get("lista", "GENERAL"), q=fm.get("sku", "")))
    if request.method == "POST" and request.form.get("accion") == "vigencia":
        fm = request.form
        return act(lambda: psvc.set_validity(g.user, fm.get("lista", "GENERAL"), f_date("vigencia_desde"), f_date("vigencia_hasta")),
                   "Vigencia actualizada.", url_for("com.prices", lista=fm.get("lista", "GENERAL")))
    if request.method == "POST":
        it = db().get(PriceItem, int(request.form["item_id"]))
        if it is None:
            abort(404)
        return act(lambda: psvc.edit_item(it, g.user, request.form.get("motivo", ""), precio=f_float("precio"),
                                          precio_kg=f_float("precio_kg"), precio_saco=f_float("precio_saco")),
                   "Precio actualizado (versión anterior en el historial).",
                   url_for("com.prices", lista=it.lista, q=request.args.get("q", ""), canal=request.args.get("canal", "")))
    lista = request.args.get("lista", "GENERAL")
    q = request.args.get("q", "").strip()
    canal = request.args.get("canal", "")
    rows = psvc.vigentes(lista, q, canal if lista == "GENERAL" else "")
    hist = psvc.history(request.args["sku"]) if request.args.get("sku") else None
    from ..models import PriceListMeta
    from ..services.core import param
    metas = {m.lista: m for m in db().execute(select(PriceListMeta)).scalars()}
    from ..models import Alert
    faltantes = list(db().execute(select(Alert).where(Alert.type_code == "PRECIO_FALTANTE", Alert.estado != "CERRADA")
                                  .order_by(Alert.id.desc()).limit(30)).scalars())
    # V64: el costo de la empresa al lado del precio mínimo (solo para quien ve costos) y filtro por margen sobre el costo
    costos = {}
    if "costos.ver" in g.perms:
        from ..services.core import param as _param
        from ..services.costs import cost_for_price_item
        for r in rows:
            costos[r.id] = cost_for_price_item(r)
        filtro = request.args.get("costo", "")
        margen_min = float(_param("precio_margen_minimo_costo_pct", 10) or 0)
        if filtro:
            def _pasa(r):
                c = costos.get(r.id)
                ref = r.precio if r.lista == "GENERAL" else r.precio_kg
                if filtro == "sin_costo":
                    return c is None
                if c is None or not ref:
                    return False
                return ref < c - 1e-9 if filtro == "bajo_costo" else ref < c * (1 + margen_min / 100) - 1e-9
            rows = [r for r in rows if _pasa(r)]
    return render_template("prices.html", rows=paginate(rows), total=len(rows), lista=lista, q=q, canal=canal, costos=costos,
                           canales=psvc.canales(), hist=hist, sku=request.args.get("sku", ""), metas=metas,
                           canal_granel=(param("lista_granel_canales", []) or ["-"])[0], faltantes=faltantes)


# ------------------------------ costos y mercado (R4, R5 – 13-oct) --------
@bp.route("/costos", methods=["GET", "POST"])
@perm_required("costos.ver")
def costs():
    from ..services import costs as csvc
    from ..models import MarketPrice, ProductCost
    if request.method == "POST":
        fm = request.form
        return act(lambda: csvc.add_market_prices([{"producto": fm.get("producto", ""), "variedad": fm.get("variedad", ""),
                                                    "precio_kg": f_float("precio_kg", True), "tipo_precio": fm.get("tipo_precio"),
                                                    "mercado": fm.get("mercado", ""), "fecha": f_date("fecha", True),
                                                    "fuente": fm.get("fuente", ""), "url": fm.get("url", "")}], g.user, "Alta manual")
                   and csvc.check_market_alerts(g.user), "Precio de mercado registrado y análisis recalculado.",
                   url_for("com.costs"))
    tipo = request.args.get("tipo", "MAYORISTA")
    analisis = csvc.market_analysis(tipo)
    costos = list(db().execute(select(ProductCost).where(ProductCost.vigente.is_(True)).order_by(ProductCost.product_code)).scalars())
    mercado = list(db().execute(select(MarketPrice).order_by(MarketPrice.fecha.desc(), MarketPrice.producto).limit(300)).scalars())
    from ..services import charts
    productos = sorted({m.producto for m in mercado if m.tipo_precio == tipo})
    sel = request.args.get("producto") or (productos[0] if productos else "")
    serie = [(m.fecha.strftime("%d/%m/%y"), m.precio_kg) for m in reversed(mercado) if m.producto == sel and m.tipo_precio == tipo]
    graf = charts.line([(f"{sel} ({tipo.lower()})", serie)], "S/ por kg", title=f"Precio de mercado {sel}")
    brechas = charts.bars([(r["code"] + " " + (r["base"] or "")[:18], r["brecha_pct"]) for r in
                           sorted(analisis, key=lambda r: r["brecha_pct"] if r["brecha_pct"] is not None else 999)
                           if r["brecha_pct"] is not None], "%", title="Margen del mercado sobre el costo")
    from ..services import market as msvc
    comparacion = [f for f in msvc.analysis(int(request.args.get("dias") or 180))["venta"]
                   if f["prom_competencia"] or f["prom_sustitutos"]]
    return render_template("costs.html", analisis=analisis, comparacion=comparacion, costos=costos, mercado=mercado, tipo=tipo, productos=productos,
                           sel=sel, graf=graf, brechas=brechas, serie=serie, impacto=csvc.quote_impact())


# ------------------------------ ficha de cliente (13-oct) ------------------
@bp.route("/clientes", methods=["GET", "POST"])
@perm_required("clientes.ver")
def customer_list():
    from ..services import customers as csv_
    if request.method == "POST":
        return act(lambda: csv_.save_customer(g.user, None, request.form), lambda c: f"Cliente {c.nombre} creado.",
                   url_for("com.customer_list"), redirect_fn=lambda c: url_for("com.customer_card", cid=c.id))
    from ..services import prices as psvc
    a = request.args
    f = {"q": a.get("q", ""), "grupo": a.get("grupo", ""), "canal": a.get("canal", ""), "vendedor_id": a.get("vendedor_id", "")}
    # V19: solo se trae de la base la página pedida (25 por defecto)
    from ..services import canales_ejecutivo as _ce
    q = csv_.search_query(f["q"], f["grupo"], f["canal"], f["vendedor_id"] or None)
    # V148: el ejecutivo con canales asignados ve solo los clientes de sus canales
    rows = paginate(q if _ce.canales_que_limitan(g.user) is None else _ce.filtrar(g.user, db().execute(q).scalars()))
    vendedores = list(db().execute(select(User).where(User.role_code.in_(("EJECUTIVO_VENTAS", "COORD_VENTAS", "JEFE_VENTAS")))
                                   .order_by(User.nombre)).scalars())
    grupos = sorted({x for x in db().execute(select(Customer.grupo).distinct()).scalars() if x})
    canales = sorted(set(psvc.canales()) | set(param("lista_granel_canales", []) or []))
    return render_template("customer_list.html", rows=rows, f=f, canal_de=psvc.channel_of, vendedores=vendedores,
                           grupos=grupos, grupos_alta=csv_.customer_groups(), canales=canales,
                           abrir_alta=request.args.get("nuevo") == "1")


@bp.route("/clientes/<int:cid>", methods=["GET", "POST"])
@perm_required("clientes.ver")
def customer_card(cid):
    from ..models import CustomerSite
    from ..services import customers as csv_
    from ..services import prices as psvc
    from ..services.core import param
    from ..services.customer_conditions import TIPO_TXT, for_customer
    c = db().get(Customer, cid) or abort(404)
    from ..services import canales_ejecutivo as _ce
    if not _ce.ve_cliente(g.user, c):  # V148: cliente de un canal que no es del ejecutivo
        abort(403)
    if request.method == "POST":
        acc = request.form.get("accion")
        if acc == "canales_cliente":  # V148: canales del cliente (Jefe o Coordinador Comercial)
            return act(lambda: _ce.asignar_canales_cliente(g.user, c, request.form.getlist("canales")),
                       "Canales del cliente guardados.", url_for("com.customer_card", cid=cid))
        if acc == "lugar":
            sid = request.form.get("site_id")
            site = db().get(CustomerSite, int(sid)) if sid else None
            if site is not None and site.customer_id != c.id:
                abort(404)
            return act(lambda: csv_.save_site(g.user, c, request.form, site), "Lugar de entrega guardado.",
                       url_for("com.customer_card", cid=cid))
        if acc in ("condicion", "condicion_resolver", "pago", "pago_confirmar", "convertir"):
            return _customer_finance_action(c, acc)
        if acc == "nota_deuda":  # V64: nota sobre la deuda para Finanzas y las demás áreas
            return act(lambda: csv_.add_debt_note(g.user, c, request.form.get("texto", "")), "Nota registrada; se avisó a Finanzas.",
                       url_for("com.customer_card", cid=cid) + "#cuenta")
        from ..services import penalties as pen
        if acc == "penalidad":
            fm = request.form
            filas = [{"tipo": t, "nombre": n, "modo": m, "valor": v} for t, n, m, v in
                     zip(fm.getlist("pen_tipo"), fm.getlist("pen_nombre"), fm.getlist("pen_modo"), fm.getlist("pen_valor"))]
            return act(lambda: pen.save_conditions(c, g.user, filas), "Condiciones y penalidades del cliente actualizadas.",
                       url_for("com.customer_card", cid=cid) + "#penalidades")
        if acc in ("penalidad_registrar", "penalidad_resolver"):
            from ..models import CustomerPenalty
            fm = request.form
            if acc == "penalidad_registrar":
                def _reg():
                    num = (fm.get("ov") or "").strip()
                    o = db().execute(select(SalesOrder).where(SalesOrder.numero == num)).scalars().first() if num else None
                    if num and (o is None or o.customer_id != c.id):
                        raise BusinessError("La OV no existe o no es de este cliente.")
                    return pen.register(c, g.user, fm.get("tipo", ""), fm.get("descripcion", ""), fm.get("monto", ""), o,
                                        f_date("fecha"))
                return act(_reg,
                           "Penalidad registrada; se alertó a Comercial.", url_for("com.customer_card", cid=cid) + "#penalidades")
            pr = db().get(CustomerPenalty, int(fm.get("pid") or 0))
            if pr is None or pr.customer_id != c.id:
                abort(404)
            return act(lambda: pen.resolve(pr, g.user, fm.get("estado", ""), fm.get("monto_pagado"), fm.get("comentario", "")),
                       "Resultado de la penalidad registrado.", url_for("com.customer_card", cid=cid) + "#penalidades")
        def _guardar():
            from flask import current_app
            from ..services.distribution import save_upload
            datos = request.form.to_dict(flat=False)
            datos = {k: (v if k in ("celulares", "correos") else v[0]) for k, v in datos.items()}
            arch = save_upload(request.files.get("contrato"), current_app.config["UPLOAD_DIR"], f"contrato_{c.ruc}")
            if arch:
                datos["contrato_archivo"] = arch
            return csv_.save_customer(g.user, c, datos)
        return act(_guardar, "Ficha guardada.", url_for("com.customer_card", cid=cid))
    canales = sorted(set(psvc.canales()) | set(param("lista_granel_canales", []) or []))
    from ..models import CustomerAction, Opportunity, Quote
    from ..services import finance as fin
    rules = fin.credit_rules()
    opps = list(db().execute(select(Opportunity).where(Opportunity.customer_id == c.id).order_by(Opportunity.id.desc())).scalars())
    acciones = list(db().execute(select(CustomerAction).where(CustomerAction.customer_id == c.id)
                                 .order_by(CustomerAction.fecha.desc()).limit(20)).scalars())
    cotiz = list(db().execute(select(Quote).where(Quote.customer_id == c.id).order_by(Quote.id.desc()).limit(20)).scalars())
    return render_template("customer_card.html", c=c, p=csv_.profile(c), fin=fin, docs_nombres=rules.get("documentos") or {},
                           tramos=rules.get("tramos") or [], todos_plazos=rules.get("plazos_todos_los_documentos") or [],
                           opps=opps, acciones=acciones, cotiz=cotiz, grupos=csv_.customer_groups(), cond=for_customer(c), canal=psvc.channel_of(c),
                           canales=canales, editable="clientes.editar" in g.perms, canales_cliente=_ce.canales_cliente,
                           tipo_txt=TIPO_TXT, penal_ind=_pen_indicator(c.id), vendedores=list(db().execute(select(User).where(User.role_code.in_(
                               ("EJECUTIVO_VENTAS", "COORD_VENTAS", "JEFE_VENTAS"))).order_by(User.nombre)).scalars()))


def _pen_indicator(cid):
    from ..services.penalties import indicator
    return indicator(customer_id=cid)


def _customer_finance_action(c, acc):
    """Ronda 23-oct-2026: condición de pago (Comercial solicita, Finanzas resuelve), comprobantes de pago y paso de
    prospecto a cliente; todo queda en el archivo del cliente."""
    from flask import current_app
    from ..services import finance as fin
    from ..services import opportunities as opsvc
    f = request.form
    back = url_for("com.customer_card", cid=c.id) + "#finanzas"
    up = current_app.config["UPLOAD_DIR"]
    if acc == "condicion":
        def _do():
            archivos = {k: fin.save_document(request.files.get(f"doc_{k}"), up, f"cond_{c.ruc}_{k.lower()}")
                        for k in (fin.credit_rules().get("documentos") or {})}
            return fin.request_condition(c, g.user, f.get("condicion"), f_float("monto"), f.get("dias") or None, archivos,
                                         f.get("comentario", ""))
        return act(_do, "Condición de pago enviada a Finanzas.", back)
    if acc == "condicion_resolver":
        return act(lambda: fin.resolve_condition(c, g.user, f.get("decision"), f.get("comentario", "")),
                   "Condición de pago resuelta.", back)
    if acc == "pago":
        return act(lambda: fin.report_payment(g.user, c, f_date("fecha") or date.today(), f_float("monto", True),
                                              fin.save_document(request.files.get("archivo"), up, f"pago_{c.ruc}"),
                                              f.get("invoice_id") or None, f.get("medio", ""), f.get("operacion", ""),
                                              f.get("observacion", "")),
                   "Comprobante registrado: Finanzas lo confirmará.", back)
    if acc == "pago_confirmar":
        from ..models import CustomerPayment
        pg = db().get(CustomerPayment, int(f.get("id") or 0)) or abort(404)
        if pg.customer_id != c.id:
            abort(404)
        return act(lambda: fin.confirm_payment(pg, g.user, f.get("ok") == "1", f.get("observacion", "")), "Pago revisado.", back)
    return act(lambda: opsvc.convert_prospect(g.user, c, fin.save_document(request.files.get("archivo"), up, f"oc_{c.ruc}")),
               "El prospecto pasó a cliente.", url_for("com.customer_card", cid=c.id))


# ------------------- precios de mercado por origen (obs. demo v0.6) -------------------
@bp.route("/mercado/registrar", methods=["POST"])
@perm_required("costos.cargar", "compras.gestionar", "importaciones.gestionar")
def market_add():
    from ..services import market
    fm = request.form
    fila = {"producto": fm.get("producto", ""), "variedad": fm.get("variedad", ""), "precio_kg": f_float("precio_kg", True),
            "tipo_precio": fm.get("tipo_precio") or "MAYORISTA", "mercado": fm.get("mercado", ""), "fecha": f_date("fecha", True),
            "fuente": fm.get("fuente", ""), "competidor": fm.get("competidor", ""), "presentacion": fm.get("presentacion", ""),
            "product_code": fm.get("product_code", "")}
    volver = fm.get("volver") or url_for("com.market_analysis")
    if not volver.startswith("/") or volver.startswith("//"):
        volver = url_for("com.market_analysis")
    return act(lambda: market.add(g.user, fm.get("categoria", ""), [fila], "Alta manual"), "Precio registrado.", volver)


@bp.route("/mercado/informe", methods=["GET", "POST"])
@perm_required("costos.cargar")
def market_report():
    """Importa un informe (Excel o PDF) y extrae los precios de productos compatibles para revisión."""
    from flask import current_app
    from ..services import market
    up = current_app.config["UPLOAD_DIR"]
    token = request.values.get("token")
    if request.method == "POST" and request.form.get("accion") == "confirmar":
        def _confirmar():
            prev = market.load_preview(up, token)
            elegidas = set(request.form.getlist("fila"))
            fecha = f_date("fecha", True)
            n = 0
            for i, x in enumerate(prev["filas"]):
                if str(i) not in elegidas:
                    continue
                cat = request.form.get(f"cat_{i}", x["categoria"])
                n += market.add(g.user, cat, [{"producto": x["producto"], "precio_kg": request.form.get(f"pkg_{i}") or x["precio_kg"],
                                               "fecha": fecha, "fuente": x["fuente"], "competidor": request.form.get(f"comp_{i}", ""),
                                               "presentacion": f"{x['presentacion_kg']:g} kg" if x.get("presentacion_kg") else "",
                                               "product_code": x["product_code"], "variedad": x["texto"][:100],
                                               "tipo_precio": "MINORISTA"}], prev["meta"]["archivo"])
            return n
        return act(_confirmar, lambda n: f"{n} precio(s) registrados desde el informe.", url_for("com.market_analysis"))
    if request.method == "POST":
        def _subir():
            f = request.files.get("archivo")
            if f is None or not f.filename:
                raise BusinessError("Seleccione el informe (Excel o PDF).")
            import os
            import tempfile
            ext = os.path.splitext(f.filename)[1].lower()
            with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
                f.save(tmp.name)
            try:
                filas = market.parse_report(tmp.name, f.filename)
            finally:
                os.unlink(tmp.name)
            return market.save_preview(up, filas, {"archivo": f.filename})
        resp = act(_subir, "Informe leído: revise las filas compatibles.", url_for("com.market_report"),
                   redirect_fn=lambda tk: url_for("com.market_report", token=tk))
        return resp
    prev = None
    if token:
        try:
            prev = market.load_preview(up, token)
        except BusinessError as e:
            flash(str(e), "error")
    return render_template("market_report.html", prev=prev, token=token, categorias=market.categorias_para(g.user),
                           hoy=date.today())


@bp.route("/mercado/sustitutos", methods=["GET", "POST"])
@perm_required("costos.ver", "mercado.sustitutos")
def market_substitutes():
    """Productos sustitutos: alta individual o por Excel (decisión del usuario, 15-oct-2026)."""
    from ..models import ProductSubstitute
    from ..services import market
    if request.method == "POST":
        if "costos.cargar" not in g.perms and "mercado.sustitutos" not in g.perms:
            abort(403)
        acc = request.form.get("accion")
        volver = url_for("com.market_substitutes")
        if acc == "desactivar":
            def _des():
                x = db().get(ProductSubstitute, int(request.form.get("sid") or 0))
                if x is None:
                    raise BusinessError("Sustituto no encontrado.")
                market.remove_substitute(g.user, x)
            return act(_des, "Sustituto desactivado.", volver)
        if acc == "excel":
            def _imp():
                f = request.files.get("archivo")
                if f is None or not f.filename:
                    raise BusinessError("Seleccione el archivo Excel.")
                import os
                import tempfile
                suf = ".pdf" if f.filename.lower().endswith(".pdf") else ".xlsx"
                with tempfile.NamedTemporaryFile(suffix=suf, delete=False) as tmp:
                    f.save(tmp.name)
                try:
                    n, errores = market.import_substitutes(g.user, tmp.name, f.filename)
                finally:
                    os.unlink(tmp.name)
                for e in errores[:20]:
                    flash(e, "error")
                return n
            return act(_imp, lambda n: f"{n} sustituto(s) nuevos registrados desde el archivo.", volver)
        return act(lambda: market.add_substitute(g.user, request.form.get("producto_base", ""),
                                                 request.form.get("sustituto", ""), request.form.get("observacion", "")),
                   "Sustituto registrado.", volver)
    filas = list(db().execute(select(ProductSubstitute).order_by(ProductSubstitute.activo.desc(),
                                                                 ProductSubstitute.producto_base,
                                                                 ProductSubstitute.sustituto)).scalars())
    return render_template("market_substitutes.html", filas=filas, bases=sorted(market.bases()),
                           editable="costos.cargar" in g.perms)


@bp.route("/mercado/analisis")
@perm_required("costos.ver")
def market_analysis():
    from ..services import charts, market
    dias = int(request.args.get("dias") or 180)
    d = market.analysis(dias)
    graf = {f["producto"]: charts.line([(n, s) for n, s in (("Compra nacional", f["serie_nacional"]),
                                                             ("Importación", f["serie_importacion"])) if s],
                                       "S/ por kg", title=f"{f['producto']}: a cuánto compramos")
            for f in d["compra"] if f["serie_nacional"] or f["serie_importacion"]}
    return render_template("market_analysis.html", d=d, graf=graf, dias=dias, categorias=market.categorias_para(g.user))


@bp.route("/estado")
@perm_required("ov.ver")
def order_status():
    """V27: Estado de OV: etapa de cada OV con indicadores (mismo estilo que «OV abiertas vs guías de SAP»)."""
    from ..services import estado_ov as eov
    a = request.args
    vend = a.get("vendedor_id") or None
    if g.user.role_code == "EJECUTIVO_VENTAS":  # el ejecutivo ve solo sus OV
        vend = g.user.id
    from ..services.ov_sap import al_dia_vista
    al_dia_vista()  # V54: las OV con guía o cerradas en SAP dejan de figurar como detenidas
    d = eov.tablero(f_date("desde"), f_date("hasta"), a.get("q", ""), vend, a.get("etapa", ""))
    vendedores = list(db().execute(select(User).where(User.role_code.in_(("EJECUTIVO_VENTAS", "COORD_VENTAS", "JEFE_VENTAS")))
                                   .order_by(User.nombre)).scalars())
    return render_template("estado_ov.html", d=d, f=a, filas=paginate(d["filas"], 30), vendedores=vendedores)


# ------------------------------ V64: vendedores de SAP por usuario --------
@bp.route("/vendedores-sap", methods=["GET", "POST"])
@perm_required("usuarios.administrar", "comercial.configurar")
def sap_sellers():
    """Cada usuario comercial ve y gestiona sus OV y, además, las que en SAP salen a nombre de los vendedores de SAP que
    se le asignan aquí (marcha blanca comercial: OV de una ejecutiva que SAP registra a nombre de otro vendedor)."""
    if request.method == "POST":
        u = db().get(User, int(request.form.get("user_id") or 0)) or abort(404)
        nombres = request.form.getlist("vendedores") + [x for x in (request.form.get("otros") or "").splitlines()]
        return act(lambda: osvc.asignar_vendedores_sap(g.user, u, nombres), f"Vendedores de SAP de {u.nombre} guardados.",
                   url_for("com.sap_sellers"))
    usuarios = list(db().execute(select(User).where(User.role_code.in_(("EJECUTIVO_VENTAS", "COORD_VENTAS", "JEFE_VENTAS",
                                                                         "ASIST_VENTAS", "GERENTE_COMERCIAL")),
                                                    User.activo.is_(True)).order_by(User.nombre)).scalars())
    nombres_usuarios = {u.nombre for u in db().execute(select(User)).scalars()}
    vistos = osvc.vendedores_sap_vistos()
    from sqlalchemy import func
    sin_usuario = {n: c for n, c in db().execute(select(SalesOrder.vendedor_nombre, func.count(SalesOrder.id))
                                                 .where(SalesOrder.vendedor_id.is_(None))
                                                 .group_by(SalesOrder.vendedor_nombre)) if (n or "").strip()}
    return render_template("v64_vendedores_sap.html", usuarios=usuarios, vistos=vistos, sin_usuario=sin_usuario,
                           nombres_usuarios=nombres_usuarios)


# ------------------------------ V140: canales a cargo de cada ejecutivo ----
@bp.route("/canales-ejecutivos", methods=["GET", "POST"])
@perm_required("canales.asignar", "comercial.configurar", "precios.ver")
def executive_channels():
    """Canales comerciales a cargo de cada ejecutivo, coordinador y jefe comercial; solo el Jefe Comercial los cambia."""
    from ..services import canales_ejecutivo as ce
    from ..services.prices import canales
    if request.method == "POST":
        if request.form.get("accion") == "clientes":  # V148: clientes sin canal, en bloque
            return act(lambda: ce.asignar_en_bloque(g.user, request.form.getlist("cliente_id"), request.form.getlist("canales")),
                       lambda n: f"Canales asignados a {n} cliente(s).", url_for("com.executive_channels") + "#sin-canal")
        u = db().get(User, int(request.form.get("user_id") or 0)) or abort(404)
        return act(lambda: ce.asignar(g.user, u, request.form.getlist("canales")), f"Canales de {u.nombre} guardados.",
                   url_for("com.executive_channels"))
    sin_canal = ce.clientes_sin_canal()
    return render_template("v140_canales_ejecutivos.html", usuarios=ce.usuarios(), canales=canales(),
                           por_canal=ce.por_canal(), puede="canales.asignar" in g.perms, canales_de=ce.canales_de,
                           ejecutivos_sin=ce.ejecutivos_sin_canal(), sin_canal=sin_canal[:200], n_sin_canal=len(sin_canal),
                           puede_clientes=ce.PERMISO_CLIENTES in g.perms)


# ------------------------------ V64: carga masiva de OV con plantilla ------
@bp.route("/carga-plantilla", methods=["GET", "POST"])
@perm_required("ov.crear")
def bulk_upload():
    """Plantilla homologada (Excel o CSV) para registrar varias OV de una vez; cada OV se valida antes de ir a SAP."""
    import os
    from flask import current_app, send_file
    from io import BytesIO
    from ..services import carga_ov
    if request.args.get("descargar"):
        return send_file(BytesIO(carga_ov.plantilla()), as_attachment=True, download_name="plantilla_ov.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if request.method == "POST":
        def _do():
            fs = request.files.get("archivo")
            if not fs or not fs.filename.lower().endswith((".xlsx", ".xlsm", ".csv")):
                raise BusinessError("Suba la plantilla en Excel (.xlsx) o CSV.")
            up = current_app.config["UPLOAD_DIR"]
            os.makedirs(up, exist_ok=True)
            ext = ".csv" if fs.filename.lower().endswith(".csv") else ".xlsx"
            path = os.path.join(up, f"carga_ov_{os.urandom(4).hex()}{ext}")
            fs.save(path)
            try:
                return carga_ov.importar(g.user, path, fs.filename, f_date("fecha_defecto"))
            finally:
                os.remove(path)

        def _msg(r):
            partes = []
            if r["creadas"]:
                partes.append(f"OV registradas: {', '.join(r['creadas'])}.")
            if r["borradores"]:
                partes.append(f"En borrador (falta adjuntar la OC u otro dato): {', '.join(r['borradores'])}.")
            if r["errores"]:
                partes.append("No se cargaron: " + " | ".join(r["errores"][:8]) + (" …" if len(r["errores"]) > 8 else ""))
            partes.append("Revise y valide cada OV antes de que se envíe a SAP.")
            return " ".join(partes)
        return act(_do, _msg, url_for("com.bulk_upload"))
    from ..services.carga_ov import COLUMNAS, por_validar
    from ..services.core import param as _param
    from ..services.maestro_skus import clientes as _cli
    return render_template("v64_carga_ov.html", columnas=COLUMNAS, pendientes=por_validar(), maestro=_cli(),
                           prompt=_param("prompt_ia_oc", "") or "")


@bp.route("/maestro-skus", methods=["GET", "POST"])
@perm_required("ov.crear")
def sku_master():
    """V86: maestro de SKUs por cliente: cargarlo (Excel) y descargar el diccionario de un cliente para la IA."""
    import os
    from io import BytesIO
    from flask import current_app, send_file
    from ..services import maestro_skus as ms
    if request.method == "POST":
        def _do():
            fs = request.files.get("archivo")
            if not fs or not fs.filename.lower().endswith((".xlsx", ".xlsm")):
                raise BusinessError("Suba el maestro en Excel (.xlsx).")
            path = os.path.join(current_app.config["UPLOAD_DIR"], f"maestro_skus_{os.urandom(4).hex()}.xlsx")
            fs.save(path)
            try:
                return ms.importar(g.user, path)
            finally:
                os.remove(path)
        return act(_do, lambda r: f"Maestro actualizado: {r['nuevos']} códigos nuevos, {r['actualizados']} actualizados"
                                  + (f", {r['omitidos']} filas sin RUC o SKU" if r["omitidos"] else "") + ".",
                   url_for("com.bulk_upload") + "#maestro")
    ruc = (request.args.get("ruc") or "").strip()
    try:
        datos, cliente = ms.exportar(ruc)
    except BusinessError as e:
        flash(str(e), "error")
        return redirect(url_for("com.bulk_upload") + "#maestro")
    nombre = "".join(ch if ch.isalnum() else "_" for ch in cliente)[:40] or ruc
    return send_file(BytesIO(datos), as_attachment=True, download_name=f"MAESTRO_{nombre}.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# V70: ven la guía, la factura y la pre-guía todos los que validan la carga (Almacén, Auxiliar de Despacho, chofer,
# Seguridad, Calidad) además de Comercial, Distribución y Facturación
VALIDAN_DOCS = ("ov.ver", "expedientes.ver", "distribucion.ver", "facturacion.cargar", "guias.estado", "ov.reservas_ver", "distribucion.carga", "distribucion.entrega", "distribucion.seguridad", "distribucion.visto_bueno_salida", "distribucion.visto_bueno_calidad", "calidad.ver", "picking.asignar", "tareas.ejecutar", "finanzas.ver")


@bp.route("/guia-sap")
@bp.route("/guia-sap/<int:docentry>")
@perm_required(*VALIDAN_DOCS)
def sap_guide(docentry=None):
    """V70: ver e imprimir (o descargar en PDF) una guía de remisión de SAP con sus productos, cantidades y lotes."""
    import io
    from flask import send_file
    from ..services import ov_sap
    if docentry is None:  # por el número de la guía (serie-correlativo)
        from ..models import SapMovement
        doc = (request.args.get("doc") or "").strip()
        m = db().execute(select(SapMovement).where(SapMovement.tipo.in_(("GUIA", "TRASLADO")), SapMovement.documento == doc)
                         .order_by(SapMovement.tipo)).scalars().first() if doc else None
        if m is None:
            abort(404)
        docentry, tipo = m.docentry, m.tipo
    else:
        tipo = "TRASLADO" if request.args.get("tipo") == "TRASLADO" else "GUIA"
    gd = ov_sap.guia_sap(docentry, leer_sap=request.args.get("sap", "1") != "0", tipo=tipo)
    if gd is None:
        abort(404)
    from ..services import guia_formato as gfmt  # V282: con el formato impreso de la guía de la empresa
    gf, rf, ruc = gfmt.armar(gd)
    html = render_template("v70_guia_sap.html", gd=gd, gf=gf, rf=rf, ruc=ruc, peso_de=gfmt.peso_de,
                           ov=osvc.order_by_number(gd["ov"]) if gd["ov"] else None)
    if request.args.get("formato") == "pdf":
        from ..services import pdfreport
        return send_file(io.BytesIO(pdfreport.html_to_pdf(html, f"Guía {gd['documento']}")), mimetype="application/pdf",
                         as_attachment=True, download_name=f"guia_{gd['documento']}.pdf")
    return html


@bp.route("/guia-sap/<int:docentry>/pdf-sap")
@perm_required(*VALIDAN_DOCS)
def sap_guide_pdf(docentry):
    """V282: el PDF de la guía electrónica tal como lo genera SAP (con su QR), para verlo, imprimirlo o descargarlo."""
    import io
    from flask import flash, send_file
    from ..services import ov_sap
    tipo = "TRASLADO" if request.args.get("tipo") == "TRASLADO" else "GUIA"
    try:
        res = ov_sap.pdf_de_sap(docentry, tipo)
    except BusinessError as e:
        res = None
        flash(str(e), "error")
    except Exception:  # noqa: BLE001
        res = None
        flash("No se pudo leer el PDF en SAP en este momento.", "error")
    if res is None:
        flash("Esta guía no tiene el PDF adjunto en SAP: se muestra con el mismo formato desde el módulo.", "warn")
        return redirect(url_for("com.sap_guide", docentry=docentry, tipo=tipo))
    nombre, datos = res
    return send_file(io.BytesIO(datos), mimetype="application/pdf", as_attachment=request.args.get("descargar") == "1",
                     download_name=nombre)


@bp.route("/factura-sap")
@perm_required(*VALIDAN_DOCS)
def sap_invoice():
    """V70: ver e imprimir (o PDF) una factura de SAP por su número."""
    import io
    from flask import send_file
    from ..services import ov_sap
    fd = ov_sap.factura_sap((request.args.get("doc") or "").strip(), leer_sap=request.args.get("sap", "1") != "0")
    if fd is None:
        abort(404)
    html = render_template("v70_factura_sap.html", fd=fd, ov=osvc.order_by_number(fd["ov"]) if fd.get("ov") else None)
    if request.args.get("formato") == "pdf":
        from ..services import pdfreport
        return send_file(io.BytesIO(pdfreport.html_to_pdf(html, f"Factura {fd['numero']}")), mimetype="application/pdf",
                         as_attachment=True, download_name=f"factura_{fd['numero']}.pdf")
    return html


@bp.route("/imprimir-documentos")
@perm_required(*VALIDAN_DOCS)
def print_documents():
    """V70: imprime juntas (o en un solo PDF) las guías y facturas de SAP que el usuario eligió en el expediente."""
    import io
    from flask import send_file
    from ..services import ov_sap
    leer = request.args.get("sap", "1") != "0"
    guias = [g for g in (ov_sap.guia_sap(int(x), leer_sap=leer) for x in request.args.getlist("g") if str(x).isdigit()) if g]
    facts = [f for f in (ov_sap.factura_sap(x.strip(), leer_sap=leer) for x in request.args.getlist("f") if x.strip()) if f]
    if not guias and not facts:
        abort(404)
    html = render_template("v70_imprimir_docs.html", guias=guias, facturas=facts)
    if request.args.get("formato") == "pdf":
        from ..services import pdfreport
        return send_file(io.BytesIO(pdfreport.html_to_pdf(html, "Documentos")), mimetype="application/pdf",
                         as_attachment=True, download_name="documentos.pdf")
    return html


@bp.route("/certificado/<int:cid>")
@perm_required(*VALIDAN_DOCS)
def view_certificate(cid):
    """V73: el certificado de calidad aprobado de la OV, en modo lectura e impresión, para quienes validan la carga
    (chofer, auxiliar, Seguridad, Almacén) y Comercial."""
    from ..models import Certificate
    from ..services import quality as qsvc
    from .calidad import _firma_url
    c = db().get(Certificate, cid) or abort(404)
    if c.estado != "APROBADO":
        abort(404)
    return render_template("certificate.html", c=c, d=c.datos, editable=qsvc.EDITABLE_CERT_FIELDS, print_mode=True,
                           tipos=qsvc.CERT_TIPOS, etiquetas=qsvc.CERT_ETIQUETAS, procesado=qsvc.CERT_PROCESADO,
                           firma_url=_firma_url(c))
