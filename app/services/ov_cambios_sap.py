"""V205 (16-dic-2026): los cambios de cantidades y productos que Comercial hace en SAP se aplican a la OV del módulo.

«Desde que inicia el picado debe haber una restricción en rojo enorme de lo que se está agregando, restando o cambiando
de la OV que ya está en picking, y alerta a Coordinación de Logística, Líder Operativo, Asistente de Almacén, Jefatura
de Logística, Jefatura de Operaciones y Coordinación de Distribución, porque son cosas que pasan y nos perjudican; e ir
mapeando un reporte de esos cambios.»

- Sin picking iniciado: el cambio se aplica y queda en el reporte.
- Con picking iniciado (en proceso, listo o con algo picado): también se aplica, se avisa (ALTA) a esos perfiles y en
  las pantallas del picking sale un aviso rojo con lo agregado, quitado o cambiado hasta que quien valida lo marca visto.
  Si SAP baja por debajo de lo ya picado, la línea queda en lo picado y el aviso dice cuánto devolver al rack (se corrige
  lo picado y la próxima sincronización aplica el resto). Si todo estaba listo y SAP agrega, se abre el picking de lo
  que falta (misma OV).
- Cada cambio queda en la auditoría como «OV_CAMBIO_SAP» (el reporte se arma de ahí)."""
from datetime import date

from sqlalchemy import select

from ..db import db
from ..models import AuditLog, now
from .core import BusinessError, audit

ACCION = "OV_CAMBIO_SAP"
ROLES = ["COORD_LOGISTICA", "LIDER_ALMACEN", "ASIST_ALMACEN", "JEFE_LOGISTICA", "JEFE_OPERACIONES", "COORD_DISTRIBUCION"]


def picking_iniciado(o):
    from .picking import tasks_of
    return any(t.estado != "PROGRAMADO" for t in tasks_of(o)) or any((l.preparado or 0) > 1e-9 for l in o.lines if l.activa)


def aplicar(o, user, lines, fecha=None, origen=""):
    """Aplica a la OV lo que SAP tiene (lines: [{product_code, cantidad, precio_unitario, …}]). Devuelve el registro del
    cambio o None si no había diferencia de cantidades o productos."""
    from .orders import EDITABLE_ESTADOS, _apply_changes
    if o.estado not in EDITABLE_ESTADOS:
        return None
    actual = {l.product_code: l for l in o.lines if l.activa}
    nuevo = {ln["product_code"]: ln for ln in lines}
    cambios, aplicar_lines = [], []
    for code in sorted(set(actual) | set(nuevo)):
        antes = actual[code].cantidad if code in actual else 0.0
        despues = float(nuevo[code]["cantidad"]) if code in nuevo else 0.0
        picado = (actual[code].preparado or 0) if code in actual else 0.0
        devolver = max(picado - despues, 0.0)
        if abs(antes - despues) > 1e-9:
            cambios.append({"producto": code, "antes": antes, "despues": despues, "picado": picado,
                            "devolver": round(devolver, 6),
                            "tipo": "AGREGADO" if code not in actual else ("QUITADO" if code not in nuevo else
                                                                         ("AUMENTO" if despues > antes else "REDUCCION"))})
        if code in nuevo or picado > 1e-9:
            ln = dict(nuevo[code]) if code in nuevo else {"product_code": code, "cantidad": picado,
                                                           "precio_unitario": actual[code].precio_unitario}
            ln["cantidad"] = max(float(ln["cantidad"]), picado)  # no por debajo de lo picado: se devuelve al rack
            aplicar_lines.append(ln)
    if not cambios:
        return None
    iniciado = picking_iniciado(o)
    ch = {"lines": aplicar_lines}
    if fecha and fecha >= date.today() and fecha != o.fecha_compromiso:
        ch["fecha_compromiso"] = fecha
    try:
        _apply_changes(o, user, ch)
    except BusinessError:
        if "fecha_compromiso" not in ch:
            raise
        ch.pop("fecha_compromiso")
        _apply_changes(o, user, ch)
    detalle = {"ov": o.numero, "oid": o.id, "cliente": o.customer.nombre if o.customer else "", "cambios": cambios,
               "picking_iniciado": iniciado, "origen": origen, "fecha_despacho": o.fecha_compromiso.isoformat()
               if o.fecha_compromiso else "", "visto_por": "", "visto_ts": ""}
    if iniciado:
        detalle["reabierto"] = _reabrir_si_todo_listo(o, user)
        from . import alerts
        resumen = "; ".join(_txt(c) for c in cambios)
        alerts.emit("OV_CAMBIO_SAP_PICKING", f"URGENTE: la OV {o.numero} cambió en SAP con el picking iniciado",
                    f"Cliente {detalle['cliente']}. {resumen}. Revise el picking (aviso en rojo en la pantalla).",
                    "SalesOrder", o.id, prioridad="ALTA", dedup_key=f"OV_CAMBIO_SAP:{o.id}:{now():%Y%m%d%H%M%S}")
    db().add(AuditLog(user_id=user.id if user else None, accion=ACCION, entidad="SalesOrder", entidad_id=o.numero,
                      detalle=detalle))
    db().flush()
    return detalle


def _txt(c):
    t = {"AGREGADO": "se agregó", "QUITADO": "se quitó", "AUMENTO": "aumentó", "REDUCCION": "bajó"}[c["tipo"]]
    s = f"{c['producto']} {t} {c['antes']:g} → {c['despues']:g}"
    if c.get("devolver"):
        s += f" (ya se picaron {c['picado']:g}: devolver {c['devolver']:g} al rack)"
    return s


def _reabrir_si_todo_listo(o, user):
    """Si el picking de la OV ya estaba listo y SAP agregó o aumentó, se abre el picking de lo que falta (misma OV)."""
    from .picking import tasks_of
    from .picking_validacion import _recomendar_faltante
    ts = tasks_of(o)
    falta = any((l.cantidad or 0) - (l.despachado or 0) - (l.preparado or 0) > 1e-9 for l in o.lines if l.activa)
    if not ts or not falta or any(t.estado != "LISTO" for t in ts):
        return False
    from ..models import PickingTask
    base = ts[-1]
    nueva = PickingTask(order_id=o.id, warehouse_code=base.warehouse_code, fecha=max(date.today(), base.fecha),
                        asignados=list(base.asignados or []), reportantes=list(base.reportantes or []),
                        asignado_por=base.asignado_por,
                        observacion=f"Cambio en SAP de la OV {o.numero}: se agregó producto o cantidad; picar lo que falta.")
    db().add(nueva)
    db().flush()
    _recomendar_faltante(nueva)
    return True


def pendientes(orders):
    """Cambios de SAP con el picking iniciado que aún nadie marcó vistos, de esas OV."""
    nums = [o.numero for o in orders]
    if not nums:
        return []
    return [a for a in db().execute(select(AuditLog).where(AuditLog.accion == ACCION, AuditLog.entidad_id.in_(nums))
                                    .order_by(AuditLog.id)).scalars()
            if (a.detalle or {}).get("picking_iniciado") and not (a.detalle or {}).get("visto_por")]


def marcar_visto(user, audit_id):
    from .core import has_perm
    if not (has_perm(user, "picking.validar_final") or has_perm(user, "picking.asignar")):
        raise BusinessError("Lo marca como visto el Líder Operativo, el Asistente o Coordinador de Almacén o Logística.")
    a = db().get(AuditLog, int(audit_id or 0))
    if a is None or a.accion != ACCION:
        raise BusinessError("Cambio no encontrado.")
    a.detalle = dict(a.detalle or {}, visto_por=user.nombre, visto_ts=now().isoformat(timespec="minutes"))
    audit(user, "OV_CAMBIO_SAP_VISTO", "SalesOrder", a.entidad_id, {"cambio": a.id})
    return a


def reporte(desde=None, hasta=None, q=""):
    """Todos los cambios de SAP en OV (reporte)."""
    from datetime import datetime, time
    st = select(AuditLog).where(AuditLog.accion == ACCION).order_by(AuditLog.id.desc())
    if desde:
        st = st.where(AuditLog.ts >= datetime.combine(desde, time.min))
    if hasta:
        st = st.where(AuditLog.ts <= datetime.combine(hasta, time.max))
    q = (q or "").strip().upper()
    out = []
    for a in db().execute(st.limit(2000)).scalars():
        d = a.detalle or {}
        if q and q not in (d.get("ov", "") + " " + d.get("cliente", "")).upper() and \
                not any(q in c.get("producto", "") for c in d.get("cambios", [])):
            continue
        for c in d.get("cambios", []):
            out.append({"ts": a.ts, "ov": d.get("ov", a.entidad_id), "oid": d.get("oid"), "cliente": d.get("cliente", ""),
                        "despacho": d.get("fecha_despacho", ""), "picking": d.get("picking_iniciado"), **c,
                        "txt": _txt(c), "visto": d.get("visto_por", ""), "id": a.id})
    return out
