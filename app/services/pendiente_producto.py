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


def moneda(m):
    """V213: una sola clave por moneda (SOLES / DOLARES / EUROS) aunque SAP la traiga como «USD», «US$», «S/», «PEN»…"""
    x = (m or "").strip().upper()
    if x.startswith(("DOL", "USD", "US$", "$")) or x in ("US", "DLS"):
        return "DOLARES"
    if x.startswith(("EUR", "€")):
        return "EUROS"
    return "SOLES"


def calcular(hasta=None, grupo="", q="", cliente=""):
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
            mon = moneda(o.moneda)  # V200: valorizado de lo pendiente con el precio de la OV (V213: moneda única)
            f["valor"][mon] = round(f["valor"].get(mon, 0.0) + pend * (l.precio_unitario or 0), 2)
            f["detalle"].append({"valor": round(pend * (l.precio_unitario or 0), 2), "moneda": mon,
                                 "cliente": nom_cli, "ov": o.numero, "oid": o.id, "ov_sap": o.sap_docnum or "",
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
    prod = en_produccion(codes)
    terminados = partes_sin_liquidar(codes, PARTES_TERMINADOS)  # V208: terminados sin liquidar (probablemente entregados)
    out = []
    for c, f in filas.items():
        f["libre"] = round(libre[c], 6)
        f["en_produccion"] = prod[c]["programado"]
        f["en_partes"] = prod[c]["en_partes"]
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


def en_produccion(codes):
    """Por producto (unidad de venta): «programado» = lo pedido a Producción por liquidar o los partes programados (lo
    mayor, sin duplicar, V200) y «en_partes» = lo de los partes que están corriendo ahora (V208). Lo usan «Pendiente por
    producto» y el consolidado de OV de Comercial (V422)."""
    from .prod_home import SOL_PENDIENTES
    from .production import liquidated_qty
    codes = list(codes)
    en_prod = {c: 0.0 for c in codes}
    for r in db().execute(select(ProductionRequest).where(ProductionRequest.product_code.in_(codes or [""]),
                                                          ProductionRequest.estado.in_(SOL_PENDIENTES))).scalars():
        en_prod[r.product_code] += max((r.cantidad or 0) - liquidated_qty(r), 0)
    en_partes = partes_sin_liquidar(codes)
    prog_partes = partes_sin_liquidar(codes, ("PROGRAMADO",))
    return {c: {"programado": round(max(en_prod[c], prog_partes.get(c, 0.0)), 6),
                "en_partes": round(en_partes.get(c, 0.0), 6)} for c in codes}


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


def _acum():
    return {"productos": 0, "pendiente": 0.0, "picado": 0.0, "por_picar": 0.0, "a_producir": 0.0, "kg_pendiente": 0.0,
            "kg_picado": 0.0, "kg_por_picar": 0.0, "kg_a_producir": 0.0, "valor": {}, "_cli": {}, "_sub": {}, "_fec": {}}


def _sumar(a, f, ku, sub=None):
    a["productos"] += 1
    for k in ("pendiente", "picado", "por_picar", "a_producir"):
        a[k] = round(a[k] + f[k], 6)
        a["kg_" + k] = round(a["kg_" + k] + f[k] * ku, 3)
    for mon, v in f["valor"].items():
        a["valor"][mon] = round(a["valor"].get(mon, 0.0) + v, 2)
    for d in f["detalle"]:  # V215: a qué clientes y cuánto (en kg y valorizado)
        c = a["_cli"].setdefault(d["cliente"], {"cliente": d["cliente"], "ovs": set(), "productos": set(),
                                                "kg_por_picar": 0.0, "kg_picado": 0.0, "valor": {}})
        c["ovs"].add(d["ov"])
        c.setdefault("_links", {})[d.get("ov_sap") or d["ov"]] = d.get("oid")  # V298: «hacer clic y ver la orden»
        c["productos"].add(f["codigo"])
        c["kg_por_picar"] = round(c["kg_por_picar"] + d["por_picar"] * ku, 3)
        c["kg_picado"] = round(c["kg_picado"] + d["picado"] * ku, 3)
        c["valor"][d["moneda"]] = round(c["valor"].get(d["moneda"], 0.0) + d["valor"], 2)
        c.setdefault("fechas", set()).add(d["fecha"]) if d["fecha"] else None
        # V233: por fecha de entrega (despacho): OV, clientes, kg pendiente y valorizado
        fe = a["_fec"].setdefault(d["fecha"], {"fecha": d["fecha"], "ovs": set(), "clientes": set(), "kg_por_picar": 0.0,
                                              "kg_picado": 0.0, "valor": {}})
        fe["ovs"].add(d["ov"])
        fe.setdefault("_links", {})[d.get("ov_sap") or d["ov"]] = d.get("oid")
        fe["clientes"].add(d["cliente"])
        fe["kg_por_picar"] = round(fe["kg_por_picar"] + d["por_picar"] * ku, 3)
        fe["kg_picado"] = round(fe["kg_picado"] + d["picado"] * ku, 3)
        fe["valor"][d["moneda"]] = round(fe["valor"].get(d["moneda"], 0.0) + d["valor"], 2)
    if sub is not None:  # subtotal (la marca dentro del grupo o el grupo dentro de la marca)
        s = a["_sub"].setdefault(sub, {"nombre": sub, "productos": 0, "kg_por_picar": 0.0, "kg_a_producir": 0.0,
                                       "valor": {}})
        s["productos"] += 1
        s["kg_por_picar"] = round(s["kg_por_picar"] + f["por_picar"] * ku, 3)
        s["kg_a_producir"] = round(s["kg_a_producir"] + f["a_producir"] * ku, 3)
        for mon, v in f["valor"].items():
            s["valor"][mon] = round(s["valor"].get(mon, 0.0) + v, 2)


def _links(x):
    return sorted(((n, oid) for n, oid in (x.pop("_links", None) or {}).items()), key=lambda t: str(t[0]))


def _cerrar(a):
    a["clientes"] = sorted(({**c, "ovs": len(c["ovs"]), "productos": len(c["productos"]), "ov_links": _links(c)}
                            for c in a.pop("_cli").values()),
                           key=lambda c: (-c["kg_por_picar"], c["cliente"]))
    a["subtotales"] = sorted(a.pop("_sub").values(), key=lambda s: (-s["kg_por_picar"], s["nombre"]))
    from datetime import date as _dd
    a["fechas"] = sorted(({**f, "ovs": len(f["ovs"]), "clientes": sorted(f["clientes"]), "ov_links": _links(f)}
                          for f in a.pop("_fec").values()),
                         key=lambda f: f["fecha"] or _dd.max)
    for c in a["clientes"]:
        fs = sorted(x for x in (c.pop("fechas", None) or set()) if x)
        c["fecha_min"], c["fecha_max"] = (fs[0], fs[-1]) if fs else (None, None)
    return a


def resumen(filas):
    """Por grupo: pendiente, picado y a producir (en su unidad y en kg) y el valorizado; y el total.
    V215: cada grupo y el total traen a qué clientes y cuánto, y el subtotal por marca."""
    from .logos_marca import marca_de
    from .orders import kg_unidad
    grupos, total = {}, _acum()
    for f in filas:
        ku = kg_unidad(db().get(Product, f["codigo"]))
        marca = marca_de(f["descripcion"]) or "(sin marca)"
        g = grupos.setdefault(f["grupo"], {"grupo": f["grupo"], **_acum()})
        _sumar(g, f, ku, marca)
        _sumar(total, f, ku, f["grupo"])
    orden = {x: i for i, x in enumerate(("PT", "MQ", "AB", "GR", "MP", "EN", "ME", "SU"))}
    return sorted((_cerrar(g) for g in grupos.values()), key=lambda g: (orden.get(g["grupo"], 99), g["grupo"])), \
        _cerrar(total)


def por_marca(filas):
    """V215: subtotales por marca (lo que va tras el último « - » de la descripción), con a qué clientes y cuánto y el
    subtotal por grupo dentro de cada marca."""
    from .logos_marca import logo_de, marca_de
    from .orders import kg_unidad
    marcas = {}
    for f in filas:
        ku = kg_unidad(db().get(Product, f["codigo"]))
        m = marca_de(f["descripcion"]) or "(sin marca)"
        a = marcas.setdefault(m, {"marca": m, "logo": logo_de(m), **_acum()})
        _sumar(a, f, ku, f["grupo"])
    return sorted((_cerrar(a) for a in marcas.values()), key=lambda a: (-a["kg_por_picar"], a["marca"]))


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
    unidad (p. ej. 5 kg por bolsa de 5 kg) no se vuelve a multiplicar. El desmedro (merma de salida) no se pide.

    V213: en cadena: «para PT se usa MP para procesar y para MP se utiliza GR». Lo que falta de un componente que a su vez
    se produce (MP) se explota en su lista de materiales (GR). Si el componente también se vende (está pendiente en OV),
    su falta = lo pendiente de sus OV + lo necesario para producir − stock libre − en producción."""
    from collections import defaultdict

    from ..models import BOMLine, BOMVersion
    from .orders import kg_unidad
    from .production import is_desmedro
    from .stock import libre_real
    v = db().execute(select(BOMVersion).where(BOMVersion.activa.is_(True))).scalars().first()
    if v is None:
        return [], False
    filas_por = {f["codigo"]: f for f in filas}
    directo = {c: f["a_producir"] for c, f in filas_por.items() if f["a_producir"] > 1e-9}
    if not directo:
        return [], True
    boms, mermas, kgs, libres = {}, {}, {}, {}

    def _bom(code):
        if code not in boms:
            boms[code] = [b for b in db().execute(select(BOMLine).where(BOMLine.version_id == v.id, BOMLine.padre == code))
                          .scalars() if not is_desmedro(b.componente, b.componente_desc)]
        return boms[code]

    def _libre(code):
        if code not in libres:
            libres[code] = sum(libre_real(lot) for lot in db().execute(select(StockLot).where(
                StockLot.product_code == code, StockLot.cantidad > 0, StockLot.estado == "DISPONIBLE")).scalars())
        return libres[code]

    def _txt(padre, q, kg, merma):
        base = f"{q:,.2f} kg" if abs(kg - 1) < 1e-9 else f"{q:,.2f} und × {kg:g} kg"
        return f"{padre}: {base} + {merma[0]:g} % ({merma[1]})"

    producir = dict(directo)
    for _ in range(5):  # PT/MQ → MP → GR (y algún nivel más si la lista lo tuviera)
        nec = {}
        for padre, cant in producir.items():
            for b in _bom(padre):
                por = (b.cantidad or 0) / (b.cantidad_bom or 1)
                q = cant * por
                grano = grupo_de(b.componente) in PREFIJOS_GRANO
                if grano:
                    if padre not in kgs:
                        kgs[padre] = kg_unidad(db().get(Product, padre)) or 1.0
                        mermas[padre] = merma_producto(padre) if v.incluye_merma != "SI" else (0.0, "ya en la lista")
                    kg = kgs[padre]
                    # la lista trae el grano por kilo del producto (≈1 kg por kg): se multiplica por la presentación
                    if abs(por - 1) <= 0.15 and abs(kg - 1) > 1e-9:
                        q = cant * kg * por
                    q *= 1 + mermas[padre][0] / 100.0
                x = nec.setdefault(b.componente, {"codigo": b.componente, "descripcion": b.componente_desc,
                                                  "grupo": grupo_de(b.componente), "um": "KG" if grano else b.um,
                                                  "necesario": 0.0, "para": set(), "merma": set()})
                x["necesario"] += q
                x["para"].add(padre)
                if grano:
                    x["merma"].add(_txt(padre, cant, kgs[padre], mermas[padre]))
        nuevo = dict(directo)
        for c, x in nec.items():
            f = filas_por.get(c)
            if f is not None:  # también se vende: sus OV pendientes + lo necesario para producir
                x["directo"] = f["por_picar"]
                x["libre"] = f["libre"]
                x["en_produccion"] = max(f["en_produccion"], f["en_partes"])
            else:
                x["directo"] = 0.0
                x["libre"] = _libre(c)
                x["en_produccion"] = 0.0
            x["falta"] = max(x["necesario"] + x["directo"] - x["libre"] - x["en_produccion"], 0)
            if x["falta"] > 1e-9 and _bom(c):
                nuevo[c] = x["falta"]
        if {k: round(q, 6) for k, q in nuevo.items()} == {k: round(q, 6) for k, q in producir.items()}:
            break
        producir = nuevo
    if not nec:
        return [], True
    out = []
    for c, x in nec.items():
        for k in ("necesario", "libre", "falta", "directo", "en_produccion"):
            x[k] = round(x[k], 3)
        x["para"] = sorted(x["para"])
        x["merma"] = sorted(x["merma"])
        x["se_produce_con"] = sorted({b.componente for b in _bom(c)}) if x["falta"] > 0 else []
        out.append(x)
    orden = {"MP": 0, "GR": 1}  # V213: en el orden de la cadena: primero la MP, luego el GR para procesarla
    out.sort(key=lambda x: (orden.get(x["grupo"], 9), -x["falta"], x["codigo"]))
    return out, True
