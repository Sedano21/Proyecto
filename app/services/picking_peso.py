"""V264 (19-dic-2026): picking POR PESO del almacén de materia prima y granel (1524 / EXT-002).

«Para el picking de 1524 (EXT-002) el picking es distinto: solo se maneja GR y MP, solo se les asignan OV con eso y
se maneja por peso: manual pero con una calculadora integrada: multiplican la altura por el peso de un saco y con eso
calculan el total, porque lo tienen así enfilado. Les debe permitir elegir qué lote es (lo jala el sistema de SAP,
porque eso lo declaran en SAP desde Importaciones) y debe calcular automáticamente la cantidad de sacos. Deja tal como
está el picking de ALM-001: no combines la lógica.»

Solo se usa cuando el almacén de la tarea es de materia prima e insumos (Warehouse.uso == "MP_INSUMOS"). Por dentro
registra con las mismas piezas del picking manual (picking_cliente.registrar y, si eligen otro lote de SAP,
picking.tomar_lote + picking.record), así la reserva, el stock, la validación del líder y la pre-guía siguen igual.

Calculadora: sacos = sacos por cama × camas de alto + sacos sueltos; kg = sacos × peso de un saco."""
import math

from sqlalchemy import select

from ..db import db
from ..models import StockLot, Warehouse
from . import lotes
from . import picking as pk
from . import picking_cliente as pc
from .core import BusinessError, audit, param


def es_almacen_peso(code):
    w = db().get(Warehouse, (code or "").strip()) if code else None
    return w is not None and w.uso == "MP_INSUMOS"


def peso_saco(product):
    """Peso de un saco: kilos por bulto del maestro (o el peso de la unidad). V288: «los sacos no siempre son de 50 kg»:
    si el maestro no lo tiene, no se asume nada (None) y el auxiliar lo escribe."""
    if product is not None:
        for v in (product.unidades_por_bulto, product.peso_kg):
            if v and v > 1:
                return float(v)
    return None


def _unidad(product):
    from .orders import unit_for
    return unit_for(product) if product is not None else "KG"


def productos(ts):
    """Por producto: lo pedido, lo picado, lo que falta (en kg y en sacos), los lotes de SAP con stock en el almacén
    (primero los recomendados) y lo ya registrado."""
    from .picking_cliente import consolidado, sin_lote
    out = {}
    almacen = ts[0].warehouse_code if ts else ""
    for f in consolidado(ts):
        p = out.setdefault(f["producto"], {"producto": f["producto"], "descripcion": f["descripcion"], "product": f["product"],
                                           "total": 0.0, "hecho": 0.0, "recomendados": [], "quien": {}})
        p["total"] += f["total"]
        p["hecho"] += f["hecho"]
        if f["pendiente"] > 1e-9:
            p["recomendados"].append(f["lote"])
            if not f.get("por_liquidar"):
                p["reservado_pend"] = p.get("reservado_pend", 0.0) + f["pendiente"]
        for k, v in (f.get("quien") or {}).items():
            p["quien"][k] = p["quien"].get(k, 0) + v
    for f in sin_lote(ts):
        p = out.setdefault(f["producto"], {"producto": f["producto"], "descripcion": f["descripcion"], "product": None,
                                           "total": 0.0, "hecho": 0.0, "recomendados": [], "quien": {}})
        p["total"] += f["falta"]
        if p["product"] is None and f["pares"]:
            p["product"] = f["pares"][0][1].product
    for p in out.values():
        p["falta"] = round(max(p["total"] - p["hecho"], 0), 3)
        p["unidad"] = _unidad(p["product"])
        p["peso_saco"] = peso_saco(p["product"])
        p["sacos_falta"] = (math.ceil(p["falta"] / p["peso_saco"] - 1e-9) if p["peso_saco"] else None) \
            if p["unidad"] == "KG" and p["falta"] else (math.ceil(p["falta"]) if p["falta"] else 0)
        p["lotes"] = lotes_sap(p["producto"], almacen, ts, p["recomendados"])
        # V372: lo que hay en SAP para picar (lo ya reservado para estas OV + lo libre del almacén)
        p["sap_disp"] = round(p.get("reservado_pend", 0.0) + sum(x["libre"] for x in p["lotes"]), 3)
    return sorted(out.values(), key=lambda p: (p["falta"] <= 1e-9, p["producto"]))


def lotes_sap(producto, almacen, ts, recomendados=()):
    """Los lotes del producto con stock en el almacén que vienen de SAP (no los anotados por liquidar)."""
    out = []
    for lot in db().execute(select(StockLot).where(StockLot.product_code == producto, StockLot.warehouse_code == almacen,
                                                   StockLot.cantidad > 0)).scalars():
        if lot.estado == "POR_LIQUIDAR":
            continue
        libre = pk.tomable(lot, ts[0].order) if ts else lot.cantidad
        out.append({"lot": lot, "recomendado": any(lotes.misma(lot.lote, r) for r in recomendados), "libre": round(max(libre, 0), 3)})
    return sorted(out, key=lambda x: (not x["recomendado"], x["lot"].fecha_venc or __import__("datetime").date.max,
                                      x["lot"].lote))


CON_CALCULADORA = ("MP", "GR")


def con_calculadora(producto):
    """V371: «en la opción manual la calculadora solo es para MP y GR»: lo demás (p. ej. AB, sin lotes) solo cantidad."""
    return (producto or "").upper().startswith(CON_CALCULADORA)


def registrar_cantidad(user, ts, producto, cantidad):
    """V371: «cuando pican productos AB solo poner la cantidad de picking porque no tienen lotes»: sin lote ni
    calculadora. El lote lo pone el sistema: primero el reservado de cada OV; si falta, el de SAP en el almacén que vence
    primero (o el único, p. ej. «SIN LOTE"); sin fechas obligatorias."""
    ts = pc._mias(user, ts)
    if not ts:
        raise BusinessError("No hay OV en este picking.")
    if con_calculadora(producto):
        raise BusinessError("MP y GR se pican con la calculadora y el lote.")
    try:
        q = float(cantidad or 0)
    except (TypeError, ValueError):
        q = 0
    if q <= 0:
        raise BusinessError("Escriba cuánto picó.")
    prod0 = next((p for p in productos(ts) if p["producto"] == producto), None)
    if prod0 is not None and q > prod0["sap_disp"] + 1e-9:  # V372
        raise BusinessError(f"En SAP solo hay {prod0['sap_disp']:g} de {producto} en {ts[0].warehouse_code}. Guarda "
                            f"{prod0['sap_disp']:g} aquí y lo demás anótalo en «¿No hay stock en SAP en tu almacén?».")
    hecho = 0.0
    for f in pc.consolidado(ts):
        if q - hecho <= 1e-9:
            break
        if f["producto"] != producto or f.get("por_liquidar") or f["pendiente"] <= 1e-9:
            continue
        y = min(f["pendiente"], q - hecho)
        pc.registrar(user, ts, producto, f["lote"], y, None, None, None)
        db().flush()
        hecho += y
    resto = q - hecho
    if resto <= 1e-9:
        return hecho
    prod = next((p for p in productos(ts) if p["producto"] == producto), None)
    if prod is None:
        raise BusinessError(f"{producto} no está en este picking.")
    lts = lotes_sap(producto, ts[0].warehouse_code, ts)
    if not lts:
        if hecho:
            return hecho
        raise BusinessError(f"No hay stock de {producto} en {ts[0].warehouse_code} en SAP.")
    pares, resto = _pares(user, ts, producto, prod, resto, lts[0]["lot"].lote)
    for t, lid, x in pares:
        for xl in lts:
            if resto <= 1e-9 or x <= 1e-9:
                break
            lot = xl["lot"]
            line = next(l for l in t.order.lines if l.id == lid)
            y = min(resto, x, max(_libre_para(line, lot), 0.0))
            if y <= 1e-9:
                continue
            pk.tomar_lote(t, user, line, lot.lote, y)
            pk.record(t, user, lid, y, lot.lote, fecha_produccion=lot.fecha_fab, fecha_venc=lot.fecha_venc,
                      comentario="Solo cantidad (sin lote)")
            db().flush()
            hecho, resto, x = hecho + y, resto - y, x - y
    if resto > 1e-9:
        raise BusinessError(f"Se guardó {hecho:g}; no hay más stock libre de {producto} en {ts[0].warehouse_code} "
                            f"para {resto:g}.")
    return hecho


def _libre_para(line, lot):
    """Lo que la línea puede tomar del lote: lo libre en SAP más lo que ya tiene reservado ahí y aún no picó (V316;
    V382: una sola fórmula para el picking por peso y el de solo cantidad)."""
    from .stock import free_qty
    db().refresh(lot)
    return free_qty(lot) + sum((r.cantidad or 0) - pk._picado_en(line, lot) for r in line.reservations
                               if r.estado == "ACTIVA" and r.lot_id == lot.id)


def calcular(peso, por_cama, camas, sueltos=0, paletas=1):
    """sacos = sacos por cama × camas × paletas iguales (V313) + sueltos; kg = sacos × peso de un saco."""
    try:
        peso, por_cama, camas, sueltos = (float(peso or 0), float(por_cama or 0), float(camas or 0), float(sueltos or 0))
        paletas = max(float(paletas or 1), 1.0)
    except (TypeError, ValueError):
        raise BusinessError("Escriba solo números en la calculadora.")
    if min(peso, por_cama, camas, sueltos) < 0:
        raise BusinessError("Los números de la calculadora no pueden ser negativos.")
    sacos = por_cama * camas * paletas + sueltos
    return {"sacos": sacos, "kg": round(sacos * peso, 3)}


def registrar(user, ts, producto, lot_id, kg, sacos=None, fp=None, fv=None, lote_txt=None):
    """Guarda lo picado por peso: con el lote elegido de SAP. Si es el recomendado, como el registro manual; si es otro
    lote de SAP, la OV toma ese lote (como al escanear) y se registra repartido entre las OV."""
    ts = pc._mias(user, ts)
    if not ts:
        raise BusinessError("No hay OV en este picking.")
    if not es_almacen_peso(ts[0].warehouse_code):
        raise BusinessError("El picking por peso es solo para el almacén de materia prima y granel.")
    try:
        kg = float(kg or 0)
    except (TypeError, ValueError):
        kg = 0
    if kg <= 0:
        raise BusinessError("Escriba cuántos kilos picó (use la calculadora).")
    escrito = None
    if lot_id == "otro":
        # V291: «si no aparece el lote debe haber opción de otro lote o digitar lote, y el lote que digite debe guardarse
        # a pesar que no esté en EXT-002; ya en la pre-guía sí o sí debe estar registrado en SAP»
        from . import lote_por_liquidar as lpl
        escrito = (lote_txt or "").strip().upper()
        if not escrito:
            raise BusinessError("Escribe el número de lote como dice el sticker.")
        lot = lpl.en_sistema(producto, ts[0].warehouse_code, escrito)
        # sí está en este almacén: se usa ese lote de SAP, SALVO que el sticker diga otras fechas (V316: «el lote está
        # en SAP pero con otra fecha: no liquidaron ayer»): se anota como otra parte del lote con esas fechas
        if lot is not None and not (fp and fv and (fp != lot.fecha_fab or fv != lot.fecha_venc)):
            escrito = None
    else:
        lot = db().get(StockLot, int(lot_id)) if str(lot_id or "").isdigit() else None
    if escrito:
        return _anotar_escrito(user, ts, producto, escrito, kg, sacos, fp, fv)
    if lot is None or lot.product_code != producto or lot.warehouse_code != ts[0].warehouse_code:
        raise BusinessError("Elija el lote que picó (de la lista).")
    # V288: «hay lotes que no traen FV ni FP»: se escriben las del sticker (quedan en lo picado; el lote de SAP no se toca)
    fp = lot.fecha_fab or fp
    fv = lot.fecha_venc or fv
    if fv is None:
        raise BusinessError(f"El lote {lot.lote} no tiene fecha de vencimiento en SAP: escriba la F.V. del sticker.")
    if fp and fv <= fp:
        raise BusinessError("La fecha de vencimiento debe ser posterior a la de producción: revise el sticker.")
    prod, q, b = _cantidades(ts, producto, kg, sacos)
    filas = [f for f in pc.consolidado(ts) if f["producto"] == producto and lotes.misma(f["lote"], lot.lote)
             and not f.get("por_liquidar")]
    hecho = 0.0
    if filas and filas[0]["pendiente"] > 1e-9:
        pend = filas[0]["pendiente"]
        if q <= pend + 1e-9:
            return pc.registrar(user, ts, producto, lot.lote, q, b, fp, fv)
        # V315: «se pickeó 23600 pero solo faltan 1378.2 de MP-038 lote 260343MU»: lo recomendado de ese lote se
        # registra y el RESTO se toma del mismo lote (si tiene stock libre en SAP), como al elegir otro lote
        b1 = round(b * pend / q, 2) if b else None
        pc.registrar(user, ts, producto, lot.lote, pend, b1, fp, fv)
        db().flush()
        hecho, q, b = pend, q - pend, (round(b - b1, 2) if b else b)
    # otro lote de SAP (no el recomendado): lo que falta del producto, por OV y línea
    pares, q = _pares(user, ts, producto, prod, q, lot.lote)
    resto, total = q, q
    from . import lote_por_liquidar as lpl
    for t, lid, x in pares:
        if resto <= 1e-9:
            break
        y = min(resto, x)
        line = next(l for l in t.order.lines if l.id == lid)
        # V316: lo que el lote tiene libre en SAP se toma del lote; lo que se pesó por encima (SAP aún no lo tiene:
        # liquidación pendiente) queda anotado «falta regularizar en SAP» (la pre-guía espera), sin error
        libre = _libre_para(line, lot)
        y_sap = max(min(y, libre), 0.0)
        if y_sap > 1e-9:
            pk.tomar_lote(t, user, line, lot.lote, y_sap)
            pk.record(t, user, lid, y_sap, lot.lote, fecha_produccion=fp, fecha_venc=fv,
                      bultos=round(b * y_sap / total, 2) if b else None, comentario="Por peso (calculadora)")
        if y - y_sap > 1e-9:
            db().flush()
            lpl.anotar(t, user, line, lot.lote, fp or lot.fecha_fab, fv or lot.fecha_venc, round(y - y_sap, 6),
                       "Picking por peso: pesado por encima del stock de SAP del lote",
                       bultos=round(b * (y - y_sap) / total, 2) if b else None)
        resto -= y
    return hecho + q


def _cantidades(ts, producto, kg, sacos):
    prod = next((p for p in productos(ts) if p["producto"] == producto), None)
    if prod is None:
        raise BusinessError(f"{producto} no está en este picking.")
    q = kg if prod["unidad"] == "KG" else float(sacos or 0)
    if q <= 0:
        raise BusinessError("Escriba cuántas unidades picó.")
    b = float(sacos) if sacos not in (None, "") else (round(kg / prod["peso_saco"], 2) if prod["peso_saco"] else None)
    if not b:
        raise BusinessError("Use la calculadora: indique el peso de un saco y cuántos sacos picó.")
    return prod, q, b


def _anotar_escrito(user, ts, producto, lote, kg, sacos, fp, fv):
    """V291: lote escrito a mano (no está en SAP en este almacén): se guarda como «Por liquidar» (igual que el lote del
    sticker del picking manual), cuenta como picado y la pre-guía espera que SAP lo tenga (lote_por_liquidar.bloquea_guia)."""
    from . import lote_por_liquidar as lpl
    if fv is None or fp is None:
        raise BusinessError(f"El lote {lote} no está en SAP: escribe la F.P. y la F.V. como dice el sticker.")
    prod, q, b = _cantidades(ts, producto, kg, sacos)
    pares, q = _pares(user, ts, producto, prod, q, lote)
    resto, total = q, q
    for t, lid, x in pares:
        if resto <= 1e-9:
            break
        y = min(resto, x)
        line = next(l for l in t.order.lines if l.id == lid)
        lpl.anotar(t, user, line, lote, fp, fv, y, "Picking por peso (calculadora): lote escrito a mano",
                   bultos=round(b * y / total, 2) if b else None)
        resto -= y
    return q


def _pares(user, ts, producto, prod, q, lote):
    """Lo que falta del producto, por OV y línea; ajusta lo pesado de más dentro de la tolerancia."""
    pares = []
    for f in pc.consolidado(ts):
        if f["producto"] != producto:
            continue
        for d in f["detalle"]:
            falta = max(d["cantidad"] - d["hecho"], 0)
            if falta > 1e-9:
                pares.append([d["tarea"], d["line_id"], falta])
    for f in pc.sin_lote(ts):
        if f["producto"] == producto:
            pares += [[t, l.id, x] for t, l, x in f["pares"]]
    juntos = {}
    for t, lid, x in pares:
        juntos.setdefault((t.id, lid), [t, lid, 0.0])[2] += x
    pares = list(juntos.values())
    falta = sum(x for _, _, x in pares)
    if falta <= 1e-9:
        raise BusinessError(f"Ya se picó todo lo pedido de {producto}.")
    if q > falta + 1e-9:
        tol = float(param("picking_tolerancia_kg_pct", 2) or 0) / 100.0
        if prod["unidad"] == "KG" and q <= falta * (1 + tol) + 1e-9:
            audit(user, "PICKING_PESO_REAL", "SalesOrder", ",".join(sorted({t.order.numero for t, _, _ in pares})),
                  {"producto": producto, "lote": lote, "pedido": falta, "real": q, "extra": round(q - falta, 3)})
            q = falta
        else:
            raise BusinessError(f"Picó {q:g} pero solo faltan {falta:g} de {producto}. Registre {falta:g}; lo que sobra "
                                "se devuelve a su ubicación.")
    return pares, q
