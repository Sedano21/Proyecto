"""V54 (17-nov-2026): la OV del módulo se mantiene al día con SAP, sin esperar a que alguien lo registre en el módulo.

- Guías: lo guiado en SAP (entregas basadas en la OV) y en las guías SUNAT subidas al módulo que aún no están en SAP se
  descuenta de cada línea (despachado). Si cubre todo lo pedido la OV queda DESPACHADA (cerrada para Operaciones); si
  cubre una parte, DESPACHO_PARCIAL (el saldo sigue pendiente y conserva su reserva; lo ya guiado libera la suya).
- La OV anulada en SAP sin guías queda CANCELADA; la cerrada en SAP con parte guiada queda CERRADA (el saldo no se
  atenderá). Nada de esto se envía a SAP: SAP es la fuente.
- Bloqueos: por ahora la OV solo se bloquea por precio (V44). Las OV que quedaron BLOQUEADAS antes por anticipación o
  por falta de opción se reactivan y se vuelven a evaluar; la evaluación de si se llega o no a la fecha se sigue
  mostrando (sin bloquear).
"""
from collections import defaultdict
from datetime import date, datetime

from sqlalchemy import select

from ..db import db
from ..models import SalesOrder
from .core import audit, param

TOL = 1e-6


def _nums(o):
    return {x for x in (o.numero, o.sap_docnum) if x}


def guias_de(orders):
    """{order_id: [{documento, fecha, origen, lineas: {codigo: cantidad}}]} con las guías de SAP y las guías SUNAT del
    módulo que todavía no están en SAP (una guía SUNAT ya registrada en SAP se cuenta una sola vez)."""
    from ..models import SapMovement, SunatGuide
    por_num = {}
    for o in orders:
        for n in _nums(o):
            por_num[n] = o.id
    out = defaultdict(dict)
    nums = list(por_num)
    for i in range(0, len(nums), 500):
        for m in db().execute(select(SapMovement).where(SapMovement.tipo == "GUIA",
                                                        SapMovement.ov_numero.in_(nums[i:i + 500]))).scalars():
            oid = por_num[m.ov_numero]
            g = out[oid].setdefault(m.documento or f"SAP {m.docentry}",
                                    {"documento": m.documento or f"SAP {m.docentry}", "fecha": m.fecha, "origen": "SAP",
                                     "docentry": m.docentry, "factura": m.factura or "", "lineas": defaultdict(float)})
            g["lineas"][m.product_code] += m.cantidad or 0
    ids = [o.id for o in orders] or [-1]
    for i in range(0, len(ids), 500):
        for sg in db().execute(select(SunatGuide).where(SunatGuide.order_id.in_(ids[i:i + 500]),
                                                        SunatGuide.estado != "ANULADA")).scalars():
            try:
                folio = f"{sg.serie.upper()}-{int(sg.numero)}"
            except ValueError:
                folio = f"{sg.serie.upper()}-{sg.numero}"
            if folio in out[sg.order_id] or (sg.sap or {}).get("estado") == "OK" and any(
                    g.get("docentry") == (sg.sap or {}).get("docentry") for g in out[sg.order_id].values()):
                continue
            g = out[sg.order_id].setdefault(folio, {"documento": folio, "fecha": sg.fecha_traslado, "origen": "MODULO",
                                                    "archivo": sg.archivo or "", "lineas": defaultdict(float)})
            for ln in sg.lineas or []:
                g["lineas"][str(ln.get("codigo") or "")] += float(ln.get("cantidad") or 0)
    # V70: la factura de cada guía de SAP, por las facturas leídas de SAP (de qué entrega salen)
    sin_fact = {g["docentry"] for gs in out.values() for g in gs.values() if g.get("docentry") and not g.get("factura")}
    if sin_fact:
        from ..models import SapBilling
        por_guia = {}
        fechas = [g["fecha"] for gs in out.values() for g in gs.values() if g.get("docentry") and g.get("fecha")]
        q = select(SapBilling).where(SapBilling.tipo == "FACTURA")
        if fechas:
            from datetime import timedelta
            q = q.where(SapBilling.fecha >= min(fechas) - timedelta(days=60))
        for b in db().execute(q).scalars():
            for de in (b.origenes or {}).get("guias") or []:
                por_guia.setdefault(int(de), b.numero)
        for gs in out.values():
            for g in gs.values():
                if g.get("docentry") and not g.get("factura") and g["docentry"] in por_guia:
                    g["factura"] = por_guia[g["docentry"]]
    # V85: de dónde sale cada guía: SAP, SUNAT regularizada en SAP o SUNAT aún no regularizada
    regularizadas = {}
    for sg in db().execute(select(SunatGuide).where(SunatGuide.order_id.in_(ids), SunatGuide.estado != "ANULADA")).scalars():
        if (sg.sap or {}).get("docentry"):
            regularizadas[(sg.sap or {}).get("docentry")] = f"{sg.serie.upper()}-{sg.numero}"
    for gs in out.values():
        for g in gs.values():
            if g["origen"] == "MODULO":
                g["tipo"], g["regularizada"] = "SUNAT", False
            elif g.get("docentry") in regularizadas:
                g["tipo"], g["regularizada"], g["sunat"] = "SUNAT", True, regularizadas[g["docentry"]]
            else:
                g["tipo"], g["regularizada"] = "SAP", None
    return {oid: sorted(gs.values(), key=lambda g: (g["fecha"] is None, g["fecha"] or datetime.min.date()))
            for oid, gs in out.items()}


def resumen_documentos(guias, facturas=()):
    """V85: cuántas guías SAP, guías SUNAT (regularizadas o no), facturas y notas de crédito tiene una OV o un grupo."""
    gs = [g for lst in guias for g in lst] if guias and isinstance(guias[0], list) else list(guias)
    fs = list(facturas)
    return {"guias_sap": sum(1 for g in gs if g.get("tipo") == "SAP"),
            "guias_sunat": sum(1 for g in gs if g.get("tipo") == "SUNAT"),
            "sunat_regularizadas": sum(1 for g in gs if g.get("tipo") == "SUNAT" and g.get("regularizada")),
            "sunat_no_regularizadas": sum(1 for g in gs if g.get("tipo") == "SUNAT" and not g.get("regularizada")),
            "facturas": sum(1 for f in fs if getattr(f, "tipo", "FACTURA") != "NOTA_CREDITO"),
            "notas_credito": sum(1 for f in fs if getattr(f, "tipo", "") == "NOTA_CREDITO")}


def facturas_de(orders):
    """V70: {order_id: [SapBilling]} facturas y notas de crédito de SAP de cada OV: las que salen de la OV, de una de sus
    guías o que la guía cita."""
    from ..models import SapBilling
    por_num = {n: o.id for o in orders for n in _nums(o)}
    guias = guias_de(orders)
    por_guia = {g["docentry"]: oid for oid, gs in guias.items() for g in gs if g.get("docentry")}
    citadas = {g["factura"]: oid for oid, gs in guias.items() for g in gs if g.get("factura")}
    # V89: también por la orden de compra del cliente (NumAtCard de la factura = OC de la OV) del mismo cliente
    import re as _re

    def _oc(t):
        return _re.sub(r"[^A-Z0-9]", "", str(t or "").upper())
    por_oc = {}
    for o in orders:
        k = _oc(getattr(o, "oc_numero", ""))
        if len(k) >= 3:
            por_oc.setdefault(k, []).append(o)
    out = defaultdict(list)
    for b in db().execute(select(SapBilling).order_by(SapBilling.fecha)).scalars():
        o = (b.origenes or {})
        oids = {por_num[n] for n in o.get("ovs") or [] if n in por_num}
        oids |= {por_guia[int(d)] for d in o.get("guias") or [] if int(d) in por_guia}
        if b.numero in citadas:
            oids.add(citadas[b.numero])
        if not oids and o.get("oc"):
            for ov in por_oc.get(_oc(o["oc"]), []):
                cod = getattr(getattr(ov, "customer", None), "codigo_sap", "") or ""
                if not b.cardcode or not cod or cod == b.cardcode:
                    oids.add(ov.id)
        for oid in oids:
            out[oid].append(b)
    return dict(out)


def estado_sap(orders):
    """{order_id: ABIERTA / CERRADA / CANCELADA} según las líneas de la OV en SAP (si SAP la tiene)."""
    from ..models import SapOrderLine
    por_num = {n: o.id for o in orders for n in _nums(o)}
    ests = defaultdict(set)
    nums = list(por_num)
    for i in range(0, len(nums), 500):
        for ln in db().execute(select(SapOrderLine).where(SapOrderLine.docnum.in_(nums[i:i + 500]))).scalars():
            ests[por_num[ln.docnum]].add(ln.estado)
    out = {}
    for oid, e in ests.items():
        if e == {"CANCELADA"}:
            out[oid] = "CANCELADA"
        elif e <= {"CERRADA", "CANCELADA"}:
            out[oid] = "CERRADA"
        else:
            out[oid] = "ABIERTA"
    return out


def fechas_sap(orders):
    """V202: {order_id: fecha de despacho (DocDueDate) en SAP} de las OV abiertas en SAP (lectura por API)."""
    from collections import Counter
    from ..models import SapOrderLine
    por_num = {n: o.id for o in orders for n in _nums(o)}
    cnt = defaultdict(Counter)
    nums = list(por_num)
    for i in range(0, len(nums), 500):
        for ln in db().execute(select(SapOrderLine).where(SapOrderLine.docnum.in_(nums[i:i + 500]),
                                                          SapOrderLine.estado == "ABIERTA")).scalars():
            if ln.fecha_entrega:
                cnt[por_num[ln.docnum]][ln.fecha_entrega] += 1
    return {oid: c.most_common(1)[0][0] for oid, c in cnt.items()}


ESTADOS_FECHA_SAP = ("REGISTRADA", "EVALUADA", "EN_PREPARACION", "PREPARADA", "PROGRAMADA", "BLOQUEADA", "DESPACHO_PARCIAL")


def _fecha_desde_sap(o, nueva, user=None):
    """V202: «hay OV a las que Comercial cambió la fecha de despacho en SAP y no se refleja en el módulo»: la OV toma la
    fecha de SAP; su picking aún no iniciado pasa a la nueva fecha y la pre-guía sin validar también. Se avisa a Almacén
    y Distribución. Lo ya iniciado no se toca (lo ve el líder)."""
    from .picking import _fecha_programada, tasks_of
    if o.estado not in ESTADOS_FECHA_SAP:
        return False
    antes = o.fecha_compromiso
    o.fecha_compromiso = nueva
    movidas = []
    for t in tasks_of(o):
        if t.estado == "PROGRAMADO":
            t.fecha = _fecha_programada(o)
            movidas.append(t.id)
    pg = dict(o.preguia or {})
    if pg and pg.get("estado") in ("POR_VALIDAR", "OBSERVADA"):
        pg["fecha_guia"] = nueva.isoformat()
        o.preguia = pg
    from . import alerts
    alerts.emit("OV_FECHA_CAMBIADA_SAP", f"OV {o.numero}: despacho cambiado en SAP al {nueva:%d/%m/%Y}",
                f"Cliente {o.customer.nombre if o.customer else '-'}. Antes: "
                + (f"{antes:%d/%m/%Y}" if antes else "sin fecha")
                + ". El picking no iniciado se movió a la nueva fecha; si ya está en una ruta, revísela.", "SalesOrder", o.id,
                dedup_key=f"OV_FECHA_SAP:{o.id}:{nueva.isoformat()}")
    from .ov_cambios_sap import en_preguia
    if en_preguia(o):  # V237: con la pre-guía en proceso, alerta urgente
        alerts.emit("OV_CAMBIO_SAP_PREGUIA", f"URGENTE: la OV {o.numero} cambió de fecha en SAP con la pre-guía en proceso",
                    "Fecha de despacho: " + (f"{antes:%d/%m/%Y}" if antes else "sin fecha") + f" → {nueva:%d/%m/%Y}. "
                    + ("La pre-guía tomó la nueva fecha; revísela." if pg.get("estado") in ("POR_VALIDAR", "OBSERVADA")
                       else "La pre-guía ya estaba validada: corrija la fecha de la guía y la ruta."),
                    "SalesOrder", o.id, prioridad="ALTA", dedup_key=f"OV_FECHA_SAP_PG:{o.id}:{nueva.isoformat()}")
    audit(user, "OV_FECHA_DESDE_SAP", "SalesOrder", o.numero,
          {"antes": antes.isoformat() if antes else "", "despues": nueva.isoformat(), "picking_movido": movidas})
    return True


def _repartir(o, guias):
    """Lo guiado por producto repartido entre las líneas activas de la OV (hasta lo pedido). {line_id: cantidad}."""
    tot = defaultdict(float)
    for g in guias:
        for c, q in g["lineas"].items():
            tot[c] += q
    out = {}
    for ln in sorted([l for l in o.lines if l.activa], key=lambda l: l.id):
        q = min(tot.get(ln.product_code, 0.0), ln.cantidad or 0)
        out[ln.id] = q
        tot[ln.product_code] = tot.get(ln.product_code, 0.0) - q
    return out


def _liberar_guiado(o, motivo):
    """Libera las reservas de lo que ya salió con guía (la línea solo reserva su saldo)."""
    from .stock import _release
    for ln in o.lines:
        saldo = max((ln.cantidad or 0) - (ln.despachado or 0), 0.0) if ln.activa else 0.0
        activas = sorted([r for r in ln.reservations if r.estado == "ACTIVA"], key=lambda r: r.id)
        for r in activas:
            if saldo <= TOL:
                _release(r, motivo)
                continue
            if r.cantidad > saldo + TOL:
                r.cantidad = saldo
            saldo -= r.cantidad


def sincronizar(user=None, orders=None):
    """Aplica a las OV del módulo lo que SAP ya registró (guías, cierre, anulación). orders=None: todas las abiertas.
    Devuelve el resumen de lo que cambió."""
    from .stock import ORDEN_ESTADOS_CERRADOS, release_order
    if orders is None:
        orders = list(db().execute(select(SalesOrder).where(SalesOrder.estado.notin_(ORDEN_ESTADOS_CERRADOS))).scalars())
    else:
        orders = [o for o in orders if o.estado not in ORDEN_ESTADOS_CERRADOS]
    res = {"despachadas": [], "parciales": [], "canceladas": [], "cerradas": []}
    if not orders:
        return res
    guias = guias_de(orders)
    sap = estado_sap(orders)
    fechas = fechas_sap(orders)  # V202: la fecha de despacho que Comercial cambió en SAP
    res["fechas"] = []
    for o in orders:
        gs = guias.get(o.id, [])
        est_sap = sap.get(o.id)
        if est_sap == "ABIERTA" and fechas.get(o.id) and fechas[o.id] != o.fecha_compromiso:
            if _fecha_desde_sap(o, fechas[o.id], user):
                res["fechas"].append(o.numero)
        antes = o.estado
        if gs:
            rep = _repartir(o, gs)
            for ln in o.lines:
                if ln.id in rep and rep[ln.id] > (ln.despachado or 0) + TOL:
                    ln.despachado = rep[ln.id]
            if o.salida_ts is None and gs[0]["fecha"]:
                o.salida_ts = datetime.combine(gs[0]["fecha"], datetime.min.time())
        activas = [l for l in o.lines if l.activa]
        guiado = sum(min(l.despachado or 0, l.cantidad or 0) for l in activas)
        completo = bool(activas) and all((l.despachado or 0) >= (l.cantidad or 0) - TOL for l in activas)
        docs = ", ".join(g["documento"] for g in gs)
        from .devoluciones import tipo_devolucion
        dev = tipo_devolucion(o) if gs else ""
        if completo and gs and dev:  # V86: con devolución registrada no es un despacho completo para el cliente
            release_order(o, f"Despachada según guía(s) {docs}, con devolución {dev.lower()}")
            o.estado = "DEVUELTA" if dev == "TOTAL" else "ENTREGA_PARCIAL"
            o.motivo_detencion = ("El cliente devolvió todo el pedido" if dev == "TOTAL"
                                  else "Despachada con devolución parcial del cliente")
            res["parciales"].append(o.numero)
        elif completo and gs:
            release_order(o, f"Despachada según guía(s) {docs}")
            o.estado = "DESPACHADA"
            o.motivo_detencion = ""
            res["despachadas"].append(o.numero)
        elif est_sap == "CANCELADA" and guiado <= TOL:
            from .picking_casos import ov_anulada
            ov_anulada(o, user, "OV anulada en SAP")  # V250
            release_order(o, "OV anulada en SAP")
            o.estado = "CANCELADA"
            o.cancelacion_motivo = o.cancelacion_motivo or "Anulada en SAP"
            res["canceladas"].append(o.numero)
        elif est_sap == "CERRADA":
            from .picking_casos import ov_anulada
            ov_anulada(o, user, "OV cerrada en SAP")  # V250
            release_order(o, "OV cerrada en SAP")
            from .orders import saldo_kg
            kg = round(saldo_kg(o), 2)  # V64: cerrada (no cancelada): cuenta como pedido; el saldo es venta perdida
            o.cierre = o.cierre or {"tipo": "CERRADA", "causal": "Cerrada en SAP", "comentario": "", "user": "SAP",
                                    "ts": datetime.now().isoformat(timespec="seconds"), "origen": "SAP",
                                    "venta_perdida": kg > TOL, "kg_perdidos": kg}
            o.estado = "CERRADA"
            o.motivo_detencion = (f"Cerrada en SAP con despacho parcial ({docs}); el saldo no se atenderá" if guiado > TOL
                                  else "Cerrada en SAP sin guía")
            res["cerradas"].append(o.numero)
        elif guiado > TOL:
            _liberar_guiado(o, f"Ya despachado con guía(s) {docs}")
            if o.estado != "DESPACHO_PARCIAL":
                o.estado = "DESPACHO_PARCIAL"
                res["parciales"].append(o.numero)
        if o.estado != antes:
            audit(user, "OV_ESTADO_DESDE_SAP", "SalesOrder", o.numero,
                  {"antes": antes, "despues": o.estado, "guias": [g["documento"] for g in gs], "sap": est_sap or ""})
    db().flush()
    return res


# ------------------------------------------------------------------ bloqueos: por ahora solo por precio
def regla_activa(tipo):
    if tipo == "EMISION":
        return bool(int(param("dias_minimos_emision_ov", 0) or 0))
    if tipo == "SIN_OPCION":
        return bool(param("bloquear_ov_sin_opcion", False))
    return True


def reactivar_bloqueadas(user=None, orders=None):
    """Las OV BLOQUEADAS por una regla que hoy está apagada (anticipación, sin opción) se reactivan y se evalúan otra
    vez (reservan stock). Queda guardado si con lo que hay se llega o no a la fecha, como información."""
    from .commitment import open_commitment
    from .orders import _hist, unfeasible_lines
    from .stock import evaluate_order
    q = select(SalesOrder).where(SalesOrder.estado == "BLOQUEADA")
    orders = [o for o in orders if o.estado == "BLOQUEADA"] if orders is not None else list(db().execute(q).scalars())
    out = []
    for o in orders:
        b = o.bloqueo_ov or {}
        tipo = b.get("tipo") or ""
        if not tipo or regla_activa(tipo):
            continue
        nb = _hist(o, "DESBLOQUEO_REGLA_INACTIVA", user,
                   motivo="Por ahora la OV solo se bloquea por precio: se reactiva y se vuelve a evaluar")
        nb.update({k: v for k, v in b.items() if k != "historial"})
        nb["estado"] = "LEVANTADO"
        nb["motivo_original"] = b.get("motivo", "")
        o.estado = "REGISTRADA"
        o.motivo_detencion = ""
        try:
            evaluate_order(o, user, "REACTIVACION")
            falta = unfeasible_lines(o)
        except Exception as e:  # noqa: BLE001 - la reactivación no debe frenar la sincronización
            falta = [{"producto": "", "analisis": f"No se pudo evaluar: {str(e)[:120]}"}]
        nb["evaluacion"] = {"ts": datetime.now().isoformat(timespec="minutes"), "llega": not falta, "lineas": falta}
        o.bloqueo_ov = nb
        open_commitment(o)
        audit(user, "OV_REACTIVADA", "SalesOrder", o.numero, {"tipo": tipo, "motivo": b.get("motivo", ""),
                                                              "llega_a_la_fecha": not falta})
        out.append(o.numero)
    db().flush()
    return out


def motivo_detencion(o):
    """Por qué la OV está detenida o bloqueada, en palabras, para la pantalla."""
    b = o.bloqueo_ov or {}
    if o.retenida_precio:
        return o.motivo_detencion or "Detenida por precio bajo el mínimo: requiere confirmación comercial."
    if o.estado == "BLOQUEADA":
        return b.get("motivo") or o.motivo_detencion or "Bloqueada"
    return o.motivo_detencion or ""


def al_dia(user=None, orders=None):
    """Lo que se llama al abrir una pantalla de OV: estado desde SAP y bloqueos fuera de regla. Devuelve si cambió algo."""
    r = sincronizar(user, orders)
    rb = reactivar_bloqueadas(user, orders)
    return any(r.values()) or bool(rb)


def al_dia_vista(orders=None):
    """Para las pantallas: aplica lo de SAP (como el sistema) y guarda; si algo falla, la pantalla se muestra igual con
    lo que había (el vigilante lo vuelve a intentar)."""
    import logging
    try:
        with db().begin_nested():
            cambio = al_dia(None, orders)
        if cambio:
            db().commit()
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).exception("OV al día con SAP")
        db().rollback()


def pdf_adjunto(sl, d):
    """V282: {entry, nombre} del PDF adjunto al documento en SAP (la guía electrónica con su QR), o None."""
    entry = (d or {}).get("AttachmentEntry")
    if not entry:
        return None
    try:
        att = sl._req("GET", f"Attachments2({int(entry)})") or {}
    except Exception:  # noqa: BLE001
        return None
    for ln in reversed(att.get("Attachments2_Lines") or []):
        if str(ln.get("FileExtension") or "").lower() == "pdf" and ln.get("FileName"):
            return {"entry": int(entry), "nombre": f"{ln['FileName']}.{ln['FileExtension']}"}
    return None


def pdf_de_sap(docentry, tipo="GUIA"):
    """V282: bytes del PDF de la guía tal como lo genera SAP (adjunto del documento). None si no tiene."""
    from . import sap_sl
    if not sap_sl.configured():
        return None
    sl = sap_sl.ServiceLayer()
    sl.login()
    try:
        d = sl._req("GET", f"{'StockTransfers' if tipo == 'TRASLADO' else 'DeliveryNotes'}({int(docentry)})"
                           "?$select=DocEntry,AttachmentEntry")
        adj = pdf_adjunto(sl, d)
        if adj is None:
            return None
        import urllib.parse
        return adj["nombre"], sl.descargar(f"Attachments2({adj['entry']})/$value?filename="
                                           + urllib.parse.quote(f"'{adj['nombre']}'"))
    finally:
        try:
            sl.logout()
        except Exception:  # noqa: BLE001
            pass


def _movs_desde_sap(docentry, tipo):
    """V414: líneas de la guía leídas directamente de SAP (solo lectura), con la forma de los movimientos del vigilante."""
    from types import SimpleNamespace
    from . import sap_sl
    if not sap_sl.configured():
        return []
    try:
        sl = sap_sl.ServiceLayer()
        sl.login()
        try:
            d = sl._req("GET", f"{'StockTransfers' if tipo == 'TRASLADO' else 'DeliveryNotes'}({int(docentry)})")
        finally:
            sl.logout()
    except Exception:  # noqa: BLE001
        return []
    d = d or {}
    pref, folio = d.get("FolioPrefixString") or "", d.get("FolioNumber")
    documento = f"{pref}-{folio}" if folio else f"SAP {d.get('DocNum') or docentry}"
    from datetime import date as _date
    try:
        fecha = _date.fromisoformat(str(d.get("DocDate") or "")[:10])
    except ValueError:
        fecha = None
    ov = ""
    for ln in d.get("DocumentLines") or d.get("StockTransferLines") or []:
        if ln.get("BaseType") == 17 and ln.get("BaseEntry"):
            from ..models import SalesOrder
            o = db().execute(select(SalesOrder).where(SalesOrder.sap_docentry == int(ln["BaseEntry"]))).scalars().first()
            ov = o.numero if o is not None else ""
            break
    return [SimpleNamespace(product_code=ln.get("ItemCode"), cantidad=ln.get("Quantity") or 0,
                            total=ln.get("LineTotal") or 0, igv=ln.get("TaxTotal") or 0, documento=documento, fecha=fecha,
                            cliente=d.get("CardName") or "", ov_numero=ov, factura="")
            for ln in d.get("DocumentLines") or d.get("StockTransferLines") or []]


def guia_sap(docentry, leer_sap=True, tipo="GUIA"):
    """V70: la guía de remisión de SAP para verla e imprimirla en el módulo. Toma las líneas leídas por el vigilante
    (cliente, OV, factura, productos y cantidades) y, si SAP responde, completa la cabecera con una lectura de solo
    lectura del documento (dirección de llegada, comentarios, lotes). No es el comprobante electrónico de SUNAT: ese se
    imprime desde SAP o el OSE."""
    from ..models import Product, SapMovement
    tipo = "TRASLADO" if tipo == "TRASLADO" else "GUIA"  # V281: también la guía de un traslado entre almacenes
    movs = list(db().execute(select(SapMovement).where(SapMovement.tipo == tipo, SapMovement.docentry == int(docentry))
                             .order_by(SapMovement.id)).scalars())
    if not movs:
        # V414: la guía recién creada desde el módulo aún no llegó con la revisión de SAP (daba «Página no encontrada»):
        # se arma con la lectura directa del documento en SAP
        movs = _movs_desde_sap(docentry, tipo) if leer_sap else []
        if not movs:
            return None
    m0 = movs[0]
    lineas = []
    for m in movs:
        p = db().get(Product, m.product_code)
        from .orders import kg_unidad
        lineas.append({"code": m.product_code, "descripcion": p.descripcion if p else "", "cantidad": m.cantidad or 0,
                       "um": p.um if p else "", "kg": round((m.cantidad or 0) * kg_unidad(p), 2) if p else None,
                       "total": round((m.total or 0) + (m.igv or 0), 2), "lotes": ""})
    g = {"docentry": int(docentry), "documento": m0.documento or f"SAP {docentry}", "fecha": m0.fecha, "cliente": m0.cliente,
         "ov": m0.ov_numero, "factura": m0.factura, "lineas": lineas, "direccion": "", "comentarios": "", "fuente": "vigilante",
         "total": round(sum(x["total"] for x in lineas), 2), "kg": round(sum(x["kg"] or 0 for x in lineas), 2)}
    if leer_sap:
        try:
            from . import sap_sl
            if sap_sl.configured():
                sl = sap_sl.ServiceLayer()
                sl.login()
                try:
                    d = sl._req("GET", f"{'StockTransfers' if tipo == 'TRASLADO' else 'DeliveryNotes'}({int(docentry)})")
                    try:  # V88/V282: datos internos de la guía (transportista, conductor, vehículo, motivo…)
                        from .sap_doc_extras import leer_uno
                        leer_uno(sl, tipo, docentry, d)
                    except Exception:  # noqa: BLE001
                        pass
                    g["pdf_sap"] = pdf_adjunto(sl, d)  # V282: el PDF de la guía electrónica que SAP tenga adjunto
                finally:
                    sl.logout()
                if tipo == "TRASLADO":  # V281: de un almacén a otro; las líneas vienen en StockTransferLines
                    d = dict(d, DocumentLines=d.get("StockTransferLines") or [])
                    g["direccion"] = f"Traslado {d.get('FromWarehouse') or ''} → {d.get('ToWarehouse') or ''}"
                    g["almacen"], g["almacen_destino"] = d.get("FromWarehouse") or "", d.get("ToWarehouse") or ""
                else:
                    g["direccion"] = d.get("Address2") or d.get("Address") or ""
                    g["almacen"] = next((ln.get("WarehouseCode") for ln in d.get("DocumentLines") or []
                                         if ln.get("WarehouseCode")), "")
                g["doc_date"] = str(d.get("DocDate") or "")[:10]
                g["tax_date"] = str(d.get("TaxDate") or "")[:10]
                lotes_det = {}  # V282: lote con su FP y FV, para la guía con el formato de la empresa
                for ln in d.get("DocumentLines") or []:
                    for b in ln.get("BatchNumbers") or []:
                        if b.get("BatchNumber"):
                            lotes_det.setdefault(ln.get("ItemCode"), []).append(
                                {"lote": b.get("BatchNumber"), "cantidad": b.get("Quantity") or 0,
                                 "fp": str(b.get("ManufacturingDate") or "")[:10], "fv": str(b.get("ExpiryDate") or "")[:10]})
                for x in g["lineas"]:
                    x["lotes_det"] = lotes_det.get(x["code"], [])
                g["comentarios"] = d.get("Comments") or ""
                g["cardcode"] = d.get("CardCode") or ""
                g["fuente"] = "SAP"
                por_cod = {}
                for ln in d.get("DocumentLines") or []:
                    lotes = ", ".join(f"{b.get('BatchNumber')} ({b.get('Quantity'):g})" for b in ln.get("BatchNumbers") or []
                                      if b.get("BatchNumber"))
                    por_cod.setdefault(ln.get("ItemCode"), []).append(lotes)
                for x in g["lineas"]:
                    if por_cod.get(x["code"]):
                        x["lotes"] = "; ".join(l for l in por_cod[x["code"]] if l)
        except Exception as e:  # noqa: BLE001 - sin conexión: se muestra lo ya leído
            g["aviso_sap"] = f"No se pudo leer la guía en SAP en este momento ({str(e)[:120]}); se muestra lo ya leído."
    from .sap_doc_extras import de as _extra
    g["internos"] = _extra(tipo, docentry)
    g["tipo"] = tipo
    return g


def factura_sap(numero, leer_sap=True):
    """V70: la factura de SAP para verla e imprimirla: cabecera leída (SapBilling) y líneas de SAP (lectura de solo
    consulta); si SAP no responde, las líneas de las guías que la citan."""
    from ..models import Product, SapBilling, SapMovement
    if not numero:
        return None
    b = db().execute(select(SapBilling).where(SapBilling.numero == numero)).scalars().first()
    movs = list(db().execute(select(SapMovement).where(SapMovement.tipo == "GUIA", SapMovement.factura == numero)).scalars())
    if b is None and not movs:
        return None
    from .orders import kg_unidad
    lineas = []
    for m in movs:
        p = db().get(Product, m.product_code)
        lineas.append({"code": m.product_code, "descripcion": p.descripcion if p else "", "cantidad": m.cantidad or 0,
                       "precio": None, "total": round((m.total or 0) + (m.igv or 0), 2),
                       "kg": round((m.cantidad or 0) * kg_unidad(p), 2) if p else None})
    f = {"numero": numero, "fecha": b.fecha if b else (movs[0].fecha if movs else None), "cliente": b.cliente if b else movs[0].cliente,
         "cardcode": b.cardcode if b else "", "tipo": b.tipo if b else "FACTURA", "moneda": b.moneda if b else "",
         "total": b.total if b else round(sum(x["total"] for x in lineas), 2), "igv": b.igv if b else None,
         "ov": movs[0].ov_numero if movs else "", "guias": sorted({m.documento for m in movs if m.documento}),
         "lineas": lineas, "fuente": "vigilante"}
    docentry = None
    if b is not None and ":" in (b.clave or ""):
        try:
            docentry = int(b.clave.split(":")[1])
        except ValueError:
            docentry = None
    if leer_sap and docentry:
        try:
            from . import sap_sl
            if sap_sl.configured():
                sl = sap_sl.ServiceLayer()
                sl.login()
                try:
                    d = sl._req("GET", f"{'CreditNotes' if f['tipo'] == 'NOTA_CREDITO' else 'Invoices'}({docentry})")
                    try:  # V88: comentarios y campos internos de quien registró la factura
                        from .sap_doc_extras import leer_uno
                        leer_uno(sl, "NOTA_CREDITO" if f["tipo"] == "NOTA_CREDITO" else "FACTURA", docentry, d)
                    except Exception:  # noqa: BLE001
                        pass
                finally:
                    sl.logout()
                f["direccion"] = d.get("Address") or ""
                f["comentarios"] = d.get("Comments") or ""
                f["fuente"] = "SAP"
                lin = []
                for ln in d.get("DocumentLines") or []:
                    p = db().get(Product, ln.get("ItemCode") or "")
                    lin.append({"code": ln.get("ItemCode"), "descripcion": ln.get("ItemDescription") or (p.descripcion if p else ""),
                                "cantidad": ln.get("Quantity") or 0, "precio": ln.get("Price"),
                                "total": round((ln.get("LineTotal") or 0) + (ln.get("TaxTotal") or 0), 2),
                                "kg": round((ln.get("Quantity") or 0) * kg_unidad(p), 2) if p else None})
                if lin:
                    f["lineas"] = lin
        except Exception as e:  # noqa: BLE001
            f["aviso_sap"] = f"No se pudo leer la factura en SAP en este momento ({str(e)[:120]}); se muestra lo ya leído."
    from .sap_doc_extras import de as _extra
    f["internos"] = _extra("NOTA_CREDITO" if f["tipo"] == "NOTA_CREDITO" else "FACTURA", docentry) if docentry else None
    return f


def faltan_en_modulo(limite=15):
    """V89: OV de venta abiertas en SAP (historial que se ve en «OV vs guías») que no están en la lista de OV del módulo,
    con el motivo: carga de SAP sin aplicar (esperando autorización) o excluida por un error. Las dos vistas deben
    coincidir: esta lista dice qué falta y por qué."""
    from ..models import SalesOrder, SapOrderLine, UploadBatch, UploadRow
    abiertas = {}
    for x in db().execute(select(SapOrderLine).where(SapOrderLine.clase == "VENTA", SapOrderLine.estado == "ABIERTA")
                          ).scalars():
        abiertas.setdefault(str(x.docnum), x)
    if not abiertas:
        return {"total": 0, "filas": []}
    en_modulo = set()
    for num, sapn in db().execute(select(SalesOrder.numero, SalesOrder.sap_docnum)).all():
        en_modulo.update(str(v) for v in (num, sapn) if v)
    faltan = [abiertas[n] for n in abiertas if n not in en_modulo]
    faltan.sort(key=lambda x: (x.fecha or date.min, x.docnum), reverse=True)
    ultima = db().execute(select(UploadBatch).where(UploadBatch.tipo == "OV").order_by(UploadBatch.id.desc())).scalars().first()
    motivos = {}
    if ultima is not None and faltan:
        nums = {str(x.docnum) for x in faltan}
        for r in db().execute(select(UploadRow).where(UploadRow.batch_id == ultima.id)).scalars():
            n = str((r.datos or {}).get("numero") or "")
            if n in nums and n not in motivos:
                if r.excluida:
                    motivos[n] = r.motivo_exclusion or "excluida de la carga"
                elif r.errores:
                    motivos[n] = "error: " + "; ".join(r.errores)
                elif ultima.estado != "CONFIRMADO":
                    motivos[n] = f"la carga de SAP #{ultima.id} está {ultima.estado.lower().replace('_', ' ')}"
    filas = [{"numero": x.docnum, "fecha": x.fecha, "entrega": x.fecha_entrega, "cliente": x.cliente,
              "motivo": motivos.get(str(x.docnum), "aún no llega en una carga de OV de SAP")} for x in faltan[:limite]]
    return {"total": len(faltan), "filas": filas, "carga": ultima}
