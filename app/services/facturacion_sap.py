"""V52 (17-nov-2026): facturación del mes desde SAP.

«Cómo va la empresa» mostraba como «Venta del mes» la suma de las OV del módulo, que no es la facturación que reporta
Comercial (facturas − notas de crédito de SAP). Además, las facturas de SAP solo quedaban en el módulo si el cliente ya
existía en su maestro. Aquí se leen de SAP todas las facturas y notas de crédito (no anuladas) con su total en soles
(DocTotal, moneda local) y su IGV (VatSum), sin depender del maestro de clientes."""
from datetime import date, timedelta

from sqlalchemy import select

from ..db import db
from ..models import SapBilling, now
from .core import param


def sync(user, sl=None, desde=None):
    from . import sap_sl
    from .sap_v31 import historial_desde
    hay = db().execute(select(SapBilling.id).limit(1)).first() is not None
    # V70: si las facturas leídas antes aún no traen de qué guía y OV salen, se relee todo el historial una vez
    sin_origen = hay and any(not (x.origenes or {}).get("leido") or (x.tipo == "NOTA_CREDITO" and "facturas" not in (x.origenes or {}))
                             or "lineas" not in (x.origenes or {})  # V86: detalle por producto para el reporte con costo
                             or "oc" not in (x.origenes or {})  # V89: orden de compra del cliente (enlace con la OV)
                             for x in db().execute(select(SapBilling).order_by(SapBilling.id.desc()).limit(50)).scalars())
    if sin_origen and desde is None:
        from .sap_v31 import historial_desde as _hd
        desde = _hd()
    hoy = date.today()
    # la primera vez, desde el inicio del historial (para comparar con el año anterior); luego, el mes en curso y el
    # anterior (las notas de crédito o anulaciones tardías)
    desde = desde or ((hoy.replace(day=1) - timedelta(days=1)).replace(day=1) if hay else historial_desde())
    propio = sl is None
    sl = sl or sap_sl.ServiceLayer()
    try:
        if propio:
            sl.login()
        docs = []
        from . import sap_doc_extras as _dx  # V88: comentarios y campos internos de quien registra la factura
        mts = {t: (_dx.metas(sl, _dx.TABLAS[t][1]) if param("sap_leer_datos_internos", True) else {})
               for t in ("FACTURA", "NOTA_CREDITO")}
        for tipo, ent in (("FACTURA", "Invoices"), ("NOTA_CREDITO", "CreditNotes")):
            extra = ",DocType,Comments" + "".join("," + c for c in (param("sap_campos_comentario", []) or []) if c)
            extra += "".join(",U_" + n for n in mts[tipo] if ("U_" + n) not in extra)
            base = ("DocEntry,DocNum,FolioPrefixString,FolioNumber,CardCode,CardName,DocDate,DocCurrency,DocTotal,VatSum,"
                    "Cancelled,NumAtCard,DocumentLines")
            try:  # V303: también CancelStatus (el documento de cancelación que crea SAP al anular)
                filas = sl.get_all(ent, {"$filter": f"DocDate ge '{desde.isoformat()}'", "$select": base + ",CancelStatus" + extra})
            except Exception:  # noqa: BLE001 — versión de SAP sin ese campo: como antes
                filas = sl.get_all(ent, {"$filter": f"DocDate ge '{desde.isoformat()}'", "$select": base + extra})
            for d in filas:
                docs.append((tipo, d))
        # V70: OV de origen (líneas basadas en una OV, BaseType 17) para ver la factura en la OV
        from .sap_v29 import _por_entry
        ovs = _por_entry(sl, "Orders", [ln.get("BaseEntry") for _, d in docs for ln in d.get("DocumentLines") or []
                                        if ln.get("BaseType") == 17], "DocEntry,DocNum")
    finally:
        if propio:
            sl.logout()
    for tipo, d in docs:  # V88
        try:
            if d.get("DocEntry") and not anulado(d):
                _dx.guardar(tipo, d["DocEntry"], d, mts.get(tipo))
        except Exception:  # noqa: BLE001 — los datos internos no impiden la facturación
            pass
    existentes = {x.clave: x for x in db().execute(select(SapBilling).where(SapBilling.fecha >= desde)).scalars()}
    nuevas = act = anuladas = 0
    vistos = set()
    for tipo, d in docs:
        clave = f"{tipo}:{d.get('DocEntry')}"
        vistos.add(clave)
        if anulado(d):
            if clave in existentes:
                db().delete(existentes.pop(clave))
                anuladas += 1
            continue
        try:
            fecha = sap_sl._d(d.get("DocDate"))
        except ValueError:
            fecha = None
        if fecha is None:
            continue
        datos = {"tipo": tipo, "numero": sap_sl._folio(d), "fecha": fecha, "cardcode": (d.get("CardCode") or "")[:30],
                 "cliente": (d.get("CardName") or "")[:200], "moneda": (d.get("DocCurrency") or "")[:10],
                 "total": float(d.get("DocTotal") or 0), "igv": float(d.get("VatSum") or 0),
                 "origenes": origenes(d, ovs)}
        x = existentes.get(clave)
        if x is None:
            db().add(SapBilling(clave=clave, ts=now(), **datos))
            nuevas += 1
        elif any(getattr(x, k) != v for k, v in datos.items()):
            for k, v in datos.items():
                setattr(x, k, v)
            act += 1
    db().flush()
    return {"desde": desde.isoformat(), "leidas": len(docs), "nuevas": nuevas, "actualizadas": act, "anuladas": anuladas}


def anulado(d):
    """V303: «no estás agarrando bien la facturación y notas de crédito»: al anular una factura o NC, SAP marca la original
    como anulada (Cancelled = tYES) y crea un DOCUMENTO DE CANCELACIÓN del mismo tipo (CancelStatus = csCancellation,
    Cancelled = tNO). Antes solo se descartaba la original y el de cancelación se sumaba como una factura (o NC) más."""
    return d.get("Cancelled") in ("tYES", "csYes", "Y") or d.get("CancelStatus") in ("csYes", "csCancellation", "C", "Y")


def origenes(d, ovs=None):
    """V70: {guias: [DocEntry de la entrega], ovs: [DocNum de la OV]} de las líneas de la factura (BaseType 15 = entrega,
    17 = orden de venta). V86: en las notas de crédito, si son por DEVOLUCION (mueven stock) o por diferencia de PRECIO
    (sin movimiento de stock o de tipo servicio), las facturas que corrigen (BaseType 13), los kilos/unidades que
    devuelven y el comentario (sustento) del documento."""
    guias, nums, facts = [], [], []
    cant_dev = 0.0
    servicio = (d.get("DocType") or "") in ("dDocument_Service", "S")
    mueve = False
    for ln in d.get("DocumentLines") or []:
        if ln.get("BaseType") == 15 and ln.get("BaseEntry") and int(ln["BaseEntry"]) not in guias:
            guias.append(int(ln["BaseEntry"]))
        if ln.get("BaseType") == 17 and ln.get("BaseEntry"):
            n = str(((ovs or {}).get(ln["BaseEntry"]) or {}).get("DocNum") or "")
            if n and n not in nums:
                nums.append(n)
        if ln.get("BaseType") == 13 and ln.get("BaseEntry") and int(ln["BaseEntry"]) not in facts:
            facts.append(int(ln["BaseEntry"]))
        if not servicio and ln.get("WithoutInventoryMovement") not in ("tYES", "Y") and float(ln.get("Quantity") or 0) > 0:
            mueve = True
            cant_dev += float(ln.get("Quantity") or 0)
    # V86: detalle por producto (para el reporte de ventas con costo): código, cantidad, total de la línea sin IGV y si
    # la línea mueve stock (en las NC por precio no se restan kilos)
    lineas = [{"codigo": ln.get("ItemCode") or "", "cantidad": float(ln.get("Quantity") or 0),
               "total": float(ln.get("LineTotal") or 0),
               "mueve": not servicio and ln.get("WithoutInventoryMovement") not in ("tYES", "Y")}
              for ln in d.get("DocumentLines") or [] if ln.get("ItemCode")]
    out = {"guias": guias, "ovs": nums, "leido": True, "facturas": facts, "lineas": lineas,
           "oc": str(d.get("NumAtCard") or "").strip()[:60],  # V89: orden de compra del cliente (referencia)
           "comentario": " · ".join(str(d.get(k)) for k in ["Comments"] + list(param("sap_campos_comentario", []) or [])
                                    if d.get(k))[:500]}
    if facts or d.get("DocType") is not None:
        out["nc_tipo"] = "DEVOLUCION" if mueve else "PRECIO"
        out["cantidad_devuelta"] = round(cant_dev, 3) if mueve else 0
    return out


def resumen(desde, hasta, canal=""):
    """Facturación del periodo: facturas, notas de crédito y neto, con y sin IGV. None si no hay datos de SAP."""
    q = select(SapBilling).where(SapBilling.fecha >= desde, SapBilling.fecha <= hasta)
    docs = list(db().execute(q).scalars())
    if not docs and db().execute(select(SapBilling.id).limit(1)).first() is None:
        return None
    if canal:
        from ..models import Customer
        from .margin import channel
        nombres = {d.cliente for d in docs}
        canal_de = {c.nombre: channel(c) for c in db().execute(select(Customer).where(Customer.nombre.in_(list(nombres) or [""])))
                    .scalars()}
        docs = [d for d in docs if canal_de.get(d.cliente) == canal]
    fac = [d for d in docs if d.tipo == "FACTURA"]
    nc = [d for d in docs if d.tipo == "NOTA_CREDITO"]
    t = lambda xs: round(sum(x.total for x in xs), 2)  # noqa: E731
    b = lambda xs: round(sum(x.total - x.igv for x in xs), 2)  # noqa: E731
    cl = clasificar_nc(nc, desde)
    return {"facturas": t(fac), "notas_credito": t(nc), "neto": round(t(fac) - t(nc), 2), "n_facturas": len(fac),
            "n_notas": len(nc), "facturas_sin_igv": b(fac), "notas_sin_igv": b(nc), "neto_sin_igv": round(b(fac) - b(nc), 2),
            "nc_devolucion": t(cl["DEVOLUCION"]), "nc_precio": t(cl["PRECIO"]), "nc_sin_clasificar": t(cl[""]),
            "nc_otro_mes": t(cl["otro_mes"]), "n_nc_otro_mes": len(cl["otro_mes"]),
            "desde": desde, "hasta": hasta, "ultima": max((d.fecha for d in docs), default=None)}


def clasificar_nc(notas, desde):
    """V86: notas de crédito por tipo (DEVOLUCION / PRECIO / '' sin dato aún) y las que corrigen facturas de un mes
    anterior al periodo («fuera del parámetro»: impactan este mes por un documento de otro)."""
    out = {"DEVOLUCION": [], "PRECIO": [], "": [], "otro_mes": []}
    bases = {int(e) for n in notas for e in (n.origenes or {}).get("facturas") or []}
    fechas = {}
    if bases:
        for x in db().execute(select(SapBilling).where(SapBilling.clave.in_([f"FACTURA:{e}" for e in bases]))).scalars():
            fechas[int(x.clave.split(":")[1])] = x.fecha
    ini = desde.replace(day=1)
    for n in notas:
        o = n.origenes or {}
        out[o.get("nc_tipo") or ""].append(n)
        fs = [fechas.get(int(e)) for e in o.get("facturas") or []]
        if any(f is not None and f < ini for f in fs):
            out["otro_mes"].append(n)
    return out


def ov_del_periodo(desde, hasta, canal=""):
    """V55: las OV de SAP con despacho (fecha de entrega) en el periodo, sin las anuladas: su valor en soles con y sin
    IGV (líneas de la OV), lo ya despachado (proporcional a lo entregado) y lo que falta despachar; además, las que
    se ingresaron (emitieron) en el periodo. None si las OV de SAP aún no traen su valor (se completa en la próxima
    lectura del historial)."""
    from ..models import SapOrderLine
    if db().execute(select(SapOrderLine.id).where(SapOrderLine.total != 0).limit(1)).first() is None:
        return None
    # V390: sin las órdenes de servicio (no se despachan), igual que los indicadores comerciales: así «por despachar»,
    # «ya salió» y «cerrado sin entregar» son las mismas cifras en las dos pantallas
    lineas = list(db().execute(select(SapOrderLine).where(SapOrderLine.fecha_entrega >= desde,
                                                          SapOrderLine.fecha_entrega <= hasta,
                                                          SapOrderLine.estado != "CANCELADA",
                                                          SapOrderLine.clase != "SERVICIO")).scalars())
    ingresadas = list(db().execute(select(SapOrderLine).where(SapOrderLine.fecha >= desde, SapOrderLine.fecha <= hasta,
                                                              SapOrderLine.estado != "CANCELADA")).scalars())
    if canal:
        from ..models import Customer
        from .margin import channel
        nombres = {x.cliente for x in lineas + ingresadas}
        canal_de = {c.nombre: channel(c) for c in db().execute(select(Customer).where(Customer.nombre.in_(list(nombres) or [""])))
                    .scalars()}
        lineas = [x for x in lineas if canal_de.get(x.cliente) == canal]
        ingresadas = [x for x in ingresadas if canal_de.get(x.cliente) == canal]
    con = lambda x: (x.total or 0) + (x.igv or 0)  # noqa: E731
    frac = lambda x: min((x.entregado or 0) / x.cantidad, 1.0) if x.cantidad else 0.0  # noqa: E731
    total = sum(con(x) for x in lineas)
    desp = sum(con(x) * frac(x) for x in lineas)
    # V314: sin IGV y separando lo cerrado sin entregar (perdido) de lo que aún falta despachar (OV abiertas)
    desp_sin = sum((x.total or 0) * frac(x) for x in lineas)
    pend_sin = sum((x.total or 0) * (1 - frac(x)) for x in lineas if x.estado == "ABIERTA" and not x.linea_cerrada)
    perd_sin = sum((x.total or 0) * (1 - frac(x)) for x in lineas if x.estado != "ABIERTA" or x.linea_cerrada)
    return {"total": round(total, 2), "sin_igv": round(sum(x.total or 0 for x in lineas), 2),
            "despachado_sin": round(desp_sin, 2), "por_despachar_sin": round(pend_sin, 2), "perdido_sin": round(perd_sin, 2),
            "despachado": round(desp, 2), "por_despachar": round(total - desp, 2), "n": len({x.docnum for x in lineas}),
            "ingresadas": round(sum(con(x) for x in ingresadas), 2), "n_ingresadas": len({x.docnum for x in ingresadas}),
            "desde": desde, "hasta": hasta}


def detalle(desde, hasta, tipo=""):
    """V55: documentos de SAP del periodo (facturas y notas de crédito), con el resumen y el neto por cliente."""
    q = select(SapBilling).where(SapBilling.fecha >= desde, SapBilling.fecha <= hasta)
    docs = list(db().execute(q.order_by(SapBilling.fecha.desc(), SapBilling.numero)).scalars())
    por_cli = {}
    for d in docs:
        c = por_cli.setdefault(d.cliente or d.cardcode, {"cliente": d.cliente or d.cardcode, "facturas": 0.0, "notas": 0.0,
                                                          "n_facturas": 0, "n_notas": 0})
        if d.tipo == "FACTURA":
            c["facturas"] += d.total
            c["n_facturas"] += 1
        else:
            c["notas"] += d.total
            c["n_notas"] += 1
    for c in por_cli.values():
        c["neto"] = round(c["facturas"] - c["notas"], 2)
    lista = [d for d in docs if not tipo or d.tipo == tipo]
    return {"resumen": resumen(desde, hasta), "docs": lista,
            "clientes": sorted(por_cli.values(), key=lambda c: -c["neto"])}


def ov_detalle(desde, hasta):
    """V55: OV de SAP con despacho en el periodo, una fila por OV: cliente, fecha, estado, valor, despachado y saldo."""
    from ..models import SapOrderLine
    # V390: sin las órdenes de servicio (no se despachan), igual que los indicadores comerciales: así «por despachar»,
    # «ya salió» y «cerrado sin entregar» son las mismas cifras en las dos pantallas
    lineas = list(db().execute(select(SapOrderLine).where(SapOrderLine.fecha_entrega >= desde,
                                                          SapOrderLine.fecha_entrega <= hasta,
                                                          SapOrderLine.estado != "CANCELADA",
                                                          SapOrderLine.clase != "SERVICIO")).scalars())
    ovs = {}
    for x in lineas:
        con = (x.total or 0) + (x.igv or 0)
        frac = min((x.entregado or 0) / x.cantidad, 1.0) if x.cantidad else 0.0
        o = ovs.setdefault(x.docnum, {"docnum": x.docnum, "cliente": x.cliente, "fecha": x.fecha, "entrega": x.fecha_entrega,
                                      "estado": x.estado, "clase": x.clase, "total": 0.0, "despachado": 0.0, "lineas": 0})
        o["total"] += con
        o["despachado"] += con * frac
        o["lineas"] += 1
    for o in ovs.values():
        o["saldo"] = round(o["total"] - o["despachado"], 2)
    return sorted(ovs.values(), key=lambda o: (o["entrega"] or date.min, o["docnum"]))


def _guias_del_periodo(desde, hasta, canal=""):
    """V58: líneas de las guías (entregas) de SAP con fecha en el periodo, con su valor en soles con IGV. Si una línea
    aún no trae su valor (antes de releer el historial), se valoriza con el precio de su OV en SAP."""
    from collections import defaultdict
    from ..models import SapMovement, SapOrderLine
    movs = list(db().execute(select(SapMovement).where(SapMovement.tipo == "GUIA", SapMovement.fecha >= desde,
                                                       SapMovement.fecha <= hasta)).scalars())
    if canal:
        from ..models import Customer
        from .margin import channel
        nombres = {m.cliente for m in movs}
        canal_de = {c.nombre: channel(c) for c in db().execute(select(Customer).where(Customer.nombre.in_(list(nombres) or [""])))
                    .scalars()}
        movs = [m for m in movs if canal_de.get(m.cliente) == canal]
    ovs = sorted({m.ov_numero for m in movs if m.ov_numero})
    pedido, precio, precio_sin, estado_ov = defaultdict(float), {}, {}, {}
    for i in range(0, len(ovs), 500):
        for ln in db().execute(select(SapOrderLine).where(SapOrderLine.docnum.in_(ovs[i:i + 500]))).scalars():
            pedido[(ln.docnum, ln.product_code)] += ln.cantidad or 0
            if ln.cantidad:
                precio[(ln.docnum, ln.product_code)] = ((ln.total or 0) + (ln.igv or 0)) / ln.cantidad
                precio_sin[(ln.docnum, ln.product_code)] = (ln.total or 0) / ln.cantidad
            estado_ov.setdefault(ln.docnum, set()).add(ln.estado)
    guiado_total = defaultdict(float)  # todo lo guiado de esas OV (también en otros meses), para saber si quedó completa
    for i in range(0, len(ovs), 500):
        for m in db().execute(select(SapMovement).where(SapMovement.tipo == "GUIA",
                                                        SapMovement.ov_numero.in_(ovs[i:i + 500]))).scalars():
            guiado_total[(m.ov_numero, m.product_code)] += m.cantidad or 0
    filas, valorizado_ov = [], 0
    for m in movs:
        v, sin = (m.total or 0) + (m.igv or 0), (m.total or 0)
        if not v and (m.ov_numero, m.product_code) in precio:
            v = (m.cantidad or 0) * precio[(m.ov_numero, m.product_code)]
            sin = (m.cantidad or 0) * precio_sin[(m.ov_numero, m.product_code)]
            valorizado_ov += 1
        m._sin_igv = sin
        filas.append((m, v))

    def tipo_ov(ov):
        if not ov or not any(k[0] == ov for k in pedido):
            return "SIN_OV"
        completa = all(guiado_total[k] >= q - 1e-9 for k, q in pedido.items() if k[0] == ov)
        return "COMPLETA" if completa else ("CERRADA_PARCIAL" if estado_ov.get(ov, set()) <= {"CERRADA", "CANCELADA"} else "PARCIAL")
    return filas, tipo_ov, valorizado_ov


def entregado(desde, hasta, canal=""):
    """V58: valor de todo lo entregado (guías de SAP) en el periodo: despachos completos, parciales y sin OV."""
    from ..models import SapMovement
    if db().execute(select(SapMovement.id).where(SapMovement.tipo == "GUIA").limit(1)).first() is None:
        return None
    filas, tipo_ov, por_precio_ov = _guias_del_periodo(desde, hasta, canal)
    total = sum(v for _, v in filas)
    sin_igv = sum(m._sin_igv for m, _ in filas)
    por_tipo = {"COMPLETA": 0.0, "PARCIAL": 0.0, "CERRADA_PARCIAL": 0.0, "SIN_OV": 0.0}
    ovs_tipo = {}
    for m, v in filas:
        t = ovs_tipo.setdefault(m.ov_numero or f"_{m.docentry}", tipo_ov(m.ov_numero))
        por_tipo[t] += v
    # V314: «¿por qué tanta diferencia entre lo despachado y lo facturado?»: las guías del periodo que aún no tienen
    # factura en SAP (ni por la guía ni por su OV)
    idx = indice_facturas()
    sin_fact = [m for m, _ in filas if int(m.docentry) not in idx["guia"] and not (m.factura or "").strip()]
    return {"total": round(total, 2), "sin_igv": round(sin_igv, 2), "guias": len({m.docentry for m, _ in filas}),
            "sin_factura_sin_igv": round(sum(m._sin_igv for m in sin_fact), 2),
            "sin_factura_guias": len({m.docentry for m in sin_fact}),
            "ovs": len({m.ov_numero for m, _ in filas if m.ov_numero}), "por_tipo": {k: round(v, 2) for k, v in por_tipo.items()},
            "n_tipo": {k: sum(1 for x in ovs_tipo.values() if x == k) for k in por_tipo},
            "estimadas": por_precio_ov, "desde": desde, "hasta": hasta}


def entregado_detalle(desde, hasta, canal=""):
    """Una fila por guía: fecha, guía, cliente, OV, tipo de despacho de la OV, productos y valor."""
    filas, tipo_ov, _ = _guias_del_periodo(desde, hasta, canal)
    guias = {}
    for m, v in filas:
        g = guias.setdefault(m.docentry, {"docentry": m.docentry, "guia": m.documento, "fecha": m.fecha, "cliente": m.cliente,
                                          "ov": m.ov_numero, "tipo": tipo_ov(m.ov_numero), "valor": 0.0, "lineas": 0,
                                          "estimada": False})
        g["valor"] += v
        g["lineas"] += 1
        g["estimada"] = g["estimada"] or not m.total
    return sorted(guias.values(), key=lambda g: (g["fecha"] or date.min, g["guia"]), reverse=True)


def ov_ingresadas(desde, hasta, canales=None, clientes=None):
    """V86: OV ingresadas (emitidas) en el periodo según SAP —abiertas y cerradas, sin anuladas— más las OV hechas en el
    módulo que aún no están en SAP. El módulo solo guarda las OV abiertas de SAP, así que sumar solo sus OV deja fuera
    lo ya facturado y cerrado. Devuelve None si las OV de SAP aún no traen su valor.
    {n, soles, kg, atendido_soles, por_canal: [...], por_cliente: [...], fuente}"""
    from collections import defaultdict
    from ..models import Customer, Product, SalesOrder, SapOrderLine
    from .margin import channel
    from .orders import order_amount
    if db().execute(select(SapOrderLine.id).where(SapOrderLine.total != 0).limit(1)).first() is None:
        return None
    lineas = list(db().execute(select(SapOrderLine).where(SapOrderLine.fecha >= desde, SapOrderLine.fecha <= hasta,
                                                          SapOrderLine.estado != "CANCELADA",
                                                          SapOrderLine.clase == "VENTA")).scalars())
    nombres = {x.cliente for x in lineas}
    clientes_db = {c.nombre: c for c in db().execute(select(Customer).where(Customer.nombre.in_(list(nombres) or [""]))).scalars()}
    canal_de = {n: (channel(c) or "") for n, c in clientes_db.items()}
    prods = {p.code: p for p in db().execute(select(Product).where(Product.code.in_(list({x.product_code for x in lineas}) or [""]))).scalars()}

    def kg(code, q):
        p = prods.get(code)
        if p is None:
            return 0.0
        return q if (p.um or "").upper().startswith("K") else q * (p.peso_kg or 0)
    acc_c, acc_cli = defaultdict(lambda: [set(), 0.0, 0.0]), defaultdict(lambda: [set(), 0.0, 0.0])
    docs, soles, kgs, aten = set(), 0.0, 0.0, 0.0
    for x in lineas:
        cn = canal_de.get(x.cliente, "") or "(sin canal)"
        if canales and cn not in canales:
            continue
        if clientes and x.cliente not in clientes:
            continue
        v = (x.total or 0) + (x.igv or 0)
        k = kg(x.product_code, x.cantidad or 0)
        docs.add(x.docnum)
        soles += v
        kgs += k
        aten += v * (min((x.entregado or 0) / x.cantidad, 1.0) if x.cantidad else 0)
        for acc, key in ((acc_c, cn), (acc_cli, x.cliente)):
            acc[key][0].add(x.docnum)
            acc[key][1] += v
            acc[key][2] += k
    # OV del módulo que todavía no están en SAP
    sap_nums = {x.docnum for x in lineas}
    solo_mod = [o for o in db().execute(select(SalesOrder).where(
        SalesOrder.fecha_emision >= desde, SalesOrder.fecha_emision <= hasta, SalesOrder.origen == "MODULO",
        SalesOrder.estado.notin_(("CANCELADA", "BORRADOR", "REGULARIZACION_OBSERVADA")))).scalars()
        if not o.sap_docnum or o.sap_docnum not in sap_nums]
    for o in solo_mod:
        cn = channel(o.customer, o) or "(sin canal)"
        if (canales and cn not in canales) or (clientes and o.customer.nombre not in clientes):
            continue
        v = order_amount(o)
        k = sum(kg(l.product_code, l.cantidad or 0) for l in o.lines)
        docs.add(o.numero)
        soles += v
        kgs += k
        for acc, key in ((acc_c, cn), (acc_cli, o.customer.nombre)):
            acc[key][0].add(o.numero)
            acc[key][1] += v
            acc[key][2] += k
    fila = lambda n, a: {"nombre": n, "ovs": len(a[0]), "soles": round(a[1], 2), "kg": round(a[2], 1)}  # noqa: E731
    return {"n": len(docs), "soles": round(soles, 2), "kg": round(kgs, 1), "atendido_soles": round(aten, 2),
            "por_canal": sorted((fila(n, a) for n, a in acc_c.items()), key=lambda r: -r["soles"]),
            "por_cliente": sorted((fila(n, a) for n, a in acc_cli.items()), key=lambda r: -r["soles"])[:40],
            "fuente": "OV de SAP del periodo (abiertas y cerradas) + OV del módulo aún no enviadas a SAP"}


def indice_facturas():
    """V310: «hay facturas que no se están jalando: tal vez solo las relacionan a la OC o a la guía». Las facturas de SAP
    (no anuladas) por cada vía de relación: OV (líneas copiadas de la OV), guía (copiadas de la entrega: DocEntry) y OC del
    cliente (NumAtCard, para las hechas sueltas). Una sola lectura por petición."""
    try:
        from flask import g, has_request_context
        if has_request_context() and getattr(g, "_idx_facturas", None) is not None:
            return g._idx_facturas
    except ImportError:  # pragma: no cover
        has_request_context = None
    from collections import defaultdict
    por_ov, por_guia, por_oc = defaultdict(set), defaultdict(set), defaultdict(set)
    for f in db().execute(select(SapBilling).where(SapBilling.tipo == "FACTURA")).scalars():
        o = f.origenes or {}
        for n in o.get("ovs") or []:
            por_ov[str(n)].add(f.numero)
        for e in o.get("guias") or []:
            por_guia[int(e)].add(f.numero)
        oc = str(o.get("oc") or "").strip().upper()
        if oc:
            por_oc[(_cli(f.cliente), oc)].add(f.numero)
    idx = {"ov": por_ov, "guia": por_guia, "oc": por_oc}
    try:
        from flask import g, has_request_context
        if has_request_context():
            g._idx_facturas = idx
    except ImportError:  # pragma: no cover
        pass
    return idx


def _cli(nombre):
    import unicodedata
    return " ".join(unicodedata.normalize("NFKD", str(nombre or "")).encode("ascii", "ignore").decode().upper().split())


def facturas_de_ov(docnum, guias_docentry=(), oc="", cliente=""):
    """V310: números de factura de SAP de una OV: por la OV, por sus guías o por su OC (del mismo cliente)."""
    idx = indice_facturas()
    out = set(idx["ov"].get(str(docnum), set()))
    for e in guias_docentry or ():
        try:
            out |= idx["guia"].get(int(e), set())
        except (TypeError, ValueError):
            continue
    oc = str(oc or "").strip().upper()
    if oc:
        out |= idx["oc"].get((_cli(cliente), oc), set())
    return out


def sin_facturar(desde, hasta, canal=""):
    """V320: «si mis despachos son mayores que mis facturas, necesito visualizar lo que falta»: las guías del periodo
    que aún no tienen factura en SAP (ni por la guía ni por su OV), una fila por guía, con su valor sin IGV."""
    from ..models import SapMovement
    if db().execute(select(SapMovement.id).where(SapMovement.tipo == "GUIA").limit(1)).first() is None:
        return []
    filas, _tipo, _n = _guias_del_periodo(desde, hasta, canal)
    idx = indice_facturas()
    guias = {}
    for m, v in filas:
        # V322: solo por la guía (o la factura de reserva de la que salió): que la OV tenga OTRA factura no significa
        # que esta guía esté facturada. V323: solo las guías de una OV
        if int(m.docentry) in idx["guia"] or (m.factura or "").strip() or not m.ov_numero:
            continue
        g = guias.setdefault(m.docentry, {"guia": m.documento, "fecha": m.fecha, "cliente": m.cliente, "ov": m.ov_numero or "",
                                          "sin_igv": 0.0, "con_igv": 0.0,
                                          "ov_con_factura": bool(m.ov_numero and str(m.ov_numero) in idx["ov"])})
        g["sin_igv"] += m._sin_igv
        g["con_igv"] += v
    out = sorted(guias.values(), key=lambda g: (g["fecha"] or date.min, g["guia"]))
    for g in out:
        g["sin_igv"], g["con_igv"] = round(g["sin_igv"], 2), round(g["con_igv"], 2)
    return out


def conciliacion(desde, hasta):
    """V322: «no debe existir incongruencias; revísame cuidadosamente»: lo despachado (guías del periodo) frente a lo
    facturado (facturas − NC del periodo), todo sin IGV, explicando cada diferencia:
    - guías del periodo según su OV: de OV con despacho en el periodo, de OV de otros meses, sin OV;
    - guías del periodo según su factura: facturadas en el periodo, facturadas antes (factura de reserva o anticipada),
      con factura solo por su OV (no se puede asegurar que esa guía esté facturada) y sin factura;
    - facturas del periodo según su guía: de guías del periodo, de guías de meses anteriores, sin guía (servicios, reserva,
      ajustes)."""
    from collections import defaultdict
    from ..models import SapMovement, SapOrderLine
    filas, _t, _n = _guias_del_periodo(desde, hasta)
    guia_val = defaultdict(float)
    guia_info = {}
    for m, _v in filas:
        guia_val[int(m.docentry)] += m._sin_igv
        guia_info.setdefault(int(m.docentry), m)
    # fecha de despacho de cada OV (de SAP)
    ovs = sorted({m.ov_numero for m in guia_info.values() if m.ov_numero})
    f_ov = {}
    for i in range(0, len(ovs), 500):
        for d, f in db().execute(select(SapOrderLine.docnum, SapOrderLine.fecha_entrega).where(
                SapOrderLine.docnum.in_(ovs[i:i + 500]))).all():
            f_ov.setdefault(d, f)
    # facturas (no anuladas) por guía y por OV, con su fecha
    fact_guia, fact_ov = defaultdict(list), defaultdict(list)
    facturas_periodo = []
    for f in db().execute(select(SapBilling).where(SapBilling.tipo == "FACTURA")).scalars():
        o = f.origenes or {}
        for e in o.get("guias") or []:
            fact_guia[int(e)].append(f)
        for n in o.get("ovs") or []:
            fact_ov[str(n)].append(f)
        if f.fecha and desde <= f.fecha <= hasta:
            facturas_periodo.append(f)
    por_ov = {"del_periodo": 0.0, "otros_meses": 0.0, "sin_ov": 0.0}
    por_fact = {"facturada_periodo": 0.0, "facturada_antes": 0.0, "solo_por_ov": 0.0, "sin_factura": 0.0}
    n_por_fact = defaultdict(int)
    for e, val in guia_val.items():
        m = guia_info[e]
        if not m.ov_numero:  # V323: «las guías no son todas, solo las relacionadas con OV»: las sin OV no cuentan
            por_ov["sin_ov"] += val
            continue
        fe = f_ov.get(m.ov_numero) if m.ov_numero else None
        k = "sin_ov" if not m.ov_numero else ("del_periodo" if fe and desde <= fe <= hasta else "otros_meses")
        por_ov[k] += val
        fs = fact_guia.get(e, [])
        if any(f.fecha and desde <= f.fecha <= hasta for f in fs):
            c = "facturada_periodo"
        elif any(f.fecha and f.fecha < desde for f in fs) or (m.factura or "").strip():
            c = "facturada_antes"  # factura de reserva o anticipada (la guía salió de la factura)
        elif fs:
            c = "sin_factura"  # su factura es posterior al periodo
        elif m.ov_numero and fact_ov.get(str(m.ov_numero)):
            c = "solo_por_ov"
        else:
            c = "sin_factura"
        por_fact[c] += val
        n_por_fact[c] += 1
    # facturas del periodo según su guía
    fecha_guia = {}
    ents = sorted({int(e) for f in facturas_periodo for e in (f.origenes or {}).get("guias") or []})
    for i in range(0, len(ents), 500):
        for e, fch in db().execute(select(SapMovement.docentry, SapMovement.fecha).where(
                SapMovement.tipo == "GUIA", SapMovement.docentry.in_(ents[i:i + 500]))).all():
            fecha_guia.setdefault(int(e), fch)
    fac = {"de_guias_periodo": 0.0, "de_guias_anteriores": 0.0, "sin_guia": 0.0}
    for f in facturas_periodo:
        val = (f.total or 0) - (f.igv or 0)
        gs = [int(e) for e in (f.origenes or {}).get("guias") or []]
        fechas = [fecha_guia.get(e) for e in gs]
        if not gs:
            fac["sin_guia"] += val
        elif any(x is not None and x < desde for x in fechas) and not any(x is not None and x >= desde for x in fechas):
            fac["de_guias_anteriores"] += val
        else:
            fac["de_guias_periodo"] += val
    # V327: las OV con despacho en el periodo: «ya salió» (según la OV en SAP) frente al valor de sus guías (de cualquier
    # fecha), OV por OV, para encontrar dónde no cuadran
    lin = list(db().execute(select(SapOrderLine).where(SapOrderLine.fecha_entrega >= desde, SapOrderLine.fecha_entrega <= hasta,
                                                       SapOrderLine.estado != "CANCELADA")).scalars())
    salio, cli_ov = defaultdict(float), {}
    for x in lin:
        if x.cantidad:
            salio[x.docnum] += (x.total or 0) * min((x.entregado or 0) / x.cantidad, 1.0)
        cli_ov.setdefault(x.docnum, x.cliente)
    g_ov, g_ov_mes, g_ov_antes = defaultdict(float), defaultdict(float), defaultdict(float)
    docs_ov = sorted(salio)
    for i in range(0, len(docs_ov), 500):
        for m in db().execute(select(SapMovement).where(SapMovement.tipo == "GUIA",
                                                        SapMovement.ov_numero.in_(docs_ov[i:i + 500]))).scalars():
            v = m.total or 0
            g_ov[m.ov_numero] += v
            if m.fecha and m.fecha < desde:
                g_ov_antes[m.ov_numero] += v
            elif m.fecha and m.fecha <= hasta:
                g_ov_mes[m.ov_numero] += v
    dif = sorted(({"ov": o, "cliente": cli_ov.get(o, ""), "salio": round(salio[o], 2), "guias": round(g_ov[o], 2),
                   "dif": round(g_ov[o] - salio[o], 2)} for o in set(salio) | set(g_ov) if abs(g_ov[o] - salio[o]) > 1),
                 key=lambda r: -abs(r["dif"]))
    ov_mes = {"salio": round(sum(salio.values()), 2), "guias": round(sum(g_ov.values()), 2),
              "guias_mes": round(sum(g_ov_mes.values()), 2), "guias_antes": round(sum(g_ov_antes.values()), 2),
              "diferencias": dif[:25], "n_dif": len(dif)}
    res = resumen(desde, hasta) or {}
    r2 = lambda d: {k: round(v, 2) for k, v in d.items()}  # noqa: E731
    con_ov = [e for e in guia_val if guia_info[e].ov_numero]
    return {"desde": desde, "hasta": hasta, "despachado": round(sum(guia_val[e] for e in con_ov), 2), "guias": len(con_ov),
            "sin_ov_excluidas": round(por_ov["sin_ov"], 2), "guias_sin_ov": len(guia_val) - len(con_ov),
            "por_ov": r2(por_ov), "por_factura": r2(por_fact), "n_por_factura": dict(n_por_fact), "facturas": r2(fac),
            "facturado": round(res.get("facturas_sin_igv", 0.0), 2), "notas": round(res.get("notas_sin_igv", 0.0), 2),
            "neto": round(res.get("neto_sin_igv", 0.0), 2), "ov_mes": ov_mes}
