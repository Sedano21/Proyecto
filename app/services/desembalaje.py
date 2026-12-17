"""V82 (29-nov-2026): desembalaje de producto terminado.

Pedido del usuario: «debería poder tener un registro de lo que se desembala; por ejemplo hubo un pedido de PT que fue
rechazado y debe desembalarse para pasar a proceso nuevamente; debe tener una opción de desembalaje y qué lotes».

Flujo:
1. REGISTRADO: Almacén (o quien solicita reempaques) registra el motivo (rechazo del cliente, devolución, etc.), la OV
   o el cliente si aplica, y los lotes de PT que se abren con su cantidad. Elige a qué granel o MP vuelve (se sugiere el
   de la receta del PT) y a qué almacén. Esas unidades quedan retenidas: no se reservan ni se pican.
2. Calidad decide si puede volver a proceso (APROBADO) o no (RECHAZADO, se liberan las unidades).
   Si el parámetro «desembalaje_requiere_calidad» está apagado, pasa directo a APROBADO.
3. EJECUTADO: quien ejecuta reempaques registra los kg recuperados, la merma y el lote resultante. Se descuentan los
   lotes de PT y se crea (o aumenta) el lote de granel o MP en el almacén de destino como PENDIENTE DE REVISIÓN, para
   que Calidad lo libere antes de usarlo.

Trazabilidad: el desembalaje guarda los lotes de origen (con fechas de producción y vencimiento) y el lote resultante;
el lote resultante tiene como origen «DESEMBALAJE-n» y todo queda en la auditoría.
"""
from collections import OrderedDict

from sqlalchemy import select

from ..db import db
from ..models import Product, SalesOrder, StockLot, Unpacking, Warehouse, now
from . import alerts
from .core import BusinessError, audit, has_perm, param

MOTIVOS = OrderedDict([("RECHAZO_CLIENTE", "Pedido rechazado por el cliente"), ("DEVOLUCION", "Devolución"),
                       ("OBSERVACION_CALIDAD", "Observación de Calidad"), ("VENCIMIENTO_PROXIMO", "Vencimiento próximo"),
                       ("STICKER_ILEGIBLE", "Sticker ilegible (no se ve el lote ni la fecha)"),  # V230
                       ("OTRO", "Otro")])
ESTADOS = OrderedDict([("REGISTRADO", "Por decidir Calidad"), ("APROBADO", "Por ejecutar"), ("EJECUTADO", "Ejecutado"),
                       ("RECHAZADO", "No procede")])
PENDIENTES = ("REGISTRADO", "APROBADO")


def retenido(lot):
    """Unidades del lote comprometidas en desembalajes pendientes."""
    if lot is None or lot.id is None:
        return 0.0
    total = 0.0
    for u in db().execute(select(Unpacking).where(Unpacking.estado.in_(PENDIENTES))).scalars():
        if u.estado not in PENDIENTES:  # cambiado en esta sesión y aún no guardado
            continue
        total += sum(float(x.get("cantidad") or 0) for x in (u.lineas or []) if x.get("lot_id") == lot.id)
    return total


def _kg(p, cantidad):
    if p is None:
        return 0.0
    if (p.um or "").upper().startswith("K"):
        return cantidad
    return cantidad * (p.peso_kg or 0)


def registrar(user, motivo, lineas, producto_destino, warehouse_destino, detalle="", ov="", customer_id=None):
    """lineas: [(lot_id, cantidad)] de lotes de PT."""
    if not has_perm(user, "desembalaje.registrar"):
        raise BusinessError("Su rol no registra desembalajes.")
    if motivo not in MOTIVOS:
        raise BusinessError("Elija el motivo del desembalaje.")
    if motivo == "OTRO" and not (detalle or "").strip():
        raise BusinessError("Describa el motivo.")
    dest = db().get(Product, (producto_destino or "").split(" ")[0].strip().upper())
    if dest is None:
        raise BusinessError("Elija el granel o la materia prima a la que vuelve el producto.")
    if (dest.tipo or "").upper() not in ("GR", "MP"):
        raise BusinessError(f"{dest.code} no es granel ni materia prima: el desembalaje devuelve el producto a proceso.")
    wh = db().get(Warehouse, warehouse_destino or "")
    if wh is None:
        raise BusinessError("Elija el almacén al que va lo recuperado.")
    o = None
    if (ov or "").strip():
        o = db().execute(select(SalesOrder).where(SalesOrder.numero == ov.strip())).scalars().first()
        if o is None:
            raise BusinessError(f"La OV {ov.strip()} no existe.")
    filas, kg, vistos = [], 0.0, set()
    from .stock import free_qty
    for lot_id, cant in lineas:
        if str(cant or "").strip() in ("", "0"):  # los lotes en los que no se escribe cantidad no se desembalan
            continue
        lot = db().get(StockLot, int(lot_id)) if str(lot_id or "").isdigit() else None
        if lot is None:
            raise BusinessError("Elija el lote de cada fila.")
        if lot.id in vistos:
            raise BusinessError(f"El lote {lot.lote} está dos veces.")
        vistos.add(lot.id)
        p = lot.product
        if p is None or (p.tipo or "").upper() != "PT":
            raise BusinessError(f"El lote {lot.lote} no es de producto terminado.")
        try:
            q = float(str(cant).replace(",", "."))
        except (TypeError, ValueError):
            raise BusinessError(f"Cantidad no válida para el lote {lot.lote}.") from None
        if q <= 0:
            raise BusinessError(f"Indique cuántas unidades del lote {lot.lote} se desembalan.")
        disponible = free_qty(lot) if lot.estado == "DISPONIBLE" else (lot.cantidad - retenido(lot))
        if q > disponible + 1e-9:
            raise BusinessError(f"El lote {lot.lote} solo tiene {disponible:g} sin reservar ni retener.")
        k = round(_kg(p, q), 3)
        kg += k
        filas.append({"lot_id": lot.id, "product_code": lot.product_code, "lote": lot.lote,
                      "warehouse_code": lot.warehouse_code, "cantidad": q, "kg": k, "estado_lote": lot.estado,
                      "fecha_fab": lot.fecha_fab.isoformat() if lot.fecha_fab else "",
                      "fecha_venc": lot.fecha_venc.isoformat() if lot.fecha_venc else ""})
    if not filas:
        raise BusinessError("Agregue al menos un lote de PT a desembalar.")
    u = Unpacking(motivo=motivo, detalle=(detalle or "").strip(), order_id=o.id if o else None,
                  customer_id=(o.customer_id if o else (int(customer_id) if str(customer_id or "").isdigit() else None)),
                  producto_destino=dest.code, warehouse_destino=wh.code, lineas=filas, kg_teoricos=round(kg, 3),
                  user_id=user.id)
    db().add(u)
    db().flush()
    audit(user, "DESEMBALAJE_REGISTRADO", "Unpacking", u.id, {"motivo": motivo, "lotes": [x["lote"] for x in filas],
                                                              "destino": dest.code, "kg": u.kg_teoricos})
    if param("desembalaje_requiere_calidad", True):
        alerts.emit("DESEMBALAJE_CALIDAD", f"Desembalaje #{u.id}: ¿puede volver a proceso?",
                    f"{MOTIVOS[motivo]} · {len(filas)} lote(s) de PT · {u.kg_teoricos:g} kg → {dest.code}",
                    "Unpacking", u.id, creado_por=user)
    else:
        u.estado = "APROBADO"
        _avisar_ejecucion(u, user)
    return u


def _avisar_ejecucion(u, user):
    alerts.emit("DESEMBALAJE_EJECUTAR", f"Desembalaje #{u.id} por ejecutar",
                f"{len(u.lineas)} lote(s) de PT · {u.kg_teoricos:g} kg → {u.producto_destino} ({u.warehouse_destino})",
                "Unpacking", u.id, creado_por=user)


def decidir_calidad(user, u, aprobar, comentario=""):
    if not has_perm(user, "calidad.liberar"):
        raise BusinessError("Lo decide Calidad.")
    if u.estado != "REGISTRADO":
        raise BusinessError("El desembalaje ya fue revisado.")
    if not aprobar and not (comentario or "").strip():
        raise BusinessError("Indique por qué no puede volver a proceso.")
    u.calidad = {"aprobado": bool(aprobar), "user": user.nombre, "ts": now().isoformat(timespec="minutes"),
                 "comentario": (comentario or "").strip()}
    u.estado = "APROBADO" if aprobar else "RECHAZADO"
    audit(user, "DESEMBALAJE_CALIDAD", "Unpacking", u.id, u.calidad)
    if aprobar:
        _avisar_ejecucion(u, user)
    return u


def ejecutar(user, u, kg_recuperado, lote, merma_kg=None, empaque="", observacion="", fecha_venc=None):
    """Registra el desembalaje hecho: descuenta los lotes de PT y crea el lote de granel o MP (pendiente de revisión)."""
    if not has_perm(user, "desembalaje.ejecutar"):
        raise BusinessError("Lo registra quien ejecuta los reempaques (Producción o Almacén).")
    if u.estado != "APROBADO":
        raise BusinessError("El desembalaje no está por ejecutar.")
    try:
        kg = float(str(kg_recuperado).replace(",", "."))
    except (TypeError, ValueError):
        raise BusinessError("Indique los kg recuperados.") from None
    if kg <= 0:
        raise BusinessError("Indique los kg recuperados.")
    lote = (lote or "").strip().upper()
    if not lote:
        raise BusinessError("Indique el lote del granel o MP recuperado.")
    merma = float(str(merma_kg).replace(",", ".")) if str(merma_kg or "").strip() else max(u.kg_teoricos - kg, 0)
    if merma < 0:
        raise BusinessError("La merma no puede ser negativa.")
    if u.kg_teoricos and kg > u.kg_teoricos * 1.02 + 1e-6:
        raise BusinessError(f"Lo recuperado ({kg:g} kg) supera lo que contenían los PT ({u.kg_teoricos:g} kg).")
    from .stock import add_or_increase_lot
    lotes = []
    for x in u.lineas:
        lot = db().get(StockLot, x["lot_id"])
        if lot is None or lot.cantidad + 1e-9 < x["cantidad"]:
            raise BusinessError(f"El lote {x['lote']} ya no tiene las {x['cantidad']:g} unidades a desembalar.")
        lotes.append((lot, x))
    u.estado = "EJECUTADO"  # primero, para que la retención no cuente al descontar
    for lot, x in lotes:
        lot.cantidad -= x["cantidad"]
        if lot.cantidad_verificada is not None:
            lot.cantidad_verificada = max(lot.cantidad_verificada - x["cantidad"], 0)
    venc = min((lot.fecha_venc for lot, _ in lotes if lot.fecha_venc), default=None) if not fecha_venc else fecha_venc
    nuevo = add_or_increase_lot(u.producto_destino, u.warehouse_destino, lote, kg, "PENDIENTE_REVISION", venc, None,
                                origen=f"DESEMBALAJE-{u.id}")
    u.lot_resultante_id = nuevo.id
    u.ejecucion = {"user": user.nombre, "ts": now().isoformat(timespec="minutes"), "kg_recuperado": kg,
                   "merma_kg": round(merma, 3), "merma_pct": round(100 * merma / u.kg_teoricos, 2) if u.kg_teoricos else None,
                   "lote": lote, "empaque": (empaque or "").strip(), "observacion": (observacion or "").strip()}
    db().flush()
    alerts.emit("STOCK_PENDIENTE_REVISION", f"Lote {lote} recuperado de desembalaje pendiente de liberación",
                f"{u.producto_destino} × {kg:g} kg (desembalaje #{u.id}, de " + ", ".join(x["lote"] for x in u.lineas) + ").",
                "StockLot", nuevo.id, creado_por=user)
    audit(user, "DESEMBALAJE_EJECUTADO", "Unpacking", u.id, {**u.ejecucion, "lot_resultante_id": nuevo.id,
                                                             "lotes_origen": [x["lote"] for x in u.lineas]})
    return nuevo


def anular(user, u, motivo):
    if not has_perm(user, "desembalaje.registrar"):
        raise BusinessError("Su rol no gestiona desembalajes.")
    if u.estado not in PENDIENTES:
        raise BusinessError("Solo se anula un desembalaje pendiente.")
    if not (motivo or "").strip():
        raise BusinessError("Indique el motivo.")
    u.estado = "RECHAZADO"
    u.calidad = dict(u.calidad or {}, anulado={"user": user.nombre, "ts": now().isoformat(timespec="minutes"),
                                               "motivo": motivo.strip()})
    audit(user, "DESEMBALAJE_ANULADO", "Unpacking", u.id, {"motivo": motivo})
    return u


def de_lote(lot):
    """Desembalajes donde participa el lote (como origen o como resultado), para verlos desde el stock."""
    out = []
    for u in db().execute(select(Unpacking).order_by(Unpacking.id.desc())).scalars():
        if u.lot_resultante_id == lot.id or any(x.get("lot_id") == lot.id for x in (u.lineas or [])):
            out.append(u)
    return out
