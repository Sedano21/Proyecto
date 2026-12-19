"""V256 (19-dic-2026): número de orden de fabricación (OF) del parte de producción.

«En los partes, cuando se cierran, añadir número de orden de fabricación; eso lo buscas en SAP para ver los datos,
porque ya está liquidado cuando tenga número de orden de fabricación… y llegue alerta si pasa un día y no registran
orden de fabricación.»

- Al finalizar el parte (o después, mientras está pendiente) se escribe el N° de OF. Se busca primero en las
  liquidaciones que el módulo ya trajo de SAP y, si no está, en SAP (solo lectura: ProductionOrders por su número). Se
  muestran sus datos (producto, cantidades planificada y completada, estado en SAP, lotes) y el parte pasa a LIQUIDADO.
- Si pasa «parte_of_horas_alerta» (24) horas desde que terminó el parte y aún no tiene OF: alerta al Jefe y a los
  Asistentes de Producción (se cierra sola al registrar la OF).
Nada se escribe en SAP."""
import urllib.parse
from datetime import timedelta

from sqlalchemy import select

from ..db import db
from ..models import Liquidation, ProductionReport, now
from . import alerts
from .core import BusinessError, audit, has_perm, param

ESTADOS_SAP = {"boposPlanned": "Planificada", "boposReleased": "Liberada", "boposClosed": "Cerrada",
               "boposCancelled": "Cancelada"}


def _numero(numero):
    n = "".join(ch for ch in str(numero or "").strip() if ch.isdigit())
    if not n:
        raise BusinessError("Escriba el número de la orden de fabricación (OF), solo números.")
    return n


def buscar(numero, sl=None):
    """Datos de la OF: de las liquidaciones traídas de SAP o, si no están, de SAP (solo lectura). None si no existe."""
    n = _numero(numero)
    liqs = list(db().execute(select(Liquidation).where(Liquidation.numero_documento == n)).scalars())
    if liqs:
        l0 = liqs[0]
        return {"numero": n, "fuente": "Liquidaciones traídas de SAP", "producto": l0.product_code,
                "descripcion": l0.product.descripcion if getattr(l0, "product", None) else "",
                "planificada": l0.cantidad_planificada, "completada": round(sum(x.cantidad_completada or 0 for x in liqs), 3),
                "estado_sap": getattr(l0, "estado", "") or "", "fecha": l0.fecha.isoformat() if l0.fecha else "",
                "lotes": sorted({x.lote for x in liqs if x.lote}), "liquidada": True}
    return _de_sap(n, sl)


def _de_sap(n, sl=None):
    from . import sap_sl
    propio = sl is None
    try:
        if propio:
            if not sap_sl.configured():
                return None
            sl = sap_sl.ServiceLayer()
            sl.login()
        r = sl._req("GET", "ProductionOrders?" + urllib.parse.urlencode(
            {"$filter": f"DocumentNumber eq {int(n)}",
             "$select": "AbsoluteEntry,DocumentNumber,ItemNo,ProductDescription,PlannedQuantity,CompletedQuantity,"
                        "ProductionOrderStatus,PostingDate,Warehouse"}, safe="$,'() "))
    except sap_sl.SapConnectionError as e:
        raise BusinessError(f"No se pudo consultar SAP ({e}). Pruebe en unos minutos o use «Traer de SAP» en "
                            "Liquidaciones.") from None
    except BusinessError:
        return None
    finally:
        if propio and sl is not None:
            try:
                sl.logout()
            except Exception:  # noqa: BLE001
                pass
    vals = (r or {}).get("value") or []
    if not vals:
        return None
    po = vals[0]
    completada = float(po.get("CompletedQuantity") or 0)
    return {"numero": n, "fuente": "SAP", "producto": po.get("ItemNo") or "", "descripcion": po.get("ProductDescription") or "",
            "planificada": po.get("PlannedQuantity"), "completada": completada,
            "estado_sap": ESTADOS_SAP.get(po.get("ProductionOrderStatus"), po.get("ProductionOrderStatus") or ""),
            "fecha": (po.get("PostingDate") or "")[:10], "lotes": [], "liquidada": completada > 0}


def asignar(user, r, numero, sl=None):
    """Registra la OF del parte (buscada en SAP) y lo deja LIQUIDADO."""
    if not has_perm(user, "produccion.liquidar"):
        raise BusinessError("Registra la OF Producción (Jefe o Asistente).")
    if r.estado in ("ANULADO", "BLOQUEADO"):
        raise BusinessError(f"El parte está {r.estado.lower()}.")
    if r.estado in ("PROGRAMADO", "EN PROCESO", "PAUSADO"):
        raise BusinessError("Primero finalice el parte.")
    n = _numero(numero)
    datos = buscar(n, sl)
    if datos is None:
        raise BusinessError(f"La OF {n} no está en SAP (ni en las liquidaciones traídas de SAP). Revise el número.")
    otro = db().execute(select(ProductionReport).where(ProductionReport.of == n, ProductionReport.id != r.id,
                                                       ProductionReport.estado != "ANULADO")).scalars().first()
    aviso = []
    if otro is not None:
        aviso.append(f"la OF {n} también está en el parte #{otro.id} ({otro.linea} · {otro.fecha:%d/%m/%Y})")
    if datos.get("producto") and r.product_code and datos["producto"] != r.product_code:
        aviso.append(f"la OF es de {datos['producto']} y el parte de {r.product_code}")
    antes = {"of": r.of, "estado": r.estado}
    r.of = n
    r.estado = "LIQUIDADO"
    r.motivo_estado = ""
    r.indicadores = dict(r.indicadores or {}) | {"of_sap": dict(datos, aviso="; ".join(aviso), ts=now().isoformat())}
    db().flush()
    alerts.close_by_system(f"PARTE_SIN_OF:{r.id}", f"OF {n} registrada")
    audit(user, "PARTE_OF_REGISTRADA", "ProductionReport", r.id, {"antes": antes, "of": n, "sap": datos, "aviso": aviso})
    return datos, aviso


def revisar_sin_of(hoy=None):
    """Partes terminados hace más de «parte_of_horas_alerta» horas sin OF: alerta (una por parte)."""
    horas = float(param("parte_of_horas_alerta", 24) or 24)
    limite = now() - timedelta(hours=horas)
    n = 0
    for r in db().execute(select(ProductionReport).where(ProductionReport.fin_ts.isnot(None),
                                                         ProductionReport.fin_ts <= limite,
                                                         ProductionReport.estado.notin_(("ANULADO", "LIQUIDADO",
                                                                                         "LIQ. EXT. LIQUIDADO")))).scalars():
        if (r.of or "").strip():
            continue
        prod = r.product.descripcion if r.product else ""
        a = alerts.emit("PARTE_SIN_OF", f"Parte sin OF: {r.linea} · {r.product_code} del {r.fecha:%d/%m/%Y}",
                        f"El parte #{r.id} ({r.linea} · {r.product_code} {prod} · lote {r.lote or '—'}) terminó el "
                        f"{r.fin_ts:%d/%m/%Y %H:%M} y pasó más de {horas:g} h sin número de orden de fabricación (OF). "
                        "Liquídelo en SAP y registre la OF en el parte.", "ProductionReport", r.id,
                        dedup_key=f"PARTE_SIN_OF:{r.id}")
        if a is not None:
            n += 1
    return n
