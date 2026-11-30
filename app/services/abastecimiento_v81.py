"""V81 (29-nov-2026): registro en el módulo de dos Excel que hoy se llevan a mano.

1. Control de costos de importación (formato «CONTROL DE IMPORTACIONES»). Lo registran el Asistente y el Coordinador de
   Importaciones. Por cada SKU y proveedor: fechas de cotización, de cierre de contrato y de registro en SAP; estado
   (Cotización → Contrato cerrado → Ingresado en SAP); cantidad y costo por TM. El sistema calcula, como el Excel:
   - TOTAL = cantidad × costo (TM)
   - COSTO $ FT (KG) = costo (TM) / 1000
   - COSTO $ PUESTO EN PLANTA (KG) = FT × (1 + % de gastos)   (6 % en el formato)
   - COSTO S/ PUESTO EN PLANTA (KG) = puesto en planta × TC
2. Precios de mercado de compras nacionales (formato «VARIACIÓN PRECIOS SEMANALES»). El Coordinador de Compras registra
   cada visita (puede haber varias por semana) con el precio por kg de cada artículo. El reporte arma, como el Excel:
   - «Precios de mercado»: artículo × semana (lunes «L dd.mm»), agrupado por mes;
   - «Registradas en SAP»: cantidad y costo de las compras nacionales por semana del mes (SEM 01 a SEM 04), con lo que
     se registró en el módulo (orden de compra con precio).
"""
import io
from collections import OrderedDict, defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import select

from ..db import db
from ..models import ImportCostControl, MarketVisit, MarketVisitItem, Product, PurchaseRequest, now
from .core import BusinessError, audit, has_perm, param

ESTADOS = OrderedDict([("COTIZACION", "Cotización"), ("CONTRATO_CERRADO", "Contrato cerrado"),
                       ("INGRESADO_SAP", "Ingresado en SAP")])
_ESTADO_TXT = {"COTIZACION": "COTIZACION", "COTIZACIÓN": "COTIZACION", "CONTRATO CERRADO": "CONTRATO_CERRADO",
               "INGRESADO EN SAP": "INGRESADO_SAP"}
TIPO_TXT = {"GR": "GRANEL", "MP": "MP", "PT": "PT", "MQ": "MQ"}
MESES = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO", "AGOSTO", "SEPTIEMBRE", "OCTUBRE",
         "NOVIEMBRE", "DICIEMBRE"]


def _f(v):
    if v in (None, ""):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    t = str(v).strip().replace("$", "").replace("S/", "").replace(" ", "").replace("\xa0", "")
    if not t:
        return None
    if "," in t and "." in t:
        t = t.replace(",", "") if t.rfind(".") > t.rfind(",") else t.replace(".", "").replace(",", ".")
    else:
        t = t.replace(",", ".")
    try:
        return float(t)
    except ValueError:
        raise BusinessError(f"Número no válido: «{v}».") from None


def _d(v):
    if v in (None, ""):
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    t = str(v).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(t, fmt).date()
        except ValueError:
            continue
    raise BusinessError(f"Fecha no válida: «{t}» (use dd/mm/aaaa).")


# ================================================================== 1. costos de importación
def puede_importaciones(user):
    return has_perm(user, "importaciones.costos")


def cantidades(x):
    """V83: la cantidad en toneladas y en kilos, según la unidad en que se registró."""
    if x.cantidad is None:
        return None, None
    if (x.unidad or "TM").upper() == "KG":
        return x.cantidad / 1000, x.cantidad
    return x.cantidad, x.cantidad * 1000


def calculo(x):
    """Las columnas calculadas del formato. El total usa la cantidad en toneladas (el costo es por TM)."""
    pct = x.gastos_pct if x.gastos_pct is not None else float(param("importaciones_gastos_pct", 6) or 0)
    tm, kg = cantidades(x)
    total = tm * x.costo_tm if tm is not None and x.costo_tm is not None else None
    ft = x.costo_tm / 1000 if x.costo_tm is not None else None
    planta = ft * (1 + pct / 100) if ft is not None else None
    soles = planta * x.tc if planta is not None and x.tc else None
    return {"total": total, "ft_kg": ft, "planta_usd_kg": planta, "planta_pen_kg": soles, "pct": pct, "tm": tm, "kg": kg}


def _producto(code):
    p = db().get(Product, (code or "").strip().upper()) if code else None
    if p is None:
        raise BusinessError(f"El SKU «{code}» no está en el maestro de artículos.")
    return p


CAMPOS = ("fecha_cotizacion", "fecha_cierre", "fecha_sap", "product_code", "descripcion", "tipo", "familia", "subfamilia",
          "proveedor", "estado", "cantidad", "unidad", "costo_tm", "tc", "gastos_pct", "observacion")


def guardar_costo(user, datos, x=None, sistema_origen=""):
    """Crea o corrige un registro. Los cambios quedan en su historial (quién, cuándo, qué cambió)."""
    if not puede_importaciones(user):
        raise BusinessError("El control de costos lo registran el Asistente y el Coordinador de Importaciones.")
    p = _producto((datos.get("product_code") or "").split(" ")[0])
    estado = _ESTADO_TXT.get(str(datos.get("estado") or "").strip().upper(), str(datos.get("estado") or "").strip().upper()) \
        or "COTIZACION"
    if estado not in ESTADOS:
        raise BusinessError("Estado no válido (Cotización, Contrato cerrado o Ingresado en SAP).")
    nuevo = {
        "fecha_cotizacion": _d(datos.get("fecha_cotizacion")), "fecha_cierre": _d(datos.get("fecha_cierre")),
        "fecha_sap": _d(datos.get("fecha_sap")), "product_code": p.code,
        "descripcion": (datos.get("descripcion") or p.descripcion or "").strip()[:200],
        "tipo": (datos.get("tipo") or TIPO_TXT.get((p.tipo or "").upper(), p.tipo or "")).strip().upper()[:30],
        "familia": (datos.get("familia") or p.familia or "").strip().upper()[:60],
        "subfamilia": (datos.get("subfamilia") or p.subfamilia or "").strip().upper()[:60],
        "proveedor": (datos.get("proveedor") or "").strip().upper()[:160], "estado": estado,
        "cantidad": _f(datos.get("cantidad")), "costo_tm": _f(datos.get("costo_tm")), "tc": _f(datos.get("tc")),
        "unidad": "KG" if str(datos.get("unidad") or "TM").strip().upper() in ("KG", "KILOS", "KILOGRAMOS") else "TM",
        "gastos_pct": _f(datos.get("gastos_pct")), "observacion": (datos.get("observacion") or "").strip(),
    }
    if not nuevo["proveedor"]:
        raise BusinessError("Indique el proveedor.")
    if nuevo["cantidad"] is not None and nuevo["cantidad"] < 0 or nuevo["costo_tm"] is not None and nuevo["costo_tm"] < 0:
        raise BusinessError("La cantidad y el costo no pueden ser negativos.")
    if estado == "CONTRATO_CERRADO" and not nuevo["fecha_cierre"]:
        raise BusinessError("Para «Contrato cerrado» indique la fecha de cierre del contrato.")
    if estado == "INGRESADO_SAP" and not nuevo["fecha_sap"]:
        raise BusinessError("Para «Ingresado en SAP» indique la fecha de registro en SAP.")
    for a, b in (("fecha_cotizacion", "fecha_cierre"), ("fecha_cierre", "fecha_sap")):
        if nuevo[a] and nuevo[b] and nuevo[b] < nuevo[a]:
            raise BusinessError("Las fechas no siguen el orden cotización → cierre del contrato → registro en SAP.")
    ts = now().isoformat(timespec="minutes")
    if x is None:
        x = ImportCostControl(user_id=user.id, historial=[{"campo": "registro", "de": "", "a": sistema_origen or "alta",
                                                           "user": user.nombre, "ts": ts}])
        db().add(x)
        cambios = None
    else:
        cambios = []
        for k in CAMPOS:
            de, a = getattr(x, k), nuevo[k]
            if (de or None) != (a or None):
                cambios.append({"campo": k, "de": de.isoformat() if hasattr(de, "isoformat") else de,
                                "a": a.isoformat() if hasattr(a, "isoformat") else a, "user": user.nombre, "ts": ts})
        x.historial = list(x.historial or []) + cambios
    for k, v in nuevo.items():
        setattr(x, k, v)
    db().flush()
    _alerta_variacion_importacion(user, x)
    audit(user, "IMPORT_COSTO" if cambios is None else "IMPORT_COSTO_CAMBIO", "ImportCostControl", x.id,
          {"sku": x.product_code, "estado": x.estado, "cambios": cambios})
    return x


def _umbral():
    return float(param("variacion_costo_alerta_pct", 5) or 0)


def _alerta_variacion_importacion(user, x):
    """V83: si el costo puesto en planta (US$ por kg) del SKU cambia frente al último registro anterior del mismo SKU en
    el umbral o más, se avisa a Costos y Presupuestos porque impacta el costo de la empresa."""
    nuevo = calculo(x)["planta_usd_kg"]
    if nuevo is None or not _umbral():
        return None
    prev = None
    for y in db().execute(select(ImportCostControl).where(ImportCostControl.product_code == x.product_code,
                                                         ImportCostControl.id != x.id)
                          .order_by(ImportCostControl.id.desc())).scalars():
        if calculo(y)["planta_usd_kg"]:
            prev = y
            break
    if prev is None:
        return None
    ant = calculo(prev)["planta_usd_kg"]
    var = 100 * (nuevo - ant) / ant
    if abs(var) + 1e-9 < _umbral():
        return None
    from . import alerts
    return alerts.emit("COSTO_VARIACION", f"Costo de importación de {x.product_code}: {var:+.1f} %",
                       f"{x.descripcion or x.product_code} · {x.proveedor}: puesto en planta {nuevo:.4f} US$/kg frente a "
                       f"{ant:.4f} US$/kg del registro anterior ({prev.proveedor}, {ESTADOS.get(prev.estado, prev.estado)}).",
                       "ImportCostControl", x.id, dedup_key=f"COSTOVAR:IMP:{x.id}", creado_por=user)


def costos(estado="", q="", familia="", proveedor=""):
    rows = list(db().execute(select(ImportCostControl).order_by(ImportCostControl.id.desc())).scalars())
    qn = (q or "").strip().upper()
    out = []
    for x in rows:
        if estado and x.estado != estado:
            continue
        if familia and x.familia != familia:
            continue
        if proveedor and x.proveedor != proveedor:
            continue
        if qn and qn not in f"{x.product_code} {x.descripcion} {x.proveedor} {x.familia} {x.subfamilia}".upper():
            continue
        out.append(x)
    return out


def resumen_costos(rows):
    r = {k: {"n": 0, "total": 0.0} for k in ESTADOS}
    for x in rows:
        r[x.estado]["n"] += 1
        r[x.estado]["total"] += calculo(x)["total"] or 0
    return r


EXCEL_COLS = ["FECHA DE COTIZACIÓN", "FECHA DE CIERRE DE CONTRATO", "FECHA DE REGISTRO EN SAP", "SKU", "DESCRIPCIÓN",
              "TIPO", "FAMILIA", "SUB FAMILIA", "PROVEEDOR", "ESTADO", "CANTIDAD (TM)", "CANTIDAD (KG)", "COSTO (TM)", "TOTAL",
              "COSTO $ FT (KG)", "COSTO $ PUESTO EN PLANTA (KG)", "TC", "COSTO S/ PUESTO EN PLANTA (KG)"]
_ALIAS_IMP = {"fecha_cotizacion": "FECHA DE COTIZACION", "fecha_cierre": "FECHA DE CIERRE DE CONTRATO",
              "fecha_sap": "FECHA DE REGISTRO EN SAP", "product_code": "SKU", "descripcion": "DESCRIPCION", "tipo": "TIPO",
              "familia": "FAMILIA", "subfamilia": "SUB FAMILIA", "proveedor": "PROVEEDOR", "estado": "ESTADO",
              "cantidad": "CANTIDAD (TM)", "cantidad_kg": "CANTIDAD (KG)", "costo_tm": "COSTO (TM)", "tc": "TC"}


def _n(t):
    import unicodedata
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode()
    return " ".join(t.upper().split())


def exportar_costos(rows):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "CONTROL DE IMPORTACIONES"
    ws.append(["IMPORTACIONES - COSTOS"])
    ws.append(EXCEL_COLS)
    for c in ws[2]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="007A3D")
    for x in rows:
        k = calculo(x)
        ws.append([x.fecha_cotizacion, x.fecha_cierre, x.fecha_sap, x.product_code, x.descripcion, x.tipo, x.familia,
                   x.subfamilia, x.proveedor, ESTADOS[x.estado].upper(), k["tm"], k["kg"], x.costo_tm, k["total"], k["ft_kg"],
                   k["planta_usd_kg"], x.tc, k["planta_pen_kg"]])
    for row in ws.iter_rows(min_row=3, max_col=3):
        for c in row:
            c.number_format = "DD/MM/YYYY"
    for i, w in enumerate([14, 14, 14, 10, 44, 10, 14, 22, 18, 18, 14, 14, 12, 16, 12, 14, 8, 14]):
        ws.column_dimensions[chr(65 + i)].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def importar_costos(user, path, nombre="", unidad="TM"):
    """Carga el Excel CONTROL DE IMPORTACIONES (o el exportado por el módulo). Fila por fila: las que tienen error se
    informan y no se cargan. V83: «unidad» dice en qué está la columna CANTIDAD (TM) del archivo (TM o KG); si el
    archivo trae la columna CANTIDAD (KG) (el exportado por el módulo), se usa la de toneladas."""
    if not puede_importaciones(user):
        raise BusinessError("El control de costos lo registran el Asistente y el Coordinador de Importaciones.")
    from openpyxl import load_workbook
    try:
        wb = load_workbook(path, data_only=True, read_only=True)
    except Exception:  # noqa: BLE001
        raise BusinessError("No se pudo leer el archivo: use el Excel (.xlsx).") from None
    ws = wb.worksheets[0]
    filas = [list(r) for r in ws.iter_rows(values_only=True)]
    cab_i, idx = None, {}
    for i, r in enumerate(filas[:15]):
        cab = [_n(h) for h in r]
        if "SKU" in cab and "ESTADO" in cab:
            cab_i = i
            for k, nom in _ALIAS_IMP.items():
                if nom in cab:
                    idx[k] = cab.index(nom)
            break
    if cab_i is None:
        raise BusinessError("No se encontró la cabecera (columnas SKU y ESTADO) del formato CONTROL DE IMPORTACIONES.")
    creados, errores = 0, []
    for n, r in enumerate(filas[cab_i + 1:], start=cab_i + 2):
        d = {k: (r[i] if i < len(r) else None) for k, i in idx.items()}
        if not str(d.get("product_code") or "").strip():
            continue
        if d.get("cantidad") in (None, "") and d.get("cantidad_kg") not in (None, ""):
            d["cantidad"], d["unidad"] = d["cantidad_kg"], "KG"
        else:
            d["unidad"] = unidad
        d.pop("cantidad_kg", None)
        try:
            with db().begin_nested():
                guardar_costo(user, d, sistema_origen=f"Excel {nombre}".strip())
            creados += 1
        except BusinessError as e:
            errores.append(f"Fila {n}: {e}")
    return {"creados": creados, "errores": errores}


# ================================================================== 2. precios de mercado (compras nacionales)
def puede_precios(user):
    return has_perm(user, "compras.precios_mercado")


def registrar_visita(user, fecha, lugar, items, observacion=""):
    """items: [(sku, precio, proveedor, observacion)]. Varias visitas por semana; cada una con sus precios."""
    if not puede_precios(user):
        raise BusinessError("Las visitas de precios las registra el Coordinador de Compras nacionales.")
    fecha = _d(fecha) or date.today()
    if fecha > date.today():
        raise BusinessError("La fecha de la visita no puede ser futura.")
    v = MarketVisit(fecha=fecha, lugar=(lugar or "").strip()[:160], observacion=(observacion or "").strip(), user_id=user.id)
    vistos = set()
    for sku, precio, prov, obs in items:
        sku = (sku or "").split(" ")[0].strip().upper()
        if not sku and precio in (None, ""):
            continue
        p = _producto(sku)
        pr = _f(precio)
        if pr is None or pr <= 0:
            raise BusinessError(f"{p.code}: indique el precio por kg.")
        if p.code in vistos:
            raise BusinessError(f"{p.code} está dos veces en la visita.")
        vistos.add(p.code)
        v.items.append(MarketVisitItem(product_code=p.code, precio=pr, proveedor=(prov or "").strip().upper()[:160],
                                       observacion=(obs or "").strip()[:250]))
    if not v.items:
        raise BusinessError("Registre al menos un precio.")
    if not v.lugar:
        raise BusinessError("Indique el lugar o mercado visitado.")
    db().add(v)
    db().flush()
    _alertas_variacion_precio(user, v)
    audit(user, "PRECIOS_MERCADO_VISITA", "MarketVisit", v.id, {"fecha": fecha.isoformat(), "lugar": v.lugar,
                                                               "items": len(v.items)})
    return v


def _alertas_variacion_precio(user, v):
    """V83: si el precio de mercado de un artículo varía frente al último precio registrado antes (otra visita) en el
    umbral o más, se avisa a Costos y Presupuestos porque puede impactar el costo de la empresa."""
    if not _umbral():
        return []
    from . import alerts
    out = []
    for it in v.items:
        prev = db().execute(select(MarketVisitItem).join(MarketVisit)
                            .where(MarketVisitItem.product_code == it.product_code, MarketVisit.id != v.id,
                                   MarketVisit.fecha <= v.fecha)
                            .order_by(MarketVisit.fecha.desc(), MarketVisit.id.desc())).scalars().first()
        if prev is None or not prev.precio:
            continue
        var = 100 * (it.precio - prev.precio) / prev.precio
        if abs(var) + 1e-9 < _umbral():
            continue
        out.append(alerts.emit("COSTO_VARIACION", f"Precio de mercado de {it.product_code}: {var:+.1f} %",
                               f"S/ {it.precio:g} por kg en {v.lugar} ({v.fecha:%d/%m/%Y}) frente a S/ {prev.precio:g} "
                               f"({prev.visit.lugar}, {prev.visit.fecha:%d/%m/%Y}).",
                               "MarketVisit", v.id, dedup_key=f"COSTOVAR:MER:{v.id}:{it.product_code}", creado_por=user))
    return out


def lunes(d):
    return d - timedelta(days=d.weekday())


def semanas_del_periodo(desde, hasta):
    out, s = [], lunes(desde)
    while s <= hasta:
        out.append(s)
        s += timedelta(days=7)
    return out


def reporte_precios(desde=None, hasta=None):
    """Artículo × semana (lunes) con el precio de la semana (promedio o último, parámetro «precio_mercado_semana»),
    agrupado por mes como el Excel, y la variación frente a la semana anterior."""
    hasta = hasta or date.today()
    desde = desde or date(hasta.year, 1, 1)
    modo = str(param("precio_mercado_semana", "PROMEDIO") or "PROMEDIO").upper()
    vs = list(db().execute(select(MarketVisit).where(MarketVisit.fecha >= desde, MarketVisit.fecha <= hasta)
                           .order_by(MarketVisit.fecha, MarketVisit.id)).scalars())
    sems = semanas_del_periodo(desde, hasta)
    datos = defaultdict(lambda: defaultdict(list))
    for v in vs:
        for it in v.items:
            datos[it.product_code][lunes(v.fecha)].append((v.fecha, it.precio, v.lugar))
    prods = {p.code: p for p in db().execute(select(Product).where(Product.code.in_(list(datos)))).scalars()} if datos else {}
    filas = []
    for code in sorted(datos, key=lambda c: ((prods[c].familia if c in prods else "") or "", c)):
        p = prods.get(code)
        celdas, prev = [], None
        for s in sems:
            obs = datos[code].get(s)
            if obs:
                val = round(sum(x[1] for x in obs) / len(obs), 4) if modo == "PROMEDIO" else obs[-1][1]
                var = round(100 * (val - prev) / prev, 1) if prev else None
                celdas.append({"precio": val, "n": len(obs), "var": var,
                               "detalle": "; ".join(f"{x[0]:%d/%m} {x[2]}: {x[1]:g}" for x in obs)})
                prev = val
            else:
                celdas.append(None)
        filas.append({"code": code, "descripcion": p.descripcion if p else "", "tipo": TIPO_TXT.get((p.tipo or "").upper(), p.tipo) if p else "",
                      "familia": p.familia if p else "", "subfamilia": p.subfamilia if p else "", "celdas": celdas})
    meses = []
    for s in sems:
        k = (s.year, s.month)
        if meses and meses[-1]["k"] == k:
            meses[-1]["n"] += 1
        else:
            meses.append({"k": k, "nombre": MESES[s.month - 1], "n": 1})
    return {"desde": desde, "hasta": hasta, "semanas": sems, "meses": meses, "filas": filas, "visitas": vs[::-1],
            "modo": modo}


def _sem_mes(d):
    return min(4, (d.day - 1) // 7 + 1)


def reporte_compras_sap(anio=None):
    """«Registradas en SAP»: compras nacionales con orden de compra y precio, por mes y semana del mes (SEM 01 a 04;
    del día 22 al fin de mes es la SEM 04): cantidad y costo (precio promedio ponderado)."""
    anio = anio or date.today().year
    q = select(PurchaseRequest).where(PurchaseRequest.numero_oc != "", PurchaseRequest.precio.is_not(None))
    acc = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0]))
    info = {}
    for r in db().execute(q).scalars():
        f = r.fecha_prevista or (r.ts.date() if r.ts else None)
        if f is None or f.year != anio:
            continue
        k = (r.product_code, (r.proveedor or "").upper())
        a = acc[k][(f.month, _sem_mes(f))]
        a[0] += r.cantidad or 0
        a[1] += (r.cantidad or 0) * (r.precio or 0)
        info[k] = r.product
    filas = []
    for k in sorted(acc):
        p = info.get(k)
        celdas = {}
        for (m, s), (qty, monto) in acc[k].items():
            celdas[(m, s)] = {"qty": round(qty, 2), "cost": round(monto / qty, 4) if qty else None}
        filas.append({"code": k[0], "proveedor": k[1], "descripcion": p.descripcion if p else "",
                      "tipo": TIPO_TXT.get((p.tipo or "").upper(), p.tipo) if p else "",
                      "familia": p.familia if p else "", "subfamilia": p.subfamilia if p else "", "celdas": celdas})
    return {"anio": anio, "filas": filas, "meses": MESES}


def exportar_precios(rep, sap):
    """Excel con las dos hojas del formato: «CN| PRECIOS MERCADO» y «CN| REG SAP»."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "CN| PRECIOS MERCADO"
    ws.append(["COMPRAS NACIONALES - PRECIOS DE MERCADO"])
    cab1 = ["SKU", "DESCRIPCIÓN", "TIPO", "FAMILIA", "SUB FAMILIA"]
    fila_mes = cab1[:]
    for m in rep["meses"]:
        fila_mes += [m["nombre"]] + [None] * (m["n"] - 1)
    ws.append(fila_mes)
    ws.append([None] * 5 + [f"L {s:%d.%m}" for s in rep["semanas"]])
    col = 6
    for m in rep["meses"]:
        if m["n"] > 1:
            ws.merge_cells(start_row=2, start_column=col, end_row=2, end_column=col + m["n"] - 1)
        col += m["n"]
    for f in rep["filas"]:
        ws.append([f["code"], f["descripcion"], f["tipo"], f["familia"], f["subfamilia"]]
                  + [c["precio"] if c else None for c in f["celdas"]])
    for r in (2, 3):
        for c in ws[r]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="007A3D")
            c.alignment = Alignment(horizontal="center")
    ws2 = wb.create_sheet("CN| REG SAP")
    ws2.append([f"COMPRAS NACIONALES - REGISTRADAS {sap['anio']}"])
    r1 = ["SKU", "DESCRIPCIÓN", "TIPO", "FAMILIA", "SUB FAMILIA", "PROVEEDOR"]
    r2 = [None] * 6
    r3 = [None] * 6
    for m in sap["meses"]:
        r1 += [m] + [None] * 7
        for s in range(1, 5):
            r2 += [f"SEM {s:02d}", None]
            r3 += ["QTY", "COST"]
    ws2.append(r1)
    ws2.append(r2)
    ws2.append(r3)
    for f in sap["filas"]:
        row = [f["code"], f["descripcion"], f["tipo"], f["familia"], f["subfamilia"], f["proveedor"]]
        for m in range(1, 13):
            for s in range(1, 5):
                c = f["celdas"].get((m, s))
                row += [c["qty"], c["cost"]] if c else [None, None]
        ws2.append(row)
    for r in (2, 3, 4):
        for c in ws2[r]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="007A3D")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
