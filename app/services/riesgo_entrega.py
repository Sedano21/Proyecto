"""V216 (16-dic-2026): cruce de la programación de producción con el picking: qué OV están en riesgo de no entregarse.

Pedido del usuario:
- «A tiempo»: está programado lo que falta de lo picado (picado parcial o total, diferenciado) y termina a más tardar
  el día de despacho.
- «En riesgo»: está programado, pero termina después del día de despacho.
- «No programado»: todo lo que no está en la programación.
- Límite del picking: 3 días hábiles antes del despacho si el pedido supera 3 t; si no, 2 (se muestra como referencia).

Cálculo por producto, en orden de fecha de despacho (la OV que despacha antes se atiende primero):
1. Lo pendiente de cada línea de OV (pedido − despachado) menos lo ya picado = lo que falta picar.
2. Eso se cubre primero con el stock libre del producto (lo disponible que nadie ha picado).
3. Lo que sigue faltando se cubre con la programación de producción (plan diario; el semanal termina el sábado de esa
   semana y el mensual el último día del mes), en orden de fecha.
4. Lo que no alcanza a cubrir la programación queda «no programado»."""
from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select

from ..db import db
from ..models import ProductionPlan, SalesOrder, StockLot
from .stock import ORDEN_ESTADOS_CERRADOS

ESTADOS_FUERA = set(ORDEN_ESTADOS_CERRADOS) | {"BORRADOR", "BLOQUEADA", "REGULARIZADA", "REGULARIZACION_OBSERVADA"}
TOL = 1e-6


def _fin_plan(p):
    if p.periodo == "SEMANA":
        return p.fecha + timedelta(days=5)  # el sábado de esa semana
    if p.periodo == "MES":
        return date(p.fecha.year, p.fecha.month, monthrange(p.fecha.year, p.fecha.month)[1])
    return p.fecha


def _oferta_produccion(codes, hoy):
    """Lo programado de cada producto desde hoy: [(fecha de término, cantidad)] en orden. Lo de hoy, menos lo ya
    liquidado hoy (eso ya está en el stock)."""
    from ..models import Liquidation
    out = defaultdict(list)
    liq_hoy = defaultdict(float)
    for l in db().execute(select(Liquidation).where(Liquidation.product_code.in_(codes), Liquidation.fecha == hoy,
                                                    Liquidation.estado != "BLOQUEADA")).scalars():
        liq_hoy[l.product_code] += l.cantidad_completada or 0
    for p in db().execute(select(ProductionPlan).where(ProductionPlan.product_code.in_(codes))
                          .order_by(ProductionPlan.fecha, ProductionPlan.id)).scalars():
        fin = _fin_plan(p)
        if fin < hoy or (p.cantidad or 0) <= TOL:
            continue
        q = p.cantidad
        if fin == hoy:
            q = max(q - liq_hoy[p.product_code], 0)
            liq_hoy[p.product_code] = max(liq_hoy[p.product_code] - p.cantidad, 0)
        if q > TOL:
            out[p.product_code].append([fin, q, p.line_code or ""])
    for c in out:
        out[c].sort(key=lambda x: x[0])
    return out


def calcular(hasta=None, q="", cliente="", hoy=None):
    from .orders import kg_unidad
    from .picking import limite_picking
    from .stock import libre_real
    hoy = hoy or date.today()
    q = (q or "").strip().upper()
    cliente = (cliente or "").strip().upper()
    lineas = []
    for o in db().execute(select(SalesOrder).where(SalesOrder.estado.notin_(ESTADOS_FUERA))).scalars():
        if hasta and o.fecha_compromiso and o.fecha_compromiso > hasta:
            continue
        nom = o.customer.nombre if o.customer else "—"
        if cliente and cliente not in nom.upper() and cliente not in ((o.customer.ruc if o.customer else "") or ""):
            continue
        limite = None
        for l in o.lines:
            if not l.activa:
                continue
            pend = max((l.cantidad or 0) - (l.despachado or 0), 0)
            if pend <= TOL:
                continue
            p = l.product
            if q and q not in l.product_code.upper() and q not in ((p.descripcion if p else "") or "").upper():
                continue
            if limite is None:
                limite = limite_picking(o)
            picado = min(l.preparado or 0, pend)
            lineas.append({"oid": o.id, "ov": o.numero, "cliente": nom, "despacho": o.fecha_compromiso,
                           "limite_picking": limite, "codigo": l.product_code,
                           "descripcion": p.descripcion if p else "", "ku": kg_unidad(p),
                           "pedido": pend, "picado": picado, "falta_picar": pend - picado,
                           "estado_picado": "TOTAL" if pend - picado <= TOL else ("PARCIAL" if picado > TOL else "SIN PICAR"),
                           "con_stock": 0.0, "programado": 0.0, "no_programado": 0.0, "fin_produccion": None,
                           "planes": []})
    if not lineas:
        return []
    codes = sorted({x["codigo"] for x in lineas})
    libre = defaultdict(float)
    for lot in db().execute(select(StockLot).where(StockLot.product_code.in_(codes), StockLot.cantidad > 0,
                                                   StockLot.estado == "DISPONIBLE")).scalars():
        libre[lot.product_code] += libre_real(lot)
    oferta = _oferta_produccion(codes, hoy)
    lineas.sort(key=lambda x: (x["despacho"] or date.max, x["ov"]))
    for x in lineas:
        falta = x["falta_picar"]
        if falta <= TOL:
            continue
        s = min(libre[x["codigo"]], falta)
        libre[x["codigo"]] -= s
        x["con_stock"] = s
        falta -= s
        for slot in oferta.get(x["codigo"], []):
            if falta <= TOL:
                break
            if slot[1] <= TOL:
                continue
            t = min(slot[1], falta)
            slot[1] -= t
            falta -= t
            x["programado"] += t
            x["planes"].append({"fecha": slot[0], "cantidad": t, "linea": slot[2]})
            x["fin_produccion"] = max(x["fin_produccion"] or slot[0], slot[0])
        x["no_programado"] = max(falta, 0)
    for x in lineas:
        if x["falta_picar"] <= TOL:
            x["estado"] = "PICADO"
        elif x["no_programado"] > TOL:
            x["estado"] = "NO_PROGRAMADO"
        elif x["programado"] > TOL and x["fin_produccion"] and x["despacho"] and x["fin_produccion"] > x["despacho"]:
            x["estado"] = "EN_RIESGO"
        elif x["programado"] > TOL:
            x["estado"] = "A_TIEMPO"
        else:
            x["estado"] = "CON_STOCK"  # lo que falta picar está en el stock libre
        x["tarde_para_picking"] = bool(x["fin_produccion"] and x["limite_picking"]
                                       and x["fin_produccion"] > x["limite_picking"])
        x["kg_no_programado"] = round(x["no_programado"] * x["ku"], 3)
        x["kg_programado"] = round(x["programado"] * x["ku"], 3)
        x["kg_falta_picar"] = round(x["falta_picar"] * x["ku"], 3)
    return lineas


ESTADOS = {
    "NO_PROGRAMADO": ("No programado", "err"),
    "EN_RIESGO": ("En riesgo: termina después del despacho", "warn"),
    "A_TIEMPO": ("A tiempo: programado y termina a más tardar el despacho", "ok"),
    "CON_STOCK": ("Cubierto con stock libre (falta picar)", "info"),
    "PICADO": ("Picado total", "ok"),
}


def resumen(lineas):
    """Totales por estado (líneas, OV y kg) y por fecha de despacho."""
    por = {k: {"estado": k, "texto": v[0], "cls": v[1], "lineas": 0, "ovs": set(), "kg": 0.0} for k, v in ESTADOS.items()}
    fechas = {}
    for x in lineas:
        e = por[x["estado"]]
        e["lineas"] += 1
        e["ovs"].add(x["ov"])
        e["kg"] += {"NO_PROGRAMADO": x["kg_no_programado"], "EN_RIESGO": x["kg_programado"],
                    "A_TIEMPO": x["kg_programado"]}.get(x["estado"], x["kg_falta_picar"])
        if x["estado"] in ("NO_PROGRAMADO", "EN_RIESGO"):
            f = fechas.setdefault(x["despacho"], {"fecha": x["despacho"], "no_programado": 0.0, "en_riesgo": 0.0,
                                                  "ovs": set()})
            f["ovs"].add(x["ov"])
            if x["estado"] == "NO_PROGRAMADO":
                f["no_programado"] += x["kg_no_programado"]
            else:
                f["en_riesgo"] += x["kg_programado"]
    for e in por.values():
        e["ovs"] = len(e["ovs"])
        e["kg"] = round(e["kg"], 1)
    fl = sorted(({**f, "ovs": len(f["ovs"]), "no_programado": round(f["no_programado"], 1),
                  "en_riesgo": round(f["en_riesgo"], 1)} for f in fechas.values()), key=lambda f: f["fecha"] or date.max)
    return list(por.values()), fl
