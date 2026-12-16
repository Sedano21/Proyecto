"""V130 (04-dic-2026): semáforo de inventario por lote, según el modelo que pidió Gerencia («SEMÁFORO DE PRODUCTOS -
ALMACENES EXTERNOS» y «CAPACIDAD X ALMACÉN»). Dos semáforos y la capacidad de los almacenes:

1. **Por stock (tiempo en almacén o grado de rotación)**: meses de calendario desde el ingreso del lote al almacén
   (fecha de admisión de SAP). Verde: hasta 3 meses («semaforo_stock_meses» [3, 6]); ámbar: de 3 meses y 1 día a 6
   meses; rojo: más de 6 meses, o vencido (V131).
2. **Por vencimiento**: días que le quedan al lote hasta su fecha de vencimiento. Rojo: vencido o vence en
   «semaforo_venc_dias»[0] días o menos; ámbar: hasta [1] días; verde: más.
3. **Capacidad por almacén**: capacidad instalada en toneladas («almacen_capacidad_ton», por almacén), stock actual en
   toneladas (los kilos de sus lotes), disponible y % de ocupación. Óptimo < 70 %, alerta 70–90 %, crítico 90–100 %,
   sobrecarga > 100 %; sin capacidad registrada: «variable» (servicio por espacio requerido).

Todo en kilos (cantidad × kilos por unidad del artículo). El valorizado (costo vigente × cantidad) solo lo ve quien
puede ver costos."""
from datetime import date

from sqlalchemy import select

from ..db import db
from ..models import ProductCost, StockLot, Warehouse
from .core import param

NIVELES = {"VERDE": "Normal", "AMBAR": "Alerta", "ROJO": "Crítico", "SIN_DATO": "Sin fecha"}
ORDEN = {"ROJO": 0, "AMBAR": 1, "VERDE": 2, "SIN_DATO": 3}
ESTADO_SAP = {"DISPONIBLE": "Liberado", "OBSERVADO": "Cuarentena", "PENDIENTE_REVISION": "Cuarentena",
              "EN_FUMIGACION": "Cuarentena", "NO_UTILIZABLE": "Bloqueado", "DANADO": "Bloqueado", "BLOQUEADO": "Bloqueado"}


def _umbrales():
    m = list(param("semaforo_stock_meses", [3, 6]) or [3, 6])
    v = list(param("semaforo_venc_dias", [30, 90]) or [30, 90])
    return (float(m[0]), float(m[1])), (int(v[0]), int(v[1]))


def _almacenes(alcance):
    ws = list(db().execute(select(Warehouse).where(Warehouse.habilitado.is_(True)).order_by(Warehouse.code)).scalars())
    if alcance == "EXTERNOS":
        ws = [w for w in ws if w.code.upper().startswith("EXT")]
    elif alcance and alcance not in ("TODOS", ""):
        ws = [w for w in ws if w.code == alcance]
    return ws


def _costos():
    return {c.product_code: c for c in db().execute(select(ProductCost).where(ProductCost.vigente.is_(True))).scalars()}


def sumar_meses(d, n):
    """La misma fecha n meses después (meses de calendario; si el día no existe, el último del mes)."""
    import calendar
    n = int(n)
    y, m = divmod(d.month - 1 + n, 12)
    y, m = d.year + y, m + 1
    return d.replace(year=y, month=m, day=min(d.day, calendar.monthrange(y, m)[1]))


def nivel_stock(lot, hoy, um):
    """V131: verde hasta 3 meses en almacén (inclusive), ámbar de 3 meses y 1 día a 6 meses, rojo más de 6 meses o
    vencido; meses de calendario desde el ingreso (p. ej. ingreso 04/09: verde hasta el 04/12, ámbar desde el 05/12)."""
    if lot.fecha_venc and lot.fecha_venc < hoy:
        return "ROJO"
    if not lot.fecha_admision:
        return "SIN_DATO"
    if hoy <= sumar_meses(lot.fecha_admision, um[0]):
        return "VERDE"
    return "AMBAR" if hoy <= sumar_meses(lot.fecha_admision, um[1]) else "ROJO"


def nivel_venc(lot, hoy, uv):
    if not lot.fecha_venc:
        return "SIN_DATO"
    dias = (lot.fecha_venc - hoy).days
    return "ROJO" if dias <= uv[0] else ("AMBAR" if dias <= uv[1] else "VERDE")


def es_cero(lot, kg_u=None):
    """V167: un lote sin existencias (cantidad nula o restos que se ven como 0,00 kg)."""
    from .orders import kg_unidad
    q = lot.cantidad or 0
    kg_u = kg_unidad(lot.product) if kg_u is None else kg_u
    return q < 0.0005 or (kg_u > 0 and q * kg_u < 0.005)


def lotes(modelo="stock", alcance="EXTERNOS", q="", nivel="", hoy=None, con_costo=False, ver_cero=False):
    """Filas por lote con su semáforo (modelo «stock» o «vencimiento») y el resumen (cuántos y kilos por nivel).
    V167: los lotes en cero van ocultos (ver_cero los muestra al final) y no cuentan en el resumen; primero los que tienen
    existencias. Un lote con cantidad pero sin peso en el maestro se marca «sin peso» (no suma kilos)."""
    from .orders import kg_unidad
    hoy = hoy or date.today()
    um, uv = _umbrales()
    codigos = {w.code for w in _almacenes(alcance)}
    costos = _costos() if con_costo else {}
    qq = (q or "").strip().upper()
    filas = []
    n_ceros = 0
    for lot in db().execute(select(StockLot).where(StockLot.cantidad > 0, StockLot.estado != "AGOTADO")
                            .order_by(StockLot.product_code, StockLot.lote)).scalars():
        if lot.warehouse_code not in codigos:
            continue
        p = lot.product
        if qq and qq not in f"{lot.product_code} {p.descripcion if p else ''} {lot.lote}".upper():
            continue
        kg_u = kg_unidad(p)
        cero = es_cero(lot, kg_u)
        if cero and not ver_cero:
            n_ceros += 1
            continue
        kg = round((lot.cantidad or 0) * kg_u, 2)
        dias_alm = (hoy - lot.fecha_admision).days if lot.fecha_admision else None
        dias_venc = (lot.fecha_venc - hoy).days if lot.fecha_venc else None
        nv = nivel_stock(lot, hoy, um) if modelo == "stock" else nivel_venc(lot, hoy, uv)
        if nivel and nv != nivel:
            continue
        f = {"lot": lot, "code": lot.product_code, "descripcion": p.descripcion if p else "", "lote": lot.lote,
             "almacen": lot.warehouse_code, "cantidad": lot.cantidad, "kg": kg, "estado": lot.estado,
             "estado_sap": ESTADO_SAP.get(lot.estado, lot.estado.replace("_", " ").title()),
             "fecha_venc": lot.fecha_venc, "fecha_fab": lot.fecha_fab, "fecha_ingreso": lot.fecha_admision,
             "dias_almacen": dias_alm, "meses": round(dias_alm / 30, 1) if dias_alm is not None else None,
             "dias_venc": dias_venc, "nivel": nv, "cero": cero, "sin_peso": not cero and kg_u <= 0}
        if con_costo:
            c = costos.get(lot.product_code)
            unit = None
            if c is not None:
                unit = c.costo * (kg_unidad(p) if (c.unidad or "").upper() == "KG" and not (p and (p.um or "").upper().startswith("K")) else 1)
            f["costo"] = round(unit, 4) if unit is not None else None
            f["valorizado"] = round(unit * (lot.cantidad or 0), 2) if unit is not None else None
        filas.append(f)
    filas.sort(key=lambda f: (f["cero"], ORDEN[f["nivel"]], -(f["dias_almacen"] or 0) if modelo == "stock" else (f["dias_venc"] if f["dias_venc"] is not None else 10 ** 6)))
    n_ceros += sum(1 for f in filas if f["cero"])
    resumen = {k: {"n": 0, "kg": 0.0} for k in ORDEN}
    for f in filas:
        if f["cero"]:
            continue
        resumen[f["nivel"]]["n"] += 1
        resumen[f["nivel"]]["kg"] += f["kg"]
    return {"filas": filas, "resumen": resumen, "total": sum(1 for f in filas if not f["cero"]),
            "kg": round(sum(f["kg"] for f in filas), 2), "ceros": n_ceros, "ver_cero": ver_cero,
            "sin_peso": sum(1 for f in filas if f["sin_peso"]),
            "valorizado": round(sum(f.get("valorizado") or 0 for f in filas), 2) if con_costo else None,
            "umbrales_stock": um, "umbrales_venc": uv, "modelo": modelo, "alcance": alcance}


def estado_capacidad(ocupacion):
    if ocupacion is None:
        return "VARIABLE"
    # como la fórmula del modelo: >100 % sobrecarga, >90 % crítico, >70 % alerta, si no óptimo
    return "SOBRECARGA" if ocupacion > 1 else ("CRITICO" if ocupacion > 0.9 else ("ALERTA" if ocupacion > 0.7 else "OPTIMO"))


def kg_sap_ultima_carga():
    """V193: kilos por almacén según la última carga de stock de SAP confirmada (filas tal como vinieron de SAP, sin lo
    excluido), para comparar con lo que el módulo calcula. ({almacén: kg}, fecha de la carga) o ({}, None)."""
    from ..models import Product, UploadBatch, UploadRow
    from .orders import kg_unidad
    b = db().execute(select(UploadBatch).where(UploadBatch.tipo == "STOCK", UploadBatch.estado == "CONFIRMADO")
                     .order_by(UploadBatch.id.desc())).scalars().first()
    if b is None:
        return {}, None
    prods, out = {}, {}
    for r in db().execute(select(UploadRow).where(UploadRow.batch_id == b.id)).scalars():
        if r.excluida:
            continue
        d = r.datos or {}
        code = str(d.get("articulo") or "").strip()
        wh = str(d.get("almacen") or "").strip()
        try:
            q = float(str(d.get("cantidad") or 0).replace(",", ""))
        except ValueError:
            continue
        if code not in prods:
            prods[code] = db().get(Product, code)
        out[wh] = out.get(wh, 0.0) + q * kg_unidad(prods[code])
    return out, b.ts


def capacidad(alcance="EXTERNOS"):
    """Capacidad instalada, stock actual, disponible y % de ocupación por almacén (en toneladas), y cómo se reparte el
    stock entre los almacenes."""
    from .orders import kg_unidad
    conf = dict(param("almacen_capacidad_ton", {}) or {})
    ws = _almacenes(alcance)
    # V167: también el almacén principal (ALM-001) con su stock, aunque aún no tenga capacidad registrada; no suma a los
    # totales de los externos
    extra = []
    if alcance == "EXTERNOS":
        extra = [w for w in db().execute(select(Warehouse).where(Warehouse.habilitado.is_(True),
                                                                 Warehouse.code.in_(list(param("capacidad_almacenes_adicionales",
                                                                                               ["ALM-001"]) or []))))
                 .scalars()]
    kg = {w.code: 0.0 for w in ws + extra}
    sin_peso = {w.code: 0 for w in ws + extra}
    for lot in db().execute(select(StockLot).where(StockLot.cantidad > 0, StockLot.estado != "AGOTADO")).scalars():
        if lot.warehouse_code in kg:
            ku = kg_unidad(lot.product)
            if ku <= 0 and not es_cero(lot, ku):
                sin_peso[lot.warehouse_code] += 1  # tiene cantidad pero el maestro no dice cuánto pesa: no suma
            kg[lot.warehouse_code] += (lot.cantidad or 0) * ku
    total_t = sum(kg.values()) / 1000
    sap_kg, sap_ts = kg_sap_ultima_carga()  # V193: lo que dice SAP (última carga) al lado de lo del módulo
    filas = []
    for w in ws:
        c = conf.get(w.code) or {}
        cap = float(c.get("capacidad") or 0)
        stock_t = round(kg[w.code] / 1000, 3)
        ocup = (stock_t / cap) if cap > 0 else None
        filas.append({"w": w, "tipo": c.get("tipo") or "", "capacidad": cap, "stock": stock_t,
                      "disponible": round(cap - stock_t, 3) if cap > 0 else None, "ocupacion": ocup,
                      "estado": estado_capacidad(ocup), "observacion": c.get("observacion") or "",
                      "participacion": (stock_t / total_t) if total_t else 0, "sin_peso": sin_peso[w.code],
                      "sap": round(sap_kg[w.code] / 1000, 3) if w.code in sap_kg else None, "sap_ts": sap_ts})
    adicionales = []
    for w in extra:
        c = conf.get(w.code) or {}
        cap = float(c.get("capacidad") or 0)
        stock_t = round(kg[w.code] / 1000, 3)
        ocup = (stock_t / cap) if cap > 0 else None
        adicionales.append({"w": w, "tipo": c.get("tipo") or "", "capacidad": cap, "stock": stock_t,
                            "disponible": round(cap - stock_t, 3) if cap > 0 else None, "ocupacion": ocup,
                            "estado": estado_capacidad(ocup), "observacion": c.get("observacion") or "",
                            "participacion": None, "sin_peso": sin_peso[w.code],
                            "sap": round(sap_kg[w.code] / 1000, 3) if w.code in sap_kg else None, "sap_ts": sap_ts})
    cap_total = sum(f["capacidad"] for f in filas if f["capacidad"] > 0)
    stock_con_cap = sum(f["stock"] for f in filas if f["capacidad"] > 0)
    ranking = sorted([f for f in filas if f["stock"] > 0], key=lambda f: -f["stock"])[:3]
    return {"filas": filas, "capacidad": cap_total, "stock": round(total_t, 3),
            "disponible": round(cap_total - stock_con_cap, 3) if cap_total else None,
            "ocupacion": (stock_con_cap / cap_total) if cap_total else None,
            "sobrecarga": sum(1 for f in filas if f["estado"] == "SOBRECARGA"), "ranking": ranking,
            "adicionales": adicionales}


def guardar_capacidad(user, code, capacidad_ton, tipo="", observacion=""):
    """Registra la capacidad instalada (t) de un almacén, si es propio o alquilado y una observación (p. ej. contrato)."""
    from .core import BusinessError, audit, has_perm, set_param
    if not (has_perm(user, "config.editar") or has_perm(user, "almacen.capacidad")):
        raise BusinessError("La capacidad de los almacenes la registra Logística u Operaciones.")
    if db().get(Warehouse, code) is None:
        raise BusinessError("Almacén no válido.")
    if capacidad_ton is None or capacidad_ton < 0:
        raise BusinessError("Indique la capacidad instalada en toneladas (0 si es variable).")
    conf = {k: dict(v) for k, v in (param("almacen_capacidad_ton", {}) or {}).items()}
    tipo = (tipo or "").upper()
    if tipo not in ("", "PROPIO", "ALQUILADO"):
        raise BusinessError("Tipo no válido.")
    conf[code] = {"capacidad": round(float(capacidad_ton), 3), "tipo": tipo, "observacion": (observacion or "").strip()[:200]}
    set_param("almacen_capacidad_ton", conf, user)
    audit(user, "ALMACEN_CAPACIDAD", "Warehouse", code, conf[code])
    return conf[code]


# ------------------------------------------------------------------ V131: Excel con el formato del modelo de Gerencia
_AZUL, _CAFE = "FF002060", "FF5D4E37"
_FILA = {"VERDE": "FFD5F5E3", "AMBAR": "FFFCF3CF", "ROJO": "FFFADBD8", "SIN_DATO": "FFFDF2E9"}
_ESTADO_COLOR = {"Liberado": "FF27AE60", "Bloqueado": "FFE74C3C", "Cuarentena": "FFF39C12"}
_CAP_TXT = {"OPTIMO": "🟢 ÓPTIMO", "ALERTA": "🟡 ALERTA", "CRITICO": "🟠 CRÍTICO", "SOBRECARGA": "🔴 SOBRECARGA",
            "VARIABLE": "📊 VARIABLE"}


def excel_gerencia(d, cap, con_costo=False, hoy=None):
    """Libro con el mismo formato del modelo «SEMÁFORO DE INVENTARIO» de Gerencia: hoja «SEMAFORO DE PRODUCTOS» (título,
    leyenda, totales por color, tabla por lote con la fila coloreada según el semáforo) y hoja «CAPACIDAD X ALMACEN»
    (capacidad, stock, disponible, % ocupación y estado, indicadores clave, leyenda y distribución del stock con su
    gráfico). Devuelve los bytes del .xlsx."""
    import io
    from openpyxl import Workbook
    from openpyxl.chart import PieChart, Reference
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.worksheet.table import Table, TableStyleInfo
    hoy = hoy or date.today()
    fill = lambda c: PatternFill("solid", fgColor=c)  # noqa: E731
    fino = Side(style="thin", color="FFBFC9CA")
    borde = Border(left=fino, right=fino, top=fino, bottom=fino)
    centro = Alignment(horizontal="center", vertical="center", wrap_text=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "SEMAFORO DE PRODUCTOS"
    venc = d["modelo"] == "vencimiento"
    ult = "P" if con_costo else "N"
    ws.merge_cells(f"A1:{ult}2")
    ws["A1"] = "SEMÁFORO DE PRODUCTOS - " + ("ALMACENES EXTERNOS" if d["alcance"] == "EXTERNOS" else "ALMACENES") + \
        (" (POR VENCIMIENTO)" if venc else "")
    ws["A1"].font = Font(bold=True, size=28, color="FFFFFFFF")
    ws["A1"].fill, ws["A1"].alignment = fill(_AZUL), centro
    u = d["umbrales_venc"] if venc else d["umbrales_stock"]
    ley = ([f"Vence en más de {u[1]} días", f"Vence en {u[0] + 1} a {u[1]} días", f"Vencido o ≤ {u[0]} días"] if venc else
           [f"≤ {u[0]:g} meses en almacén", f"{u[0]:g} meses y 1 día a {u[1]:g} meses", f"> {u[1]:g} meses / Vencido"])
    ws.merge_cells("A3:B3")
    for col, val, color in (("A", "LEYENDA SEMÁFORO", _AZUL), ("C", "✓ NORMAL", None), ("D", ley[0], "FF00B050"),
                            ("E", "⚠ ALERTA", None), ("F", ley[1], "FFFFFF00"), ("G", "✗ CRÍTICO", None), ("H", ley[2], "FFFF0000")):
        c = ws[f"{col}3"]
        c.value, c.font, c.alignment = val, Font(bold=True, size=14, color="FFFFFFFF" if col == "A" else "FF2C3E50"), centro
        if color:
            c.fill = fill(color)
    r = d["resumen"]
    tot = (("J", "📦 TOTAL", d["total"], "FF2C3E50", "0"), ("K", "🟢 NORMAL", r["VERDE"]["n"], "FF27AE60", "0"),
           ("L", "🟡 ALERTA", r["AMBAR"]["n"], "FFF39C12", "0"), ("M", "🔴 CRÍTICO", r["ROJO"]["n"], "FFE74C3C", "0"),
           ("N", "⚖️ TOTAL KG", round(d["kg"] / 1000, 3), "FF2C3E50", '#,##0.00\\ "Ton"'))
    for col, tit, val, color, fmt in tot:
        a, b = ws[f"{col}3"], ws[f"{col}4"]
        a.value, a.font, a.alignment = tit, Font(bold=True, size=14, color="FF7F8C8D"), centro
        b.value, b.font, b.alignment, b.number_format = val, Font(bold=True, size=14, color=color), centro, fmt
        a.border = b.border = borde
    cab = ["Número de Artículo", "Descripción del Artículo", "LOTE", "Almacén", "Cantidad Kilos", "ESTADO",
           "Fecha de vencimiento", "Fecha de Produccion", "Fecha de Ingreso al almacen", "Fecha Actual",
           "Días para vencer" if venc else "Tiempo en Almacen", "Meses", "Alerta Semaforo", "INFO DETALLADA"] + \
        (["Costo Promedio Unitario", "Valorizado"] if con_costo else [])
    ws.append([])
    for j, t in enumerate(cab, start=1):
        c = ws.cell(row=6, column=j, value=t)
        c.font, c.fill, c.alignment, c.border = Font(bold=True, size=14, color="FFFFFFFF"), fill(_AZUL), centro, borde
    fila = 7
    for x in d["filas"]:
        dias = x["dias_venc"] if venc else x["dias_almacen"]
        vals = [x["code"], x["descripcion"], x["lote"], x["almacen"], x["kg"], x["estado_sap"], x["fecha_venc"],
                x["fecha_fab"], x["fecha_ingreso"], hoy, dias, round(dias / 30, 1) if dias is not None else None,
                NIVELES[x["nivel"]].upper(), ""] + ([x.get("costo"), x.get("valorizado")] if con_costo else [])
        for j, v in enumerate(vals, start=1):
            c = ws.cell(row=fila, column=j, value=v)
            c.fill, c.border = fill(_FILA[x["nivel"]]), borde
            if j == 5:
                c.number_format = "#,##0.00"
            elif j in (7, 8, 9, 10):
                c.number_format = "dd/mm/yyyy"
            elif j in (12, 13):
                c.alignment = Alignment(horizontal="center")
                c.font = Font(bold=True, color=_CAFE, size=12)
            elif j == 6 and v in _ESTADO_COLOR:
                c.font = Font(bold=True, color=_ESTADO_COLOR[v])
            elif j in (15, 16):
                c.number_format = "#,##0.00"
        fila += 1
    if fila > 7:
        t = Table(displayName="Tabla1", ref=f"A6:{ult}{fila - 1}")
        t.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=False)
        ws.add_table(t)
    for col, w in zip("ABCDEFGHIJKLMNOP", (16.2, 58, 19, 12.5, 16.2, 13.3, 17.2, 21.7, 18.2, 15.3, 16.2, 12.7, 16, 30.5, 13.5, 20.8)):
        ws.column_dimensions[col].width = w
    ws.row_dimensions[6].height = 40
    ws.freeze_panes = "A7"

    # --- hoja 2: capacidad por almacén
    wc = wb.create_sheet("CAPACIDAD X ALMACEN")
    wc.merge_cells("A1:K2")
    wc["A1"] = " CAPACIDAD - " + ("ALMACENES EXTERNOS" if d["alcance"] == "EXTERNOS" else "ALMACENES")
    wc["A1"].font, wc["A1"].fill, wc["A1"].alignment = Font(bold=True, size=20, color="FFFFFFFF"), fill(_AZUL), centro
    cabc = ["STATUS", "CÓDIGO", "NOMBRE ALMACÉN", "CAPACIDAD\nINSTALADA (Ton)", "STOCK\nACTUAL (Ton)", "DISPONIBLE\n(Ton)",
            "% OCUPACIÓN", "ESTADO", "OBSERVACIONES"]
    for j, t in enumerate(cabc, start=1):
        c = wc.cell(row=4, column=j, value=t)
        c.font, c.fill, c.alignment, c.border = Font(bold=True, size=10, color="FFFFFFFF"), fill(_AZUL), centro, borde
    wc.row_dimensions[4].height = 32
    est_fill = {"OPTIMO": "FFD5F5E3", "ALERTA": "FFFCF3CF", "CRITICO": "FFFAE5D3", "SOBRECARGA": "FFFADBD8", "VARIABLE": "FFFFFFFF"}
    i = 5
    for x in cap["filas"]:
        vals = [x["tipo"] or "", x["w"].code, x["w"].nombre, x["capacidad"], x["stock"],
                x["disponible"] if x["disponible"] is not None else "N/A",
                x["ocupacion"] if x["ocupacion"] is not None else "LIBRE", _CAP_TXT[x["estado"]], x["observacion"]]
        for j, v in enumerate(vals, start=1):
            c = wc.cell(row=i, column=j, value=v)
            c.font, c.border = Font(size=10), borde
            if j == 4:
                c.number_format = "#,##0"
            elif j in (5, 6):
                c.number_format = "#,##0.00"
            elif j == 7:
                c.number_format = "0.0%"
            elif j == 8:
                c.fill = fill(est_fill[x["estado"]])
        i += 1
    for j, v in ((3, "TOTAL GENERAL"), (4, cap["capacidad"]), (5, cap["stock"]),
                 (6, cap["disponible"] if cap["disponible"] is not None else "N/A"),
                 (7, cap["ocupacion"] if cap["ocupacion"] is not None else 0)):
        c = wc.cell(row=i, column=j, value=v)
        c.font, c.border = Font(bold=True, size=10), borde
        c.number_format = {4: "#,##0", 5: "#,##0.00", 6: "#,##0.00", 7: "0.0%"}.get(j, "General")
    k = i + 2
    wc.merge_cells(start_row=k, start_column=1, end_row=k, end_column=9)
    wc.cell(row=k, column=1, value="📊 INDICADORES CLAVE DE GESTIÓN").font = Font(size=12, color="FFFFFFFF")
    wc.cell(row=k, column=1).fill = fill(_AZUL)
    ind = (("OCUPACIÓN GLOBAL", cap["ocupacion"] or 0, "0.0%"), ("ALMACENES\nSOBRECARGA", cap["sobrecarga"], "0"),
           ("ESPACIO\nDISPONIBLE", ("DÉFICIT" if (cap["disponible"] or 0) < 0 else cap["disponible"]) if cap["disponible"] is not None else "—", "#,##0.00"),
           ("STOCK\nTOTAL", cap["stock"], "#,##0.00"))
    for n, (tit, val, fmt) in enumerate(ind):
        a = wc.cell(row=k + 1, column=1 + 2 * n, value=tit)
        b = wc.cell(row=k + 1, column=2 + 2 * n, value=val)
        a.font, a.fill, a.alignment = Font(bold=True, size=8), fill("FFFAE5D3"), centro
        b.font, b.alignment, b.number_format = Font(bold=True, size=18, color="FFD35400"), centro, fmt
        wc.merge_cells(start_row=k + 1, start_column=1 + 2 * n, end_row=k + 2, end_column=1 + 2 * n)
        wc.merge_cells(start_row=k + 1, start_column=2 + 2 * n, end_row=k + 2, end_column=2 + 2 * n)
    k2 = k + 4
    wc.cell(row=k2, column=1, value="LEYENDA DE ESTADOS:").font = Font(bold=True, size=9, color=_CAFE)
    for n, (t, rango, color) in enumerate((("🟢 ÓPTIMO", "< 70%", "FFD5F5E3"), ("🟡 ALERTA", "70-90%", "FFFCF3CF"),
                                           ("🟠 CRÍTICO", "90-100%", "FFFAE5D3"), ("🔴 SOBRECARGA", "> 100%", "FFFADBD8"))):
        a = wc.cell(row=k2, column=2 + 2 * n, value=t)
        a.fill, a.font = fill(color), Font(size=9)
        wc.cell(row=k2, column=3 + 2 * n, value=rango).font = Font(size=9)
    # distribución del stock por almacén (columnas O-Q, como el modelo) y su gráfico
    wc.merge_cells("O1:Q1")
    wc["O1"] = "📊 ANÁLISIS DISTRIBUCIÓN"
    wc["O1"].font, wc["O1"].fill, wc["O1"].alignment = Font(bold=True, size=11, color="FFFFFFFF"), fill(_CAFE), centro
    wc["O3"] = "Distribución de Stock por Almacén"
    wc["O3"].font = Font(bold=True, size=10, color=_CAFE)
    for j, t in enumerate(("Almacén", "Stock (Ton)", "% del Total"), start=15):
        c = wc.cell(row=4, column=j, value=t)
        c.font, c.fill, c.alignment = Font(bold=True, size=11, color="FFFFFFFF"), fill(_CAFE), centro
    r0 = 5
    for n, x in enumerate(cap["filas"]):
        wc.cell(row=r0 + n, column=15, value=x["w"].nombre)
        wc.cell(row=r0 + n, column=16, value=x["stock"]).number_format = "#,##0.00"
        wc.cell(row=r0 + n, column=17, value=x["participacion"]).number_format = "0.0%"
    if cap["filas"] and cap["stock"]:
        pie = PieChart()
        pie.title = "Distribución de Stock por Almacén"
        pie.add_data(Reference(wc, min_col=16, min_row=4, max_row=4 + len(cap["filas"])), titles_from_data=True)
        pie.set_categories(Reference(wc, min_col=15, min_row=5, max_row=4 + len(cap["filas"])))
        pie.height, pie.width = 9, 12
        wc.add_chart(pie, "O14")
    rr = max(r0 + len(cap["filas"]) + 18, 32)
    wc.merge_cells(start_row=rr, start_column=15, end_row=rr, end_column=17)
    wc.cell(row=rr, column=15, value="📋 RESUMEN DE DISTRIBUCIÓN").font = Font(bold=True, size=10, color=_CAFE)
    wc.cell(row=rr, column=15).fill = fill("FFFDF2E9")
    for n, x in enumerate(cap["ranking"]):
        wc.cell(row=rr + 1 + n, column=15, value=["🥇 Mayor Stock:", "🥈 Segundo:", "🥉 Tercero:"][n]).font = Font(size=9, color="FF7F8C8D")
        wc.cell(row=rr + 1 + n, column=16, value=x["w"].nombre)
        wc.cell(row=rr + 1 + n, column=17, value=x["participacion"]).number_format = "0.0%"
    for col, w in zip("ABCDEFGHI", (19.2, 13.3, 26.7, 17.2, 14, 16.2, 15.3, 18.2, 34.3)):
        wc.column_dimensions[col].width = w
    for col, w in zip("OPQ", (21, 14.3, 12.5)):
        wc.column_dimensions[col].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def lotes_antiguos(hoy=None, meses=None):
    """V170: lotes con existencias y más de N meses desde su producción (parámetro «lotes_antiguos_meses», 6): ya no
    salen para la mayoría de clientes; Inventarios decide qué hacer con ellos."""
    from .customer_conditions import add_months
    hoy = hoy or date.today()
    meses = int(meses or param("lotes_antiguos_meses", 6) or 6)
    habilitados = {w.code for w in db().execute(select(Warehouse).where(Warehouse.habilitado.is_(True))).scalars()}
    out = []
    for lot in db().execute(select(StockLot).where(StockLot.cantidad > 0, StockLot.fecha_fab.isnot(None),
                                                   StockLot.estado != "AGOTADO")).scalars():
        if lot.warehouse_code not in habilitados or es_cero(lot):
            continue
        if hoy > add_months(lot.fecha_fab, meses):
            out.append(lot)
    return sorted(out, key=lambda l: (l.fecha_fab, l.product_code))


def avisar_lotes_antiguos(hoy=None):
    """V170: aviso diario a Inventarios (Supervisores de Almacén, Líder Operativo, Coordinador de Logística)."""
    from . import alerts
    hoy = hoy or date.today()
    xs = lotes_antiguos(hoy)
    if not xs:
        return 0
    meses = int(param("lotes_antiguos_meses", 6) or 6)
    det = "; ".join(f"{l.product_code} lote {l.lote} ({l.warehouse_code}) FP {l.fecha_fab:%d/%m/%Y}" for l in xs[:30])
    alerts.emit("LOTES_FUERA_DE_PLAZO", f"{len(xs)} lote(s) con más de {meses} meses desde su producción",
                f"Ya no salen para la mayoría de clientes: decidan qué hacer (promoción, reproceso, cliente que lo acepte…). "
                f"{det}{' …' if len(xs) > 30 else ''}. Ver Semáforo de inventarios.", "StockLot", "",
                dedup_key=f"LOTES_ANTIGUOS:{hoy.isoformat()}")
    return len(xs)
