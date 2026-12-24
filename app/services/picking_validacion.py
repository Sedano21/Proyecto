"""V157 (11-dic-2026): dos validaciones del picking.

1. Al inicio (ya existía): el Líder Operativo revisa los lotes que asignó el sistema (FEFO, condiciones del cliente).
2. Al final (nueva): al marcar «Todo listo», el sistema compara lo que picó el auxiliar con lo asignado.
   - Si coincide (mismos lotes y cantidades completas): «Coincide» y sigue solo, sin otra revisión.
   - Si no coincide (lote cambiado o agregado, o salió incompleto): queda «Por validar» y le llega la tarea al Líder
     Operativo, al Coordinador de Almacén y al Jefe de Logística. Quien valida puede:
       · Validar: sigue al despacho; si salió incompleto, lo no picado se libera y el saldo se reprograma (misma lógica
         del despacho parcial: OV de saldo a la fecha indicada al confirmar la salida).
       · Devolver: con motivo; los auxiliares corrigen y vuelven a marcar listo.
       · Reprogramar la OV: cuando no se picó nada de ella (no sale en este despacho).
"""
from datetime import date

from sqlalchemy import select

from ..db import db
from ..models import PickingRecord, PickingTask, now
from . import alerts
from . import lotes
from .core import BusinessError, audit, has_perm

PERM = "picking.validar_final"
ESTADOS = {"COINCIDE": "Coincide", "POR_VALIDAR": "Por validar", "OBSERVADO": "Devuelto para corregir",
           "VALIDADO": "Validado", "REPROGRAMADO": "OV reprogramada"}


def estado(t):
    return (t.validacion_final or {}).get("estado", "")


def por_validar(t):
    return estado(t) == "POR_VALIDAR"


def _objetivo(line):
    """V169: la meta del picking es lo pedido (la reserva sigue a lo picado); con despacho parcial aprobado, lo reservado."""
    from .stock import line_reserved
    if line.order.decision_parcial == "APROBADA":
        return line_reserved(line)
    return max((line.cantidad or 0) - (line.despachado or 0), 0)


def avance_linea(l):
    """V356: (meta, hecho) de una línea para el % de avance. «6 de 12 picados y sale 0 %»: con guía parcial en SAP lo
    entregado se restaba de la meta y lo picado de esos productos ya no contaba. Ahora la meta es todo lo pedido y lo
    hecho es lo picado o lo ya entregado (lo que sea mayor), sin pasar de
    lo pedido. Con despacho parcial aprobado sigue la meta reservada."""
    if l.order.decision_parcial == "APROBADA":
        ob = _objetivo(l)
        return ob, min(l.preparado or 0, ob)
    pedido = l.cantidad or 0
    desp, prep = l.despachado or 0, l.preparado or 0
    # lo picado ya incluye lo que se guió en SAP: el mayor de los dos (nunca infla el avance)
    hecho = max(desp, prep)
    return pedido, min(hecho, pedido)


def avance(order):
    """V169: % picado frente a lo pedido (o a lo reservado si hay despacho parcial aprobado). V356: ver avance_linea."""
    pares = [avance_linea(l) for l in order.lines if l.activa]
    obj = sum(a for a, _ in pares)
    hecho = sum(b for _, b in pares)
    return round(100.0 * hecho / obj, 1) if obj else 100.0


def diferencias(t):
    """Lo que no coincide con lo asignado por el sistema: lotes cambiados o agregados y líneas incompletas."""
    out = []
    juntos = {}  # V171: los escaneos del mismo cambio de lote se suman en una sola línea
    for c in t.cambios_lote or []:
        k = (c.get("producto", ""), c.get("lote_anterior", ""), c.get("lote_nuevo", ""), c.get("motivo", ""),
             c.get("ts", "") if c.get("motivo") == "CORRECCION" else "")  # V181: cada corrección por separado
        if k in juntos:
            juntos[k]["cantidad"] = (juntos[k].get("cantidad") or 0) + (c.get("cantidad") or 0)
        else:
            juntos[k] = dict(c)
    for c in juntos.values():
        if c.get("aviso_lote"):  # V228: lote bloqueado o fuera de la vida útil del cliente, picado igual
            out.append({"tipo": "LOTE_CON_AVISO", "producto": c.get("producto", ""),
                        "detalle": f"Lote {c.get('lote_nuevo', '')} picado con aviso: {c['aviso_lote']}"})
        if c.get("motivo") == "CORRECCION":  # V181: lo corrigió quien valida
            out.append({"tipo": "CORREGIDO", "producto": c.get("producto", ""),
                        "detalle": f"Corregido por {c.get('corregido_por', '')}: lote {c.get('lote_anterior', '')} × "
                                   f"{c.get('cantidad_anterior', 0):g} → "
                                   + (f"lote {c['lote_nuevo']} × {c.get('cantidad', 0):g}" if c.get("lote_nuevo") else "quitado")
                                   + (f" · {c['observacion']}" if c.get("observacion") else "")})
        elif c.get("por_liquidar"):  # V177: lote del sticker que no está en SAP ni en el módulo
            out.append({"tipo": "LOTE_POR_LIQUIDAR", "producto": c.get("producto", ""),
                        "detalle": f"Lote del sticker {c.get('lote_nuevo', '')} (FP {_f(c.get('fp'))}, FV {_f(c.get('fv'))}) "
                                   f"× {c.get('cantidad', 0):g}: "
                                   + ("se picó más de lo que dice SAP, falta regularizar el stock en SAP" if c.get("falta_stock")
                                      else f"en SAP está en {c['traslado_de']}, falta el traslado en SAP" if c.get("traslado_de")
                                      else "no está en SAP ni en el módulo, por liquidar en SAP")
                                   + (f" · {c['observacion']}" if c.get("observacion") else "")})
        elif c.get("lote_anterior"):
            out.append({"tipo": "LOTE_CAMBIADO", "producto": c.get("producto", ""),
                        "detalle": f"Lote recomendado {c['lote_anterior']} → picado {c.get('lote_nuevo', '')} "
                                   f"({c.get('cantidad', 0):g}) · " + ": ".join(x for x in (c.get('motivo', ''),
                                                                                    c.get('observacion', '')) if x)})
        else:
            out.append({"tipo": "LOTE_AGREGADO", "producto": c.get("producto", ""),
                        "detalle": f"Lote agregado {c.get('lote_nuevo', '')} ({c.get('cantidad', 0):g}) · "
                                   f"{c.get('observacion', '') or c.get('motivo', '')}".strip(" ·")})
    for l in t.order.lines:
        if not l.activa:
            continue
        obj = _objetivo(l)
        if obj - (l.preparado or 0) > 1e-9:
            out.append({"tipo": "INCOMPLETO", "producto": l.product_code,
                        "detalle": f"Picado {l.preparado or 0:g} de {obj:g} (faltan {obj - (l.preparado or 0):g})"})
    return out


def _f(iso):
    try:
        return date.fromisoformat(str(iso)[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return "—"


def espera_validacion(order):
    """Mientras alguna tarea de la OV tenga cambios de lote sin validar, la OV no pasa sola a «Preparada»."""
    for t in db().execute(select(PickingTask).where(PickingTask.order_id == order.id)).scalars():
        if t.cambios_lote and estado(t) not in ("VALIDADO",):
            return True
    return False


def _cerrar_tarea(t, user, foto, observacion=""):
    """Lo mismo que «Todo listo» de siempre: la tarea queda lista y se avisa al montacarguista."""
    from .picking import cerrar_asignacion
    t.estado, t.fin_ts, t.foto_listo = "LISTO", now(), foto or t.foto_listo
    cerrar_asignacion(t, "Picking terminado")
    if observacion:
        t.observacion = (t.observacion + "\n" if t.observacion else "") + observacion
    alerts.emit("MONTACARGUISTA_DESPACHO", f"Picking listo: trasladar OV {t.order.numero} a la zona de despacho",
                f"Almacén {t.warehouse_code}. {observacion}".strip(), "SalesOrder", t.order_id, creado_por=user,
                dedup_key=f"PICK_LISTO:{t.id}")
    audit(user, "PICKING_LISTO", "SalesOrder", t.order.numero, {"tarea": t.id})


DECLARADOS = {"INCOMPLETO": "Sale con menos productos de lo pedido", "NO_SALE": "La OV no sale (no se picó nada)"}


def marcar_listo(t, user, foto, observacion="", declarado=None):
    """«Todo listo» del auxiliar: compara lo picado con lo asignado. Devuelve COINCIDE o POR_VALIDAR.
    V162: si falta picar, el botón está bloqueado y el auxiliar declara si la OV sale con menos productos (INCOMPLETO) o
    si no sale (NO_SALE), con el motivo; el Líder Operativo decide al validar."""
    from .orders import finish_preparation, prep_progress
    from .picking import _es_asignado
    if not _es_asignado(t, user):
        raise BusinessError("Este picking no le fue asignado.")
    if t.estado != "EN_PROCESO":
        raise BusinessError("El picking no está en proceso.")
    if por_validar(t):
        raise BusinessError("Lo picado ya está por validar por el Líder Operativo.")
    picado = sum(l.preparado or 0 for l in t.order.lines if l.activa)
    falta = avance(t.order) < 100 - 1e-9
    if falta:
        if declarado not in DECLARADOS:
            raise BusinessError("Aún falta picar: termine de picar o indique si la OV sale con menos productos o si no sale.")
        if declarado == "NO_SALE" and picado > 1e-9:
            raise BusinessError("Ya se picó parte de esta OV: elija «Sale con menos productos de lo pedido».")
        if declarado == "INCOMPLETO" and picado <= 1e-9:
            raise BusinessError("No se picó nada de esta OV: elija «La OV no sale».")
        if not (observacion or "").strip():
            raise BusinessError("Indique el motivo: por qué falta (no se encontró, dañado, sin stock físico…).")
    else:
        declarado = None
    if not foto and declarado != "NO_SALE":
        raise BusinessError("Tome la foto de la mercadería lista.")
    difs = diferencias(t)
    from .core import param
    # V183: «por seguridad» todo picking terminado lo valida el líder (o quien valida), aunque coincida con lo asignado;
    # con el parámetro en falso vuelve la regla de V157 (si coincide, pasa solo)
    if not difs and not param("picking_validar_siempre", True):
        _cerrar_tarea(t, user, foto, observacion)
        t.validacion_final = {"anteriores": _previas(t), "estado": "COINCIDE", "ts": now().isoformat(),
                              "user": user.nombre}
        if t.order.estado in ("EVALUADA", "EN_PREPARACION") and prep_progress(t.order) >= 100 - 1e-9:
            finish_preparation(t.order, user)  # (si tuvo cambios de lote validados antes, aún no estaba preparada)
        return "COINCIDE"
    if any(d["tipo"] == "INCOMPLETO" for d in difs) and not (observacion or "").strip():
        raise BusinessError("Salió incompleto: indique en la observación por qué falta (no se encontró, dañado, etc.).")
    previas = _previas(t)  # V237: las validaciones anteriores (picking reabierto) quedan en el historial
    t.validacion_final = {"anteriores": previas, "estado": "POR_VALIDAR", "diferencias": difs, "coincide": not difs, "foto": foto, "observacion": (observacion or "").strip(),
                          "ts": now().isoformat(), "user": user.nombre, "user_id": user.id, "declarado": declarado or "",
                          "declarado_txt": DECLARADOS.get(declarado, "")}
    resumen = "; ".join(f"{d['producto']}: {d['detalle']}" for d in difs) or "Lo picado coincide con lo asignado"
    incompleto = any(d["tipo"] == "INCOMPLETO" for d in difs)
    # V171: urgente si salió incompleto o la OV no sale; si solo se usó otro lote, aviso normal (se valida sin apuro). Le
    # llega también a quien asignó el picking
    sticker = any(d["tipo"] == "LOTE_POR_LIQUIDAR" for d in difs)
    titulo = (f"URGENTE: picking incompleto de la OV {t.order.numero}: validar" if incompleto
              else f"Picking terminado de la OV {t.order.numero} (lote del sticker por liquidar en SAP): validar" if sticker
              else f"Picking terminado de la OV {t.order.numero} (otro lote): validar" if difs
              else f"Picking terminado de la OV {t.order.numero} (coincide con lo asignado): validar")
    alerts.emit("PICKING_POR_VALIDAR", titulo,
                f"Cliente {t.order.customer.nombre} · almacén {t.warehouse_code}. {resumen}."
                + (f" Observación: {observacion.strip()}" if (observacion or "").strip() else ""),
                "SalesOrder", t.order_id, prioridad="ALTA" if incompleto else "MEDIA",
                extra_users=[t.asignado_por] if t.asignado_por else None, creado_por=user,
                dedup_key=f"PICK_VALFIN:{t.id}:{now():%Y%m%d%H%M%S}")
    audit(user, "PICKING_POR_VALIDAR", "SalesOrder", t.order.numero, {"tarea": t.id, "diferencias": difs})
    return "POR_VALIDAR"


def _previas(t):
    vf = t.validacion_final or {}
    return list(vf.get("anteriores") or [])


def _cerrar_aviso(t, motivo):
    """Cierra los avisos «por validar» de esta tarea (V171: uno por cada vez que se marcó listo)."""
    from ..models import Alert
    for a in db().execute(select(Alert).where(Alert.dedup_key.like(f"PICK_VALFIN:{t.id}%"),
                                              Alert.estado.notin_(alerts.CERRADOS))).scalars():
        alerts.close_by_system(a.dedup_key, motivo)


def _check(t, user):
    if not has_perm(user, PERM):
        raise BusinessError("Lo valida el Líder Operativo, el Coordinador o Asistente de Almacén, o el Jefe o Coordinador "
                            "de Logística.")
    if not por_validar(t):
        raise BusinessError("Este picking no está por validar.")


def _ajustar_reservas_a_lo_picado(t, user, motivo):
    """Lo no picado deja de estar reservado (queda libre) para que el despacho y el saldo salgan bien."""
    from .stock import _release
    recs = list(db().execute(select(PickingRecord).where(PickingRecord.order_id == t.order_id)).scalars())
    for l in t.order.lines:
        if not l.activa:
            continue
        for r in sorted([r for r in l.reservations if r.estado == "ACTIVA"], key=lambda r: r.id):
            picado = sum(x.cantidad or 0 for x in recs if x.line_id == l.id and r.lot and lotes.misma(x.lote, r.lot.lote))
            if picado <= 1e-9:
                _release(r, motivo)
            elif picado < r.cantidad - 1e-9:
                r.cantidad = picado


def es_faltante(t):
    """V187: tarea creada para volver a picar el faltante de la misma OV (hay otra tarea anterior de la OV)."""
    return any(x.id < t.id for x in db().execute(select(PickingTask).where(PickingTask.order_id == t.order_id)).scalars())


def _recomendar_faltante(t):
    """V187: lote recomendado para lo que falta (FEFO, solo saldo libre de lotes que el cliente acepta), como al evaluar la
    OV; si no hay stock, el auxiliar pica con otro lote o anota el del sticker (V177)."""
    from ..models import Reservation
    from .picking import lot_options
    from .stock import free_qty, line_reserved
    for l in t.order.lines:
        if not l.activa:
            continue
        falta = (l.cantidad or 0) - (l.despachado or 0) - line_reserved(l)
        for lot in lot_options(t, l):
            if falta <= 1e-9:
                break
            q = min(free_qty(lot), falta)
            if q <= 1e-9:
                continue
            r = Reservation(ov_line_id=l.id, lot_id=lot.id, cantidad=q, estado="ACTIVA")
            db().add(r)
            l.reservations.append(r)
            falta -= q
    db().flush()


def _crear_faltante(t, user, fecha):
    """V187: el faltante sigue en la misma OV: otra tarea de picking para la fecha elegida, con el mismo personal."""
    from . import picking as pk
    nueva = PickingTask(order_id=t.order_id, warehouse_code=t.warehouse_code, fecha=fecha, asignados=list(t.asignados or []),
                        reportantes=list(t.reportantes or []), asignado_por=user.id,
                        observacion=f"Faltante de la OV {t.order.numero}: se vuelve a picar (validó {user.nombre}).")
    db().add(nueva)
    db().flush()
    _recomendar_faltante(nueva)
    if nueva.asignados:
        pk._avisar(nueva, list(nueva.asignados), user)
    return nueva


def validar(t, user, fecha_saldo=None, comentario="", faltante=False, fecha_faltante=None, _auto=False):
    from ..models import OVDecision
    from .orders import finish_preparation, prep_progress
    if _auto:  # V378: 1524 no pasa por validación (lo cierra el sistema al «Todo listo»)
        if not por_validar(t):
            raise BusinessError("Este picking no está por validar.")
    else:
        _check(t, user)
    o = t.order
    difs = diferencias(t)
    incompleto = any(d["tipo"] == "INCOMPLETO" for d in difs)
    nueva = None
    if incompleto and faltante:
        # V187: «picking parcial, sigue en la misma OV: es un faltante de esa OV». Sale la guía de lo picado y lo que falta
        # se vuelve a picar en la fecha que elige quien valida (hasta la fecha de despacho); Distribución hace otra guía
        if sum(l.preparado or 0 for l in o.lines if l.activa) <= 1e-9:
            raise BusinessError("No se picó nada de esta OV: use «Reprogramar la OV» (no sale en este despacho).")
        if fecha_faltante is None:
            raise BusinessError("Indique la fecha en que se vuelve a picar el faltante.")
        if fecha_faltante < date.today():
            raise BusinessError("La fecha para picar el faltante no puede ser anterior a hoy.")
        if o.fecha_compromiso and fecha_faltante > o.fecha_compromiso:
            raise BusinessError(f"El despacho es el {o.fecha_compromiso:%d/%m/%Y}: el faltante se pica hasta esa fecha. "
                                "Si no alcanza, use «Saldo en otra OV» con su fecha.")
        _ajustar_reservas_a_lo_picado(t, user, f"Picking parcial validado por {user.nombre}: el faltante se vuelve a picar")
        nueva = _crear_faltante(t, user, fecha_faltante)
        db().add(OVDecision(order_id=o.id, tipo="PICKING_FALTANTE", estado="APROBADA", user_id=user.id,
                            comentario=f"Faltante de la OV: se vuelve a picar el {fecha_faltante:%d/%m/%Y}. {comentario}".strip(),
                            detalle={"fecha_faltante": fecha_faltante.isoformat(), "diferencias": difs, "tarea": nueva.id}))
    elif incompleto:
        if sum(l.preparado or 0 for l in o.lines if l.activa) <= 1e-9:
            raise BusinessError("No se picó nada de esta OV: use «Reprogramar la OV» (no sale en este despacho).")
        if fecha_saldo is None:
            raise BusinessError("Indique la fecha a la que se reprograma lo que no se picó (saldo).")
        if fecha_saldo < date.today():
            raise BusinessError("La fecha del saldo no puede ser anterior a hoy.")
        _ajustar_reservas_a_lo_picado(t, user, f"Picking incompleto validado por {user.nombre}")
        o.decision_parcial = "APROBADA"  # misma lógica del despacho parcial: al salir se crea la OV de saldo
        o.fecha_saldo = fecha_saldo
        o.parcial_aprobaciones = dict(o.parcial_aprobaciones or {}) | {user.role_code: {
            "user": user.nombre, "user_id": user.id, "rol_usuario": user.role_code, "ts": now().isoformat(),
            "comentario": f"Picking incompleto validado. {comentario}".strip()}}
        db().add(OVDecision(order_id=o.id, tipo="DESPACHO_PARCIAL", estado="APROBADA", user_id=user.id,
                            comentario=f"Picking incompleto validado al final. {comentario}".strip(),
                            detalle={"fecha_saldo": fecha_saldo.isoformat(), "diferencias": difs}))
    vf = dict(t.validacion_final or {})
    _cerrar_tarea(t, user, vf.get("foto"), vf.get("observacion", ""))
    t.validacion_final = vf | {"estado": "VALIDADO", "validado_por": user.nombre, "validado_ts": now().isoformat(),
                               "comentario": (comentario or "").strip(), "incompleto": incompleto,
                               "fecha_saldo": fecha_saldo.isoformat() if incompleto and not nueva else "",
                               **({"faltante": {"fecha": fecha_faltante.isoformat(), "tarea": nueva.id}} if nueva else {})}
    _cerrar_aviso(t, f"Validado por {user.nombre}")
    db().flush()
    if o.estado in ("EVALUADA", "EN_PREPARACION") and prep_progress(o) >= 100 - 1e-9:
        finish_preparation(o, user)
    elif o.estado == "PREPARADA" and es_faltante(t):  # V187: guía aparte de lo picado del faltante
        from . import guides
        guides.generate(o, user)
    audit(user, "PICKING_VALIDADO_FINAL", "SalesOrder", o.numero, {"tarea": t.id, "incompleto": incompleto,
                                                                  "comentario": comentario})


def devolver(t, user, motivo):
    _check(t, user)
    if not (motivo or "").strip():
        raise BusinessError("Indique qué deben corregir.")
    t.validacion_final = dict(t.validacion_final or {}) | {"estado": "OBSERVADO", "motivo": motivo.strip(),
                                                           "devuelto_por": user.nombre, "devuelto_ts": now().isoformat()}
    _cerrar_aviso(t, f"Devuelto por {user.nombre}: {motivo.strip()}")
    alerts.emit("PICKING_OBSERVADO", f"Corrija el picking de la OV {t.order.numero}",
                f"{user.nombre}: {motivo.strip()}. Corrija y vuelva a marcar «Todo listo».", "SalesOrder", t.order_id,
                extra_users=list(t.reportantes or t.asignados or []), creado_por=user,
                dedup_key=f"PICK_OBS:{t.id}:{now():%Y%m%d%H%M%S}")
    audit(user, "PICKING_DEVUELTO", "SalesOrder", t.order.numero, {"tarea": t.id, "motivo": motivo.strip()})


def reprogramar(t, user, fecha, motivo):
    """La OV no sale en este despacho (no se picó nada): pasa a otra fecha con sus reservas y vuelve a programarse."""
    from .distribution import active_stop
    _check(t, user)
    o = t.order
    if sum(l.preparado or 0 for l in o.lines if l.activa) > 1e-9:
        raise BusinessError("Ya se picó parte de la OV: valide lo picado (el saldo se reprograma) o devuélvalo.")
    if fecha is None or fecha <= date.today():
        raise BusinessError("Indique una fecha posterior a hoy.")
    if not (motivo or "").strip():
        raise BusinessError("Indique por qué no sale la OV.")
    antes = o.fecha_compromiso
    o.fecha_compromiso = fecha
    t.fecha = fecha
    t.estado, t.inicio_ts, t.fin_ts = "PROGRAMADO", None, None
    t.validacion_final = {"estado": "REPROGRAMADO", "motivo": motivo.strip(), "user": user.nombre, "ts": now().isoformat(),
                          "fecha_anterior": antes.isoformat() if antes else "", "fecha_nueva": fecha.isoformat()}
    _cerrar_aviso(t, f"OV reprogramada por {user.nombre}")
    st = active_stop(o)
    ruta = f" Estaba en la ruta #{st.route_id}: Distribución debe retirarla." if st is not None else ""
    alerts.emit("PICKING_OV_REPROGRAMADA", f"OV {o.numero} no sale el {antes:%d/%m/%Y}: reprogramada al {fecha:%d/%m/%Y}",
                f"Cliente {o.customer.nombre}. Motivo: {motivo.strip()} (decidió {user.nombre}).{ruta}", "SalesOrder", o.id,
                extra_users=[o.vendedor_id] if o.vendedor_id else None, extra_roles=["JEFE_LOGISTICA"] if st else None,
                creado_por=user)
    audit(user, "PICKING_OV_REPROGRAMADA", "SalesOrder", o.numero, {"tarea": t.id, "antes": antes.isoformat() if antes else "",
                                                                   "despues": fecha.isoformat(), "motivo": motivo.strip()})


def comparar(t):
    """V172: para quien valida, por producto: lo pedido, lo picado, el lote recomendado, los lotes picados y el estado
    (coincide, otro lote o faltan N)."""
    from . import lotes as _lotes
    recs = list(db().execute(select(PickingRecord).where(PickingRecord.task_id == t.id)).scalars())
    filas = []
    for l in t.order.lines:
        if not l.activa:
            continue
        pedido = _objetivo(l)
        picado = l.preparado or 0
        picados = {}
        for r in recs:
            if r.line_id == l.id:
                picados[r.lote] = picados.get(r.lote, 0) + (r.cantidad or 0)
        cambios = [c for c in (t.cambios_lote or []) if c.get("producto") == l.product_code
                   and c.get("motivo") != "CORRECCION"]  # V181: la corrección no cambia el lote recomendado
        recomendados = list(dict.fromkeys(x.strip() for c in cambios for x in (c.get("lote_anterior") or "").split(",")
                                          if x.strip()))
        if not recomendados:
            recomendados = [r.lot.lote for r in l.reservations if r.estado in ("ACTIVA", "CONSUMIDA") and r.lot is not None
                            and any(_lotes.misma(r.lot.lote, k) for k in picados)] or \
                           [r.lot.lote for r in l.reservations if r.estado == "ACTIVA" and r.lot is not None]
        falta = max(pedido - picado, 0)
        otro = any(not any(_lotes.misma(k, x) for x in recomendados) for k in picados)
        por_liquidar = sorted({c.get("lote_nuevo", "") for c in cambios if c.get("por_liquidar")})  # V177
        estado = "FALTA" if falta > 1e-9 else ("POR_LIQUIDAR" if por_liquidar else ("OTRO_LOTE" if otro else "OK"))
        filas.append({"producto": l.product_code, "descripcion": l.product.descripcion if l.product else "",
                      "pedido": pedido, "picado": picado, "falta": falta, "recomendados": recomendados,
                      "picados": picados, "estado": estado, "por_liquidar": por_liquidar,
                      "motivos": sorted({c.get("motivo", "") for c in cambios if c.get("motivo")})})
    return filas
