"""V86 (30-nov-2026): guías de remisión, según la capacitación de la asistente de distribución.

- **Comentario de la guía en SAP.** Va primero el número de la OC del cliente y al final la OV, como lo escribe hoy la
  asistente: «192459 LENTEJA ESTON Basado en Pedidos de cliente 1636870.». El formato está en el parámetro
  «guia_comentario_formato».
- **Anular una guía SUNAT cargada por error.** Se puede anular una guía SUNAT que se subió y no debía subirse.
  - Si su stock ya se descontó en el módulo, ese stock vuelve a los mismos lotes.
  - Si ya está en SAP, queda marcada para anular la entrega en SAP: el módulo no anula documentos en SAP.
- **Corregir el lote de una guía ya generada.** A veces pican tarde y la guía ya salió con un lote equivocado. Hoy la
  asistente lo corrige en Word; ahora se corrige en el módulo aunque la guía ya esté en SAP, y queda el aviso de
  corregirlo también en SAP. Si lo que cambia es la cantidad, se anula la guía y se carga de nuevo.
- **Guías con detalle.** Todas las guías cargadas (SUNAT regularizadas y pre-guías de la OV), una fila por producto y
  lote, con filtros y Excel.
"""
import io
from datetime import date, datetime

from sqlalchemy import select

from ..db import db
from ..models import SalesOrder, SapMovement, SunatGuide, now
from .core import BusinessError, audit, has_perm, param

FORMATO_DEFECTO = "Basado en Pedidos de cliente {ov}."  # V334: igual que SAP (la OC va en Referencia)


def comentario_guia(order=None, ov="", producto="", oc="", extra=""):
    """Comentario de la entrega en SAP: OC primero, OV al final (parámetro «guia_comentario_formato»)."""
    oc = (oc or (order.oc_numero if order is not None else "") or "").strip()
    ov = (ov or (order.sap_docnum if order is not None and order.sap_docnum else (order.numero if order is not None else ""))
          or "").strip()
    if not producto and order is not None:
        activas = [l for l in order.lines if l.activa]
        if activas:
            p = activas[0].product
            producto = (p.descripcion if p is not None else activas[0].product_code) + (" y otros" if len(activas) > 1 else "")
    fmt = param("guia_comentario_formato", FORMATO_DEFECTO) or FORMATO_DEFECTO
    try:
        txt = fmt.format(oc=oc, producto=(producto or "").strip(), ov=ov)
    except (KeyError, IndexError, ValueError):
        txt = FORMATO_DEFECTO.format(oc=oc, producto=producto, ov=ov)
    if extra:
        txt = f"{txt} {extra}"
    return " ".join(txt.split())[:254]


# ------------------------------------------------------------------ anular una guía SUNAT cargada por error
def anular(user, g, motivo):
    if not (has_perm(user, "guias.sunat_cargar") or has_perm(user, "guias.regularizar_inventario")):
        raise BusinessError("Anulan la guía Distribución y la Jefatura de Operaciones.")
    if g.estado == "ANULADA":
        raise BusinessError("La guía ya está anulada.")
    motivo = (motivo or "").strip()
    if len(motivo) < 5:
        raise BusinessError("Indique por qué se anula (p. ej. «no debió subirse», «cambió la cantidad»).")
    devuelto = []
    if (g.inventario or {}).get("decision") == "DESCONTADO":
        from ..models import StockLot
        for d in (g.inventario or {}).get("detalle") or []:
            lot = db().execute(select(StockLot).where(StockLot.product_code == d["producto"], StockLot.lote == d["lote"],
                                                      StockLot.warehouse_code == d["almacen"])).scalars().first()
            if lot is not None:
                lot.cantidad = round((lot.cantidad or 0) + float(d["cantidad"]), 6)
                devuelto.append(d)
        g.inventario = dict(g.inventario, devuelto_al_anular=True)
    en_sap = (g.sap or {}).get("estado") == "OK"
    if en_sap:
        g.sap = dict(g.sap, anular_en_sap=True)
    g.estado = "ANULADA"
    g.ediciones = list(g.ediciones or []) + [{"user": user.nombre, "ts": now().isoformat(timespec="minutes"),
                                              "motivo": motivo, "anulada": True, "lineas_cambiadas": False,
                                              "stock_devuelto": len(devuelto), "en_sap": en_sap}]
    audit(user, "GUIA_SUNAT_ANULADA", "SunatGuide", g.id, {"guia": f"{g.serie}-{g.numero}", "motivo": motivo,
                                                            "stock_devuelto": devuelto, "en_sap": en_sap})
    return g


def solo_cambia_lote(antes, nuevas):
    """True si las líneas nuevas tienen los mismos productos y cantidades (solo cambian lote, FP o FV)."""
    def base(xs):
        return sorted((str(x.get("codigo") or ""), round(float(x.get("cantidad") or 0), 6)) for x in xs)
    return base(antes) == base(nuevas)


# ------------------------------------------------------------------ guías con detalle
def _desc(code):
    from ..models import Product
    p = db().get(Product, code) if code else None
    return p.descripcion if p else ""


def detalle(desde=None, hasta=None, q="", estado=""):
    """Una fila por producto y lote de cada guía: SUNAT regularizadas, pre-guías de las OV y (V278) las guías que solo
    están en SAP: entregas y traslados entre almacenes."""
    q = (q or "").strip().lower()
    filas = []
    docs_sap = set(db().execute(select(SapMovement.documento).where(SapMovement.tipo == "GUIA")).scalars())
    sq = select(SunatGuide).order_by(SunatGuide.id.desc())
    for g in db().execute(sq).scalars():
        f = g.fecha_traslado or g.fecha_emision or g.ts.date()
        if (desde and f < desde) or (hasta and f > hasta):
            continue
        est = "ANULADA" if g.estado == "ANULADA" else ("EN SAP" if (g.sap or {}).get("estado") == "OK" else "POR REGISTRAR EN SAP")
        for x in g.lineas or []:
            filas.append({"origen": "SUNAT", "guia": f"{g.serie}-{g.numero}", "fecha": f, "cliente": g.destinatario,
                          "ruc": g.destinatario_ruc, "oc": g.order.oc_numero if g.order else "",
                          "ov": g.sap_ov or (g.order.numero if g.order else ""), "codigo": x.get("codigo", ""),
                          "descripcion": x.get("descripcion", ""), "lote": x.get("lote", ""), "fv": x.get("fv", ""),
                          "cantidad": float(x.get("cantidad") or 0), "placa": g.placa, "estado": est,
                          # V283: si la guía está en SAP, su número abre la guía de SAP (con su PDF adjunto)
                          "url": ("com.sap_guide", {"doc": f"{g.serie}-{g.numero}"}) if f"{g.serie}-{g.numero}" in docs_sap
                          else ("v22.sunat_guides", {}),
                          "sap_doc": f"{g.serie}-{g.numero}" if f"{g.serie}-{g.numero}" in docs_sap else ""})
    oq = select(SalesOrder).where(SalesOrder.preguia.isnot(None))
    for o in db().execute(oq).scalars():
        pg = o.preguia or {}
        if not pg.get("items"):
            continue
        try:
            f = date.fromisoformat(str(pg.get("fecha_guia") or "")[:10])
        except ValueError:
            f = o.fecha_compromiso or date.today()
        if (desde and f < desde) or (hasta and f > hasta):
            continue
        sap = pg.get("sap") or {}
        est = "EN SAP" if sap.get("estado") == "ENVIADA" and sap.get("docnum") else {
            "POR_VALIDAR": "PRE-GUÍA POR VALIDAR", "OBSERVADA": "PRE-GUÍA OBSERVADA", "VALIDADA": "VALIDADA"}.get(
            pg.get("estado"), pg.get("estado") or "PRE-GUÍA")
        for it in pg.get("items") or []:
            lotes = it.get("lotes") or [{"lote": "", "cantidad": it.get("preparado")}]
            for b in lotes:
                filas.append({"origen": "PRE-GUÍA", "guia": sap.get("docnum") or f"OV {o.numero}",
                              "fecha": f, "cliente": o.customer.nombre if o.customer else "",
                              "ruc": o.customer.ruc if o.customer else "", "oc": o.oc_numero, "ov": o.sap_docnum or o.numero,
                              "codigo": it.get("codigo", ""), "descripcion": it.get("descripcion", ""),
                              "lote": b.get("lote", ""), "fv": b.get("fv", ""), "cantidad": float(b.get("cantidad") or 0),
                              "placa": pg.get("placa", ""), "estado": est,
                              # V283: la pre-guía ya enviada a SAP abre la guía de SAP (con su PDF adjunto)
                              "url": ("com.sap_guide", {"docentry": sap["docentry"]}) if sap.get("docentry") and sap.get("docnum")
                              else ("com.order_detail", {"oid": o.id})})
    # V278: «todas las guías, así no estén relacionadas con una OV: también las internas o de cualquier denominación»:
    # las que solo están en SAP (entregas y traslados entre almacenes con guía) y no salieron ya arriba
    ya = {x["guia"] for x in filas}
    ya_entries = {(o.preguia or {}).get("sap", {}).get("docentry") for o in db().execute(oq).scalars()} - {None}
    movs = [m for m in db().execute(select(SapMovement).where(SapMovement.tipo.in_(("GUIA", "TRASLADO")))
                                    .order_by(SapMovement.docentry, SapMovement.id)).scalars()
            if m.fecha is not None and not ((desde and m.fecha < desde) or (hasta and m.fecha > hasta))]
    # V296: las descripciones en UNA consulta (antes «setdefault(code, _desc(code))» consultaba el producto en cada
    # fila: 10 000 consultas en producción con un rango de 3 meses)
    from ..models import Product
    codigos = {m.product_code for m in movs if m.product_code}
    por_doc = {c: (d or "") for c, d in db().execute(select(Product.code, Product.descripcion)
                                                     .where(Product.code.in_(codigos))).all()} if codigos else {}
    for m in movs:
        f = m.fecha
        if m.documento in ya or (m.tipo == "GUIA" and m.docentry in ya_entries):
            continue
        filas.append({"origen": "SAP · TRASLADO" if m.tipo == "TRASLADO" else "SAP · ENTREGA", "guia": m.documento,
                      "fecha": f, "cliente": m.cliente, "ruc": "", "oc": "", "ov": m.ov_numero or "",
                      "codigo": m.product_code, "descripcion": por_doc.get(m.product_code, ""),
                      "lote": "", "fv": "", "cantidad": float(m.cantidad or 0), "placa": "", "estado": "EN SAP",
                      "url": ("com.sap_guide", {"doc": m.documento}),  # V281: entregas y traslados se abren igual
                      "sap_doc": m.documento if m.tipo == "GUIA" else ""})
    filas.sort(key=lambda x: (x["fecha"], x["guia"]), reverse=True)
    return filtrar(filas, q, estado)


def filtrar(filas, q="", estado=""):
    q = (q or "").strip().lower()
    if q:
        filas = [x for x in filas if q in " ".join(str(v) for k, v in x.items() if k != "url").lower()]
    if estado:
        filas = [x for x in filas if x["estado"] == estado]
    return filas


def detalle_excel(filas):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Guías"
    cab = ["Origen", "Guía", "Fecha", "Cliente", "RUC", "OC", "OV", "Código", "Descripción", "Lote", "FV", "Cantidad",
           "Placa", "Estado"]
    ws.append(cab)
    for x in filas:
        ws.append([x["origen"], x["guia"], x["fecha"], x["cliente"], x["ruc"], x["oc"], x["ov"], x["codigo"],
                   x["descripcion"], x["lote"], x["fv"], x["cantidad"], x["placa"], x["estado"]])
    ws.auto_filter.ref = ws.dimensions
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
