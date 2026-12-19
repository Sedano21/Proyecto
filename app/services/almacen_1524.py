"""V264 (19-dic-2026): vista sencilla para el almacén 1524 (EXT-002: materia prima y granel).

«¿Dónde está la vista para el supervisor de 1524 para que vea qué está solicitando Producción que le entregue para
producir, o lo que tienen que acomodar, que es MP?»

Dos bloques, en palabras simples:
- LLEVAR A PRODUCCIÓN (sale de mi almacén): solicitudes de traslado abiertas de SAP y del módulo con origen en mi
  almacén, y lo que el plan de producción necesita de MP/GR (plan de materiales).
- RECIBIR Y ACOMODAR (llega a mi almacén): solicitudes de traslado abiertas con destino en mi almacén y lo que
  Producción liquidó en mi almacén (MP/GR que sale de las líneas y hay que ubicar en el rack).
Solo se muestran productos MP, GR e insumos (no PT ni MQ). Solo lectura: no cambia nada."""
from datetime import date, timedelta

from sqlalchemy import select

from ..db import db
from ..models import Liquidation, ModuleTransferRequest, Product, SapTransferRequest, Warehouse
from .stock import product_kind

TIPOS = ("MP", "GR", "INSUMO")


def almacen_de(user):
    """El almacén de materia prima del usuario (EXT-002 en 1524) o el primero con ese uso."""
    w = db().get(Warehouse, (user.almacen or "").strip()) if (user.almacen or "").strip() else None
    if w is not None and w.uso == "MP_INSUMOS":
        return w
    return db().execute(select(Warehouse).where(Warehouse.uso == "MP_INSUMOS").order_by(Warehouse.code)).scalars().first()


def almacenes_mp():
    return list(db().execute(select(Warehouse).where(Warehouse.uso == "MP_INSUMOS").order_by(Warehouse.code)).scalars())


def _kind(code, cache):
    if code not in cache:
        cache[code] = product_kind(db().get(Product, code)) if code else ""
    return cache[code]


def _lineas(lineas, cache, alm, lado):
    out = []
    for l in lineas or []:
        k = _kind(l.get("codigo", ""), cache)
        if k and k not in TIPOS:
            continue
        if l.get(lado) and str(l.get(lado)).upper() != alm.upper():
            continue
        out.append({"codigo": l.get("codigo", ""), "descripcion": l.get("descripcion", ""),
                    "cantidad": l.get("cantidad") or 0, "um": l.get("um", "") or "kg", "tipo": k})
    return out


def _solicitudes(alm, lado, cache):
    """lado = 'origen' (sale de mi almacén) o 'destino' (llega a mi almacén)."""
    out = []
    col = getattr(SapTransferRequest, lado)
    for x in db().execute(select(SapTransferRequest).where(SapTransferRequest.estado == "ABIERTA", col == alm)
                          .order_by(SapTransferRequest.fecha)).scalars():
        ls = _lineas(x.lineas, cache, alm, lado)
        if ls:
            out.append({"fuente": "SAP", "numero": x.docnum, "fecha": x.fecha, "origen": x.origen,
                        "destino": x.destino, "comentarios": x.comentarios, "lineas": ls,
                        "nota": (x.atencion or {}).get("nota", "")})
    col = getattr(ModuleTransferRequest, lado)
    for x in db().execute(select(ModuleTransferRequest).where(col == alm, ModuleTransferRequest.fecha >=
                                                              date.today() - timedelta(days=7))
                          .order_by(ModuleTransferRequest.fecha)).scalars():
        ls = _lineas(x.lineas, cache, alm, lado)
        if ls:
            out.append({"fuente": "Módulo", "numero": (x.sap or {}).get("docnum") or f"M-{x.id}", "fecha": x.fecha,
                        "origen": x.origen, "destino": x.destino, "comentarios": x.comentarios, "lineas": ls,
                        "nota": ""})
    return out


def resumen(user, alm_code=None, desde=None, hasta=None):
    from . import plan_produccion_v72 as pv
    w = db().get(Warehouse, alm_code) if alm_code else almacen_de(user)
    if w is None:
        return None
    alm = w.code
    cache = {}
    desde = desde or date.today()
    hasta = hasta or desde + timedelta(days=6)
    try:
        plan = pv.materiales(desde, hasta)["filas"]
    except Exception:  # noqa: BLE001  el plan es una ayuda: si no se puede calcular, la vista igual se muestra
        plan = []
    plan = [a for a in plan if _kind(a["componente"], cache) in TIPOS and (not a["almacen"] or a["almacen"] == alm)]
    liq = []
    for l in db().execute(select(Liquidation).where(Liquidation.warehouse_code == alm,
                                                    Liquidation.fecha >= date.today() - timedelta(days=3))
                          .order_by(Liquidation.fecha.desc())).scalars():
        if _kind(l.product_code, cache) in TIPOS:
            liq.append(l)
    return {"almacen": w, "desde": desde, "hasta": hasta,
            "llevar": _solicitudes(alm, "origen", cache), "plan": plan,
            "recibir": _solicitudes(alm, "destino", cache), "liquidado": liq}
