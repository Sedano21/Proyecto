"""V86 (30-nov-2026): capacitación con Costos y Presupuestos.

1. **Costo empresa y precios mínimos por canal.**
   - Costo empresa = costo de producción por kg × (1 + gasto administrativo % + gasto de venta %). Los porcentajes
     son parámetros que define Costos.
   - Precio mínimo del canal = costo empresa × (1 + margen mínimo del canal).
   - Se compara con el precio de la lista vigente.
2. **Ventas con costo, leídas de las facturas y notas de crédito de SAP.**
   - Nota de crédito por diferencia de precio: resta soles, no kilos.
   - Nota de crédito por devolución: resta soles y kilos.
   - Las notas de crédito de facturas de otro mes se muestran aparte, para depurarlas del periodo.
3. **Muestras.** Son un gasto del canal, no costo de venta. Se valorizan al costo y se agrupan por canal y cliente.
   Lo que vuelve de una muestra (devolución de tipo MUESTRA) se descuenta.
4. **Auditoría de stock de un ítem.** Todos sus movimientos registrados:
   - salidas de SAP (guías y consumos);
   - traslados del módulo;
   - ajustes por conteo;
   - devoluciones.
5. **Órdenes de fabricación de SAP.** Se alerta cuando:
   - la OF no ingresa al almacén de producción (parámetro «of_almacen_produccion»);
   - la OF tiene el mismo artículo como producto y como componente: se usó para cambiar el lote, que debería hacerse
     con salida y entrada de mercancías.
   Además se cuentan los reprocesos y se lee el comentario o sustento de la OF.
"""
import io
from collections import defaultdict
from datetime import date, datetime

from sqlalchemy import select

from ..db import db
from ..models import Product
from . import alerts
from .core import audit, param, set_param


# ------------------------------------------------------------------ 1. costo empresa y precios mínimos
def pcts():
    return {"administrativo": float(param("costo_empresa_gasto_administrativo_pct", 0) or 0),
            "venta": float(param("costo_empresa_gasto_venta_pct", 0) or 0)}


def costo_empresa_kg(product):
    from .costs import cost_per_kg
    c = cost_per_kg(product)
    if c is None:
        return None, None
    p = pcts()
    return c, round(c * (1 + (p["administrativo"] + p["venta"]) / 100), 4)


def precios_minimos(q="", tipo=""):
    """[{producto, costo_kg, costo_empresa_kg, canales: {canal: {minimo_kg, lista_kg, debajo}}}]"""
    from .costs import _por_kg
    from ..models import PriceItem
    margenes = {str(k): float(v or 0) for k, v in (param("margen_minimo_por_canal", {}) or {}).items()}
    lista = defaultdict(dict)  # code -> canal -> precio por kg vigente más bajo
    for it in db().execute(select(PriceItem).where(PriceItem.vigente.is_(True))).scalars():
        canal = it.canal or it.lista
        pk = it.precio_kg or None
        if pk is None and it.precio:
            p = db().get(Product, it.product_code)
            pk = _por_kg(p, it.precio)
        if pk:
            prev = lista[it.product_code].get(canal)
            lista[it.product_code][canal] = min(prev, pk) if prev else pk
    out = []
    qy = select(Product).order_by(Product.code)
    for p in db().execute(qy).scalars():
        if tipo and (p.tipo or "") != tipo:
            continue
        if q and q.lower() not in f"{p.code} {p.descripcion}".lower():
            continue
        costo, emp = costo_empresa_kg(p)
        if costo is None:
            continue
        canales = {}
        for canal in sorted(set(margenes) | set(lista.get(p.code, {}))):
            m = margenes.get(canal)
            minimo = round(emp * (1 + m / 100), 4) if m is not None else None
            lk = lista.get(p.code, {}).get(canal)
            canales[canal] = {"minimo_kg": minimo, "lista_kg": round(lk, 4) if lk else None, "margen_pct": m,
                              "debajo": bool(lk and lk + 1e-9 < emp), "debajo_minimo": bool(lk and minimo and lk + 1e-9 < minimo)}
        out.append({"producto": p, "costo_kg": round(costo, 4), "costo_empresa_kg": emp, "canales": canales})
    return out


# ------------------------------------------------------------------ 2. ventas con costo (SAP)
def _kg(p, cantidad):
    if p is None:
        return None
    if (p.um or "").upper().startswith("K"):
        return cantidad
    return cantidad * p.peso_kg if p.peso_kg else None


def ventas_con_costo(desde, hasta):
    """Por producto: facturado (kg y S/ sin IGV), NC por precio (solo S/), NC por devolución (kg y S/), neto, costo y
    margen. Las NC de facturas de otro mes van aparte («fuera del periodo»)."""
    from ..models import SapBilling
    from .costs import cost_per_kg
    from .facturacion_sap import clasificar_nc
    acc = defaultdict(lambda: {"fact_kg": 0.0, "fact_soles": 0.0, "nc_precio_soles": 0.0, "nc_dev_kg": 0.0,
                               "nc_dev_soles": 0.0, "sin_peso": False})
    fuera, sin_detalle = [], 0
    docs = list(db().execute(select(SapBilling).where(SapBilling.fecha >= desde, SapBilling.fecha <= hasta)).scalars())
    otro_mes = {n.id for n in clasificar_nc([d for d in docs if d.tipo == "NOTA_CREDITO"], desde)["otro_mes"]}
    for d in docs:
        o = d.origenes or {}
        if d.id in otro_mes:  # corrige una factura de un mes anterior: se depura del periodo
            fuera.append({"numero": d.numero, "fecha": d.fecha, "cliente": d.cliente, "total": d.total,
                          "tipo": o.get("nc_tipo", ""), "comentario": o.get("comentario", "")})
            continue
        if "lineas" not in o:
            sin_detalle += 1
            continue
        for ln in o.get("lineas") or []:
            p = db().get(Product, ln["codigo"])
            a = acc[ln["codigo"]]
            kg = _kg(p, ln["cantidad"])
            if kg is None:
                a["sin_peso"] = True
                kg = 0
            if d.tipo == "FACTURA":
                a["fact_kg"] += kg
                a["fact_soles"] += ln["total"]
            elif ln.get("mueve"):
                a["nc_dev_kg"] += kg
                a["nc_dev_soles"] += ln["total"]
            else:
                a["nc_precio_soles"] += ln["total"]
    filas = []
    for code, a in sorted(acc.items()):
        p = db().get(Product, code)
        neto_kg = a["fact_kg"] - a["nc_dev_kg"]
        neto_soles = a["fact_soles"] - a["nc_dev_soles"] - a["nc_precio_soles"]
        ck = cost_per_kg(p) if p is not None else None
        costo = ck * neto_kg if ck is not None else None
        filas.append({"codigo": code, "descripcion": p.descripcion if p else "", **{k: round(v, 2) if isinstance(v, float) else v
                                                                                      for k, v in a.items()},
                      "neto_kg": round(neto_kg, 2), "neto_soles": round(neto_soles, 2),
                      "precio_kg": round(neto_soles / neto_kg, 4) if neto_kg else None,
                      "costo": round(costo, 2) if costo is not None else None,
                      "margen": round(neto_soles - costo, 2) if costo is not None else None,
                      "margen_pct": round(100 * (neto_soles - costo) / neto_soles, 1) if costo is not None and neto_soles else None})
    tot = {k: round(sum(f[k] or 0 for f in filas), 2) for k in ("fact_kg", "fact_soles", "nc_precio_soles", "nc_dev_kg",
                                                                 "nc_dev_soles", "neto_kg", "neto_soles", "costo", "margen")}
    return {"filas": filas, "total": tot, "fuera_periodo": fuera, "sin_detalle": sin_detalle, "documentos": len(docs)}


# ------------------------------------------------------------------ 3. muestras como gasto por canal
def muestras(desde, hasta):
    """Muestras despachadas en el periodo (OV de muestra del módulo), valorizadas al costo, por canal y cliente;
    lo que volvió de la muestra se descuenta."""
    from ..models import ReturnReceipt, SalesOrder
    from .costs import cost_per_kg
    from .prices import channel_of
    por_canal = defaultdict(lambda: {"kg": 0.0, "costo": 0.0, "clientes": defaultdict(float)})
    filas = []
    for o in db().execute(select(SalesOrder).where(SalesOrder.tipo_venta.ilike("%MUESTRA%"),
                                                   SalesOrder.estado.notin_(("CANCELADA", "BORRADOR")))).scalars():
        f = o.fecha_compromiso
        if f is None or f < desde or f > hasta:
            continue
        vuelto = defaultdict(float)
        for r in db().execute(select(ReturnReceipt).where(ReturnReceipt.order_id == o.id, ReturnReceipt.tipo == "MUESTRA")).scalars():
            for e in r.esperado or []:
                vuelto[e["line_id"]] += float(e["cantidad"] or 0)
        canal = channel_of(o.customer) or "(sin canal)"
        for l in o.lines:
            if not l.activa:
                continue
            q = max(0.0, float(l.despachado or l.cantidad or 0) - vuelto.get(l.id, 0))
            kg = _kg(l.product, q) or 0
            ck = cost_per_kg(l.product) if l.product else None
            costo = (ck or 0) * kg
            por_canal[canal]["kg"] += kg
            por_canal[canal]["costo"] += costo
            por_canal[canal]["clientes"][o.customer.nombre] += kg
            filas.append({"ov": o.numero, "fecha": f, "cliente": o.customer.nombre, "canal": canal, "codigo": l.product_code,
                          "kg": round(kg, 2), "vuelto": vuelto.get(l.id, 0), "costo": round(costo, 2), "sin_costo": ck is None})
    canales = [{"canal": c, "kg": round(v["kg"], 2), "costo": round(v["costo"], 2),
                "clientes": sorted(((k, round(x, 2)) for k, x in v["clientes"].items()), key=lambda t: -t[1])}
               for c, v in sorted(por_canal.items())]
    return {"filas": filas, "canales": canales, "kg": round(sum(c["kg"] for c in canales), 2),
            "costo": round(sum(c["costo"] for c in canales), 2)}


# ------------------------------------------------------------------ 4. auditoría de stock de un ítem
def auditoria_stock(code, desde=None, hasta=None):
    from ..models import PhysicalCount, PhysicalCountLine, ReturnReceipt, SapMovement, SalesOrder, StockLot, Transfer
    code = (code or "").strip().upper()
    movs = []

    def _ok(f):
        return f is not None and (not desde or f >= desde) and (not hasta or f <= hasta)
    for m in db().execute(select(SapMovement).where(SapMovement.product_code == code,
                                                    SapMovement.tipo != "TRASLADO")).scalars():  # V278
        if _ok(m.fecha):
            movs.append({"fecha": m.fecha, "origen": "SAP", "tipo": "Guía (salida)" if m.tipo == "GUIA" else "Consumo de producción",
                         "documento": m.documento, "detalle": m.cliente or m.orden_fabricacion or m.ov_numero,
                         "cantidad": -abs(m.cantidad or 0)})
    for t in db().execute(select(Transfer).join(StockLot, Transfer.origen_lot_id == StockLot.id)
                          .where(StockLot.product_code == code)).scalars():
        f = t.ts.date() if t.ts else None
        if _ok(f):
            movs.append({"fecha": f, "origen": "Módulo", "tipo": "Traslado entre almacenes", "documento": f"#{t.id}",
                         "detalle": f"{t.lot.warehouse_code if t.lot else ''} → {t.destino_code} · lote "
                                    f"{t.lot.lote if t.lot else ''} · {t.estado.lower()}",
                         "cantidad": 0, "cantidad_traslado": t.cantidad})
    for ln in db().execute(select(PhysicalCountLine).where(PhysicalCountLine.product_code == code)).scalars():
        c = db().get(PhysicalCount, ln.count_id)
        f = c.fecha if c is not None else None
        if _ok(f):
            dif = (ln.sobrante or 0) - (ln.faltante or 0)
            movs.append({"fecha": f, "origen": "Módulo", "tipo": "Conteo físico / ajuste", "documento": f"Conteo #{c.id}",
                         "detalle": f"lote {ln.lote or '—'} · SAP {ln.sap or 0:g} · físico {ln.fisico or 0:g}"
                                    + (f" · {ln.comentario}" if ln.comentario else ""), "cantidad": dif})
    for r in db().execute(select(ReturnReceipt)).scalars():
        for e in r.esperado or []:
            if e.get("producto") == code and _ok(r.ts.date()):
                o = db().get(SalesOrder, r.order_id)
                movs.append({"fecha": r.ts.date(), "origen": "Módulo", "tipo": f"Devolución ({r.tipo.lower()})",
                             "documento": f"OV {o.numero if o else r.order_id}", "detalle": r.estado.lower(),
                             "cantidad": float(e.get("cantidad") or 0)})
    movs.sort(key=lambda x: x["fecha"], reverse=True)
    stock = sum(l.cantidad or 0 for l in db().execute(select(StockLot).where(StockLot.product_code == code)).scalars())
    return {"codigo": code, "producto": db().get(Product, code), "movimientos": movs, "stock_modulo": round(stock, 3)}


# ------------------------------------------------------------------ 5. órdenes de fabricación
def revisar_of(user, ordenes):
    """Alertas de las OF de SAP: almacén distinto al de producción y OF usada para cambiar el lote; cuenta los
    reprocesos. Guarda el resultado para la pantalla de Costos."""
    alm = str(param("of_almacen_produccion", "") or "").strip().upper()
    palabras = [str(x).lower() for x in (param("of_palabras_reproceso", ["reproceso"]) or [])]
    filas, n_alm, n_lote, n_rep = [], 0, 0, 0
    for o in ordenes:
        comentario = o.get("comentario", "") or ""
        comps = {c["producto"] for c in o.get("componentes") or []}
        mismo = o["producto"] in comps
        fuera = bool(alm and o.get("almacen") and o["almacen"].upper() != alm)
        rep = any(p in comentario.lower() for p in palabras) or any(str(c).upper().startswith("RE-") for c in comps)
        n_alm += fuera
        n_lote += mismo
        n_rep += rep
        if fuera or mismo or rep:
            filas.append({"orden": o["orden"], "producto": o["producto"], "fecha": o.get("fecha", ""), "almacen": o.get("almacen", ""),
                          "fuera_almacen": fuera, "cambio_lote": mismo, "reproceso": rep, "comentario": comentario[:300]})
        if fuera:
            alerts.emit("OF_OBSERVADA", f"OF {o['orden']} ({o['producto']}) ingresa a {o['almacen']}, no a {alm}",
                        "La producción debe ingresar al almacén de producción. " + (f"Sustento: {comentario}" if comentario else ""),
                        "ProductionOrderSAP", o["orden"], dedup_key=f"OF_ALM:{o['orden']}", creado_por=user)
        if mismo:
            alerts.emit("OF_OBSERVADA", f"OF {o['orden']}: el producto {o['producto']} también es componente",
                        "Parece una OF para cambiar el lote. El cambio de lote se registra con salida y entrada de mercancías, "
                        "no con una orden de fabricación. " + (f"Sustento: {comentario}" if comentario else ""),
                        "ProductionOrderSAP", o["orden"], dedup_key=f"OF_LOTE:{o['orden']}", creado_por=user)
    res = {"ts": datetime.now().isoformat(timespec="minutes"), "ordenes": len(ordenes), "fuera_almacen": n_alm,
           "cambio_lote": n_lote, "reprocesos": n_rep, "filas": filas[:300]}
    set_param("costos_of_ultimo", res, user)
    if user is not None:
        audit(user, "OF_REVISADAS", "ProductionOrderSAP", "", {k: v for k, v in res.items() if k != "filas"})
    return res


# ------------------------------------------------------------------ Excel
def excel(desde, hasta):
    from openpyxl import Workbook
    from openpyxl.styles import Font
    v, m = ventas_con_costo(desde, hasta), muestras(desde, hasta)
    wb = Workbook()
    ws = wb.active
    ws.title = "Ventas con costo"
    ws.append([f"Ventas con costo {desde:%d/%m/%Y} – {hasta:%d/%m/%Y} (facturas y notas de crédito de SAP, sin IGV)"])
    ws["A1"].font = Font(bold=True)
    ws.append(["Código", "Descripción", "Facturado kg", "Facturado S/", "NC precio S/ (no resta kg)", "NC devolución kg",
               "NC devolución S/", "Neto kg", "Neto S/", "Precio S/kg", "Costo S/", "Margen S/", "Margen %"])
    for f in v["filas"]:
        ws.append([f["codigo"], f["descripcion"], f["fact_kg"], f["fact_soles"], f["nc_precio_soles"], f["nc_dev_kg"],
                   f["nc_dev_soles"], f["neto_kg"], f["neto_soles"], f["precio_kg"], f["costo"], f["margen"], f["margen_pct"]])
    t = v["total"]
    ws.append(["Total", "", t["fact_kg"], t["fact_soles"], t["nc_precio_soles"], t["nc_dev_kg"], t["nc_dev_soles"],
               t["neto_kg"], t["neto_soles"], "", t["costo"], t["margen"]])
    fz = wb.create_sheet("NC de otro mes")
    fz.append(["NC", "Fecha", "Cliente", "Total S/", "Tipo", "Comentario / sustento"])
    for x in v["fuera_periodo"]:
        fz.append([x["numero"], x["fecha"], x["cliente"], x["total"], x["tipo"], x["comentario"]])
    ms = wb.create_sheet("Muestras (gasto)")
    ms.append(["OV", "Fecha", "Cliente", "Canal", "Código", "Kg", "Volvió", "Costo S/"])
    for x in m["filas"]:
        ms.append([x["ov"], x["fecha"], x["cliente"], x["canal"], x["codigo"], x["kg"], x["vuelto"], x["costo"]])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
