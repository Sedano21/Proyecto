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
PERM_AUTORIZA = "picking.autorizar_correccion"  # V195
MOTIVO = "CORRECCION"


def puede_corregir(t):
    """(bool, motivo) según el momento del picking y de la pre-guía."""
    vf = (t.validacion_final or {}).get("estado", "")
    o = t.order
    from .stock import ORDEN_ESTADOS_CERRADOS
    if o.estado in ORDEN_ESTADOS_CERRADOS:  # V235: solo si ya salió o se cerró (no por un cambio de estado de SAP)
        return False, "La OV ya salió o está cerrada."
    if ((o.preguia or {}).get("estado") or "") == "VALIDADA":
        return False, "La pre-guía ya fue validada por Distribución: ya es la guía."
    if vf == "POR_VALIDAR" or (t.estado == "LISTO" and vf in ("COINCIDE", "VALIDADO")):
        return True, ""
    if t.estado == "EN_PROCESO":  # V184: también mientras pican, desde la tabla MANUAL (lo registrado en tiempo real)
        return True, ""
    return False, "Aún no se ha picado: se corrige lo ya registrado."


def corregir(t, user, record_id, lote, cantidad, motivo, fp=None, fv=None, _auxiliar=False):
    """Corrige un registro del picking: lote y/o cantidad (V181) y, V195, la FP y la FV del sticker (solo en el registro
    del picking y la pre-guía; el lote del sistema, que viene de SAP, no se toca)."""
    from .picking import bultos_de, tomar_lote
    from .picking_validacion import _objetivo, diferencias
    from ..models import StockLot
    if not _auxiliar and not (has_perm(user, PERM) or has_perm(user, PERM_AUTORIZA)):
        raise BusinessError("Corrigen lo picado quienes validan o autorizan: Líder Operativo, Coordinador o Supervisor de "
                            "Almacén, Jefe de Logística o Jefe de Operaciones.")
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
    if fp and fv and fv <= fp:
        raise BusinessError("La fecha de vencimiento debe ser posterior a la de producción.")
    cambia_fechas = (fp is not None and fp != rec.fecha_produccion) or (fv is not None and fv != rec.fecha_venc)
    if _lotes.misma(lote1, lote2) and abs(q2 - q1) <= 1e-9:
        if not cambia_fechas:
            raise BusinessError("No hay nada que corregir: es el mismo lote, la misma cantidad y las mismas fechas.")
        # V195: solo cambian la FP o la FV del sticker
        antes_f = (rec.fecha_produccion, rec.fecha_venc)
        rec.fecha_produccion = fp or rec.fecha_produccion
        rec.fecha_venc = fv or rec.fecha_venc
        rec.comentario = (f"{rec.comentario} · fechas corregidas por {user.nombre}: {motivo}".strip(" ·"))[:250]
        cambio = {"ts": now().isoformat(timespec="seconds"), "user": user.nombre, "producto": rec.line.product_code,
                  "lote_anterior": lote1, "cantidad_anterior": q1, "lote_nuevo": lote1, "cantidad": q1, "motivo": MOTIVO,
                  "observacion": f"FP/FV: {_f(antes_f[0])}/{_f(antes_f[1])} → {_f(rec.fecha_produccion)}/"
                                 f"{_f(rec.fecha_venc)}. {motivo}", "corregido_por": user.nombre}
        t.cambios_lote = list(t.cambios_lote or []) + [cambio]
        _despues(t, user, cambio)
        return cambio
    obj = _objetivo(line)
    total = (line.preparado or 0) - q1 + q2
    if total > obj + 1e-9:
        raise BusinessError(f"De {line.product_code} se pidieron {obj:g}: con esta corrección se picarían {total:g}.")
    if t.estado == "LISTO" and total < min(line.preparado or 0, obj) - 1e-9 and t.order.decision_parcial != "APROBADA":
        raise BusinessError(f"La OV ya pasó como completa: con esta corrección faltarían {obj - total:g} de "
                            f"{line.product_code} y saldría con menos de lo pedido sin saldo reprogramado. Complete con "
                            "otro lote o avise al ejecutivo.")
    quien = rec.user_id  # V194: lo picado sigue siendo de quien lo picó
    db().refresh(line, with_for_update=True)  # V173
    # 1) se quita lo registrado. V199: su reserva queda como lote recomendado (aún por picar): la línea conserva lo que
    # tenía reservado; así, al eliminar, se puede volver a picar, y al corregir, tomar_lote mueve solo lo necesario
    # V279: el lote «anotado» (por liquidar o por trasladar en SAP) tiene como cantidad justo lo picado: si el registro
    # era de ese lote, al quitarlo baja lo anotado y su reserva (antes, al editar, salía «solo se pueden tomar 0»)
    from .picking import rec_de_lote
    pl1 = next((x for x in _por_liquidar(t, line) if _lotes.misma(x.lote, lote1) and rec_de_lote(rec, x)), None)
    line.preparado = max((line.preparado or 0) - q1, 0)
    db().delete(rec)
    db().flush()
    if pl1 is not None:
        pl1.cantidad = max((pl1.cantidad or 0) - q1, 0)
        _bajar_reserva(line, pl1, q1)
    # 2) se registra lo corregido (mismas reglas que al picar: lote válido, disponible, máximo de lotes del cliente)
    lot2 = None
    if q2 > 1e-9:
        n = len(t.cambios_lote or [])
        # V279: el mismo lote anotado (o un lote que solo está anotado en este almacén): sube lo anotado y su reserva
        pl2 = pl1 if pl1 is not None and _lotes.misma(lote1, lote2) else None
        if pl2 is None and not any(_lotes.misma(x.lote, lote2) and (x.cantidad or 0) > 0 and x.estado != "POR_LIQUIDAR"
                                   for x in db().execute(select(StockLot).where(
                                       StockLot.product_code == line.product_code,
                                       StockLot.warehouse_code == t.warehouse_code)).scalars()):
            pl2 = next((x for x in _por_liquidar(t, line) if _lotes.misma(x.lote, lote2)), None)
        if pl2 is not None:
            pl2.cantidad = (pl2.cantidad or 0) + q2
            _subir_reserva(line, pl2, q2)
            lot2 = pl2
        else:
            tomar_lote(t, user, line, lote2, q2)
        t.cambios_lote = list(t.cambios_lote or [])[:n]  # el cambio queda como corrección (abajo), no como otro lote
        lot2 = lot2 or next((x for x in db().execute(select(StockLot).where(StockLot.product_code == line.product_code,
                                                                            StockLot.warehouse_code == t.warehouse_code)).scalars()
                             if _lotes.misma(x.lote, lote2) and (x.cantidad or 0) > 0), None)
        line.preparado = (line.preparado or 0) + q2
        db().add(PickingRecord(order_id=t.order_id, line_id=line.id, task_id=t.id, lote=lot2.lote, cantidad=q2,
                               bultos=bultos_de(line.product, q2), fecha_produccion=fp or lot2.fecha_fab,
                               fecha_venc=fv or lot2.fecha_venc, comentario=f"Corregido por {user.nombre}: {motivo}"[:250],
                               user_id=quien or user.id))
    cambio = {"ts": now().isoformat(timespec="seconds"), "user": user.nombre, "producto": line.product_code,
              "lote_anterior": lote1, "cantidad_anterior": q1, "lote_nuevo": lot2.lote if lot2 else "", "cantidad": q2,
              "motivo": MOTIVO, "observacion": motivo, "corregido_por": user.nombre}
    t.cambios_lote = list(t.cambios_lote or []) + [cambio]
    _despues(t, user, cambio)
    return cambio


def _f(d):
    return d.strftime("%d/%m/%Y") if d else "—"


def _por_liquidar(t, line):
    from ..models import StockLot
    return list(db().execute(select(StockLot).where(StockLot.product_code == line.product_code,
                                                     StockLot.warehouse_code == t.warehouse_code,
                                                     StockLot.estado == "POR_LIQUIDAR")).scalars())


def _bajar_reserva(line, lot, q):
    from .stock import _release
    r = next((r for r in line.reservations if r.estado == "ACTIVA" and r.lot_id == lot.id), None)
    if r is None:
        return
    if (r.cantidad or 0) - q <= 1e-9:
        _release(r, "Corrección del picking: se quitó lo anotado")
    else:
        r.cantidad -= q


def _subir_reserva(line, lot, q):
    from ..models import Reservation
    r = next((r for r in line.reservations if r.estado == "ACTIVA" and r.lot_id == lot.id), None)
    if r is None:
        r = Reservation(ov_line_id=line.id, lot_id=lot.id, cantidad=0, estado="ACTIVA")
        db().add(r)
        line.reservations.append(r)
    r.cantidad = (r.cantidad or 0) + q


def _despues(t, user, cambio):
    from .picking_validacion import diferencias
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


# ------------------------------------------------------------------ V195: el auxiliar pide, el responsable autoriza
def _fecha(x):
    from datetime import date
    if x in (None, ""):
        return None
    if isinstance(x, date):
        return x
    return date.fromisoformat(str(x)[:10])


def solicitar(t, user, record_id, lote="", cantidad=None, fp=None, fv=None, motivo=""):
    """V195: «editar lo ya guardado en picking bajo autorización»: quien picó pide corregir el lote, la cantidad, la FP o la
    FV de un registro; lo autoriza el Líder Operativo, el Coordinador o Supervisor de Almacén, el Jefe de Logística o el
    Jefe de Operaciones (cualquiera de ellos)."""
    from .picking import _es_asignado
    from . import alerts
    if not _es_asignado(t, user):
        raise BusinessError("Este picking no le fue asignado.")
    ok, porque = puede_corregir(t)
    if not ok:
        raise BusinessError(porque)
    rec = db().get(PickingRecord, int(record_id or 0))
    if rec is None or rec.task_id != t.id:
        raise BusinessError("Registro no encontrado en este picking.")
    motivo = (motivo or "").strip()
    if not motivo:
        raise BusinessError("Indique el motivo (qué cambió a último momento).")
    lote = (lote or "").strip()
    q = float(cantidad) if cantidad not in (None, "") else None
    fp, fv = _fecha(fp), _fecha(fv)
    if fp and fv and fv <= fp:
        raise BusinessError("La fecha de vencimiento debe ser posterior a la de producción.")
    cambia = ((lote and not _lotes.misma(lote, rec.lote)) or (q is not None and abs(q - (rec.cantidad or 0)) > 1e-9)
              or (fp and fp != rec.fecha_produccion) or (fv and fv != rec.fecha_venc))
    if not cambia:
        raise BusinessError("No hay nada que corregir: indique el lote, la cantidad o las fechas correctas.")
    if any(x.get("estado") == "PENDIENTE" and x.get("record_id") == rec.id for x in t.solicitudes or []):
        raise BusinessError("Ese registro ya tiene una corrección pendiente de autorizar.")
    sol = {"id": len(t.solicitudes or []) + 1, "record_id": rec.id, "producto": rec.line.product_code,
           "lote_actual": rec.lote, "cantidad_actual": rec.cantidad,
           "fp_actual": rec.fecha_produccion.isoformat() if rec.fecha_produccion else "",
           "fv_actual": rec.fecha_venc.isoformat() if rec.fecha_venc else "",
           "lote": lote or rec.lote, "cantidad": q if q is not None else rec.cantidad,
           "fp": fp.isoformat() if fp else "", "fv": fv.isoformat() if fv else "", "motivo": motivo,
           "estado": "PENDIENTE", "user": user.nombre, "user_id": user.id, "ts": now().isoformat(timespec="seconds")}
    t.solicitudes = list(t.solicitudes or []) + [sol]
    alerts.emit("PICKING_CORRECCION_SOLICITADA", f"Autorizar corrección del picking de la OV {t.order.numero}",
                f"{user.nombre} pide corregir {sol['producto']} lote {rec.lote} × {rec.cantidad:g} → lote {sol['lote']} × "
                f"{sol['cantidad']:g}" + (f", FP {sol['fp']}" if sol["fp"] else "") + (f", FV {sol['fv']}" if sol["fv"] else "")
                + f". Motivo: {motivo}.", "PickingTask", t.id, prioridad="ALTA",
                extra_users=[t.asignado_por] if t.asignado_por else None, creado_por=user,
                dedup_key=f"PICK_CORR:{t.id}:{sol['id']}")
    audit(user, "PICKING_CORRECCION_SOLICITADA", "SalesOrder", t.order.numero, dict(sol, tarea=t.id))
    return sol


def resolver(t, user, sol_id, aprobar, comentario=""):
    """V195: autoriza (se aplica la corrección) o rechaza (con motivo) la solicitud del auxiliar."""
    from . import alerts
    if not has_perm(user, PERM_AUTORIZA):
        raise BusinessError("Autoriza el Líder Operativo, el Coordinador o Supervisor de Almacén, el Jefe de Logística o el "
                            "Jefe de Operaciones.")
    sols = [dict(x) for x in t.solicitudes or []]
    sol = next((x for x in sols if x.get("id") == int(sol_id or 0)), None)
    if sol is None or sol.get("estado") != "PENDIENTE":
        raise BusinessError("Esa solicitud ya no está pendiente.")
    comentario = (comentario or "").strip()
    if aprobar:
        corregir(t, user, sol["record_id"], sol["lote"], sol["cantidad"],
                 f"Autorizado a pedido de {sol['user']}: {sol['motivo']}" + (f" ({comentario})" if comentario else ""),
                 _fecha(sol.get("fp")), _fecha(sol.get("fv")))
    elif not comentario:
        raise BusinessError("Indique por qué se rechaza.")
    sol.update({"estado": "AUTORIZADA" if aprobar else "RECHAZADA", "resuelto_por": user.nombre,
                "resuelto_ts": now().isoformat(timespec="seconds"), "comentario": comentario})
    t.solicitudes = sols
    alerts.close_by_system(f"PICK_CORR:{t.id}:{sol['id']}", f"{'Autorizada' if aprobar else 'Rechazada'} por {user.nombre}")
    alerts.emit("PICKING_CORRECCION_RESUELTA",
                f"Corrección del picking de la OV {t.order.numero} {'autorizada' if aprobar else 'rechazada'}",
                f"{user.nombre} {'autorizó' if aprobar else 'rechazó'} la corrección de {sol['producto']} lote "
                f"{sol['lote_actual']}." + (f" {comentario}" if comentario else ""), "PickingTask", t.id,
                extra_users=[sol["user_id"]], creado_por=user)
    audit(user, "PICKING_CORRECCION_" + ("AUTORIZADA" if aprobar else "RECHAZADA"), "SalesOrder", t.order.numero,
          dict(sol, tarea=t.id))
    return sol



# ------------------------------------------------------------------ V199: el auxiliar edita lo que picó mientras pica
def editar_auxiliar(t, user, record_id, lote="", cantidad=None):
    """V199: «a los auxiliares les debe salir un botón para editar (escáner y manual): ven lo que ya picaron y pueden
    eliminar el lote y la cantidad, o cambiar el lote (solo lotes de ese producto) y la cantidad». Directo mientras pican
    (antes de «Todo listo»); después se pide autorización (V195). Queda en el historial de ediciones que ven el Líder
    Operativo y el Asistente de Almacén. Cantidad 0 = eliminar."""
    from .picking import _es_asignado
    if not _es_asignado(t, user):
        raise BusinessError("Este picking no le fue asignado.")
    if t.estado != "EN_PROCESO" or (t.validacion_final or {}).get("estado") == "POR_VALIDAR":
        raise BusinessError("Ya marcó «Todo listo»: para cambiar lo picado pida la corrección (la autoriza el Líder).")
    rec = db().get(PickingRecord, int(record_id or 0))
    if rec is None or rec.task_id != t.id:
        raise BusinessError("Registro no encontrado en este picking.")
    q = rec.cantidad if cantidad in (None, "") else float(cantidad)
    if q < 0:
        raise BusinessError("Cantidad inválida.")
    motivo = "Eliminado por el auxiliar mientras picaba" if q <= 1e-9 else "Editado por el auxiliar mientras picaba"
    cambio = corregir(t, user, rec.id, (lote or "").strip() or rec.lote, q, motivo, _auxiliar=True)
    t.cambios_lote = [dict(c, auxiliar=True) if c is cambio or c == cambio else c for c in t.cambios_lote or []]
    return cambio
