"""V130 (04-dic-2026): semáforo de inventario por lote, según el modelo que pidió Gerencia («SEMÁFORO DE PRODUCTOS -
ALMACENES EXTERNOS» y «CAPACIDAD X ALMACÉN»). Dos semáforos y la capacidad de los almacenes:

1. **Por stock (tiempo en almacén)**: meses desde el ingreso del lote al almacén (fecha de admisión de SAP; 30 días por
   mes). Verde: menos de 3 meses («semaforo_stock_meses» [3, 6]); ámbar: de 3 a 6; rojo: 6 o más, o vencido.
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


def nivel_stock(lot, hoy, um):
    if lot.fecha_venc and lot.fecha_venc < hoy:
        return "ROJO"
    if not lot.fecha_admision:
        return "SIN_DATO"
    meses = (hoy - lot.fecha_admision).days / 30
    return "VERDE" if meses < um[0] else ("AMBAR" if meses < um[1] else "ROJO")


def nivel_venc(lot, hoy, uv):
    if not lot.fecha_venc:
        return "SIN_DATO"
    dias = (lot.fecha_venc - hoy).days
    return "ROJO" if dias <= uv[0] else ("AMBAR" if dias <= uv[1] else "VERDE")


def lotes(modelo="stock", alcance="EXTERNOS", q="", nivel="", hoy=None, con_costo=False):
    """Filas por lote con su semáforo (modelo «stock» o «vencimiento») y el resumen (cuántos y kilos por nivel)."""
    from .orders import kg_unidad
    hoy = hoy or date.today()
    um, uv = _umbrales()
    codigos = {w.code for w in _almacenes(alcance)}
    costos = _costos() if con_costo else {}
    qq = (q or "").strip().upper()
    filas = []
    for lot in db().execute(select(StockLot).where(StockLot.cantidad > 0, StockLot.estado != "AGOTADO")
                            .order_by(StockLot.product_code, StockLot.lote)).scalars():
        if lot.warehouse_code not in codigos:
            continue
        p = lot.product
        if qq and qq not in f"{lot.product_code} {p.descripcion if p else ''} {lot.lote}".upper():
            continue
        kg = round((lot.cantidad or 0) * kg_unidad(p), 2)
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
             "dias_venc": dias_venc, "nivel": nv}
        if con_costo:
            c = costos.get(lot.product_code)
            unit = None
            if c is not None:
                unit = c.costo * (kg_unidad(p) if (c.unidad or "").upper() == "KG" and not (p and (p.um or "").upper().startswith("K")) else 1)
            f["costo"] = round(unit, 4) if unit is not None else None
            f["valorizado"] = round(unit * (lot.cantidad or 0), 2) if unit is not None else None
        filas.append(f)
    filas.sort(key=lambda f: (ORDEN[f["nivel"]], -(f["dias_almacen"] or 0) if modelo == "stock" else (f["dias_venc"] if f["dias_venc"] is not None else 10 ** 6)))
    resumen = {k: {"n": 0, "kg": 0.0} for k in ORDEN}
    for f in filas:
        resumen[f["nivel"]]["n"] += 1
        resumen[f["nivel"]]["kg"] += f["kg"]
    return {"filas": filas, "resumen": resumen, "total": len(filas), "kg": round(sum(f["kg"] for f in filas), 2),
            "valorizado": round(sum(f.get("valorizado") or 0 for f in filas), 2) if con_costo else None,
            "umbrales_stock": um, "umbrales_venc": uv, "modelo": modelo, "alcance": alcance}


def estado_capacidad(ocupacion):
    if ocupacion is None:
        return "VARIABLE"
    return "SOBRECARGA" if ocupacion > 1 else ("CRITICO" if ocupacion > 0.9 else ("ALERTA" if ocupacion >= 0.7 else "OPTIMO"))


def capacidad(alcance="EXTERNOS"):
    """Capacidad instalada, stock actual, disponible y % de ocupación por almacén (en toneladas), y cómo se reparte el
    stock entre los almacenes."""
    from .orders import kg_unidad
    conf = dict(param("almacen_capacidad_ton", {}) or {})
    ws = _almacenes(alcance)
    kg = {w.code: 0.0 for w in ws}
    for lot in db().execute(select(StockLot).where(StockLot.cantidad > 0, StockLot.estado != "AGOTADO")).scalars():
        if lot.warehouse_code in kg:
            kg[lot.warehouse_code] += (lot.cantidad or 0) * kg_unidad(lot.product)
    total_t = sum(kg.values()) / 1000
    filas = []
    for w in ws:
        c = conf.get(w.code) or {}
        cap = float(c.get("capacidad") or 0)
        stock_t = round(kg[w.code] / 1000, 3)
        ocup = (stock_t / cap) if cap > 0 else None
        filas.append({"w": w, "tipo": c.get("tipo") or "", "capacidad": cap, "stock": stock_t,
                      "disponible": round(cap - stock_t, 3) if cap > 0 else None, "ocupacion": ocup,
                      "estado": estado_capacidad(ocup), "observacion": c.get("observacion") or "",
                      "participacion": (stock_t / total_t) if total_t else 0})
    cap_total = sum(f["capacidad"] for f in filas if f["capacidad"] > 0)
    stock_con_cap = sum(f["stock"] for f in filas if f["capacidad"] > 0)
    ranking = sorted([f for f in filas if f["stock"] > 0], key=lambda f: -f["stock"])[:3]
    return {"filas": filas, "capacidad": cap_total, "stock": round(total_t, 3),
            "disponible": round(cap_total - stock_con_cap, 3) if cap_total else None,
            "ocupacion": (stock_con_cap / cap_total) if cap_total else None,
            "sobrecarga": sum(1 for f in filas if f["estado"] == "SOBRECARGA"), "ranking": ranking}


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
