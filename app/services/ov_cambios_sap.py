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
- Cada cambio queda en la auditoría como «OV_CAMBIO_SAP» (el reporte se arma de ahí).

V237 (18-dic-2026): «en el ítem que se ha actualizado, ya sea sumado o restado, que se borre todo el progreso y vuelva a
hacer el picking… siempre y cuando no haya pasado ya a pre-guía; en caso que esté en proceso de pre-guía debería salir
alerta urgente si es fecha y cambios de cantidad».
- Sin pre-guía: SOLO de los productos que SAP cambió se borra lo picado (los registros quedan copiados en el historial de
  la tarea y en la auditoría) y se vuelven a picar; la tarea cerrada se reabre (pasa otra vez por la validación). Lo
  demás de la OV no se toca.
- Con pre-guía (por validar, observada o validada): no se borra nada; regla V205 (no por debajo de lo picado) y alerta
  URGENTE a Almacén y Distribución con lo cambiado."""
from datetime import date

from sqlalchemy import select

from ..db import db
from ..models import AuditLog, now
from .core import BusinessError, audit, param

ACCION = "OV_CAMBIO_SAP"
ROLES = ["COORD_LOGISTICA", "LIDER_ALMACEN", "ASIST_ALMACEN", "JEFE_LOGISTICA", "JEFE_OPERACIONES", "COORD_DISTRIBUCION"]


def picking_iniciado(o):
    from .picking import tasks_of
    return any(t.estado != "PROGRAMADO" for t in tasks_of(o)) or any((l.preparado or 0) > 1e-9 for l in o.lines if l.activa)


def aplicar(o, user, lines, fecha=None, origen=""):
    """V253: todo o nada: si algo falla al aplicar el cambio de SAP, no queda lo picado borrado con la OV sin cambiar."""
    with db().begin_nested():
        return _aplicar(o, user, lines, fecha, origen)


def _aplicar(o, user, lines, fecha=None, origen=""):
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
    preguia = en_preguia(o)
    borrados = []
    if iniciado and not preguia and param("ov_cambio_sap_repicar", True):
        borrados = _borrar_picado(o, user, {c["producto"] for c in cambios})
        if borrados:  # lo borrado ya no limita: la OV toma lo de SAP tal cual
            hechos = {b["producto"] for b in borrados}
            aplicar_lines = [ln for ln in aplicar_lines if ln["product_code"] not in hechos or ln["product_code"] in nuevo]
            for ln in aplicar_lines:
                if ln["product_code"] in hechos:
                    ln["cantidad"] = float(nuevo[ln["product_code"]]["cantidad"])
            for c in cambios:
                if c["producto"] in hechos:
                    c["borrado"], c["devolver"] = c["picado"], 0.0
    ch = {"lines": aplicar_lines}
    cambia_fecha = bool(fecha and fecha >= date.today() and fecha != o.fecha_compromiso)
    fecha_antes = o.fecha_compromiso
    if cambia_fecha:
        ch["fecha_compromiso"] = fecha
    try:
        _apply_changes(o, user, ch)
    except BusinessError:
        if "fecha_compromiso" not in ch:
            raise
        ch.pop("fecha_compromiso")
        cambia_fecha = False
        _apply_changes(o, user, ch)
    from .alerts import ovs_del_cliente
    cliente = o.customer.nombre if o.customer else ""
    detalle = {"ov": o.numero, "oid": o.id, "cliente": cliente, "cambios": cambios,
               "picking_iniciado": iniciado, "origen": origen, "fecha_despacho": o.fecha_compromiso.isoformat()
               if o.fecha_compromiso else "", "visto_por": "", "visto_ts": "", "en_preguia": preguia,
               "repicar": [b["producto"] for b in borrados], "ovs_cliente": ovs_del_cliente(o)}
    from . import alerts
    resumen = "; ".join(_txt(c) for c in cambios)
    if preguia:
        fecha_txt = (f" Fecha de despacho: {fecha_antes:%d/%m/%Y} → {o.fecha_compromiso:%d/%m/%Y}."
                     if cambia_fecha and fecha_antes else "")
        alerts.emit("OV_CAMBIO_SAP_PREGUIA", f"URGENTE: la OV {o.numero} cambió en SAP con la pre-guía en proceso",
                    f"{resumen}.{fecha_txt} Lo picado no se borró: corrija la pre-guía y lo picado antes de registrar "
                    "la guía.", "SalesOrder", o.id, prioridad="ALTA",
                    dedup_key=f"OV_CAMBIO_SAP_PG:{o.id}:{now():%Y%m%d%H%M%S}")
    if iniciado:
        if not borrados or any(c["tipo"] in ("AGREGADO", "AUMENTO") for c in cambios):
            detalle["reabierto"] = _reabrir_si_todo_listo(o, user)
        quitados = {c["producto"] for c in cambios if c["tipo"] == "QUITADO"}
        re_picar = [p for p in detalle["repicar"] if p not in quitados]
        devolver = [p for p in detalle["repicar"] if p in quitados]
        extra = ((f" Se borró lo picado de {', '.join(re_picar)}: vuelva a picarlo desde cero (lo demás sigue igual)."
                  if re_picar else "")
                 + (f" Se quitó de la OV {', '.join(devolver)}: devuelva al rack lo que ya se había picado."
                    if devolver else "")) if borrados else " Revise el picking (aviso en rojo en la pantalla)."
        alerts.emit("OV_CAMBIO_SAP_PICKING", f"URGENTE: la OV {o.numero} cambió en SAP con el picking iniciado",
                    f"{resumen}.{extra}", "SalesOrder", o.id, prioridad="ALTA",
                    dedup_key=f"OV_CAMBIO_SAP:{o.id}:{now():%Y%m%d%H%M%S}")
    db().add(AuditLog(user_id=user.id if user else None, accion=ACCION, entidad="SalesOrder", entidad_id=o.numero,
                      detalle=detalle))
    db().flush()
    return detalle


def _descontar_por_liquidar(line, rec):
    """V253: si lo borrado era de un lote anotado del sticker (por liquidar o registrar en SAP), se descuenta de ese lote
    y de su reserva: al volver a anotarlo no se duplica lo que hay que liquidar."""
    from . import alerts
    from .picking import rec_de_lote
    for res in list(line.reservations):
        lot = res.lot
        if res.estado != "ACTIVA" or lot is None or lot.estado != "POR_LIQUIDAR" or not rec_de_lote(rec, lot):
            continue
        q = min(rec.cantidad or 0, res.cantidad or 0)
        res.cantidad = round((res.cantidad or 0) - q, 6)
        lot.cantidad = round(max((lot.cantidad or 0) - q, 0), 6)
        if res.cantidad <= 1e-9:
            from .stock import _release
            res.cantidad = q  # se libera lo que quedaba (la reserva sale de la OV)
            _release(res, "Lo anotado del sticker se borró por un cambio de la OV en SAP")
        if (lot.cantidad or 0) <= 1e-9:
            for k in (f"LOTE_LIQ:{lot.id}", f"LOTE_LIQ_URG:{lot.id}"):
                alerts.close_by_system(k, "Lo anotado se borró por un cambio de la OV en SAP")
        return


def en_preguia(o):
    """V237: la OV ya pasó a pre-guía (por validar, observada o validada; no cuenta la anulada)."""
    pg = o.preguia or {}
    return bool(pg) and pg.get("estado") not in (None, "", "ANULADA")


def _borrar_picado(o, user, productos):
    """V237: borra lo picado SOLO de los productos que SAP cambió (copia de cada registro en el historial de la tarea y en
    la auditoría) y reabre la tarea cerrada para volver a picarlos. Devuelve [{producto, cantidad, registros}]."""
    from ..models import PickingRecord
    from .picking import tasks_of
    from .picking_validacion import _cerrar_aviso
    lineas = [l for l in o.lines if l.activa and l.product_code in productos]
    out, tareas = [], {}
    for l in lineas:
        recs = list(db().execute(select(PickingRecord).where(PickingRecord.line_id == l.id)).scalars())
        if not recs and (l.preparado or 0) <= 1e-9:
            continue
        copia = [{"id": r.id, "tarea": r.task_id, "lote": r.lote, "cantidad": r.cantidad, "bultos": r.bultos,
                  "fp": r.fecha_produccion.isoformat() if r.fecha_produccion else "",
                  "fv": r.fecha_venc.isoformat() if r.fecha_venc else "", "user_id": r.user_id,
                  "ts": r.ts.isoformat(timespec="seconds") if r.ts else ""} for r in recs]
        out.append({"producto": l.product_code, "cantidad": round(l.preparado or 0, 6), "registros": copia})
        for r in recs:
            if r.task_id:
                tareas.setdefault(r.task_id, []).append({"producto": l.product_code, "lote": r.lote,
                                                         "cantidad": r.cantidad})
            _descontar_por_liquidar(l, r)  # V253
            db().delete(r)
        l.preparado = 0.0
    if not out:
        return out
    db().flush()
    ts_txt = now().isoformat(timespec="seconds")
    quien = user.nombre if user else "Sistema (cambio en SAP)"
    for t in tasks_of(o):
        borr = tareas.get(t.id)
        if not borr and t.estado == "LISTO":
            continue
        if borr:
            t.cambios_lote = list(t.cambios_lote or []) + [
                {"ts": ts_txt, "user": quien, "producto": b["producto"], "lote_anterior": b["lote"],
                 "cantidad_anterior": b["cantidad"], "lote_nuevo": "", "cantidad": 0, "motivo": "CAMBIO_SAP",
                 "observacion": "Comercial cambió la OV en SAP: se borró lo picado de este producto para volver a picarlo.",
                 "corregido_por": quien} for b in borr]
        vf = dict(t.validacion_final or {})
        if borr and (t.estado == "LISTO" or vf.get("estado") in ("POR_VALIDAR", "OBSERVADO", "COINCIDE", "VALIDADO")):
            # cerrada o esperando al validador: vuelve a picarse y pasa otra vez por la validación
            anteriores = list(vf.pop("anteriores", []) or [])
            if vf.get("estado"):
                anteriores.append(vf)
            _cerrar_aviso(t, "Cambio en SAP: se vuelve a picar lo cambiado")
            t.validacion_final = {"estado": "", "reabierto_sap": ts_txt, "anteriores": anteriores}
            t.estado, t.fin_ts = "EN_PROCESO", None
    if o.estado == "PREPARADA":
        o.estado = "EN_PREPARACION"
    audit(user, "PICKING_BORRADO_CAMBIO_SAP", "SalesOrder", o.numero, {"borrado": out})
    return out


def _txt(c):
    t = {"AGREGADO": "se agregó", "QUITADO": "se quitó", "AUMENTO": "aumentó", "REDUCCION": "bajó"}[c["tipo"]]
    s = f"{c['producto']} {t} {c['antes']:g} → {c['despues']:g}"
    if c.get("borrado") and c.get("tipo") == "QUITADO":  # V253: se quitó de la OV: no se vuelve a picar
        s += f" (ya se habían picado {c['borrado']:g}: devolverlo al rack)"
    elif c.get("borrado"):
        s += f" (se borró lo picado: {c['borrado']:g}; volver a picar)"
    elif c.get("devolver"):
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


def ov_nuevas(desde=None, hasta=None, q=""):
    """V389: «se que hoy añadieron una OV para despacho mañana; eso es importante tenerlo mapeado y hasta un reporte»: las
    OV que se subieron (o registraron) en el periodo, con su fecha de despacho y con cuántos días de anticipación
    llegaron (0–1 día = de última hora). Va en el mismo reporte de cambios de SAP en las OV."""
    from datetime import datetime, time, timedelta
    from sqlalchemy import select as _sel
    from ..models import SalesOrder
    hoy = date.today()
    desde = desde or hoy - timedelta(days=7)
    st = _sel(SalesOrder).where(SalesOrder.creado_ts >= datetime.combine(desde, time.min),
                                SalesOrder.estado != "CANCELADA").order_by(SalesOrder.creado_ts.desc())
    if hasta:
        st = st.where(SalesOrder.creado_ts <= datetime.combine(hasta, time.max))
    q = (q or "").strip().upper()
    out = []
    for o in db().execute(st.limit(2000)).scalars():
        cli = o.customer.nombre if o.customer else ""
        if q and q not in f"{o.numero} {cli}".upper():
            continue
        dias = (o.fecha_compromiso - o.creado_ts.date()).days if o.fecha_compromiso and o.creado_ts else None
        out.append({"ts": o.creado_ts, "ov": o.numero, "oid": o.id, "cliente": cli, "despacho": o.fecha_compromiso,
                    "dias": dias, "ultima_hora": dias is not None and dias <= 1,
                    "productos": len([l for l in o.lines if l.activa]), "origen": o.origen or ""})
    return out

