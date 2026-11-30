"""V86 (30-nov-2026): solicitudes de traslado de SAP, para la asistente de distribución.

Hoy la asistente entra en SAP a Inventario › Operaciones de stock › Solicitud de traslado.
- Revisa las solicitudes abiertas (por ejemplo, de EXT-002 a ALM-003).
- Con «Copiar a» genera la transferencia de stock y su guía de traslado entre almacenes.
- Le llegan muchas y se pierde: quiere saber cuáles son, sobre todo las de los almacenes externos (lo que se recibe y
  lo que sale).

El módulo hace tres cosas:
1. Lee de SAP las solicitudes (InventoryTransferRequests) y las transferencias de stock (StockTransfers) basadas en
   ellas.
2. Clasifica cada solicitud:
   - RECEPCIÓN: de un almacén externo a uno de la empresa.
   - SALIDA: de la empresa a un almacén externo.
   - INTERNO: el resto.
   Avisa de las nuevas abiertas que tocan un almacén externo (parámetro «almacenes_externos»).
3. Muestra las abiertas para atenderlas y las cerradas con su transferencia y su guía (serie-número de SUNAT).

El «Copiar a» se sigue haciendo en SAP: el módulo no crea la transferencia. Así el número de la guía lo sigue dando SAP
con su localización.
"""
from datetime import date, datetime, timedelta

from sqlalchemy import select

from ..db import db
from ..models import SapTransferRequest, now
from . import alerts
from .core import BusinessError, audit, has_perm, param

TIPOS = {"RECEPCION": "Recepción (de almacén externo)", "SALIDA": "Salida (a almacén externo)", "INTERNO": "Entre almacenes propios"}
OBJ_SOLICITUD = ("1250000001", "InventoryTransferRequest", "dTransferRequest")


def _externos():
    return [str(x).upper() for x in (param("almacenes_externos", ["EXT-"]) or [])]


def es_externo(alm):
    a = (alm or "").upper()
    return any(a == x or (x.endswith("-") and a.startswith(x)) or (x.endswith("*") and a.startswith(x[:-1])) for x in _externos())


def tipo_de(origen, destino):
    if es_externo(origen) and not es_externo(destino):
        return "RECEPCION"
    if es_externo(destino) and not es_externo(origen):
        return "SALIDA"
    return "INTERNO"


def _fecha(v):
    try:
        return date.fromisoformat(str(v)[:10]) if v else None
    except ValueError:
        return None


def guardar(docs, transferencias=()):
    """Guarda las solicitudes leídas de SAP y las cierra con sus transferencias. Devuelve {nuevas, cerradas, avisos}."""
    existentes = {x.docentry: x for x in db().execute(select(SapTransferRequest)).scalars()}
    nuevas, avisos = [], 0
    for d in docs:
        de = int(d.get("DocEntry") or 0)
        if not de:
            continue
        lineas = [{"codigo": ln.get("ItemCode") or "", "descripcion": ln.get("ItemDescription") or "",
                   "cantidad": float(ln.get("Quantity") or 0), "origen": ln.get("FromWarehouseCode") or d.get("FromWarehouse") or "",
                   "destino": ln.get("WarehouseCode") or d.get("ToWarehouse") or ""}
                  for ln in d.get("StockTransferLines") or []]
        origen, destino = d.get("FromWarehouse") or "", d.get("ToWarehouse") or ""
        x = existentes.get(de)
        if x is None:
            x = SapTransferRequest(docentry=de)
            db().add(x)
            existentes[de] = x
            nuevas.append(x)
        x.docnum = str(d.get("DocNum") or "")
        x.fecha = _fecha(d.get("DocDate"))
        x.origen, x.destino, x.tipo = origen, destino, tipo_de(origen, destino)
        x.socio = (d.get("CardName") or "")[:200]
        x.comentarios = d.get("Comments") or ""
        x.lineas = lineas
        x.estado = "CERRADA" if str(d.get("DocumentStatus") or "").lower() in ("bost_close", "c", "closed") else "ABIERTA"
        x.leida_ts = now()
    cerradas = 0
    for t in transferencias:
        bases = {int(ln.get("BaseEntry")) for ln in t.get("StockTransferLines") or []
                 if str(ln.get("BaseType")) in OBJ_SOLICITUD and ln.get("BaseEntry") is not None}
        for de in bases:
            x = existentes.get(de)
            if x is None:
                continue
            guia = (f"{t.get('FolioPrefixString')}-{t.get('FolioNumber')}" if t.get("FolioNumber") else "")
            ya = {str(y.get("docnum")) for y in x.transferencias or []}
            if str(t.get("DocNum")) not in ya:
                x.transferencias = list(x.transferencias or []) + [{"docnum": str(t.get("DocNum") or ""),
                                                                    "docentry": t.get("DocEntry"),
                                                                    "fecha": str(t.get("DocDate") or "")[:10], "guia": guia}]
            if x.estado != "CERRADA":
                x.estado = "CERRADA"
                cerradas += 1
    db().flush()
    for x in nuevas:
        if x.estado == "ABIERTA" and x.tipo != "INTERNO":
            alerts.emit("SOLICITUD_TRASLADO_SAP", f"Solicitud de traslado {x.docnum}: {TIPOS[x.tipo].split(' (')[0].lower()} "
                        f"{x.origen} → {x.destino}",
                        f"{len(x.lineas)} producto(s), {sum(l['cantidad'] for l in x.lineas):,.0f} en total. Atiéndala en SAP "
                        "(Copiar a › Transferencia de stock) y genere la guía.", "SapTransferRequest", x.id,
                        dedup_key=f"SOL_TRASL:{x.docentry}")
            avisos += 1
    return {"nuevas": len(nuevas), "cerradas": cerradas, "avisos": avisos}


def sync(user=None, sl=None, desde=None):
    """Lee de SAP las solicitudes de traslado y las transferencias basadas en ellas que cambiaron en los últimos
    «solicitudes_traslado_dias» días (UpdateDate: incluye las creadas y las cerradas en ese periodo)."""
    from . import sap_sl
    desde = desde or (date.today() - timedelta(days=int(param("solicitudes_traslado_dias", 60) or 60)))
    propio = sl is None
    sl = sl or sap_sl.ServiceLayer()
    try:
        if propio:
            sl.login()
        docs = sl.get_all("InventoryTransferRequests", {
            "$filter": f"UpdateDate ge '{desde.isoformat()}'",
            "$select": "DocEntry,DocNum,DocDate,FromWarehouse,ToWarehouse,DocumentStatus,CardName,Comments,StockTransferLines"})
        trs = sl.get_all("StockTransfers", {
            "$filter": f"UpdateDate ge '{desde.isoformat()}'",
            "$select": "DocEntry,DocNum,DocDate,FolioPrefixString,FolioNumber,StockTransferLines"})
    finally:
        if propio:
            sl.logout()
    r = guardar(docs, trs)
    if user is not None:
        audit(user, "SAP_SOLICITUDES_TRASLADO", "SapTransferRequest", "", r)
    return r


def listar(estado="ABIERTA", tipo="", q="", desde=None, hasta=None):
    qy = select(SapTransferRequest)
    if estado:
        qy = qy.where(SapTransferRequest.estado == estado)
    if tipo:
        qy = qy.where(SapTransferRequest.tipo == tipo)
    if desde:
        qy = qy.where(SapTransferRequest.fecha >= desde)
    if hasta:
        qy = qy.where(SapTransferRequest.fecha <= hasta)
    filas = list(db().execute(qy.order_by(SapTransferRequest.fecha.desc(), SapTransferRequest.docentry.desc())).scalars())
    q = (q or "").strip().lower()
    if q:
        filas = [x for x in filas if q in " ".join([x.docnum, x.origen, x.destino, x.socio, x.comentarios]
                                                   + [l["codigo"] + " " + l["descripcion"] for l in x.lineas or []]
                                                   + [t.get("guia", "") for t in x.transferencias or []]).lower()]
    return filas


def resumen():
    abiertas = listar("ABIERTA")
    return {"abiertas": len(abiertas), "recepcion": sum(1 for x in abiertas if x.tipo == "RECEPCION"),
            "salida": sum(1 for x in abiertas if x.tipo == "SALIDA"),
            "antiguas": sum(1 for x in abiertas if x.fecha and x.fecha < date.today() - timedelta(days=2))}


def anotar(user, x, nota):
    """La asistente deja una nota (p. ej. «se atiende mañana con la unidad X»)."""
    if not (has_perm(user, "distribucion.programar") or has_perm(user, "guias.sunat_cargar") or has_perm(user, "distribucion.ver")):
        raise BusinessError("Las solicitudes de traslado las atiende Distribución.")
    nota = (nota or "").strip()
    if not nota:
        raise BusinessError("Escriba la nota.")
    x.atencion = {"user": user.nombre, "ts": datetime.now().isoformat(timespec="minutes"), "nota": nota}
    audit(user, "SOLICITUD_TRASLADO_NOTA", "SapTransferRequest", x.id, {"nota": nota})
    return x
