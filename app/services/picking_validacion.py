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


def avance(order):
    """V169: % picado frente a lo pedido (o a lo reservado si hay despacho parcial aprobado)."""
    obj = sum(_objetivo(l) for l in order.lines if l.activa)
    hecho = sum(min(l.preparado or 0, _objetivo(l)) for l in order.lines if l.activa)
    return round(100.0 * hecho / obj, 1) if obj else 100.0


def diferencias(t):
    """Lo que no coincide con lo asignado por el sistema: lotes cambiados o agregados y líneas incompletas."""
    out = []
    for c in t.cambios_lote or []:
        if c.get("lote_anterior"):
            out.append({"tipo": "LOTE_CAMBIADO", "producto": c.get("producto", ""),
                        "detalle": f"Lote asignado {c['lote_anterior']} → picado {c.get('lote_nuevo', '')} "
                                   f"({c.get('cantidad', 0):g}) · {c.get('motivo', '')}: {c.get('observacion', '')}".strip()})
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
    if not difs:
        _cerrar_tarea(t, user, foto, observacion)
        t.validacion_final = {"estado": "COINCIDE", "ts": now().isoformat(), "user": user.nombre}
        if t.order.estado in ("EVALUADA", "EN_PREPARACION") and prep_progress(t.order) >= 100 - 1e-9:
            finish_preparation(t.order, user)  # (si tuvo cambios de lote validados antes, aún no estaba preparada)
        return "COINCIDE"
    if any(d["tipo"] == "INCOMPLETO" for d in difs) and not (observacion or "").strip():
        raise BusinessError("Salió incompleto: indique en la observación por qué falta (no se encontró, dañado, etc.).")
    t.validacion_final = {"estado": "POR_VALIDAR", "diferencias": difs, "foto": foto, "observacion": (observacion or "").strip(),
                          "ts": now().isoformat(), "user": user.nombre, "user_id": user.id, "declarado": declarado or "",
                          "declarado_txt": DECLARADOS.get(declarado, "")}
    resumen = "; ".join(f"{d['producto']}: {d['detalle']}" for d in difs)
    alerts.emit("PICKING_POR_VALIDAR", f"Picking de la OV {t.order.numero} no coincide con lo asignado: validar",
                f"Cliente {t.order.customer.nombre} · almacén {t.warehouse_code}. {resumen}."
                + (f" Observación: {observacion.strip()}" if (observacion or "").strip() else ""),
                "SalesOrder", t.order_id, creado_por=user, dedup_key=f"PICK_VALFIN:{t.id}")
    audit(user, "PICKING_POR_VALIDAR", "SalesOrder", t.order.numero, {"tarea": t.id, "diferencias": difs})
    return "POR_VALIDAR"


def _check(t, user):
    if not has_perm(user, PERM):
        raise BusinessError("Lo valida el Líder Operativo, el Coordinador de Almacén o el Jefe de Logística.")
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


def validar(t, user, fecha_saldo=None, comentario=""):
    from ..models import OVDecision
    from .orders import finish_preparation, prep_progress
    _check(t, user)
    o = t.order
    difs = diferencias(t)
    incompleto = any(d["tipo"] == "INCOMPLETO" for d in difs)
    if incompleto:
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
                               "fecha_saldo": fecha_saldo.isoformat() if incompleto else ""}
    alerts.close_by_system(f"PICK_VALFIN:{t.id}", f"Validado por {user.nombre}")
    db().flush()
    if o.estado in ("EVALUADA", "EN_PREPARACION") and prep_progress(o) >= 100 - 1e-9:
        finish_preparation(o, user)
    audit(user, "PICKING_VALIDADO_FINAL", "SalesOrder", o.numero, {"tarea": t.id, "incompleto": incompleto,
                                                                  "comentario": comentario})


def devolver(t, user, motivo):
    _check(t, user)
    if not (motivo or "").strip():
        raise BusinessError("Indique qué deben corregir.")
    t.validacion_final = dict(t.validacion_final or {}) | {"estado": "OBSERVADO", "motivo": motivo.strip(),
                                                           "devuelto_por": user.nombre, "devuelto_ts": now().isoformat()}
    alerts.close_by_system(f"PICK_VALFIN:{t.id}", f"Devuelto por {user.nombre}: {motivo.strip()}")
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
    alerts.close_by_system(f"PICK_VALFIN:{t.id}", f"OV reprogramada por {user.nombre}")
    st = active_stop(o)
    ruta = f" Estaba en la ruta #{st.route_id}: Distribución debe retirarla." if st is not None else ""
    alerts.emit("PICKING_OV_REPROGRAMADA", f"OV {o.numero} no sale el {antes:%d/%m/%Y}: reprogramada al {fecha:%d/%m/%Y}",
                f"Cliente {o.customer.nombre}. Motivo: {motivo.strip()} (decidió {user.nombre}).{ruta}", "SalesOrder", o.id,
                extra_users=[o.vendedor_id] if o.vendedor_id else None, extra_roles=["JEFE_LOGISTICA"] if st else None,
                creado_por=user)
    audit(user, "PICKING_OV_REPROGRAMADA", "SalesOrder", o.numero, {"tarea": t.id, "antes": antes.isoformat() if antes else "",
                                                                   "despues": fecha.isoformat(), "motivo": motivo.strip()})
