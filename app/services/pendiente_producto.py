"""V197 (16-dic-2026): «de un producto: cuánto tengo pendiente por despachar, cuánto está picado y cuánto debería
producir, y ver en el detalle a qué clientes corresponde, para una correcta planificación».

Por producto, de las OV abiertas (fecha de despacho hasta la elegida):
- Pendiente: lo pedido menos lo despachado.
- Picado: lo ya picado de esas OV que aún no sale.
- Stock libre: lo disponible del producto que nadie ha picado (lo solo recomendado cuenta como libre, V188).
- En producción: lo pedido a Producción en curso (enviado, validado, programado o en proceso) que falta liquidar.
- En partes: lo que ya registraron los partes de producción y aún no se liquida (en tiempo real, V197).
- A producir: pendiente − picado − stock libre − lo mayor entre «en producción» y «en partes» (lo de un parte suele
  ser parte de una solicitud: no se cuenta dos veces). Si es negativo, 0.
El detalle muestra cada OV: cliente, número, fecha de despacho, pedido, despachado, picado y pendiente."""
from datetime import date

from sqlalchemy import select

from ..db import db
from ..models import Product, ProductionReport, ProductionRequest, SalesOrder, StockLot
from .stock import ORDEN_ESTADOS_CERRADOS

ESTADOS_FUERA = set(ORDEN_ESTADOS_CERRADOS) | {"BORRADOR", "BLOQUEADA", "REGULARIZADA", "REGULARIZACION_OBSERVADA"}
GRUPOS = ("PT", "MQ", "AB", "GR", "MP", "EN", "ME", "SU")  # V198: + EN, ME y SU


def calcular(hasta=None, grupo="", q=""):
    from .prod_home import SOL_PENDIENTES
    from .production import liquidated_qty
    from .stock import libre_real
    grupo = (grupo or "").strip().upper()
    q = (q or "").strip().upper()
    filas = {}
    for o in db().execute(select(SalesOrder).where(SalesOrder.estado.notin_(ESTADOS_FUERA))).scalars():
        if hasta and o.fecha_compromiso and o.fecha_compromiso > hasta:
            continue
        for l in o.lines:
            if not l.activa:
                continue
            pend = max((l.cantidad or 0) - (l.despachado or 0), 0)
            if pend <= 1e-9:
                continue
            code = l.product_code
            if grupo and not code.upper().startswith(grupo):
                continue
            p = l.product
            if q and q not in code.upper() and q not in ((p.descripcion if p else "") or "").upper():
                continue
            f = filas.setdefault(code, {"codigo": code, "descripcion": p.descripcion if p else "", "pendiente": 0.0,
                                        "picado": 0.0, "detalle": []})
            picado = min(l.preparado or 0, pend)
            f["pendiente"] += pend
            f["picado"] += picado
            f["detalle"].append({"cliente": o.customer.nombre if o.customer else "—", "ov": o.numero, "oid": o.id,
                                 "fecha": o.fecha_compromiso, "estado": o.estado, "pedido": l.cantidad or 0,
                                 "despachado": l.despachado or 0, "picado": picado, "pendiente": pend})
    if not filas:
        return []
    codes = list(filas)
    libre = {c: 0.0 for c in codes}
    for lot in db().execute(select(StockLot).where(StockLot.product_code.in_(codes), StockLot.cantidad > 0,
                                                   StockLot.estado == "DISPONIBLE")).scalars():
        libre[lot.product_code] += libre_real(lot)
    en_prod = {c: 0.0 for c in codes}
    for r in db().execute(select(ProductionRequest).where(ProductionRequest.product_code.in_(codes),
                                                          ProductionRequest.estado.in_(SOL_PENDIENTES))).scalars():
        en_prod[r.product_code] += max((r.cantidad or 0) - liquidated_qty(r), 0)
    en_partes = partes_sin_liquidar(codes)
    out = []
    for c, f in filas.items():
        f["libre"] = round(libre[c], 6)
        f["en_produccion"] = round(en_prod[c], 6)
        f["en_partes"] = round(en_partes.get(c, 0.0), 6)
        en_curso = max(f["en_produccion"], f["en_partes"])
        f["a_producir"] = round(max(f["pendiente"] - f["picado"] - f["libre"] - en_curso, 0), 6)
        f["detalle"].sort(key=lambda d: (d["fecha"] or date.max, d["cliente"], d["ov"]))
        f["clientes"] = len({d["cliente"] for d in f["detalle"]})
        out.append(f)
    out.sort(key=lambda f: (-f["a_producir"], -f["pendiente"], f["codigo"]))
    return out


PARTES_SIN_LIQUIDAR = ("EN PROCESO", "PAUSADO", "PENDIENTE", "LIQ. EXT. PENDIENTE")


def partes_sin_liquidar(codes):
    """Lo producido en los partes que aún no se liquidan, en la unidad de venta del producto: las unidades del parte o,
    si no las tiene, los kg de salida entre los kg por unidad."""
    from .orders import kg_unidad
    out = {}
    for r in db().execute(select(ProductionReport).where(ProductionReport.product_code.in_(list(codes)),
                                                         ProductionReport.estado.in_(PARTES_SIN_LIQUIDAR))).scalars():
        if r.unidades:
            q = r.unidades
        else:
            ku = kg_unidad(db().get(Product, r.product_code))
            q = (r.granel_kg or 0) / ku if ku else 0.0
        out[r.product_code] = out.get(r.product_code, 0.0) + (q or 0)
    return out
