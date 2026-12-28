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
    """Personal operativo activo del almacén (también a quién se avisa del picking programado)."""
    q = select(User).where(User.activo.is_(True), User.role_code.in_(roles)).order_by(User.role_code, User.nombre)
    return [u for u in db().execute(q).scalars() if u.almacen and wh_in(warehouse_code, [u.almacen])]


def asignables(warehouse_code):
    """Quiénes se pueden ASIGNAR al picking del almacén: su personal operativo (staff) y, además (V382: separado de
    staff() para no mandarles los avisos del picking programado):
    - V374/V375: en el almacén de materia prima (1524), el Supervisor de Almacén y el rol «Supervisor de Almacén 1524»
      (COORD_ALMACEN_MP; sin almacén en su ficha se toma como de 1524);
    - V376: el Jefe de Logística en ALM-001 (1560) y EXT-002 (1524) (parámetro «picking_almacenes_jefe_logistica»);
    - V410: el Asistente de Almacén sin almacén en su ficha, en esos mismos almacenes."""
    base = staff(warehouse_code)
    extra = []
    from .picking_peso import es_almacen_peso
    if es_almacen_peso(warehouse_code):
        q = select(User).where(User.activo.is_(True), User.role_code.in_(("SUPERV_ALMACEN", "COORD_ALMACEN_MP")))
        extra += [u for u in db().execute(q.order_by(User.role_code, User.nombre)).scalars()
                  if (u.almacen and wh_in(warehouse_code, [u.almacen]))
                  or (u.role_code == "COORD_ALMACEN_MP" and not (u.almacen or "").strip())]
    if (warehouse_code or "").strip() in (param("picking_almacenes_jefe_logistica", ["ALM-001", "EXT-002"]) or []):
        extra += list(db().execute(select(User).where(User.activo.is_(True), User.role_code == "JEFE_LOGISTICA")
                                   .order_by(User.nombre)).scalars())
        # V410: «los asistentes de almacén también pueden picar: deben salir para asignarlos»: con el almacén vacío en su
        # ficha no salían (con almacén, ya salen en el suyo como personal operativo)
        extra += [u for u in db().execute(select(User).where(User.activo.is_(True), User.role_code == "ASIST_ALMACEN")
                                          .order_by(User.nombre)).scalars() if not (u.almacen or "").strip()]
    vistos = {u.id for u in base}
    for u in extra:
        if u.id not in vistos:
            vistos.add(u.id)
            base.append(u)
    return base


def _alterno_ab(warehouse_code):
    """V373: «por ahora asigna AB tanto para EXT-002 como ALM-001 aunque la OV diga ALM-001»: almacén hermano para AB."""
    alt = param("picking_ab_almacenes_alternos", {"ALM-001": "EXT-002", "EXT-002": "ALM-001"}) or {}
    return alt.get((warehouse_code or "").strip(), "")


def solo_ab(order):
    activas = [l for l in order.lines if l.activa] if order is not None else []
    return bool(activas) and all((l.product_code or "").upper().startswith("AB") for l in activas)


def staff_para(warehouse_code, orders):
    """V373: personal que se puede asignar: el del almacén y, si las OV son solo de AB, también el del almacén hermano."""
    base = asignables(warehouse_code)
    alt = _alterno_ab(warehouse_code)
    orders = [o for o in (orders or []) if o is not None]
    if alt and orders and all(solo_ab(o) for o in orders):
        vistos = {u.id for u in base}
        base = base + [u for u in asignables(alt) if u.id not in vistos]
    return base


def staff_tarea(t):
    return staff_para(t.warehouse_code, [t.order])


def dias_picking(order):
    """V216: «el límite del picking para pedidos que superen las 3 t es tres días hábiles antes del despacho; para
    pedidos menores, 2 días antes»."""
    from .orders import saldo_kg
    umbral = float(param("picking_umbral_kg", 3000) or 3000)
    if saldo_kg(order) > umbral + 1e-9:
        return int(param("picking_dias_habiles_mayor", 3) or 0)
    return int(param("picking_dias_habiles_menor", 2) or 0)


def habiles_antes(fecha, n, area="Almacén"):
    """El día hábil que queda n días hábiles antes de la fecha (sábado cuenta; domingo, feriado o día no laborable
    del área no)."""
    from .calendar import day_factor, holidays
    from .dias_no_laborables import es_no_laborable
    fer = holidays()
    d = fecha
    for _ in range(int(n)):
        d -= timedelta(days=1)
        for _ in range(30):
            if day_factor(d, fer) > 0 and not es_no_laborable(area, d):
                break
            d -= timedelta(days=1)
    return d


def limite_picking(order):
    """V216: fecha límite del picking de la OV (3 o 2 días hábiles antes del despacho, según su peso)."""
    return habiles_antes(order.fecha_compromiso, dias_picking(order))


def _fecha_programada(order, hoy=None):
    """Día en que se programa el picking: el límite de picking de la OV (V216: 3 días hábiles antes del despacho si el
    pedido supera 3 t; si no, 2), nunca antes de hoy; si hoy no se labora, el siguiente día hábil. V207: los días que no
    se laboran (domingo, feriado, no laborable del almacén) se saltan hacia atrás: «los del lunes se pican el sábado»."""
    hoy = hoy or date.today()
    from .calendar import day_factor, holidays
    from .dias_no_laborables import es_no_laborable, siguiente_habil
    f = limite_picking(order)
    if f >= hoy:
        return f
    fer = holidays()
    if day_factor(hoy, fer) <= 0 or es_no_laborable("Almacén", hoy):
        return siguiente_habil("Almacén", hoy)
    return hoy


def _warehouses(order):
    whs = []
    for l in order.lines:
        for r in l.reservations:
            if r.estado == "ACTIVA" and r.lot.warehouse_code not in whs:
                whs.append(r.lot.warehouse_code)
    return whs


def tasks_of(order):
    m = _memo_vista()  # V272: al ver una página, las tareas de cada OV se leen una vez
    if m is not None:
        k = ("tareas", order.id)
        if k not in m:
            m[k] = list(db().execute(select(PickingTask).where(PickingTask.order_id == order.id).order_by(PickingTask.id)).scalars())
        return list(m[k])
    return list(db().execute(select(PickingTask).where(PickingTask.order_id == order.id).order_by(PickingTask.id)).scalars())


def preschedule(order, user=None, hoy=None):
    """Preprograma el picking de la OV (una tarea por almacén) con el auxiliar de menor carga ese día."""
    from .orders import puede_picar
    # V202: también las OV con cobertura incompleta (desde V169 se pica lo que hay): así la programación tiene todas las
    # OV del despacho del cliente, como la lista de OV y el consolidado
    if not puede_picar(order) or order.estado == "PREPARADA":
        return []
    existentes = {t.warehouse_code for t in tasks_of(order)}
    nuevas = []
    whs = _warehouses(order)
    if not whs and not existentes:  # sin nada reservado: el almacén principal del primer producto
        from .stock import principal_warehouses
        for l in order.lines:
            if l.activa:
                ws = principal_warehouses(l.product)
                if ws:
                    whs = [ws[0].code]
                    break
    for wh in whs:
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
        # V189: «que no sea automática hasta que el líder operativo apriete el botón de asignar automáticamente»
        if not param("picking_asignacion_automatica", False):
            propuesto = None
        t = PickingTask(order_id=order.id, warehouse_code=wh, fecha=fecha, asignados=[propuesto.id] if propuesto else [])
        db().add(t)
        db().flush()
        nuevas.append(t)
        alerts.emit("PICKING_PROGRAMADO", f"Picking preprogramado: OV {order.numero} ({wh}) para el {fecha:%d/%m/%Y}",
                    f"Cliente {order.customer.nombre}. " + (f"Auxiliar propuesto: {propuesto.nombre}. Revise y modifique si hace falta."
                                                          if propuesto else "Sin auxiliar asignado: asígnelo o use «Asignar "
                                                          "automáticamente» en el Consolidado del picking."), "SalesOrder", order.id, creado_por=user,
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
    validos = {u.id for u in staff_tarea(t)}  # V373: AB también con el personal del almacén hermano
    if any(i not in validos for i in ids):
        raise BusinessError("Solo puede asignar personal del almacén del picking.")
    from .shifts import filter_on_shift
    en_turno = {u.id for u in filter_on_shift(staff_tarea(t), fecha or t.fecha)}
    fuera = [i for i in ids if i not in en_turno]
    if fuera:
        nombres = ", ".join(u.nombre for u in staff_tarea(t) if u.id in fuera)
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


def reanudar(t, user):
    """V231: el picking de la OV ya había empezado (otra tarea suya con foto de inicio o algo ya picado) y le volvieron a
    asignar lo que falta (faltante, cambio de la OV, «sin asignar»…): no se pide otra foto de inicio. Al entrar o
    registrar el auxiliar asignado, la tarea pasa a «En proceso» y su tiempo empieza en ese momento (termina cuando la
    vuelve a enviar al validador)."""
    if t is None or t.estado != "PROGRAMADO" or not _es_asignado(t, user):
        return False
    previas = [x for x in tasks_of(t.order) if x.id != t.id and x.foto_inicio]
    if not previas:  # V347: el despacho (mismo cliente, fecha y almacén) ya lo inició un compañero con una sola foto
        from ..models import PickingTask, SalesOrder
        previas = [x for x in db().execute(
            select(PickingTask).join(SalesOrder, SalesOrder.id == PickingTask.order_id)
            .where(SalesOrder.customer_id == t.order.customer_id, SalesOrder.fecha_compromiso == t.order.fecha_compromiso,
                   PickingTask.warehouse_code == t.warehouse_code, PickingTask.id != t.id,
                   PickingTask.estado == "EN_PROCESO")).scalars() if x.foto_inicio]
    picado = any((l.preparado or 0) > 1e-9 for l in t.order.lines if l.activa)
    if not previas and not picado:
        return False
    if (t.order.validacion_almacen or {}).get("estado") == "PENDIENTE":
        return False
    t.estado, t.inicio_ts = "EN_PROCESO", now()
    t.foto_inicio = (previas[-1].foto_inicio if previas else "") or t.foto_inicio or ""
    audit(user, "PICKING_REANUDADO", "SalesOrder", t.order.numero,
          {"tarea": t.id, "motivo": "el picking de la OV ya había empezado: sin nueva foto de inicio"})
    db().flush()
    return True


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
    if lot is None or lot.estado == "POR_LIQUIDAR":  # V177: lote del sticker por liquidar en SAP (no es de Calidad)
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


def _avisar_fechas(t, user, lot, lote, fp, fv):
    """V228: el sticker dice otra FP o FV que SAP, o el lote no tiene fechas en SAP: se pica igual (con las del sticker
    si las anotaron) y se avisa a Inventarios y Calidad para corregirlas en SAP."""
    if lot is None:
        return
    difs = []
    if fp and lot.fecha_fab and fp != lot.fecha_fab:
        difs.append(f"FP del sticker {fp:%d/%m/%Y} ≠ SAP {lot.fecha_fab:%d/%m/%Y}")
    if fv and lot.fecha_venc and fv != lot.fecha_venc:
        difs.append(f"FV del sticker {fv:%d/%m/%Y} ≠ SAP {lot.fecha_venc:%d/%m/%Y}")
    sin = [x for x, v in (("FP", lot.fecha_fab), ("FV", lot.fecha_venc)) if not v]
    if sin:
        anot = ", ".join(f"{k} del sticker {v:%d/%m/%Y}" for k, v in (("FP", fp), ("FV", fv)) if v)
        difs.append(f"el lote no tiene {' ni '.join(sin)} en SAP" + (f" (anotaron {anot})" if anot else
                                                                    " y no se anotaron las del sticker"))
    if not difs:
        return
    alerts.emit("PICKING_FECHAS_STICKER", f"Fechas del lote {lot.lote} de {lot.product_code}: corregir en SAP",
                f"{getattr(user, 'nombre', '')} picó el lote {lot.lote} de {lot.product_code} ({lot.warehouse_code}) para "
                f"la OV {t.order.numero}: " + "; ".join(difs) + ". Se picó igual; corrija las fechas en SAP.",
                "StockLot", lot.id, creado_por=user if getattr(user, "id", None) else None,
                dedup_key=f"PICK_FECHAS:{lot.id}:{fp}:{fv}")


def bultos_de(product, cantidad):
    """Bultos o cajas según las unidades por bulto del artículo (None si no está configurado)."""
    if product is None or not product.unidades_por_bulto or cantidad is None:
        return None
    return round(cantidad / product.unidades_por_bulto, 2)


def _d(iso):
    from datetime import date as _date
    try:
        return _date.fromisoformat(iso) if iso else None
    except ValueError:
        return None


def fechas_de_variante(variantes, lote, fp=None, fv=None):
    """V240: el lote tiene varias FP/FV en SAP: se registra la que dice el sticker. Con solo una de las dos, la otra se
    toma de la variante que coincide; sin ninguna, se pide elegirla."""
    vs = list(variantes or [])
    if len(vs) < 2:
        return fp, fv
    if not fp and not fv and _eligio_sin_fechas() and any(not v.get("fp") and not v.get("fv") for v in vs):
        return None, None  # V253: eligió la parte del lote que en SAP no tiene fechas
    if not fp and not fv:
        raise BusinessError(f"El lote {lote} tiene {len(vs)} fechas distintas en SAP: elija la FP/FV que dice el sticker ("
                            + "; ".join(f"FP {_txt_f(v['fp'])} · FV {_txt_f(v['fv'])}" for v in vs) + ").")
    for v in vs:
        if (not fp or _d(v["fp"]) == fp) and (not fv or _d(v["fv"]) == fv):
            fp, fv = fp or _d(v["fp"]), fv or _d(v["fv"])
            break
    from datetime import date as _date
    if fv and fv < _date.today() and any(_d(v["fv"]) == fv for v in vs):
        raise BusinessError(f"La parte del lote {lote} con FV {fv:%d/%m/%Y} está vencida: no se puede picar. Use la otra "
                            "fecha del lote o separe ese producto.")
    return fp, fv


def _eligio_sin_fechas():
    """V253: en la pantalla eligió (lista o escaneo) la parte del lote que SAP trae sin FP ni FV."""
    try:
        from flask import g, has_request_context
        return has_request_context() and bool(getattr(g, "variante_sin_fechas", False))
    except Exception:  # noqa: BLE001
        return False


def _txt_f(iso):
    x = _d(iso)
    return f"{x:%d/%m/%Y}" if x else "—"


def es_variante(lot, fp, fv):
    """V240: las fechas del sticker son las de una de las variantes del lote en SAP (no hay que corregir nada)."""
    return any(_d(v.get("fp")) == fp and _d(v.get("fv")) == fv for v in (getattr(lot, "variantes", None) or []))


def record(t, user, line_id, cantidad, lote, fecha_produccion=None, fecha_venc=None, comentario="", bultos=None):
    """Registro del picking como en el formato: despachado, lote, fecha de producción y de vencimiento."""
    from .orders import register_picking
    if not _es_asignado(t, user):
        raise BusinessError("Este picking no le fue asignado.")
    reanudar(t, user)  # V231
    if t.estado == "PROGRAMADO":
        raise BusinessError("Inicie el picking con su foto antes de registrar.")
    if t.estado == "LISTO":
        raise BusinessError("El picking ya está listo para despacho.")
    _no_por_validar(t)
    order = t.order
    line = next((l for l in order.lines if l.id == int(line_id)), None)
    if line is None:
        raise BusinessError("Línea no encontrada.")
    _mismo = [r.lot for r in line.reservations if r.estado == "ACTIVA"
              and __import__("app.services.lotes", fromlist=["x"]).misma(r.lot.lote, lote)]
    # V247: el mismo número de lote puede estar en SAP y, con otras fechas, como parte por registrar: el de esas fechas
    lot = next((x for x in _mismo if (fecha_produccion or fecha_venc) and (not fecha_produccion or x.fecha_fab == fecha_produccion)
                and (not fecha_venc or x.fecha_venc == fecha_venc)), None) or \
        next((x for x in _mismo if x.estado != "POR_LIQUIDAR"), None) or next(iter(_mismo), None)  # V253
    from ..models import StockLot
    picado = lot or next((x for x in db().execute(select(StockLot).where(StockLot.product_code == line.product_code,
                                                                          StockLot.warehouse_code == t.warehouse_code)).scalars()
                          if __import__("app.services.lotes", fromlist=["x"]).misma(x.lote, lote)), None)
    # V240: el lote tiene varias FP/FV en SAP: el registro lleva la del sticker
    fecha_produccion, fecha_venc = fechas_de_variante((picado or lot).variantes if (picado or lot) else None, lote,
                                                      fecha_produccion, fecha_venc)
    avance = register_picking(order, user, line_id, cantidad, lote, auto_preparar=False, requiere_plan=False)
    db().add(PickingRecord(order_id=order.id, line_id=line.id, task_id=t.id, lote=lote, cantidad=cantidad,
                           bultos=bultos if bultos is not None else bultos_de(line.product, cantidad),
                           fecha_produccion=fecha_produccion or (lot.fecha_fab if lot else None),
                           fecha_venc=fecha_venc or (lot.fecha_venc if lot else None),
                           comentario=(comentario or "").strip(), user_id=user.id))
    avisar_lote_bloqueado(t, user, picado, cantidad, "registró en el picking")  # V125
    variante = es_variante(picado or lot, fecha_produccion, fecha_venc)  # V240: fechas de SAP de otra variante
    if not variante:
        _avisar_fechas(t, user, picado or lot, lote, fecha_produccion, fecha_venc)  # V228
    if lot and fecha_venc and lot.fecha_venc and fecha_venc != lot.fecha_venc and not variante:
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
        libre = tomable(lot, t.order)  # V169: lo solo recomendado a otras OV también se puede tomar
        if todos:
            if not ok:
                pass
            elif libre <= 1e-9:
                motivo = "ya reservado a otras OV (terminaron su picking o ya lo picaron)"
            out.append({"lot": lot, "ok": ok and libre > 1e-9, "motivo": "" if ok and libre > 1e-9 else (motivo or ""),
                        "libre": libre})
        elif ok and libre > 1e-9:
            out.append(lot)
    clave = (lambda x: (not x["ok"], x["lot"].fecha_venc or date.max, x["lot"].id)) if todos else \
        (lambda l: (l.fecha_venc or date.max, l.id))
    return sorted(out, key=clave)


def _memo_vista():
    """V272: memoria por página SOLO al ver (GET): lo mismo no se vuelve a preguntar a la base en la misma carga de la
    pantalla (Stock, picking, consolidado…). Al guardar (POST) no se usa: los valores cambian dentro de la petición."""
    try:
        from flask import has_request_context, request
        if not has_request_context() or request.method != "GET":
            return None
    except ImportError:  # pragma: no cover
        return None
    from .core import _cache
    c = _cache()
    return c.setdefault("v272", {}) if c is not None else None


def _otras_fechas(lot):
    m = _memo_vista()
    if m is not None:
        k = ("otras", lot.id)
        if k not in m:
            m[k] = _otras_fechas_db(lot)
        return m[k]
    return _otras_fechas_db(lot)


def _otras_fechas_db(lot):
    """V253: fechas (FP, FV) de las «otras partes» del mismo número de lote anotadas en el picking (V247, por registrar
    en SAP), del mismo producto y almacén."""
    from . import lotes as _lotes
    from ..models import StockLot
    from .lote_por_liquidar import otra_fecha
    from .lote_por_liquidar import fechas_de_parte
    out = set()
    for x in db().execute(select(StockLot).where(
            StockLot.product_code == lot.product_code, StockLot.warehouse_code == lot.warehouse_code,
            StockLot.estado == "POR_LIQUIDAR", StockLot.id != (lot.id or 0))).scalars():
        if otra_fecha(x) and _lotes.misma(x.lote, lot.lote):
            out |= fechas_de_parte(x)  # V280: con las otras fechas anotadas en el mismo lote
    return out


def rec_de_lote(rec, lot, otras=None):
    """V253: el registro de picking es de ese lote. El mismo número de lote puede estar en SAP y, con otras fechas, como
    parte por registrar (V247): cada registro cuenta solo para su parte (por sus fechas), no para las dos."""
    from . import lotes as _lotes
    from .lote_por_liquidar import otra_fecha
    if not _lotes.misma(rec.lote, lot.lote):
        return False
    if otra_fecha(lot):
        from .lote_por_liquidar import fechas_de_parte
        return (rec.fecha_produccion, rec.fecha_venc) in fechas_de_parte(lot)  # V280: también sus otras fechas
    otras = _otras_fechas(lot) if otras is None else otras
    return not otras or (rec.fecha_produccion, rec.fecha_venc) not in otras


def _picado_en(line, lot):
    """Lo ya picado de una línea en ese lote (sus registros de picking). V253: sin contar la otra parte del mismo
    número de lote con otras fechas."""
    otras = _otras_fechas(lot)
    m = _memo_vista()
    if m is not None:
        k = ("recs", line.id)
        if k not in m:
            m[k] = list(db().execute(select(PickingRecord).where(PickingRecord.line_id == line.id)).scalars())
        recs = m[k]
    else:
        recs = db().execute(select(PickingRecord).where(PickingRecord.line_id == line.id)).scalars()
    return sum(x.cantidad or 0 for x in recs if rec_de_lote(x, lot, otras))


def _blanda(r):
    """V169: cuánto de una reserva de otra OV es solo «recomendado» (se puede tomar): lo no picado, mientras esa OV no
    termine su picking. Lo picado o de una OV que ya terminó queda reservado."""
    m = _memo_vista()
    if m is not None and ("blanda", r.id) in m:
        return m[("blanda", r.id)]
    o = r.line.order
    if o.estado not in ("EVALUADA", "EN_PREPARACION"):
        v = 0.0
    elif _orden_con_listo(o.id, m):
        v = 0.0
    else:
        v = max((r.cantidad or 0) - _picado_en(r.line, r.lot), 0.0)
    if m is not None:
        m[("blanda", r.id)] = v
    return v


def _orden_con_listo(oid, m=None):
    if m is not None and ("listo", oid) in m:
        return m[("listo", oid)]
    v = any(x.estado == "LISTO" for x in db().execute(select(PickingTask).where(PickingTask.order_id == oid)).scalars())
    if m is not None:
        m[("listo", oid)] = v
    return v


def lotes_del_despacho(t, producto, excluir_linea=None):
    """V170: lotes de un producto en uso (reservados o picados) en todo el despacho del cliente: sus OV con la misma fecha
    comprometida y almacén."""
    from ..models import SalesOrder
    q = (select(PickingTask).join(SalesOrder, PickingTask.order_id == SalesOrder.id)
         .where(SalesOrder.customer_id == t.order.customer_id, SalesOrder.fecha_compromiso == t.order.fecha_compromiso,
                PickingTask.warehouse_code == t.warehouse_code))
    out = set()
    for tk in db().execute(q).scalars():
        for l in tk.order.lines:
            if not l.activa or l.product_code != producto or (excluir_linea is not None and l.id == excluir_linea.id):
                continue
            out |= {r.lot_id for r in l.reservations if r.estado in ("ACTIVA", "CONSUMIDA")}
    return out


def liberar_blandas(lot, order, necesita, user=None):
    """V232: para tomar `necesita` de un lote que no tiene tanto libre, se quita lo solo recomendado (sin picar) a otras
    OV, como al escanear (V169); a esas OV se les recalcula otro lote. Devuelve las OV afectadas."""
    from .stock import _release, evaluate_order, free_qty
    falta = necesita - free_qty(lot)
    afectadas = []
    for r in sorted([r for r in lot.reservations if r.estado == "ACTIVA" and r.line.order_id != order.id],
                    key=lambda r: -r.id):
        if falta <= 1e-9:
            break
        x = min(_blanda(r), falta)
        if x <= 1e-9:
            continue
        if x >= (r.cantidad or 0) - 1e-9:
            _release(r, f"Lote picado para la OV {order.numero}")
        else:
            r.cantidad -= x
        falta -= x
        afectadas.append(r.line.order)
    db().flush()
    for o in {x.id: x for x in afectadas}.values():
        try:
            evaluate_order(o, user, "REEVALUACION")
        except BusinessError:
            pass
    return afectadas


def tomable(lot, order):
    """V169: lo que una OV puede tomar de un lote: lo libre más lo solo recomendado a otras OV."""
    from .stock import free_qty
    extra = sum(_blanda(r) for r in lot.reservations if r.estado == "ACTIVA" and r.line.order_id != order.id)
    return free_qty(lot) + extra


def tomar_lote(t, user, line, lote, q):
    """V169: la reserva se confirma con lo que se pica. Al escanear un lote del mismo producto que no es el recomendado
    (o cuando el recomendado no alcanza), la OV toma de ese lote lo que necesita: primero baja lo recomendado aún no
    picado de sus otros lotes, y si el lote está recomendado a otras OV se lo quita y a esas OV se les recalcula otro
    lote. No se toma lo ya reservado (picado o de OV que terminaron su picking). Queda como cambio de lote para la
    validación final del líder."""
    from . import lotes as _lotes
    from ..models import Reservation, StockLot
    from .stock import _release, evaluate_order, free_qty, lot_usable
    lot = next((x for x in sorted(db().execute(select(StockLot).where(StockLot.product_code == line.product_code,
                                                                      StockLot.warehouse_code == t.warehouse_code)).scalars(),
                                  key=lambda x: (x.estado == "POR_LIQUIDAR", x.id))  # V253: primero el lote de SAP
                if _lotes.misma(x.lote, lote) and (x.cantidad or 0) > 0), None)
    if lot is None:
        raise BusinessError(f"El lote {lote} de {line.product_code} no tiene stock en {t.warehouse_code}.")
    # V173: si dos auxiliares escanean el mismo lote a la vez, el segundo espera al primero y ve el saldo ya actualizado
    db().refresh(lot, with_for_update=True)
    ok, porque = lot_usable(lot, t.order.fecha_compromiso, t.order.customer)
    aviso_lote = ""
    if not ok:
        # V228: el inventario no está sincerado: se pica con normalidad y queda registrado. Lote bloqueado por Calidad
        # (no disponible) → la guía espera su liberación; vida útil o plazo del cliente → lo ve quien valida. Lo que
        # no se permite: vencido, almacén no habilitado o restringido por Calidad para este cliente.
        if not param("picking_permitir_lote_observado", True) or porque.startswith(("Vencido", "Almacén", "Calidad:")):
            raise BusinessError(f"El lote {lot.lote} no se puede usar: {porque}.")
        aviso_lote = porque
    propias = [r for r in line.reservations if r.estado == "ACTIVA" and r.lot_id == lot.id]
    pendiente = sum(r.cantidad or 0 for r in propias) - _picado_en(line, lot)
    falta = q - max(pendiente, 0)
    if falta <= 1e-9:
        return None
    pedido_libre = (line.cantidad or 0) - (line.despachado or 0) - (line.preparado or 0)
    if pedido_libre <= 1e-9:
        raise BusinessError(f"Ya se picó todo lo pedido de {line.product_code}: ya completó.")
    if q > pedido_libre + 1e-9:
        raise BusinessError(f"De {line.product_code} solo faltan {pedido_libre:g} y este código suma {q:g}: "
                            "abra el paquete y escanee las unidades.")
    # V170: máximo de lotes por producto que acepta el cliente, en todo su despacho (todas sus OV de esa fecha y almacén)
    from .customer_conditions import max_lots
    maxl = max_lots(t.order.customer)
    if maxl and not propias:
        en_uso = lotes_del_despacho(t, line.product_code, excluir_linea=line)
        for r in line.reservations:  # de esta línea quedan los lotes con algo picado o con recomendado que no se suelta
            if r.estado == "ACTIVA" and r.lot_id != lot.id and (
                    _picado_en(line, r.lot) > 1e-9 or (r.cantidad or 0) - _picado_en(line, r.lot) > falta + 1e-9):
                en_uso.add(r.lot_id)
        if len(en_uso | {lot.id}) > maxl:
            raise BusinessError(f"{t.order.customer.nombre} acepta máximo {maxl} lote(s) por producto en su despacho: "
                                "complete con un lote que ya está usando.")
    if tomable(lot, t.order) + 1e-9 < falta:
        raise BusinessError(f"Del lote {lot.lote} solo se pueden tomar {tomable(lot, t.order):g} (el resto ya está reservado).")
    # 1) baja lo recomendado aún no picado de los otros lotes de esta línea. V209: solo lo que excede lo que la línea
    # aún no tiene recomendado (lo pedido sin lote se toma primero: no se quita a los otros lotes)
    sin_reserva = max((line.cantidad or 0) - (line.despachado or 0)
                      - sum(r.cantidad or 0 for r in line.reservations if r.estado == "ACTIVA"), 0)
    quitar, anteriores = max(falta - sin_reserva, 0), []
    for r in sorted([r for r in line.reservations if r.estado == "ACTIVA" and r.lot_id != lot.id], key=lambda r: -r.id):
        if quitar <= 1e-9:
            break
        libre_r = max((r.cantidad or 0) - _picado_en(line, r.lot), 0)
        x = min(libre_r, quitar)
        if x <= 1e-9:
            continue
        anteriores.append(r.lot.lote)
        if x >= (r.cantidad or 0) - 1e-9:
            _release(r, f"Se picó el lote {lot.lote} (recomendado: {r.lot.lote})")
        else:
            r.cantidad -= x
        quitar -= x
    # 2) si el lote no tiene libre, se toma lo recomendado a otras OV (y a esas se les recalcula otro lote)
    afectadas = []
    necesita = falta - free_qty(lot)
    for r in sorted([r for r in lot.reservations if r.estado == "ACTIVA" and r.line.order_id != t.order_id],
                    key=lambda r: -r.id):
        if necesita <= 1e-9:
            break
        x = min(_blanda(r), necesita)
        if x <= 1e-9:
            continue
        if x >= (r.cantidad or 0) - 1e-9:
            _release(r, f"Lote picado para la OV {t.order.numero}")
        else:
            r.cantidad -= x
        necesita -= x
        afectadas.append(r.line.order)
    if propias:
        propias[0].cantidad = (propias[0].cantidad or 0) + falta
    else:
        nueva = Reservation(ov_line_id=line.id, lot_id=lot.id, cantidad=falta, estado="ACTIVA")
        db().add(nueva)
        line.reservations.append(nueva)
        lot.reservations.append(nueva)
    db().flush()
    for o in {x.id: x for x in afectadas}.values():
        try:
            evaluate_order(o, user, "REEVALUACION")
        except BusinessError:
            pass
    cambio = {"ts": now().isoformat(), "user": user.nombre, "producto": line.product_code,
              "lote_anterior": ", ".join(dict.fromkeys(anteriores)), "lote_nuevo": lot.lote, "cantidad": falta,
              "motivo": "Lote distinto al recomendado" if anteriores else "Lote adicional (lo recomendado no alcanzaba)",
              "observacion": ("tomado de lo recomendado a la(s) OV " + ", ".join(sorted({o.numero for o in afectadas})))
              if afectadas else "", "estado_lote_anterior": "DISPONIBLE (reserva liberada)" if anteriores else ""}
    if aviso_lote:  # V228: lo ve quien valida (y Calidad si el lote está bloqueado)
        cambio["aviso_lote"] = aviso_lote
        _avisar_validador(t, user, lot, aviso_lote)
    t.cambios_lote = list(t.cambios_lote or []) + [cambio]
    audit(user, "PICKING_TOMA_LOTE", "SalesOrder", t.order.numero, cambio)
    return cambio


def _avisar_validador(t, user, lot, porque):
    """V228: «picar normal pero la alerta le llega al encargado que valida para que lo tenga en cuenta al validar»."""
    alerts.emit("PICKING_LOTE_CON_AVISO", f"Al validar: lote {lot.lote} de {lot.product_code} ({porque}) · OV {t.order.numero}",
                f"{user.nombre} picó el lote {lot.lote} de {lot.product_code} para "
                f"{t.order.customer.nombre if t.order.customer else '-'} (despacho {t.order.fecha_compromiso:%d/%m/%Y}): "
                f"{porque}. Téngalo en cuenta al validar el picking."
                + (" La guía espera que Calidad libere el lote." if lot.estado != "DISPONIBLE" else ""),
                "PickingTask", t.id, creado_por=user if getattr(user, "id", None) else None,
                dedup_key=f"PICK_AVISO:{t.id}:{lot.id}")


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
    if tomable(nuevo, t.order) + 1e-9 < qty:  # V232: lo solo recomendado a otras OV también se puede tomar
        raise BusinessError(f"El lote {nuevo.lote} solo tiene {tomable(nuevo, t.order):g} disponibles para esta OV "
                            "(lo demás ya está picado o reservado).")
    liberar_blandas(nuevo, t.order, qty, user)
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


def escaneo_sumar(t, user, line_id, lote, unidades, fp=None, fv=None):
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
    db().refresh(line, with_for_update=True)  # V173: un escaneo a la vez por línea (picking simultáneo)
    if not _es_asignado(t, user):
        raise BusinessError("Este picking no le fue asignado.")
    reanudar(t, user)  # V231
    if t.estado != "EN_PROCESO":
        raise BusinessError("Inicie el picking con su foto antes de registrar.")
    _no_por_validar(t)
    tomar_lote(t, user, line, lote, q)  # V169: cualquier lote válido del producto; la reserva sigue a lo picado
    res = [r for r in line.reservations if r.estado == "ACTIVA" and r.lot is not None and _lotes.misma(r.lot.lote, lote)
           and r.lot.warehouse_code == t.warehouse_code]
    if not res:
        raise BusinessError(f"El lote {lote} no está disponible para esta OV.")
    recs = [x for x in db().execute(select(PickingRecord).where(PickingRecord.task_id == t.id,
                                                                 PickingRecord.line_id == line.id)).scalars()
            if _lotes.misma(x.lote, lote)]
    reservado = sum(r.cantidad or 0 for r in res)
    hecho = sum(x.cantidad or 0 for x in recs)
    if hecho + q > reservado + 1e-9:
        falta = max(reservado - hecho, 0)
        raise BusinessError(f"Del lote {res[0].lot.lote} solo faltan {falta:g} y este código suma {q:g}: "
                            + ("ya completó este lote." if falta <= 1e-9 else "abra el paquete y escanee las unidades."))
    fp, fv = fechas_de_variante(res[0].lot.variantes, res[0].lot.lote, fp, fv)  # V240
    record(t, user, line.id, q, res[0].lot.lote, fp, fv, comentario="Escaneo")
    db().flush()
    nuevo = db().execute(select(PickingRecord).where(PickingRecord.task_id == t.id, PickingRecord.line_id == line.id,
                                                      PickingRecord.comentario == "Escaneo")
                         .order_by(PickingRecord.id.desc())).scalars().first()
    # V240: un registro por lote y por fechas (el mismo lote con otra FP/FV va aparte, para la pre-guía)
    mios = [x for x in db().execute(select(PickingRecord).where(PickingRecord.task_id == t.id, PickingRecord.line_id == line.id,
                                                                 PickingRecord.comentario == "Escaneo")
                                    .order_by(PickingRecord.id)).scalars() if _lotes.misma(x.lote, lote)
            and (nuevo is None or (x.fecha_produccion, x.fecha_venc) == (nuevo.fecha_produccion, nuevo.fecha_venc))]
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
    db().refresh(line, with_for_update=True)  # V173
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
    from .picking_validacion import _objetivo, avance
    return {"ok": True, "line_id": line.id, "picado": line.preparado or 0, "pedido": _objetivo(line), "avance": avance(t.order),
            "quien": quien_pico([line])}  # V194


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
    if tomable(lot, t.order) + 1e-9 < q:  # V232: igual que el stock «libre» de la pantalla (V188)
        raise BusinessError(f"El lote {lot.lote} solo tiene {tomable(lot, t.order):g} disponibles para esta OV "
                            "(lo demás ya está picado o reservado).")
    liberar_blandas(lot, t.order, q, user)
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
        abiertas = [t for t in todas if t.estado != "LISTO"]
        if not abiertas and todas and _falta_preparar(o) and not por_validar_lider(o):
            # V220: todo listo pero aún falta preparar: otra tarea en el mismo almacén para lo que falta
            t = PickingTask(order_id=o.id, warehouse_code=todas[-1].warehouse_code, fecha=_fecha_programada(o),
                            asignados=[], observacion=f"Lo que aún falta picar de la OV {o.numero}.")
            db().add(t)
            db().flush()
            abiertas = [t]
            creadas += 1
        tareas += abiertas
    if not tareas:
        raise BusinessError("El picking de estas OV ya está listo para despacho.")
    for t in tareas:
        validos = {u.id for u in staff_tarea(t)}  # V373
        sel = [i for i in ids if i in validos]
        if not sel:
            raise BusinessError(f"Para el almacén {t.warehouse_code} (OV {t.order.numero}) marque a alguien de ese almacén.")
        assign(t, user, sel)
    return {"tareas": len(tareas), "creadas": creadas}


# ------------------------------------------------------------------ V189: asignación automática solo con el botón
def _falta_preparar(order):
    return any(l.activa and (l.cantidad or 0) - (l.despachado or 0) - (l.preparado or 0) > 1e-9 for l in order.lines)


def por_validar_lider(order):
    """V220: su picking terminó y espera la validación final del Líder Operativo (no hay nada que asignar)."""
    from .picking_validacion import por_validar
    ts = tasks_of(order)
    return bool(ts) and not any(t.estado != "LISTO" for t in ts) and any(por_validar(t) for t in ts)


def sin_asignar(order):
    """La OV no tiene a nadie asignado en su picking pendiente (o aún no tiene tarea). V220: también si todas sus
    tareas están listas pero aún le falta preparar algo (p. ej. SAP aumentó la cantidad) y no espera validación."""
    ts = tasks_of(order)
    if not ts:
        return True
    if any(t.estado != "LISTO" and not (t.asignados or []) for t in ts):
        return True
    return not any(t.estado != "LISTO" for t in ts) and _falta_preparar(order) and not por_validar_lider(order) \
        and not faltante_decidido(order)


def faltante_decidido(order):
    """V238: el líder ya validó la OV como incompleta (el faltante se decidió: saldo o despacho parcial): lo que falta no
    es para asignar otra vez en este despacho."""
    ts = tasks_of(order)
    if order.decision_parcial == "APROBADA":
        return True
    vf = (ts[-1].validacion_final or {}) if ts else {}
    return vf.get("estado") in ("VALIDADO", "COINCIDE") and bool(vf.get("incompleto"))


ESTADO_PEDIDO = {  # V238: el estado del pedido en palabras simples (Consolidado del picking)
    "SIN_EMPEZAR": ("Aún no se empieza a picar", "warn"),
    "PICANDO": ("Se está picando", "info"),
    "DEVUELTO": ("Devuelto: hay que corregir", "ALTA"),
    "POR_VALIDAR": ("Ya picado · falta que lo valide el líder", "MEDIA"),
    "VALIDADO": ("Ya picado y validado ✓", "ok"),
    "VALIDADO_INCOMPLETO": ("Validado incompleto (falta algo) ✓", "MEDIA"),
}


def estado_pedido(ords):
    """V238: cómo va el pedido del cliente (todas sus OV juntas)."""
    from .picking_validacion import estado as _ev
    ts = [t for o in ords for t in tasks_of(o)]
    if not ts or all(t.estado == "PROGRAMADO" for t in ts):
        return "SIN_EMPEZAR"
    vals = [_ev(t) for t in ts]
    if "OBSERVADO" in vals:
        return "DEVUELTO"
    if any(t.estado != "LISTO" and _ev(t) != "POR_VALIDAR" for t in ts):
        return "PICANDO"
    if "POR_VALIDAR" in vals:
        return "POR_VALIDAR"
    if any(_falta_preparar(o) and not faltante_decidido(o) for o in ords):
        return "PICANDO"
    return "VALIDADO_INCOMPLETO" if any((t.validacion_final or {}).get("incompleto") for t in ts) else "VALIDADO"


def asignar_automatico(user, grupos, almacen_defecto=""):
    """V189: el Líder Operativo pulsa «Asignar automáticamente» en el Consolidado del picking: para la fecha de despacho
    filtrada, cada despacho del cliente (sus OV sin asignar) va al auxiliar en turno con menos carga ese día (como la
    propuesta de antes). grupos: lista de listas de OV (una por cliente y fecha). No toca lo ya asignado."""
    from .shifts import filter_on_shift
    if not has_perm(user, "picking.asignar"):
        raise BusinessError("Asigna el picking el Líder Operativo o el Supervisor de Almacén.")
    asignadas, sin_personal = 0, []
    for ords in grupos:
        pend = [o for o in ords if sin_asignar(o)]
        if not pend:
            continue
        o0 = pend[0]
        ts = [t for o in pend for t in tasks_of(o) if t.estado != "LISTO"]
        wh = (ts[0].warehouse_code if ts else None) or next(iter(_warehouses(o0)), None) or almacen_defecto or \
            (user.almacen or "").strip() or "ALM-001"
        fecha = ts[0].fecha if ts else _fecha_programada(o0)
        auxs = filter_on_shift(staff(wh, ROLES_PROPUESTA), fecha)
        if not auxs:
            sin_personal.append(f"{o0.customer.nombre if o0.customer else '-'} ({wh})")
            continue
        carga = Counter()
        for x in db().execute(select(PickingTask).where(PickingTask.fecha == fecha)).scalars():
            for uid in x.asignados or []:
                carga[uid] += 1
        u = min(auxs, key=lambda a: (carga[a.id], a.id))
        asignar_consolidado(user, pend, [u.id], wh)
        asignadas += len(pend)
    if not asignadas and not sin_personal:
        raise BusinessError("No hay pedidos sin asignar para esa fecha.")
    audit(user, "PICKING_ASIGNACION_AUTOMATICA", "PickingTask", "", {"ov": asignadas, "sin_personal": sin_personal})
    return {"asignadas": asignadas, "sin_personal": sin_personal}


MARCA_DESASIGNAR = "V189_DESASIGNAR_AUTOMATICAS"


def desasignar_automaticas_una_vez():
    """V189: una sola vez al actualizar el servidor: se quita la asignación que hizo el sistema solo (al programar) en los
    pickings que no se han iniciado ni tienen avance. Se conservan los iniciados, los que tienen algo picado y los que
    asignó una persona (asignado_por). Queda en la auditoría."""
    from ..models import AuditLog
    s = db()
    if s.execute(select(AuditLog.id).where(AuditLog.accion == MARCA_DESASIGNAR)).first():
        return 0
    quitadas = []
    for t in s.execute(select(PickingTask).where(PickingTask.estado == "PROGRAMADO")).scalars():
        if not (t.asignados or []) or t.asignado_por is not None:
            continue
        if s.execute(select(PickingRecord.id).where(PickingRecord.task_id == t.id)).first() is not None:
            continue
        if any((l.preparado or 0) > 1e-9 for l in t.order.lines):
            continue
        quitadas.append({"tarea": t.id, "ov": t.order.numero, "fecha": t.fecha.isoformat(), "asignados": list(t.asignados)})
        t.asignados, t.reportantes = [], []
        cerrar_asignacion(t, "Asignación automática retirada: la asigna el Líder Operativo")
    s.add(AuditLog(user_id=None, accion=MARCA_DESASIGNAR, entidad="PickingTask", entidad_id="automaticas",
                   detalle={"quitadas": quitadas, "ts": now().isoformat()}))
    s.flush()
    return len(quitadas)


def quien_pico(lineas):
    """V194: cantidad picada por persona de esas líneas (todas sus tareas)."""
    out = {}
    ids = [l.id for l in lineas]
    if not ids:
        return out
    for rec in db().execute(select(PickingRecord).where(PickingRecord.line_id.in_(ids))).scalars():
        if rec.user is not None:
            out[rec.user.nombre] = round(out.get(rec.user.nombre, 0) + (rec.cantidad or 0), 6)
    return {k: v for k, v in out.items() if v > 1e-9}



def programar_pendientes(user=None, dias=None, hoy=None):
    """V202: OV abiertas que se pueden picar y aún no tienen picking (p. ej. las que llegaron con cobertura incompleta):
    se programan, para que la programación tenga todas las OV del despacho. Hasta «dias» de anticipación."""
    from .orders import puede_picar
    hoy = hoy or date.today()
    dias = int(param("picking_programar_dias", 7) if dias is None else dias)
    n = 0
    q = select(SalesOrder).where(SalesOrder.estado.in_(("EVALUADA", "EN_PREPARACION")),
                                 SalesOrder.fecha_compromiso <= hoy + timedelta(days=dias))
    for o in db().execute(q).scalars():
        if puede_picar(o) and not tasks_of(o):
            n += len(preschedule(o, user, hoy))
    return n
