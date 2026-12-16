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


def calcular(hasta=None, grupo="", q="", cliente=""):
    from .prod_home import SOL_PENDIENTES
    from .production import liquidated_qty
    from .stock import libre_real
    grupo = (grupo or "").strip().upper()
    q = (q or "").strip().upper()
    cliente = (cliente or "").strip().upper()  # V208: p. ej. «MERKAT»: solo lo de ese cliente
    filas = {}
    for o in db().execute(select(SalesOrder).where(SalesOrder.estado.notin_(ESTADOS_FUERA))).scalars():
        if hasta and o.fecha_compromiso and o.fecha_compromiso > hasta:
            continue
        nom_cli = o.customer.nombre if o.customer else "—"
        if cliente and cliente not in nom_cli.upper() and cliente not in ((o.customer.ruc if o.customer else "") or ""):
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
                                        "picado": 0.0, "por_picar": 0.0, "detalle": [], "valor": {},
                                        "grupo": grupo_de(code)})
            picado = min(l.preparado or 0, pend)
            f["pendiente"] += pend
            f["picado"] += picado
            f["por_picar"] += pend - picado  # V208: lo pendiente descontando lo ya picado
            mon = (o.moneda or "SOLES").upper()  # V200: valorizado de lo pendiente con el precio de la OV
            f["valor"][mon] = round(f["valor"].get(mon, 0.0) + pend * (l.precio_unitario or 0), 2)
            f["detalle"].append({"valor": round(pend * (l.precio_unitario or 0), 2), "moneda": mon,
                                 "cliente": nom_cli, "ov": o.numero, "oid": o.id,
                                 "fecha": o.fecha_compromiso, "estado": o.estado, "pedido": l.cantidad or 0,
                                 "despachado": l.despachado or 0, "picado": picado, "pendiente": pend,
                                 "por_picar": pend - picado})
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
    en_partes = partes_sin_liquidar(codes)  # V208: solo los partes que están corriendo ahora (tiempo real)
    terminados = partes_sin_liquidar(codes, PARTES_TERMINADOS)  # V208: terminados sin liquidar (probablemente entregados)
    prog_partes = partes_sin_liquidar(codes, ("PROGRAMADO",))  # V200: partes ya programados que aún no corren
    out = []
    for c, f in filas.items():
        f["libre"] = round(libre[c], 6)
        # V200: «Programado»: lo pedido a Producción por liquidar o los partes programados (lo mayor, sin duplicar)
        f["en_produccion"] = round(max(en_prod[c], prog_partes.get(c, 0.0)), 6)
        f["en_partes"] = round(en_partes.get(c, 0.0), 6)
        f["partes_terminados"] = round(terminados.get(c, 0.0), 6)
        f["por_picar"] = round(f["por_picar"], 6)
        en_curso = max(f["en_produccion"], f["en_partes"])
        f["a_producir"] = round(max(f["por_picar"] - f["libre"] - en_curso, 0), 6)
        f["detalle"].sort(key=lambda d: (d["fecha"] or date.max, d["cliente"], d["ov"]))
        # V208: «ver siempre la suma de cada uno y qué clientes»: total por cliente
        pc = {}
        for d in f["detalle"]:
            x = pc.setdefault(d["cliente"], {"cliente": d["cliente"], "ovs": 0, "pendiente": 0.0, "picado": 0.0,
                                             "por_picar": 0.0})
            x["ovs"] += 1
            for k in ("pendiente", "picado", "por_picar"):
                x[k] = round(x[k] + d[k], 6)
        f["por_cliente"] = sorted(pc.values(), key=lambda x: (-x["por_picar"], x["cliente"]))
        f["clientes"] = len(pc)
        out.append(f)
    out.sort(key=lambda f: (-f["a_producir"], -f["pendiente"], f["codigo"]))
    return out


# V208: «si ya terminó el parte, eso probablemente ya se haya entregado»: «en proceso» solo cuenta los partes que están
# corriendo; los terminados sin liquidar se muestran aparte y no se descuentan de lo que falta producir
PARTES_SIN_LIQUIDAR = ("EN PROCESO", "PAUSADO")
PARTES_TERMINADOS = ("PENDIENTE", "LIQ. EXT. PENDIENTE")


def partes_sin_liquidar(codes, estados=None):
    """Lo producido en los partes que aún no se liquidan, en la unidad de venta del producto: las unidades del parte o,
    si no las tiene, los kg de salida entre los kg por unidad."""
    from .orders import kg_unidad
    out = {}
    for r in db().execute(select(ProductionReport).where(ProductionReport.product_code.in_(list(codes)),
                                                         ProductionReport.estado.in_(estados or PARTES_SIN_LIQUIDAR))).scalars():
        if r.unidades:
            q = r.unidades
        else:
            ku = kg_unidad(db().get(Product, r.product_code))
            q = (r.granel_kg or 0) / ku if ku else 0.0
        out[r.product_code] = out.get(r.product_code, 0.0) + (q or 0)
    return out



# ------------------------------------------------------------------ V200: totales por grupo, valorizado y GR/MP necesarios
def grupo_de(code):
    """Grupo del artículo por el prefijo del código (PT, MQ, AB, GR, MP, EN, ME, SU…)."""
    import re
    m = re.match(r"[A-Za-z]+", code or "")
    return m.group(0).upper()[:3] if m else ""


def resumen(filas):
    """Por grupo: pendiente, picado y a producir (en su unidad y en kg) y el valorizado; y el total."""
    from .orders import kg_unidad
    grupos, total = {}, {"kg_pendiente": 0.0, "kg_por_picar": 0.0, "kg_a_producir": 0.0, "valor": {}}
    for f in filas:
        ku = kg_unidad(db().get(Product, f["codigo"]))
        g = grupos.setdefault(f["grupo"], {"grupo": f["grupo"], "productos": 0, "pendiente": 0.0, "picado": 0.0,
                                           "por_picar": 0.0, "a_producir": 0.0, "kg_pendiente": 0.0, "kg_por_picar": 0.0,
                                           "kg_a_producir": 0.0, "valor": {}})
        g["productos"] += 1
        for k in ("pendiente", "picado", "por_picar", "a_producir"):
            g[k] = round(g[k] + f[k], 6)
        g["kg_pendiente"] = round(g["kg_pendiente"] + f["pendiente"] * ku, 3)
        g["kg_a_producir"] = round(g["kg_a_producir"] + f["a_producir"] * ku, 3)
        g["kg_por_picar"] = round(g["kg_por_picar"] + f["por_picar"] * ku, 3)
        total["kg_por_picar"] = round(total["kg_por_picar"] + f["por_picar"] * ku, 3)
        total["kg_pendiente"] = round(total["kg_pendiente"] + f["pendiente"] * ku, 3)
        total["kg_a_producir"] = round(total["kg_a_producir"] + f["a_producir"] * ku, 3)
        for mon, v in f["valor"].items():
            g["valor"][mon] = round(g["valor"].get(mon, 0.0) + v, 2)
            total["valor"][mon] = round(total["valor"].get(mon, 0.0) + v, 2)
    orden = {x: i for i, x in enumerate(("PT", "MQ", "AB", "GR", "MP", "EN", "ME", "SU"))}
    return sorted(grupos.values(), key=lambda g: (orden.get(g["grupo"], 99), g["grupo"])), total


PREFIJOS_GRANO = ("MP", "GR", "C3")  # grano a granel: se pide en kilos


def merma_producto(code):
    """V206: merma (%) para producir el artículo: el promedio de sus partes de producción terminados (desmedro / peso
    de entrada) de los últimos días; si no hay, la del maestro del artículo; si no, la global; si no, 3 %.
    Devuelve (pct, origen)."""
    from datetime import timedelta

    from .core import param
    from .prod_analytics import CERRADOS_EXCLUIR, _merma_kg
    desde = date.today() - timedelta(days=int(param("merma_pendiente_dias", 180) or 180))
    ent = mer = 0.0
    for r in db().execute(select(ProductionReport).where(ProductionReport.product_code == code,
                                                         ProductionReport.fecha >= desde)).scalars():
        if r.estado in CERRADOS_EXCLUIR or not r.peso_entrada_kg:
            continue
        ent += r.peso_entrada_kg
        mer += _merma_kg(r)
    if ent > 1e-9:
        return round(100.0 * mer / ent, 2), "promedio de sus partes"
    p = db().get(Product, code)
    if p is not None and p.merma_pct is not None:
        return float(p.merma_pct), "maestro del artículo"
    g = param("merma_pct_global")
    if g is not None:
        return float(g), "merma global"
    return float(param("merma_pendiente_pct", 3) or 3), "aproximada"


def componentes(filas):
    """«Cuánto GR y cuánto MP necesito para producir lo pendiente»: lo que falta producir de cada producto por su lista
    de materiales vigente, sumado por componente, frente al stock libre del componente.

    V206: el grano (MP/GR) se calcula en kilos: unidades a producir × presentación (kg por unidad) × la cantidad por kg
    de la lista de materiales, más la merma (promedio registrado del producto o ≈3 %). Si la lista ya trae el grano por
    unidad (p. ej. 5 kg por bolsa de 5 kg) no se vuelve a multiplicar. El desmedro (merma de salida) no se pide."""
    from ..models import BOMLine, BOMVersion
    from .orders import kg_unidad
    from .production import is_desmedro
    from .stock import libre_real
    v = db().execute(select(BOMVersion).where(BOMVersion.activa.is_(True))).scalars().first()
    if v is None:
        return [], False
    falta = {f["codigo"]: f["a_producir"] for f in filas if f["a_producir"] > 1e-9}
    if not falta:
        return [], True
    nec, mermas, kgs = {}, {}, {}
    for b in db().execute(select(BOMLine).where(BOMLine.version_id == v.id, BOMLine.padre.in_(list(falta)))).scalars():
        if is_desmedro(b.componente, b.componente_desc):
            continue
        por = (b.cantidad or 0) / (b.cantidad_bom or 1)
        q = falta[b.padre] * por
        grano = grupo_de(b.componente) in PREFIJOS_GRANO
        if grano:
            if b.padre not in kgs:
                kgs[b.padre] = kg_unidad(db().get(Product, b.padre)) or 1.0
                mermas[b.padre] = merma_producto(b.padre) if v.incluye_merma != "SI" else (0.0, "ya en la lista")
            kg = kgs[b.padre]
            # la lista trae el grano por kilo del producto (≈1 kg por kg): se multiplica por la presentación
            if abs(por - 1) <= 0.15 and abs(kg - 1) > 1e-9:
                q = falta[b.padre] * kg * por
            q *= 1 + mermas[b.padre][0] / 100.0
        x = nec.setdefault(b.componente, {"codigo": b.componente, "descripcion": b.componente_desc,
                                          "grupo": grupo_de(b.componente), "um": "KG" if grano else b.um,
                                          "necesario": 0.0, "para": set(), "merma": set()})
        x["necesario"] += q
        x["para"].add(b.padre)
        if grano:
            x["merma"].add(f"{b.padre}: {falta[b.padre]:g} und × {kgs[b.padre]:g} kg + {mermas[b.padre][0]:g} % "
                           f"({mermas[b.padre][1]})")
    if not nec:
        return [], True
    libre = {c: 0.0 for c in nec}
    for lot in db().execute(select(StockLot).where(StockLot.product_code.in_(list(nec)), StockLot.cantidad > 0,
                                                   StockLot.estado == "DISPONIBLE")).scalars():
        libre[lot.product_code] += libre_real(lot)
    out = []
    for c, x in nec.items():
        x["necesario"] = round(x["necesario"], 3)
        x["libre"] = round(libre[c], 3)
        x["falta"] = round(max(x["necesario"] - x["libre"], 0), 3)
        x["para"] = sorted(x["para"])
        x["merma"] = sorted(x["merma"])
        out.append(x)
    orden = {"GR": 0, "MP": 1}
    out.sort(key=lambda x: (orden.get(x["grupo"], 9), -x["falta"], x["codigo"]))
    return out, True
