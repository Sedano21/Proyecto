"""Programación del picking por persona (observaciones al demo v0.6, Líder Operativo y Supervisor de Almacén).

- Al quedar una OV lista para preparar, el sistema preprograma el picking por almacén (fecha y auxiliar propuesto
  según la carga del día) y avisa al Líder Operativo y al Coordinador del almacén, que ven el detalle (tipo, cantidad,
  lote, mercadería, auxiliar asignado) y pueden reasignarlo a otra persona o a un grupo.
- El auxiliar recibe su programación diaria y semanal; durante el picking registra lo que antes llenaba a mano en el
  formato 'Seguimiento de control de despacho de producto terminado' (despachado, lote, fecha de producción y fecha de
  vencimiento), sube foto al iniciar y al dejar todo listo para trasladar al despacho.
- La dotación por almacén sale de los usuarios activos con su almacén asignado (1560: auxiliares, líderes y
  montacarguistas; 1524: auxiliar y montacarguista).
"""
from collections import Counter
from datetime import date, timedelta

from sqlalchemy import select

from ..db import db
from ..models import PickingRecord, PickingTask, SalesOrder, User, now
from . import alerts
from .core import BusinessError, audit, has_perm, param, wh_in

ROLES_PICKING = ("AUX_ALMACEN", "AUX_DESPACHO", "LIDER_ALMACEN", "ASIST_ALMACEN", "MONTACARGUISTA")
# obs. demo v0.7: el prepicking propone al auxiliar de almacén o de despacho del almacén donde está el pedido
ROLES_PROPUESTA = ("AUX_ALMACEN", "AUX_DESPACHO")
# motivo del cambio de lote en el picking -> (texto, estado en que queda el lote original o None si sigue disponible)
MOTIVOS_CAMBIO_LOTE = {
    "ROTURA": ("Rotura o dañado", "OBSERVADO"),
    "INFESTACION": ("Infestación", "OBSERVADO"),
    "CONTAMINACION": ("Contaminación", "OBSERVADO"),
    "DIFICIL_ACCESO": ("Difícil acceso (lote en buen estado, no se picó)", None),
    # V165: lo ideal es un solo lote por producto, pero se puede completar con otro lote del mismo producto
    "LOTE_AGOTADO": ("Se acabó el lote reservado: se completa con otro lote del mismo producto", None),
}


def staff(warehouse_code, roles=ROLES_PICKING):
    """Personal operativo activo del almacén."""
    q = select(User).where(User.activo.is_(True), User.role_code.in_(roles)).order_by(User.role_code, User.nombre)
    return [u for u in db().execute(q).scalars() if u.almacen and wh_in(warehouse_code, [u.almacen])]


def _fecha_programada(order, hoy=None):
    hoy = hoy or date.today()
    antes = int(param("dias_picking_antes_despacho", 1) or 0)
    f = max(hoy, order.fecha_compromiso - timedelta(days=antes))
    from .dias_no_laborables import es_no_laborable, siguiente_habil  # V27: el almacén no labora ese día
    return siguiente_habil("Almacén", f) if es_no_laborable("Almacén", f) else f


def _warehouses(order):
    whs = []
    for l in order.lines:
        for r in l.reservations:
            if r.estado == "ACTIVA" and r.lot.warehouse_code not in whs:
                whs.append(r.lot.warehouse_code)
    return whs


def tasks_of(order):
    return list(db().execute(select(PickingTask).where(PickingTask.order_id == order.id).order_by(PickingTask.id)).scalars())


def preschedule(order, user=None, hoy=None):
    """Preprograma el picking de la OV (una tarea por almacén) con el auxiliar de menor carga ese día."""
    from .orders import ready_for_preparation
    if not ready_for_preparation(order):
        return []
    existentes = {t.warehouse_code for t in tasks_of(order)}
    nuevas = []
    for wh in _warehouses(order):
        if wh in existentes:
            continue
        fecha = _fecha_programada(order, hoy)
        from .shifts import filter_on_shift  # marcha blanca: solo personal en turno (incluye refuerzos)
        auxs = filter_on_shift(staff(wh, ROLES_PROPUESTA), fecha)
        carga = Counter()
        for t in db().execute(select(PickingTask).where(PickingTask.fecha == fecha)).scalars():
            for uid in t.asignados or []:
                carga[uid] += 1
        propuesto = min(auxs, key=lambda u: (carga[u.id], u.id)) if auxs else None
        t = PickingTask(order_id=order.id, warehouse_code=wh, fecha=fecha, asignados=[propuesto.id] if propuesto else [])
        db().add(t)
        db().flush()
        nuevas.append(t)
        alerts.emit("PICKING_PROGRAMADO", f"Picking preprogramado: OV {order.numero} ({wh}) para el {fecha:%d/%m/%Y}",
                    f"Cliente {order.customer.nombre}. Auxiliar propuesto: {propuesto.nombre if propuesto else 'sin auxiliar con almacén asignado'}. "
                    "Revise el detalle y asigne o modifique.", "SalesOrder", order.id, creado_por=user,
                    extra_users=[u.id for u in staff(wh)],  # el personal del almacén del pedido
                    dedup_key=f"PICKING_PROG:{t.id}")
        if propuesto:
            _avisar(t, [propuesto.id], user)
    return nuevas


def adelantar(user, tareas, fecha=None):
    """V115: «a veces pican 1 día antes»: el Líder Operativo trae a hoy (o a la fecha indicada) el picking programado
    para otro día. El personal asignado recibe de nuevo su tarea con la nueva fecha. Devuelve las tareas movidas."""
    if not has_perm(user, "picking.asignar"):
        raise BusinessError("Adelanta el picking quien lo asigna (Líder Operativo, Supervisor o Coordinador de Almacén).")
    fecha = fecha or date.today()
    if fecha < date.today():
        raise BusinessError("No se adelanta el picking a una fecha pasada.")
    movidas = []
    for t in tareas:
        if t.estado == "LISTO" or t.fecha == fecha:
            continue
        antes = t.fecha
        t.fecha = fecha
        audit(user, "PICKING_ADELANTADO", "SalesOrder", t.order.numero, {"tarea": t.id, "antes": antes.isoformat(),
                                                                        "despues": fecha.isoformat()})
        if t.asignados:
            cerrar_asignacion(t, f"Adelantado al {fecha:%d/%m/%Y}")
            _avisar(t, list(t.asignados), user)
        movidas.append(t)
    if not movidas:
        raise BusinessError("No hay picking pendiente que adelantar.")
    return movidas


def cerrar_asignacion(t, motivo):
    """V115: cierra las tareas «Picking asignado» de esta tarea de picking (se cumplieron)."""
    from ..models import Alert
    for a in db().execute(select(Alert).where(Alert.dedup_key.like(f"PICKING_ASIG:{t.id}:%"),
                                              Alert.estado.notin_(alerts.CERRADOS))).scalars():
        alerts.close_by_system(a.dedup_key, motivo)


def _avisar(t, ids, user):
    alerts.emit("PICKING_ASIGNADO", f"Picking asignado: OV {t.order.numero} el {t.fecha:%d/%m/%Y}",
                f"Almacén {t.warehouse_code}. Cliente {t.order.customer.nombre}.", "SalesOrder", t.order_id,
                extra_users=ids, creado_por=user,
                dedup_key=f"PICKING_ASIG:{t.id}:{','.join(map(str, sorted(ids)))}:{t.fecha:%Y%m%d}")


def assign(t, user, user_ids, fecha=None, comentario="", reportantes=None):
    """Asigna (o reasigna) el picking a una persona o a un grupo del mismo almacén. V17: los supervisores también
    asignan (a su personal y al montacarguista); reportantes: del grupo, quién(es) registra(n) el avance en el sistema."""
    from .core import check_warehouse_scope
    if not has_perm(user, "picking.asignar"):
        raise BusinessError("El picking lo asigna el Líder Operativo o el Supervisor de Almacén.")
    if t.estado == "LISTO":
        raise BusinessError("El picking ya está listo para despacho.")
    if user.role_code.startswith("COORD_ALMACEN") or user.role_code in ("SUPERV_ALMACEN", "COORD_LOGISTICA"):
        check_warehouse_scope(user, t.warehouse_code)
    ids = sorted({int(x) for x in user_ids if str(x).strip()})
    if not ids:
        raise BusinessError("Seleccione al menos una persona.")
    validos = {u.id for u in staff(t.warehouse_code)}
    if any(i not in validos for i in ids):
        raise BusinessError("Solo puede asignar personal del almacén del picking.")
    from .shifts import filter_on_shift
    en_turno = {u.id for u in filter_on_shift(staff(t.warehouse_code), fecha or t.fecha)}
    fuera = [i for i in ids if i not in en_turno]
    if fuera:
        nombres = ", ".join(u.nombre for u in staff(t.warehouse_code) if u.id in fuera)
        raise BusinessError(f"{nombres}: no está(n) en turno el {(fecha or t.fecha):%d/%m/%Y}. Asigne personal en turno o "
                            "agregue un refuerzo de emergencia en «Turnos del personal».")
    antes = list(t.asignados or [])
    t.asignados = ids
    rep_ids = sorted({int(x) for x in (reportantes or []) if str(x).strip()} & set(ids))
    t.reportantes = rep_ids if len(ids) > 1 else []
    if fecha:
        t.fecha = fecha
    t.asignado_por = user.id
    if comentario:
        t.observacion = (t.observacion + "\n" if t.observacion else "") + f"{user.nombre}: {comentario}"
    alerts.close_by_system(f"PICKING_PROG:{t.id}", f"Asignado por {user.nombre}")
    if antes and set(antes) != set(ids):  # V115: la tarea anterior se reemplaza por la del nuevo grupo (sin duplicados)
        cerrar_asignacion(t, f"Reasignado por {user.nombre}")
    _avisar(t, ids, user)
    audit(user, "PICKING_ASIGNADO", "SalesOrder", t.order.numero, {"tarea": t.id, "antes": antes, "despues": ids,
                                                                   "fecha": t.fecha.isoformat()})


def _es_asignado(t, user):
    """Registra el avance quien fue asignado; si en el grupo se eligió quién reporta, solo esa(s) persona(s)."""
    if has_perm(user, "picking.asignar"):
        return True
    return user.id in (t.reportantes or t.asignados or [])


def start(t, user, foto):
    if not _es_asignado(t, user):
        raise BusinessError("Este picking no le fue asignado.")
    if t.estado != "PROGRAMADO":
        raise BusinessError("El picking ya fue iniciado.")
    if (t.order.validacion_almacen or {}).get("estado") == "PENDIENTE":
        raise BusinessError("Pedido grande de última hora: espere la validación del Líder, el Asistente o el Coordinador de Almacén.")
    if not foto:
        raise BusinessError("Tome la foto al iniciar el picking.")
    t.estado, t.inicio_ts, t.foto_inicio = "EN_PROCESO", now(), foto
    audit(user, "PICKING_INICIADO", "SalesOrder", t.order.numero, {"tarea": t.id})
    for l in t.order.lines:  # V125: si un lote reservado está bloqueado por Calidad, Calidad se entera al empezar
        if l.activa:
            for r in l.reservations:
                if r.estado == "ACTIVA" and r.lot is not None and r.lot.warehouse_code == t.warehouse_code:
                    avisar_lote_bloqueado(t, user, r.lot, r.cantidad, "inició el picking con")


def restringido_para(lot, customer):
    """V126: Calidad restringió el lote para este cliente (solo a otros clientes, o excepto este)."""
    rc = (lot.restriccion_clientes or {}) if lot is not None else {}
    if customer is None or not rc.get("clientes"):
        return False
    ids = {c.get("id") for c in rc["clientes"]}
    return (rc.get("modo") == "SOLO" and customer.id not in ids) or (rc.get("modo") == "EXCEPTO" and customer.id in ids)


def bloqueo_calidad(lot, customer=None):
    """V125: motivo por el que Calidad tiene bloqueado el lote (no está Disponible o lo restringió para el cliente), o
    None si no está bloqueado."""
    from .stock import ESTADOS_LABEL
    if lot is None:
        return None
    if lot.estado != "DISPONIBLE":
        return f"está {ESTADOS_LABEL.get(lot.estado, lot.estado).lower()}"
    if restringido_para(lot, customer):
        return f"Calidad lo restringió para {customer.nombre}"
    return None


def avisar_lote_bloqueado(t, user, lot, cantidad=None, accion="está picando"):
    """V125: «llegar alerta si están picando algún lote bloqueado, eso es importante». Alerta a Calidad (y al Líder y la
    Supervisión de Almacén) una vez por picking y lote."""
    motivo = bloqueo_calidad(lot, t.order.customer)
    if motivo is None:
        return False
    quien = getattr(user, "nombre", "")
    alerts.emit("PICKING_LOTE_BLOQUEADO", f"Picking con lote bloqueado: {lot.product_code} lote {lot.lote} (OV {t.order.numero})",
                f"{quien} {accion} el lote {lot.lote} de {lot.product_code} ({lot.warehouse_code})"
                + (f", {cantidad:g}" if cantidad else "") + f", y el lote {motivo}. Cliente "
                f"{t.order.customer.nombre if t.order.customer else '-'}, despacho {t.order.fecha_compromiso:%d/%m/%Y}. "
                "Revise antes de que salga.", "PickingTask", t.id, creado_por=user if getattr(user, "id", None) else None,
                dedup_key=f"PICK_BLOQ:{t.id}:{lot.id}")
    audit(user if getattr(user, "id", None) else None, "PICKING_LOTE_BLOQUEADO", "StockLot", lot.id,
          {"ov": t.order.numero, "lote": lot.lote, "motivo": motivo})
    return True


def bultos_de(product, cantidad):
    """Bultos o cajas según las unidades por bulto del artículo (None si no está configurado)."""
    if product is None or not product.unidades_por_bulto or cantidad is None:
        return None
    return round(cantidad / product.unidades_por_bulto, 2)


def record(t, user, line_id, cantidad, lote, fecha_produccion=None, fecha_venc=None, comentario="", bultos=None):
    """Registro del picking como en el formato: despachado, lote, fecha de producción y de vencimiento."""
    from .orders import register_picking
    if not _es_asignado(t, user):
        raise BusinessError("Este picking no le fue asignado.")
    if t.estado == "PROGRAMADO":
        raise BusinessError("Inicie el picking con su foto antes de registrar.")
    if t.estado == "LISTO":
        raise BusinessError("El picking ya está listo para despacho.")
    _no_por_validar(t)
    order = t.order
    line = next((l for l in order.lines if l.id == int(line_id)), None)
    if line is None:
        raise BusinessError("Línea no encontrada.")
    lot = next((r.lot for r in line.reservations if r.estado == "ACTIVA" and __import__("app.services.lotes", fromlist=["x"]).misma(r.lot.lote, lote)), None)
    from ..models import StockLot
    picado = lot or next((x for x in db().execute(select(StockLot).where(StockLot.product_code == line.product_code,
                                                                          StockLot.warehouse_code == t.warehouse_code)).scalars()
                          if __import__("app.services.lotes", fromlist=["x"]).misma(x.lote, lote)), None)
    avance = register_picking(order, user, line_id, cantidad, lote, auto_preparar=False, requiere_plan=False)
    db().add(PickingRecord(order_id=order.id, line_id=line.id, task_id=t.id, lote=lote, cantidad=cantidad,
                           bultos=bultos if bultos is not None else bultos_de(line.product, cantidad),
                           fecha_produccion=fecha_produccion or (lot.fecha_fab if lot else None),
                           fecha_venc=fecha_venc or (lot.fecha_venc if lot else None),
                           comentario=(comentario or "").strip(), user_id=user.id))
    avisar_lote_bloqueado(t, user, picado, cantidad, "registró en el picking")  # V125
    if lot and fecha_venc and lot.fecha_venc and fecha_venc != lot.fecha_venc:
        alerts.emit("CARGA_INCONGRUENCIA", f"Picking OV {order.numero}: vencimiento distinto al del sistema",
                    f"Lote {lote}: registrado {fecha_venc:%d/%m/%Y}, sistema {lot.fecha_venc:%d/%m/%Y}.", "SalesOrder",
                    order.id, creado_por=user, dedup_key=f"PICK_VENC:{order.id}:{lote}")
    return avance


def lot_options(t, line, todos=False):
    """Lotes del mismo producto y almacén que pueden reemplazar al reservado (utilizables para la OV y con saldo libre).
    todos=True (V18): todos los lotes del producto con stock en el almacén, con su condición, para verlos en la lista
    (los que no se pueden usar aparecen con el motivo)."""
    from .stock import free_qty, lot_usable, lots_of
    from ..models import StockLot
    actuales = {r.lot_id for r in line.reservations if r.estado == "ACTIVA"}
    out = []
    lotes = lots_of(line.product_code, [t.warehouse_code])
    if todos:
        ids = {x.id for x in lotes}
        lotes += [x for x in db().execute(select(StockLot).where(StockLot.product_code == line.product_code,
                                                                 StockLot.warehouse_code == t.warehouse_code,
                                                                 StockLot.cantidad > 0)).scalars() if x.id not in ids]
    for lot in lotes:
        if lot.id in actuales:
            continue
        ok, motivo = lot_usable(lot, t.order.fecha_compromiso, t.order.customer)
        libre = free_qty(lot)
        if todos:
            if not ok:
                pass
            elif libre <= 1e-9:
                motivo = "sin saldo libre (reservado a otras OV)"
            out.append({"lot": lot, "ok": ok and libre > 1e-9, "motivo": "" if ok and libre > 1e-9 else (motivo or ""),
                        "libre": libre})
        elif ok and libre > 1e-9:
            out.append(lot)
    clave = (lambda x: (not x["ok"], x["lot"].fecha_venc or date.max, x["lot"].id)) if todos else \
        (lambda l: (l.fecha_venc or date.max, l.id))
    return sorted(out, key=clave)


def change_lot(t, user, reservation_id, nuevo_lot_id, cantidad, motivo, observacion):
    """Cambio de lote durante el picking (obs. demo v0.7): el auxiliar indica el motivo y la observación; se libera la
    reserva del lote original, se reserva el lote picado y el formato se actualiza con su lote, fecha de producción y
    vencimiento. Rotura o dañado, infestación y contaminación dejan lo afectado como «Producto observado» y avisan a
    Calidad; difícil acceso solo libera el lote original (sigue disponible)."""
    from ..models import Reservation, StockLot
    from .stock import _release, add_or_increase_lot, free_qty, lot_usable
    if not _es_asignado(t, user):
        raise BusinessError("Este picking no le fue asignado.")
    if t.estado != "EN_PROCESO":
        raise BusinessError("El lote se cambia durante el picking (iniciado con su foto).")
    if motivo not in MOTIVOS_CAMBIO_LOTE:
        raise BusinessError("Elija el motivo del cambio de lote.")
    if not (observacion or "").strip():
        raise BusinessError("Indique la observación del cambio de lote.")
    _no_por_validar(t)
    res = db().get(Reservation, int(reservation_id or 0))
    if res is None or res.estado != "ACTIVA" or res.line.order_id != t.order_id or res.lot.warehouse_code != t.warehouse_code:
        raise BusinessError("Reserva no encontrada en este picking.")
    nuevo = db().get(StockLot, int(nuevo_lot_id or 0))
    if nuevo is None or nuevo.product_code != res.lot.product_code or nuevo.warehouse_code != t.warehouse_code:
        raise BusinessError("Elija un lote del mismo producto en el almacén del picking.")
    ok, porque = lot_usable(nuevo, t.order.fecha_compromiso, t.order.customer)
    if not ok:
        raise BusinessError(f"El lote {nuevo.lote} no se puede usar: {porque}.")
    qty = min(float(cantidad or res.cantidad), res.cantidad)
    if qty <= 0:
        raise BusinessError("Cantidad inválida.")
    if free_qty(nuevo) + 1e-9 < qty:
        raise BusinessError(f"El lote {nuevo.lote} solo tiene {free_qty(nuevo):g} libre.")
    texto, estado_dest = MOTIVOS_CAMBIO_LOTE[motivo]
    viejo = res.lot
    if qty < res.cantidad - 1e-9:
        res.cantidad -= qty
    else:
        _release(res, f"Cambio de lote en el picking: {texto}")
    nueva = Reservation(ov_line_id=res.ov_line_id, lot_id=nuevo.id, cantidad=qty, estado="ACTIVA")
    db().add(nueva)
    res.line.reservations.append(nueva)
    nuevo.reservations.append(nueva)
    if estado_dest:  # lo afectado del lote original queda observado (segmento aparte), el resto sigue como estaba
        mover = min(qty, viejo.cantidad)
        viejo.cantidad -= mover
        if viejo.cantidad_verificada is not None:
            viejo.cantidad_verificada = max(0.0, viejo.cantidad_verificada - mover)
        seg = add_or_increase_lot(viejo.product_code, viejo.warehouse_code, viejo.lote, mover, estado_dest,
                                  viejo.fecha_venc, viejo.fecha_fab, origen=f"Picking OV {t.order.numero}")
        seg.motivo_estado = f"{texto}: {observacion.strip()}"
        seg.estado_anterior = viejo.estado
        alerts.emit("PICKING_LOTE_OBSERVADO", f"Producto observado en el picking: lote {viejo.lote} ({texto.lower()})",
                    f"{viejo.product_code} en {viejo.warehouse_code}: {mover:g} pasan a «Producto observado». "
                    f"Observación: {observacion.strip()}. OV {t.order.numero}.", "StockLot", seg.id, creado_por=user)
    cambio = {"ts": now().isoformat(), "user": user.nombre, "producto": viejo.product_code, "lote_anterior": viejo.lote,
              "lote_nuevo": nuevo.lote, "cantidad": qty, "motivo": texto, "observacion": observacion.strip(),
              "estado_lote_anterior": estado_dest or "DISPONIBLE (reserva liberada)"}
    t.cambios_lote = list(t.cambios_lote or []) + [cambio]
    t.observacion = (t.observacion + "\n" if t.observacion else "") + (
        f"{user.nombre}: cambio de lote {viejo.lote} → {nuevo.lote} ({qty:g}) por {texto.lower()}: {observacion.strip()}")
    audit(user, "PICKING_CAMBIO_LOTE", "SalesOrder", t.order.numero, cambio)
    db().flush()
    return cambio


def escaneo_sumar(t, user, line_id, lote, unidades):
    """V163: picking como en el supermercado. Cada escaneo del código de barras suma al lote confirmado: la unidad
    (EAN-13) suma 1 y el paquete (EAN-14) suma sus unidades. No se pasa de lo reservado del lote ni de lo pedido. Se
    acumula en un solo registro por tarea, línea y lote."""
    from . import lotes as _lotes
    q = float(unidades or 0)
    if q <= 0:
        raise BusinessError("Cantidad inválida.")
    line = next((l for l in t.order.lines if l.id == int(line_id or 0) and l.activa), None)
    if line is None:
        raise BusinessError("Línea no encontrada.")
    res = [r for r in line.reservations if r.estado == "ACTIVA" and r.lot is not None and _lotes.misma(r.lot.lote, lote)
           and r.lot.warehouse_code == t.warehouse_code]
    if not res:
        raise BusinessError(f"El lote {lote} no está reservado para esta OV: cambie de lote primero.")
    recs = [x for x in db().execute(select(PickingRecord).where(PickingRecord.task_id == t.id,
                                                                 PickingRecord.line_id == line.id)).scalars()
            if _lotes.misma(x.lote, lote)]
    reservado = sum(r.cantidad or 0 for r in res)
    hecho = sum(x.cantidad or 0 for x in recs)
    if hecho + q > reservado + 1e-9:
        falta = max(reservado - hecho, 0)
        raise BusinessError(f"Del lote {res[0].lot.lote} solo faltan {falta:g} y este código suma {q:g}: "
                            + ("ya completó este lote." if falta <= 1e-9 else "abra el paquete y escanee las unidades."))
    record(t, user, line.id, q, res[0].lot.lote, comentario="Escaneo")
    db().flush()
    mios = [x for x in db().execute(select(PickingRecord).where(PickingRecord.task_id == t.id, PickingRecord.line_id == line.id,
                                                                 PickingRecord.comentario == "Escaneo")
                                    .order_by(PickingRecord.id)).scalars() if _lotes.misma(x.lote, lote)]
    if len(mios) > 1:  # un solo registro por lote: se suma al primero
        base = mios[0]
        for x in mios[1:]:
            base.cantidad = (base.cantidad or 0) + (x.cantidad or 0)
            db().delete(x)
        base.bultos = bultos_de(line.product, base.cantidad)
    db().flush()
    return _estado_escaneo(t, line)


def escaneo_quitar(t, user, line_id, lote, unidades):
    """V163: deshacer el último escaneo (código leído dos veces o producto devuelto al rack)."""
    from . import lotes as _lotes
    if not _es_asignado(t, user):
        raise BusinessError("Este picking no le fue asignado.")
    if t.estado != "EN_PROCESO":
        raise BusinessError("El picking no está en proceso.")
    _no_por_validar(t)
    q = float(unidades or 0)
    line = next((l for l in t.order.lines if l.id == int(line_id or 0) and l.activa), None)
    if line is None or q <= 0:
        raise BusinessError("Nada que quitar.")
    rec = next((x for x in db().execute(select(PickingRecord).where(PickingRecord.task_id == t.id, PickingRecord.line_id == line.id,
                                                                     PickingRecord.comentario == "Escaneo")
                                        .order_by(PickingRecord.id.desc())).scalars() if _lotes.misma(x.lote, lote)), None)
    if rec is None or (rec.cantidad or 0) + 1e-9 < q:
        raise BusinessError("No hay ese escaneo para quitar.")
    if t.order.estado not in ("EVALUADA", "EN_PREPARACION"):
        raise BusinessError("La OV ya pasó a preparada: pida al Líder Operativo que lo corrija.")
    rec.cantidad -= q
    line.preparado = max((line.preparado or 0) - q, 0)
    if rec.cantidad <= 1e-9:
        db().delete(rec)
    else:
        rec.bultos = bultos_de(line.product, rec.cantidad)
    audit(user, "PICKING_ESCANEO_QUITADO", "SalesOrder", t.order.numero, {"producto": line.product_code, "lote": lote,
                                                                          "cantidad": q})
    db().flush()
    return _estado_escaneo(t, line)


def _estado_escaneo(t, line):
    from .orders import prep_progress
    from .stock import line_reserved
    return {"ok": True, "line_id": line.id, "picado": line.preparado or 0, "pedido": line_reserved(line),
            "avance": prep_progress(t.order)}


def _no_por_validar(t):
    """V157: mientras el líder revisa lo picado no se registra ni se cambia nada."""
    if (t.validacion_final or {}).get("estado") == "POR_VALIDAR":
        raise BusinessError("Lo picado está por validar por el Líder Operativo: espere su revisión.")


def falta_reservar(t, line):
    """Lo que la línea aún no tiene reservado (no alcanzó un solo lote): se completa con otro lote."""
    from .stock import line_reserved
    return max(0.0, (line.cantidad or 0) - (line.despachado or 0) - line_reserved(line))


def add_lot(t, user, line_id, lot_id, cantidad, observacion=""):
    """V66 (marcha blanca almacén): cuando un solo lote no cubre lo pedido, quien hace el picking agrega otro lote para
    completar la línea. El lote debe ser del mismo producto y almacén, utilizable para el cliente y con saldo libre; el
    formato toma sus fechas de producción y vencimiento."""
    from ..models import Reservation, StockLot
    from .stock import free_qty, lot_usable
    if not _es_asignado(t, user):
        raise BusinessError("Este picking no le fue asignado.")
    if t.estado != "EN_PROCESO":
        raise BusinessError("El lote se agrega durante el picking (iniciado con su foto).")
    _no_por_validar(t)
    line = next((l for l in t.order.lines if l.id == int(line_id or 0) and l.activa), None)
    if line is None:
        raise BusinessError("Línea no encontrada.")
    lot = db().get(StockLot, int(lot_id or 0))
    if lot is None or lot.product_code != line.product_code or lot.warehouse_code != t.warehouse_code:
        raise BusinessError("Elija un lote del mismo producto en el almacén del picking.")
    ok, porque = lot_usable(lot, t.order.fecha_compromiso, t.order.customer)
    if not ok:
        raise BusinessError(f"El lote {lot.lote} no se puede usar: {porque}.")
    falta = falta_reservar(t, line)
    if falta <= 1e-9:
        raise BusinessError("La línea ya tiene todo reservado: si picó otro lote, use «Cambiar lote».")
    q = min(float(cantidad or falta), falta)
    if q <= 0:
        raise BusinessError("Cantidad inválida.")
    if free_qty(lot) + 1e-9 < q:
        raise BusinessError(f"El lote {lot.lote} solo tiene {free_qty(lot):g} libre.")
    r = Reservation(ov_line_id=line.id, lot_id=lot.id, cantidad=q, estado="ACTIVA")
    db().add(r)
    line.reservations.append(r)
    lot.reservations.append(r)
    cambio = {"ts": now().isoformat(), "user": user.nombre, "producto": line.product_code, "lote_anterior": "",
              "lote_nuevo": lot.lote, "cantidad": q, "motivo": "Lote adicional (un lote no alcanzaba)",
              "observacion": (observacion or "").strip(), "estado_lote_anterior": ""}
    t.cambios_lote = list(t.cambios_lote or []) + [cambio]
    audit(user, "PICKING_LOTE_ADICIONAL", "SalesOrder", t.order.numero, cambio)
    db().flush()
    from .stock import evaluate_order  # la cobertura de la OV se recalcula con el nuevo lote
    try:
        evaluate_order(t.order, user, "REEVALUACION")
    except BusinessError:
        pass
    return cambio


def finish(t, user, foto, observacion="", declarado=None):
    """Todo listo para trasladar al despacho (con foto). V157: compara lo picado con lo asignado; si coincide queda
    listo; si no (lote cambiado o agregado, o incompleto), queda por validar por el Líder Operativo."""
    from .picking_validacion import marcar_listo
    return marcar_listo(t, user, foto, observacion, declarado)


def schedule(user, desde, hasta, warehouse=None, solo_mios=False):
    q = select(PickingTask).where(PickingTask.fecha >= desde, PickingTask.fecha <= hasta).order_by(PickingTask.fecha, PickingTask.id)
    rows = list(db().execute(q).scalars())
    if warehouse:
        rows = [t for t in rows if t.warehouse_code == warehouse]
    if solo_mios:
        rows = [t for t in rows if user.id in (t.asignados or [])]
    return rows


def format_rows(tasks):
    """Filas del formato 'Seguimiento de control de despacho de producto terminado'."""
    out = []
    for t in tasks:
        o = t.order
        recs = list(db().execute(select(PickingRecord).where(PickingRecord.task_id == t.id)).scalars())
        for l in o.lines:
            if not l.activa:
                continue
            mios = [r for r in recs if r.line_id == l.id]
            if mios:
                for r in mios:
                    out.append({"fecha": t.fecha, "ov": o.numero, "codigo": l.product_code, "cliente": o.customer.nombre,
                                "descripcion": l.product.descripcion if l.product else "", "solicitado": l.cantidad,
                                "bultos": r.bultos, "despachado": r.cantidad, "lote": r.lote,
                                "fecha_produccion": r.fecha_produccion, "fecha_venc": r.fecha_venc,
                                "comentario": r.comentario or o.lugar_entrega or o.distrito})
                continue
            # V18: sin registro aún, el formato sale con el lote reservado y sus fechas (el auxiliar completa
            # despachado y bultos)
            res = [r for r in l.reservations if r.estado == "ACTIVA" and r.lot and r.lot.warehouse_code == t.warehouse_code]
            for r in res or [None]:
                lot = r.lot if r else None
                out.append({"fecha": t.fecha, "ov": o.numero, "codigo": l.product_code, "cliente": o.customer.nombre,
                            "descripcion": l.product.descripcion if l.product else "",
                            "solicitado": r.cantidad if r else l.cantidad, "bultos": None, "despachado": None,
                            "lote": lot.lote if lot else "", "fecha_produccion": lot.fecha_fab if lot else None,
                            "fecha_venc": lot.fecha_venc if lot else None, "comentario": o.lugar_entrega or o.distrito,
                            "ubicacion": _ubic_txt(lot)})
    return out


def _ubic_txt(lot):
    """V81: ubicaciones del lote para el formato de picking (de dónde se saca)."""
    from .v30 import ubicaciones_de
    return " · ".join(x["ubicacion"] + (f": {x['cantidad']:g}" if x["cantidad"] is not None else "") for x in ubicaciones_de(lot))


def users_by_id():
    return {u.id: u for u in db().execute(select(User)).scalars()}


def asignar_consolidado(user, ordenes, user_ids, almacen_defecto=""):
    """V154: «¿por qué solo algunos tienen el botón? te dije en todos»: desde el consolidado del picking se asigna el
    picking de todas las OV del cliente, aunque aún no tengan tarea (p. ej. las que van sin reserva): se crea la tarea en
    el almacén de su reserva o, si no tiene, en el almacén elegido; cada persona marcada queda en las tareas de su
    almacén."""
    if not has_perm(user, "picking.asignar"):
        raise BusinessError("El picking lo asigna el Líder Operativo o el Supervisor de Almacén.")
    ids = sorted({int(x) for x in user_ids or [] if str(x).strip().isdigit()})
    if not ids:
        raise BusinessError("Seleccione al menos una persona.")
    tareas, creadas = [], 0
    for o in ordenes:
        todas = tasks_of(o)
        if not todas:  # nunca se programó: se crea su tarea de picking
            whs = _warehouses(o) or ([almacen_defecto] if almacen_defecto else [])
            if not whs:
                raise BusinessError(f"OV {o.numero} va sin reserva: elija el almacén del picking.")
            for wh in whs:
                t = PickingTask(order_id=o.id, warehouse_code=wh, fecha=_fecha_programada(o), asignados=[])
                db().add(t)
                db().flush()
                todas.append(t)
                creadas += 1
        tareas += [t for t in todas if t.estado != "LISTO"]
    if not tareas:
        raise BusinessError("El picking de estas OV ya está listo para despacho.")
    for t in tareas:
        validos = {u.id for u in staff(t.warehouse_code)}
        sel = [i for i in ids if i in validos]
        if not sel:
            raise BusinessError(f"Para el almacén {t.warehouse_code} (OV {t.order.numero}) marque a alguien de ese almacén.")
        assign(t, user, sel)
    return {"tareas": len(tareas), "creadas": creadas}
