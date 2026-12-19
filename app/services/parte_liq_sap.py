"""V265 (19-dic-2026): ¿el parte ya se liquidó en SAP? y ¿a qué hora, comparado con cuando terminó el proceso?

«Aquí (partes «Pendiente de: liquidación de la OF en SAP») se debe validar si se liquidó en SAP y traer la hora en que
se liquidó, en comparación al proceso cuando acabó.»

Solo LECTURA en SAP: se buscan los recibos de producción (InventoryGenEntries con la línea basada en una orden de
fabricación, BaseType 202) desde el día del parte, del mismo producto y con el lote del parte (lote del producto
terminado o, si no tiene, el lote del parte), o de su OF si ya la tiene. Con el recibo se toma su fecha y hora
(DocDate + DocTime) y el número de la OF. Si se encontró:
- el parte guarda en indicadores["liq_sap"] la OF, la entrada, la fecha y hora de la liquidación y los minutos desde que
  terminó el proceso;
- si estaba PENDIENTE sin OF, queda LIQUIDADO con esa OF (como al registrar la OF a mano, V256).
Se revisa solo (cada «parte_liq_sap_minutos») y con el botón «Ver en SAP si ya se liquidó»."""
import re
import time
from datetime import date, datetime, timedelta

from sqlalchemy import select

from ..db import db
from ..models import ProductionReport, now
from . import alerts, lotes
from .core import BusinessError, audit, param

_ULTIMA = {"t": 0.0}


def _hora(fecha, doctime):
    """DocDate + DocTime de SAP («15:29:00», «15:29», «1529» o minutos/HHMM como número)."""
    if not fecha:
        return None
    try:
        d = date.fromisoformat(str(fecha)[:10])
    except ValueError:
        return None
    h = str(doctime or "").strip().replace(".", ":")
    m = re.match(r"^(\d{1,2}):?(\d{2})(?::?(\d{2}))?$", h.zfill(4) if h.isdigit() else h)
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return datetime.combine(d, datetime.min.time())
    return datetime.combine(d, datetime.min.time()).replace(hour=int(m.group(1)), minute=int(m.group(2)))


def _entradas(sl, desde):
    """Recibos de producción desde una fecha: [{docnum, ts, con_hora, base_entry, item, lotes, cantidad}]."""
    sel = "DocEntry,DocNum,DocDate,DocTime,DocumentLines"
    try:
        filas = sl.get_all("InventoryGenEntries", {"$filter": f"DocDate ge '{desde.isoformat()}'", "$select": sel})
        con_hora = True
    except Exception as e:  # noqa: BLE001  si el Service Layer no expone DocTime, se trae sin la hora
        if "DocTime" not in str(e):
            raise
        filas = sl.get_all("InventoryGenEntries", {"$filter": f"DocDate ge '{desde.isoformat()}'",
                                                   "$select": sel.replace(",DocTime", "")})
        con_hora = False
    out = []
    for ent in filas:
        for ln in ent.get("DocumentLines") or []:
            if ln.get("BaseType") != 202 or not ln.get("BaseEntry"):
                continue
            out.append({"docnum": ent.get("DocNum"), "ts": _hora(ent.get("DocDate"), ent.get("DocTime")),
                        "con_hora": con_hora and bool(ent.get("DocTime")), "base_entry": ln["BaseEntry"],
                        "item": ln.get("ItemCode") or "", "cantidad": ln.get("Quantity"),
                        "lotes": [b.get("BatchNumber") or "" for b in (ln.get("BatchNumbers") or [])]})
    return out


def _of_de(sl, entry, cache):
    if entry not in cache:
        try:
            cache[entry] = str((sl._req("GET", f"ProductionOrders({entry})?$select=DocumentNumber") or {})
                               .get("DocumentNumber") or "")
        except Exception:  # noqa: BLE001
            cache[entry] = ""
    return cache[entry]


def _candidatos(r):
    return [x for x in (r.lote_pt, r.lote) if (x or "").strip()]


def _coincide(r, e, of):
    if r.of and of and str(r.of) == str(of):
        return True
    if e["item"] != r.product_code:
        return False
    return any(lotes.misma(b, c) for b in e["lotes"] for c in _candidatos(r))


def _aplicar(r, e, of, user=None):
    fin = r.fin_ts
    minutos = round((e["ts"] - fin).total_seconds() / 60.0) if (e["ts"] and fin and e["con_hora"]) else None
    r.indicadores = dict(r.indicadores or {}) | {"liq_sap": {
        "of": of, "entrada": e["docnum"], "ts": e["ts"].isoformat(timespec="minutes") if e["ts"] else "",
        "con_hora": e["con_hora"], "minutos": minutos, "cantidad": e["cantidad"], "revisado": now().isoformat(timespec="minutes")}}
    if r.estado == "PENDIENTE" and of:
        antes = {"of": r.of, "estado": r.estado}
        r.of = r.of or of
        r.estado = "LIQUIDADO"
        r.motivo_estado = ""
        alerts.close_by_system(f"PARTE_SIN_OF:{r.id}", f"Liquidado en SAP (OF {of})")
        audit(user, "PARTE_LIQUIDADO_EN_SAP", "ProductionReport", r.id,
              {"antes": antes, "of": of, "entrada": e["docnum"], "hora_sap": r.indicadores["liq_sap"]["ts"]})


def _no_encontrado(r):
    r.indicadores = dict(r.indicadores or {}) | {"liq_sap": {"no_encontrado": True,
                                                             "revisado": now().isoformat(timespec="minutes")}}


def revisar(partes, sl=None, user=None):
    """Busca en SAP la liquidación de los partes dados. Devuelve cuántos encontró."""
    from . import sap_sl
    partes = [r for r in partes if r.fin_ts is not None and r.estado not in ("ANULADO",)]
    if not partes:
        return 0
    propio = sl is None
    try:
        if propio:
            if not sap_sl.configured():
                raise BusinessError("SAP no está configurado: no se puede revisar la liquidación.")
            sl = sap_sl.ServiceLayer()
            sl.login()
        return _revisar(partes, sl, user)
    except sap_sl.SapConnectionError as e:
        raise BusinessError(f"No se pudo consultar SAP ({e}). Pruebe en unos minutos.") from None
    finally:
        if propio and sl is not None:
            try:
                sl.logout()
            except Exception:  # noqa: BLE001
                pass


def _revisar(partes, sl, user):
    desde = min(r.fecha for r in partes) - timedelta(days=1)
    ents = _entradas(sl, desde)
    cache, n = {}, 0
    for r in partes:
        hallados = []
        for e in ents:
            of = _of_de(sl, e["base_entry"], cache) if (r.of or e["item"] == r.product_code) else ""
            if e["ts"] and e["ts"].date() >= r.fecha and _coincide(r, e, of):
                hallados.append((e, of))
        if hallados:
            e, of = min(hallados, key=lambda x: x[0]["ts"])
            _aplicar(r, e, of, user)
            n += 1
        else:
            _no_encontrado(r)
    db().flush()
    return n


def revisar_pendientes():
    """Paso del programador: los partes PENDIENTES (terminados en los últimos «parte_liq_sap_dias» días), cada
    «parte_liq_sap_minutos» minutos. Sin SAP configurado no hace nada."""
    from . import sap_sl
    if not sap_sl.configured():
        return 0
    cada = float(param("parte_liq_sap_minutos", 30) or 30) * 60
    if time.time() - _ULTIMA["t"] < cada:
        return 0
    _ULTIMA["t"] = time.time()
    dias = int(param("parte_liq_sap_dias", 15) or 15)
    partes = [r for r in db().execute(select(ProductionReport).where(
        ProductionReport.estado.in_(("PENDIENTE", "LIQUIDADO")), ProductionReport.fin_ts.isnot(None),
        ProductionReport.fecha >= date.today() - timedelta(days=dias))).scalars()
        if r.estado == "PENDIENTE" or not ((r.indicadores or {}).get("liq_sap") or {}).get("ts")]
    return revisar(partes)  # los LIQUIDADO con OF puesta a mano también traen su hora de SAP


def texto_diferencia(minutos):
    if minutos is None:
        return ""
    m = abs(int(minutos))
    t = (f"{m // 1440} d " if m >= 1440 else "") + (f"{(m % 1440) // 60} h " if m >= 60 else "") + f"{m % 60} min"
    return t.strip() + (" después de terminar" if minutos >= 0 else " ANTES de terminar el proceso")
