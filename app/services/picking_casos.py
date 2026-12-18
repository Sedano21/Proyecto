"""V229 (17-dic-2026): más casuísticas del picking con el inventario sin sincerar (se pica con normalidad y todo queda
registrado, como el historial).

- Caso 10 · «No hay este lote en físico»: SAP tiene stock del lote, pero en el almacén no está. Cada aviso queda
  registrado y llega a Inventarios. Como no siempre es cierto lo que se reporta, el lote deja de recomendarse recién a la
  3.ª vez (parámetro «picking_no_hay_veces»), en pickings distintos y mientras SAP tenga la misma cantidad. Vuelve solo si
  SAP trae más stock de ese lote (se olvidaron de registrarlo) o cuando Inventarios lo cuenta (conteo físico).
- Caso 6 · Sobrante: se picó más de lo pedido. Se registra el sobrante y queda la tarea de devolverlo a su ubicación.
- Caso 7 · Otra ubicación: el lote estaba en otro lugar que el del sistema: se registra y se actualiza.
- Caso 8 · Granel con peso real distinto: se registra el peso real; dentro de la tolerancia se acepta, si la pasa lo
  decide el líder (queda en la validación)."""
from sqlalchemy import select

from ..db import db
from ..models import AuditLog, StockLot, now
from . import alerts
from . import lotes as _lotes
from .core import BusinessError, audit, param

MARCA_SIN_FISICO = "SIN_FISICO"


def _lote(t, producto, lote):
    return next((x for x in db().execute(select(StockLot).where(StockLot.product_code == producto,
                                                                StockLot.warehouse_code == t.warehouse_code)).scalars()
                 if _lotes.misma(x.lote, lote) and x.estado != "POR_LIQUIDAR"), None)


# ------------------------------------------------------------------ caso 10: no hay en físico
def reportes_sin_fisico(lot):
    """Avisos «no hay en físico» del lote con la cantidad de SAP actual (si SAP cambió la cantidad, se empieza de cero)."""
    out = []
    for a in db().execute(select(AuditLog).where(AuditLog.accion == "PICKING_LOTE_SIN_FISICO",
                                                 AuditLog.entidad == "StockLot",
                                                 AuditLog.entidad_id == str(lot.id))).scalars():
        d = a.detalle or {}
        if abs(float(d.get("cantidad_sap") or 0) - float(lot.cantidad or 0)) < 1e-9 and not d.get("reiniciado"):
            out.append(d)
    return out


def no_hay(user, t, producto, lote, nota=""):
    lot = _lote(t, producto, lote)
    if lot is None:
        raise BusinessError(f"El lote {lote} de {producto} no está en {t.warehouse_code}.")
    previos = reportes_sin_fisico(lot)
    tareas = {d.get("tarea") for d in previos}
    audit(user, "PICKING_LOTE_SIN_FISICO", "StockLot", lot.id,
          {"tarea": t.id, "ov": t.order.numero, "lote": lot.lote, "producto": producto, "cantidad_sap": lot.cantidad,
           "nota": (nota or "").strip()[:200]})
    tareas.add(t.id)
    veces = len(tareas)
    limite = int(param("picking_no_hay_veces", 3) or 3)
    bloqueado = False
    if veces >= limite and lot.verificado:
        lot.verificado = False  # deja de recomendarse hasta que Inventarios lo cuente o SAP traiga más
        lot.motivo_estado = (f"{MARCA_SIN_FISICO}: el picking reportó {veces} veces que no hay en físico "
                             f"(SAP {lot.cantidad:g}). Contar.")[:500]
        bloqueado = True
    alerts.emit("PICKING_LOTE_SIN_FISICO",
                f"{'Dejó de recomendarse' if bloqueado else 'Revisar'}: lote {lot.lote} de {producto} sin stock en físico "
                f"({veces} de {limite} avisos)",
                f"{user.nombre} reportó en el picking de la OV {t.order.numero} que el lote {lot.lote} de {producto} no está "
                f"en físico en {t.warehouse_code}, aunque SAP tiene {lot.cantidad:g}."
                + (f" Nota: {nota.strip()}." if (nota or "").strip() else "")
                + (" Al ser el aviso número " + str(veces) + ", el lote dejó de recomendarse hasta que se cuente o SAP "
                   "traiga más stock." if bloqueado else " Si se repite en otros pickings, dejará de recomendarse."),
                "StockLot", lot.id, creado_por=user, dedup_key=f"SINFIS:{lot.id}:{veces}")
    return {"veces": veces, "limite": limite, "bloqueado": bloqueado, "lote": lot.lote}


def revisar_rellenados():
    """Tras la carga de stock de SAP: el lote que dejó de recomendarse por «no hay en físico» vuelve si SAP trae otra
    cantidad (se registró lo que faltaba)."""
    n = 0
    for lot in db().execute(select(StockLot).where(StockLot.verificado.is_(False),
                                                   StockLot.motivo_estado.like(f"{MARCA_SIN_FISICO}:%"))).scalars():
        import re
        m = re.search(r"\(SAP ([\d.]+)\)", lot.motivo_estado or "")
        if m and abs(float(m.group(1)) - float(lot.cantidad or 0)) > 1e-9:
            lot.verificado = True
            lot.motivo_estado = ""
            alerts.close_by_system(f"SINFIS:{lot.id}", "SAP trajo otra cantidad del lote")
            n += 1
    return n


# ------------------------------------------------------------------ caso 6: sobrante
def sobrante(user, t, producto, lote, cantidad, nota=""):
    q = float(cantidad or 0)
    if q <= 0:
        raise BusinessError("Indique cuánto sobró.")
    lot = _lote(t, producto, lote)
    detalle = {"tarea": t.id, "ov": t.order.numero, "producto": producto, "lote": (lote or "").upper(), "cantidad": q,
               "ubicacion": (lot.ubicacion if lot is not None else "") or "", "nota": (nota or "").strip()[:200],
               "ts": now().isoformat(timespec="minutes"), "user": user.nombre}
    audit(user, "PICKING_SOBRANTE", "PickingTask", t.id, detalle)
    t.observacion = ((t.observacion + "\n") if t.observacion else "") + \
        f"{user.nombre}: sobrante {q:g} de {producto} lote {detalle['lote']}: devolver a su ubicación."
    alerts.emit("PICKING_SOBRANTE", f"Devolver a su ubicación: {q:g} de {producto} lote {detalle['lote']}",
                f"En el picking de la OV {t.order.numero} sobraron {q:g} de {producto} (lote {detalle['lote']})"
                + (f", ubicación {detalle['ubicacion']}" if detalle["ubicacion"] else "")
                + ". Devuélvalos a su ubicación y cierre esta tarea." + (f" Nota: {detalle['nota']}." if detalle["nota"] else ""),
                "PickingTask", t.id, creado_por=user, dedup_key=f"SOBRA:{t.id}:{producto}:{detalle['lote']}:{q:g}")
    return detalle


# ------------------------------------------------------------------ caso 7: otra ubicación
def ubicacion_real(user, t, producto, lote, ubicacion):
    ub = (ubicacion or "").strip().upper()[:80]
    if not ub:
        raise BusinessError("Indique dónde estaba el lote.")
    lot = _lote(t, producto, lote)
    if lot is None:
        raise BusinessError(f"El lote {lote} de {producto} no está en {t.warehouse_code}.")
    antes = lot.ubicacion or ""
    lot.ubicacion = ub
    lot.ubicacion_hist = list(lot.ubicacion_hist or []) + [{"de": antes, "a": ub, "user": user.nombre,
                                                            "ts": now().isoformat(timespec="minutes"),
                                                            "motivo": f"Picking OV {t.order.numero}"}]
    if lot.ubicaciones:  # V67: lote repartido en varios lugares: se agrega el lugar real
        if not any((x.get("ubicacion") or "").upper() == ub for x in lot.ubicaciones):
            lot.ubicaciones = list(lot.ubicaciones) + [{"ubicacion": ub, "cantidad": None}]
    audit(user, "PICKING_UBICACION_REAL", "StockLot", lot.id, {"de": antes, "a": ub, "ov": t.order.numero})
    return {"lote": lot.lote, "de": antes, "a": ub}


def tarea_de(ts, producto):
    """La tarea en proceso (de las del cliente) que tiene el producto."""
    for t in ts:
        if t.estado == "EN_PROCESO" and any(l.activa and l.product_code == producto for l in t.order.lines):
            return t
    for t in ts:
        if any(l.activa and l.product_code == producto for l in t.order.lines):
            return t
    raise BusinessError(f"{producto} no está en este picking.")


# ------------------------------------------------------------------ caso 4: sticker ilegible
def ilegible(user, t, producto, cantidad, nota=""):
    """V230: «en el caso de sticker ilegible no se pica: se separa para desmontaje (no se ve el lote ni la fecha). El
    Líder Operativo y el Asistente lo reportan, lo separan a un costado y lo derivan a desmontaje; se reprocesa a granel
    o se vende como merma». No cuenta como picado: queda en el historial y avisa para registrar el desembalaje."""
    q = float(cantidad or 0)
    if q <= 0:
        raise BusinessError("Indique cuántas unidades separó.")
    detalle = {"tarea": t.id, "ov": t.order.numero, "producto": producto, "cantidad": q,
               "nota": (nota or "").strip()[:200], "ts": now().isoformat(timespec="minutes"), "user": user.nombre}
    audit(user, "PICKING_STICKER_ILEGIBLE", "PickingTask", t.id, detalle)
    t.observacion = ((t.observacion + "\n") if t.observacion else "") + \
        f"{user.nombre}: {q:g} de {producto} con sticker ilegible separados para desmontaje (no se picaron)."
    alerts.emit("PICKING_STICKER_ILEGIBLE", f"Separado para desmontaje: {q:g} de {producto} con sticker ilegible",
                f"En el picking de la OV {t.order.numero} ({t.warehouse_code}) se separaron a un costado {q:g} de "
                f"{producto} porque el sticker no deja ver el lote ni la fecha; no se picaron."
                + (f" Nota: {detalle['nota']}." if detalle["nota"] else "")
                + " Regístrelo en «Desembalaje de PT» (motivo «Sticker ilegible») para reprocesarlo a granel, o "
                "véndalo como merma. Complete lo de la OV con otro lote.",
                "PickingTask", t.id, creado_por=user, dedup_key=f"ILEG:{t.id}:{producto}:{q:g}")
    return detalle


# ------------------------------------------------------------------ V250: OV anulada o cerrada con el picking iniciado
def ov_anulada(o, user=None, motivo=""):
    """V250: Comercial anula o cierra la OV (en el módulo o en SAP) cuando ya se picó parte: lo picado y aún no
    despachado está separado en el almacén. Se avisa (ALTA) a Almacén qué devolver al rack (producto, lote y cantidad)
    y queda en la auditoría. La OV ya no sale en la programación ni en el picking."""
    from ..models import PickingRecord
    pend = []
    for l in o.lines:
        q = (l.preparado or 0) - (l.despachado or 0)
        if not l.activa or q <= 1e-9:
            continue
        recs = list(db().execute(select(PickingRecord).where(PickingRecord.line_id == l.id)).scalars())
        por_lote = {}
        for r in recs:
            por_lote[r.lote] = por_lote.get(r.lote, 0) + (r.cantidad or 0)
        pend.append({"producto": l.product_code, "descripcion": l.product.descripcion if l.product else "",
                     "cantidad": round(q, 6), "lotes": {k: round(v, 6) for k, v in por_lote.items()}})
    if not pend:
        return []
    detalle = "; ".join(f"{p['producto']} {p['descripcion'][:40]}: {p['cantidad']:g} ("
                        + ", ".join(f"lote {k}: {v:g}" for k, v in p["lotes"].items()) + ")" for p in pend)
    cliente = o.customer.nombre if o.customer else ""
    alerts.emit("PICKING_DEVOLVER_OV_ANULADA", f"Devolver al rack lo picado: OV {o.numero} anulada o cerrada",
                f"Cliente {cliente}. {motivo or 'La OV se anuló o cerró'} con el picking iniciado. Devuelva a su "
                f"ubicación: {detalle}.", "SalesOrder", o.id, prioridad="ALTA",
                creado_por=user if getattr(user, "id", None) else None, dedup_key=f"PICK_DEVOLVER:{o.id}")
    audit(user if getattr(user, "id", None) else None, "PICKING_DEVOLVER_OV_ANULADA", "SalesOrder", o.numero,
          {"motivo": motivo, "devolver": pend})
    return pend
