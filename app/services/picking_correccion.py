"""V181 (15-dic-2026): quienes validan el picking (Líder Operativo, Coordinador o Asistente de Almacén, Jefe o
Coordinador de Logística) corrigen al final lo que picaron los auxiliares: el lote y la cantidad de cada registro.

- Cuándo: con el picking «por validar», y también si salió «coincide» o ya se validó, mientras la pre-guía no esté
  validada por Distribución (después ya es la guía). V184: también mientras los auxiliares pican (lo registrado en
  tiempo real, desde la tabla MANUAL).
- Qué: el lote (otro lote válido del mismo producto y almacén) y/o la cantidad, con motivo obligatorio.
- El sistema ajusta la reserva, lo picado y el avance; queda en el historial de cambios de lote y en la auditoría; si la
  OV ya tenía pre-guía, se vuelve a generar con lo corregido. Los auxiliares no editan lo ya registrado.
"""
from sqlalchemy import select

from ..db import db
from ..models import PickingRecord, now
from . import lotes as _lotes
from .core import BusinessError, audit, has_perm

PERM = "picking.validar_final"
MOTIVO = "CORRECCION"


def puede_corregir(t):
    """(bool, motivo) según el momento del picking y de la pre-guía."""
    vf = (t.validacion_final or {}).get("estado", "")
    o = t.order
    if o.estado not in ("EVALUADA", "EN_PREPARACION", "PREPARADA"):
        return False, "La OV ya salió o está cerrada."
    if ((o.preguia or {}).get("estado") or "") == "VALIDADA":
        return False, "La pre-guía ya fue validada por Distribución: ya es la guía."
    if vf == "POR_VALIDAR" or (t.estado == "LISTO" and vf in ("COINCIDE", "VALIDADO")):
        return True, ""
    if t.estado == "EN_PROCESO":  # V184: también mientras pican, desde la tabla MANUAL (lo registrado en tiempo real)
        return True, ""
    return False, "Aún no se ha picado: se corrige lo ya registrado."


def corregir(t, user, record_id, lote, cantidad, motivo):
    from .picking import bultos_de, tomar_lote
    from .picking_validacion import _objetivo, diferencias
    from ..models import StockLot
    from .stock import _release
    if not has_perm(user, PERM):
        raise BusinessError("Corrigen lo picado quienes validan: Líder Operativo, Coordinador o Asistente de Almacén, "
                            "Jefe o Coordinador de Logística.")
    ok, porque = puede_corregir(t)
    if not ok:
        raise BusinessError(porque)
    motivo = (motivo or "").strip()
    if not motivo:
        raise BusinessError("Indique el motivo de la corrección.")
    rec = db().get(PickingRecord, int(record_id or 0))
    if rec is None or rec.task_id != t.id:
        raise BusinessError("Registro no encontrado en este picking.")
    try:
        q2 = float(cantidad)
    except (TypeError, ValueError):
        raise BusinessError("Cantidad inválida.") from None
    if q2 < 0:
        raise BusinessError("Cantidad inválida.")
    line = rec.line
    q1, lote1 = rec.cantidad or 0, rec.lote
    lote2 = (lote or "").strip() or lote1
    if _lotes.misma(lote1, lote2) and abs(q2 - q1) <= 1e-9:
        raise BusinessError("No hay nada que corregir: es el mismo lote y la misma cantidad.")
    obj = _objetivo(line)
    total = (line.preparado or 0) - q1 + q2
    if total > obj + 1e-9:
        raise BusinessError(f"De {line.product_code} se pidieron {obj:g}: con esta corrección se picarían {total:g}.")
    if t.estado == "LISTO" and total < min(line.preparado or 0, obj) - 1e-9 and t.order.decision_parcial != "APROBADA":
        raise BusinessError(f"La OV ya pasó como completa: con esta corrección faltarían {obj - total:g} de "
                            f"{line.product_code} y saldría con menos de lo pedido sin saldo reprogramado. Complete con "
                            "otro lote o avise al ejecutivo.")
    db().refresh(line, with_for_update=True)  # V173
    r0 = sum(r.cantidad or 0 for r in line.reservations if r.estado == "ACTIVA")
    # 1) se quita lo registrado (lo picado y su reserva en ese lote)
    line.preparado = max((line.preparado or 0) - q1, 0)
    res = next((r for r in sorted(line.reservations, key=lambda r: -r.id) if r.estado == "ACTIVA" and r.lot is not None
                and r.lot.warehouse_code == t.warehouse_code and _lotes.misma(r.lot.lote, lote1)), None)
    if res is not None:
        if (res.cantidad or 0) <= q1 + 1e-9:
            _release(res, f"Corrección del picking por {user.nombre}")
        else:
            res.cantidad -= q1
    db().delete(rec)
    db().flush()
    # 2) se registra lo corregido (mismas reglas que al picar: lote válido, disponible, máximo de lotes del cliente)
    lot2 = None
    if q2 > 1e-9:
        n = len(t.cambios_lote or [])
        # V184: lo recomendado de los otros lotes de la línea (aún por picar) no se toca: la corrección solo mueve lo
        # registrado (ya se liberó arriba); tomar_lote lo bajaría otra vez
        antes = {r.id: (r.estado, r.cantidad, r.motivo_liberacion) for r in line.reservations}
        tomar_lote(t, user, line, lote2, q2)
        # solo se devuelve lo que tomar_lote bajó de más: la línea queda con lo reservado antes, menos lo quitado, más lo
        # corregido, sin pasar de lo pedido
        meta = min(r0 - q1 + q2, max(obj, (line.preparado or 0) + q2))
        falta = meta - sum(r.cantidad or 0 for r in line.reservations if r.estado == "ACTIVA")
        for r in sorted(line.reservations, key=lambda r: r.id):
            if falta <= 1e-9:
                break
            if r.id not in antes or r.lot is None or _lotes.misma(r.lot.lote, lote2):
                continue
            est0, cant0, mot0 = antes[r.id]
            if est0 != "ACTIVA":
                continue
            actual = (r.cantidad or 0) if r.estado == "ACTIVA" else 0.0
            x = min(max(cant0 - actual, 0), falta)
            if x <= 1e-9:
                continue
            if r.estado != "ACTIVA":
                r.estado, r.cantidad, r.motivo_liberacion = "ACTIVA", 0.0, mot0
            r.cantidad = (r.cantidad or 0) + x
            falta -= x
        t.cambios_lote = list(t.cambios_lote or [])[:n]  # el cambio queda como corrección (abajo), no como otro lote
        lot2 = next((x for x in db().execute(select(StockLot).where(StockLot.product_code == line.product_code,
                                                                    StockLot.warehouse_code == t.warehouse_code)).scalars()
                     if _lotes.misma(x.lote, lote2) and (x.cantidad or 0) > 0), None)
        line.preparado = (line.preparado or 0) + q2
        db().add(PickingRecord(order_id=t.order_id, line_id=line.id, task_id=t.id, lote=lot2.lote, cantidad=q2,
                               bultos=bultos_de(line.product, q2), fecha_produccion=lot2.fecha_fab,
                               fecha_venc=lot2.fecha_venc, comentario=f"Corregido por {user.nombre}: {motivo}"[:250],
                               user_id=user.id))
    cambio = {"ts": now().isoformat(timespec="seconds"), "user": user.nombre, "producto": line.product_code,
              "lote_anterior": lote1, "cantidad_anterior": q1, "lote_nuevo": lot2.lote if lot2 else "", "cantidad": q2,
              "motivo": MOTIVO, "observacion": motivo, "corregido_por": user.nombre}
    t.cambios_lote = list(t.cambios_lote or []) + [cambio]
    db().flush()
    vf = dict(t.validacion_final or {})
    if vf.get("estado") == "POR_VALIDAR":
        vf["diferencias"] = diferencias(t)
        t.validacion_final = vf
    o = t.order
    if o.estado == "PREPARADA" and o.preguia:  # la pre-guía se rehace con lo corregido (aún no la valida Distribución)
        from . import guides
        guides.generate(o, user)
    audit(user, "PICKING_CORREGIDO", "SalesOrder", o.numero, dict(cambio, tarea=t.id))
    return cambio
