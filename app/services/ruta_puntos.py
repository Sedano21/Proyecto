"""V99 (01-dic-2026): los puntos de una ruta tal como se programaron (Excel, imagen o a mano), en su orden.

«El recorrido de los vehículos debe verse con la programación que se cargó en Excel o la que se suba a mano, esa lista
para que el chofer se pueda guiar… y a medida que se registra que ya entregó, salir en verde (cada bolita)… Si algo pasa,
cancelar la ruta a algún cliente, que le llegue la alerta y se actualice la ruta del chofer.»

Un punto es una parada con OV (RouteStop) o una línea «sin OV» (Route.carga_libre: cliente, dirección y kg tal como
vienen en la programación). Ambos comparten el mismo orden (el de las filas del Excel). Las líneas sin OV también se
marcan en el cliente (Llegué → Entregado) y los clientes cancelados quedan a la vista con su motivo.
"""
from ..db import db
from ..models import RouteStop, now
from . import alerts
from .core import BusinessError, audit, has_perm

ENTREGADOS = ("ENTREGADO", "ENTREGADA", "ENTREGA_PARCIAL")
NO_ENTREGADOS = ("RECHAZADO", "NO_ENTREGADO", "DEVUELTO")
ACTIVAS = ("PROPUESTA", "CONFIRMADA", "EN_RUTA")


def _orden_libre(x, i):
    try:
        return float(x.get("orden"))
    except (TypeError, ValueError):
        return 1000 + i


def num_viaje(v):
    """V109: número de viaje guardado (entero o texto como «2DO VIAJE»); vacío o no reconocido = 1er viaje."""
    if isinstance(v, int) and not isinstance(v, bool):
        return v if v > 0 else 1
    if v in (None, ""):
        return 1
    from .rutas_excel import _viaje
    return _viaje(v) or (int(v) if str(v).strip().isdigit() and int(v) > 0 else 1)


ORDINAL = {1: "1er", 2: "2do", 3: "3er", 4: "4to", 5: "5to", 6: "6to", 7: "7mo", 8: "8vo"}


def texto_viaje(n):
    return f"{ORDINAL.get(n, str(n) + '°')} viaje"


def viajes(route, pts=None):
    """V109: los viajes de la ruta en orden: [{n, texto, puntos, kg, excede}]. Entre viajes la unidad vuelve a la base,
    así que la capacidad se compara con lo que lleva cada viaje."""
    pts = pts if pts is not None else puntos(route)
    cap = route.vehicle.capacidad_kg if route.vehicle is not None else None
    out = {}
    for p in pts:
        v = out.setdefault(p["viaje"], {"n": p["viaje"], "texto": texto_viaje(p["viaje"]), "puntos": [], "kg": 0.0})
        v["puntos"].append(p)
        if p["color"] != "cancel":
            v["kg"] += float(p["kg"] or 0)
    for v in out.values():
        v["kg"] = round(v["kg"], 1)
        v["excede"] = bool(cap and v["kg"] > cap + 1e-6)
    return [out[k] for k in sorted(out)]


def puntos(route):
    """Todos los puntos de la ruta en su orden: [{tipo, ref, orden, cliente, ov, destino, kg, cita, color, estado…}].
    color: ok (entregado, verde), mal (no entregado), cancel (cancelado), actual (el siguiente) o pend."""
    out = []
    for st in route.stops:
        o = st.order
        h = st.hitos or {}
        if st.estado in ENTREGADOS:
            color, est = "ok", "Entregado" if st.estado != "ENTREGA_PARCIAL" else "Entrega parcial"
        elif st.estado in NO_ENTREGADOS:
            color, est = "mal", {"RECHAZADO": "Rechazado", "NO_ENTREGADO": "No entregado", "DEVUELTO": "Devuelto"}[st.estado]
        elif st.estado == "LLEGADA":
            color, est = "pend", "Descargando" if h.get("atencion") else "En el cliente"
        else:
            color, est = "pend", "Pendiente"
        out.append({"tipo": "OV", "ref": st.id, "orden": float(st.orden or 0), "cliente": o.customer.nombre if o.customer else "",
                    "ov": o.numero, "destino": " · ".join(x for x in (o.direccion, o.distrito) if x), "kg": st.peso_kg,
                    "cita": o.hora_cita or "", "color": color, "estado": est, "hecho": color in ("ok", "mal"),
                    "stop": st, "viaje": num_viaje(st.viaje)})
    for i, x in enumerate(route.carga_libre or []):
        h = x.get("hitos") or {}
        if x.get("estado") == "ENTREGADO":
            color, est = "ok", "Entregado"
        elif h.get("llegada"):
            color, est = "pend", "En el cliente"
        else:
            color, est = "pend", "Pendiente"
        out.append({"tipo": "LIBRE", "ref": i, "orden": _orden_libre(x, i), "cliente": x.get("descripcion", ""), "ov": "",
                    "destino": x.get("destino", ""), "kg": x.get("peso_kg"), "cita": x.get("cita", ""), "color": color,
                    "estado": est, "hecho": color == "ok", "llegada": (h.get("llegada") or {}).get("ts", "")[11:16],
                    "entrega": (h.get("entrega") or {}).get("ts", "")[11:16], "fotos": h.get("fotos") or [],
                    "viaje": num_viaje(x.get("viaje")), "ov_pend": x.get("ov_num") or "", "motivo": x.get("motivo") or "",
                    "ovs_guia": x.get("ovs_guia") or []})
    for j, c in enumerate(route.cancelados or []):
        out.append({"tipo": c.get("tipo", "OV"), "ref": None, "orden": float(c.get("orden") or 2000 + j),
                    "cliente": c.get("cliente", ""), "ov": c.get("ov", ""), "destino": c.get("destino", ""), "kg": c.get("kg"),
                    "cita": "", "color": "cancel", "estado": "Cancelado", "hecho": True, "cancelado": c,
                    "viaje": num_viaje(c.get("viaje"))})
    # V109: primero el 1er viaje, luego el 2do (la unidad vuelve a la base entre viajes)…
    out.sort(key=lambda p: (p["viaje"], p["orden"], p["tipo"] != "OV", str(p["ref"])))
    sig = next((p for p in out if not p["hecho"]), None)
    if sig is not None and route.estado == "EN_RUTA":
        sig["color"] = "actual"
    previo = None
    hay_viajes = len({p["viaje"] for p in out}) > 1
    for n, p in enumerate(out, 1):
        p["n"] = n
        # V109: al empezar otro viaje se marca el corte «vuelve a la base · 2do viaje»
        p["nuevo_viaje"] = hay_viajes and p["viaje"] != previo
        p["texto_viaje"] = texto_viaje(p["viaje"]) if hay_viajes else ""
        previo = p["viaje"]
    return out


def resumen(route):
    ps = puntos(route)
    activos = [p for p in ps if p["color"] != "cancel"]
    return {"puntos": ps, "total": len(activos), "entregados": sum(1 for p in activos if p["color"] == "ok"),
            "cancelados": len(ps) - len(activos), "viajes": viajes(route, ps)}


def renumerar(route):
    """Deja paradas con OV y líneas sin OV en una sola secuencia 1..N respetando el orden actual."""
    items = [(num_viaje(st.viaje), float(st.orden or 0), 0, k, "OV", st) for k, st in enumerate(route.stops)]
    libre = [dict(x) for x in (route.carga_libre or [])]
    items += [(num_viaje(x.get("viaje")), _orden_libre(x, i), 1, i, "LIBRE", x) for i, x in enumerate(libre)]
    items.sort(key=lambda t: (t[0], t[1], t[2], t[3]))  # V109: por viaje y, dentro del viaje, por orden
    for n, (_, _, _, _, tipo, obj) in enumerate(items, 1):
        if tipo == "OV":
            obj.orden = n
        else:
            obj["orden"] = n
    route.carga_libre = libre


def conservar(nuevo, viejo):
    """Al editar la carga sin OV con el lápiz se conservan el orden, la cita y lo registrado en el cliente."""
    usados = set()
    for x in nuevo:
        for i, v in enumerate(viejo or []):
            if i not in usados and v.get("descripcion") == x.get("descripcion"):
                usados.add(i)
                for k in ("orden", "cita", "sin_ov", "estado", "hitos", "viaje"):
                    if k in v and k not in x:
                        x[k] = v[k]
                break
    return nuevo


def puede_programar(user):
    return has_perm(user, "distribucion.programar") or has_perm(user, "distribucion.ruta_editar")


def _personal(route):
    return [i for i in ([route.driver.user_id] if route.driver is not None and route.driver.user_id else [])
            + list(route.auxiliares or ([route.auxiliar_id] if route.auxiliar_id else [])) if i]


def _libre(route, ref, desc=None):
    try:
        i = int(ref)
        x = (route.carga_libre or [])[i]
    except (TypeError, ValueError, IndexError):
        raise BusinessError("Ese cliente ya no está en la ruta: actualice la pantalla.") from None
    if desc is not None and x.get("descripcion") != desc:
        raise BusinessError("La ruta cambió: actualice la pantalla.")
    return i, x


def marcar_libre(user, route, ref, hito, desc=None, fotos=None, nota=""):
    """El chofer o el auxiliar marca una línea sin OV: «llegada» (llegué) o «entrega» (entregado, con foto opcional)."""
    from .ruta_chofer_v73 import _check_participa
    _check_participa(user, route)
    if route.estado != "EN_RUTA":
        raise BusinessError("Se registra cuando la ruta ya salió.")
    if hito not in ("llegada", "entrega"):
        raise BusinessError("Paso no válido.")
    i, x = _libre(route, ref, desc)
    libre = [dict(v) for v in route.carga_libre]
    x = libre[i]
    h = dict(x.get("hitos") or {})
    if h.get(hito):
        raise BusinessError("Ya está registrado.")
    if hito == "entrega" and not h.get("llegada"):
        h["llegada"] = {"ts": now().isoformat(timespec="minutes"), "user": user.nombre}
    h[hito] = {"ts": now().isoformat(timespec="minutes"), "user": user.nombre, "nota": (nota or "").strip()[:300]}
    if fotos:
        h["fotos"] = list(h.get("fotos") or []) + [{"archivo": a, "ts": now().isoformat(timespec="minutes"),
                                                     "user": user.nombre} for a in fotos]
    x["hitos"] = h
    if hito == "entrega":
        x["estado"] = "ENTREGADO"
    route.carga_libre = libre
    audit(user, "RUTA_LIBRE_" + hito.upper(), "Route", route.id, {"cliente": x.get("descripcion"), "fotos": fotos or []})
    return x


def cancelar(user, route, tipo, ref, motivo, desc=None):
    """Cancela la visita a un cliente de la ruta (con o sin OV), con motivo. La OV queda libre para reprogramarla. Le
    llega la alerta al chofer y a los auxiliares (su «Mi ruta» se actualiza) y, si tiene OV, a Comercial."""
    if not puede_programar(user):
        raise BusinessError("Cancela un cliente de la ruta Distribución o la Jefatura de Operaciones.")
    if route.estado not in ACTIVAS:
        raise BusinessError("La ruta ya terminó o está anulada.")
    motivo = (motivo or "").strip()
    if not motivo:
        raise BusinessError("Indique el motivo de la cancelación.")
    from .rutas_manual import _log, _recalc
    reg = {"tipo": tipo, "motivo": motivo[:300], "user": user.nombre, "ts": now().isoformat(timespec="minutes")}
    o = None
    if tipo == "OV":
        st = db().get(RouteStop, int(ref or 0))
        if st is None or st.route_id != route.id:
            raise BusinessError("Ese cliente ya no está en la ruta: actualice la pantalla.")
        if st.estado not in ("PENDIENTE", "EN_CAMINO"):
            raise BusinessError("El chofer ya llegó a ese cliente: registre la entrega o el rechazo en la parada.")
        o = st.order
        reg.update(cliente=o.customer.nombre if o.customer else "", ov=o.numero, kg=st.peso_kg, orden=st.orden,
                   viaje=num_viaje(st.viaje),
                   destino=" · ".join(x for x in (o.direccion, o.distrito) if x))
        route.stops.remove(st)
        db().delete(st)
    elif tipo == "LIBRE":
        i, x = _libre(route, ref, desc)
        if x.get("estado") == "ENTREGADO":
            raise BusinessError("Ese cliente ya fue entregado.")
        reg.update(cliente=x.get("descripcion", ""), ov="", kg=x.get("peso_kg"), orden=_orden_libre(x, i),
                   viaje=num_viaje(x.get("viaje")),
                   destino=x.get("destino", ""))
        libre = [dict(v) for v in route.carga_libre]
        libre.pop(i)
        route.carga_libre = libre
    else:
        raise BusinessError("Cliente no válido.")
    route.cancelados = list(route.cancelados or []) + [reg]
    _log(route, user, "cliente cancelado", f"{reg['cliente']}{' (OV ' + reg['ov'] + ')' if reg['ov'] else ''}", "-", motivo)
    db().flush()
    _recalc(route, user)
    ids = _personal(route)
    try:
        alerts.emit("RUTA_CLIENTE_CANCELADO", f"Ruta #{route.id}: se canceló la visita a {reg['cliente']}",
                    f"Motivo: {motivo}. {route.fecha:%d/%m/%Y}" + (f" · {route.vehicle.placa}" if route.vehicle else "")
                    + ". Su «Mi ruta» ya está actualizada.", "Route", route.id,
                    extra_users=ids + ([o.vendedor_id] if o is not None and o.vendedor_id else []) or None,
                    dedup_key=f"CANCELA:{route.id}:{len(route.cancelados)}", creado_por=user)
    except Exception:  # noqa: BLE001 — el aviso no debe impedir la cancelación
        pass
    audit(user, "RUTA_CLIENTE_CANCELADO", "Route", route.id, reg)
    return reg


def cambiar_peso(user, route, tipo, ref, kg, desc=None):
    """Peso (kg) de un cliente de la ruta, con o sin OV."""
    if not puede_programar(user):
        raise BusinessError("El peso lo corrige Distribución o la Jefatura de Operaciones.")
    if route.estado not in ACTIVAS:
        raise BusinessError("La ruta ya terminó o está anulada.")
    try:
        kg = float(str(kg).replace(",", "."))
    except (TypeError, ValueError):
        raise BusinessError("Peso inválido.") from None
    if kg < 0:
        raise BusinessError("El peso no puede ser negativo.")
    from .rutas_manual import _log, _recalc
    if tipo == "OV":
        st = db().get(RouteStop, int(ref or 0))
        if st is None or st.route_id != route.id:
            raise BusinessError("Ese cliente ya no está en la ruta: actualice la pantalla.")
        if abs((st.peso_kg or 0) - kg) > 1e-9:
            _log(route, user, f"peso OV {st.order.numero}", f"{st.peso_kg or 0:g} kg", f"{kg:g} kg", "")
            st.peso_kg = kg
    else:
        i, x = _libre(route, ref, desc)
        libre = [dict(v) for v in route.carga_libre]
        if abs(float(libre[i].get("peso_kg") or 0) - kg) > 1e-9:
            _log(route, user, "peso carga sin OV", f"{float(libre[i].get('peso_kg') or 0):g} kg", f"{kg:g} kg",
                 libre[i].get("descripcion", ""))
            libre[i]["peso_kg"] = round(kg, 2)
            route.carga_libre = libre
    db().flush()
    _recalc(route, user)
    return route


def eliminar_ruta(user, route, motivo):
    """V99: elimina una ruta (p. ej. las de prueba) para no confundir. Sus OV quedan libres para programarlas de nuevo.
    Lo que la ruta tenga relacionado (checklists, incidencias, combustible…) se conserva sin la ruta. No se elimina una
    ruta cerrada (ya cumplida): queda en el historial. Todo queda en auditoría con el detalle de la ruta."""
    from sqlalchemy import select, update
    from ..models import (FuelLog, Incident, ReturnReceipt, RouteTransfer, ThirdPartyTransport, VehicleChecklist,
                          VehicleDocument)
    if not has_perm(user, "distribucion.ruta_eliminar"):
        raise BusinessError("Eliminan rutas solo la Coordinación y la Asistencia de Distribución, la Jefatura de "
                            "Operaciones y Sistemas.")
    motivo = (motivo or "").strip()
    if not motivo:
        raise BusinessError("Indique el motivo (por ejemplo: ruta de prueba).")
    if route.estado == "CERRADA":
        raise BusinessError("La ruta ya se cumplió (cerrada): queda en el historial y no se elimina.")
    detalle = {"fecha": route.fecha.isoformat(), "estado": route.estado,
               "placa": route.vehicle.placa if route.vehicle else (route.transportista or {}).get("placa", ""),
               "chofer": route.driver.nombre if route.driver else "", "ov": [st.order.numero for st in route.stops],
               "carga_libre": [x.get("descripcion") for x in route.carga_libre or []], "motivo": motivo[:300]}
    ids = _personal(route) if route.estado in ACTIVAS else []
    rid = route.id
    stop_ids = [st.id for st in route.stops]
    if stop_ids:
        db().execute(update(Incident).where(Incident.stop_id.in_(stop_ids)).values(stop_id=None))
    for m in (VehicleChecklist, Incident, FuelLog, ThirdPartyTransport, ReturnReceipt, VehicleDocument):
        db().execute(update(m).where(m.route_id == rid).values(route_id=None))
    for t in db().execute(select(RouteTransfer).where(RouteTransfer.route_id == rid)).scalars():
        db().delete(t)
    for st in list(route.stops):
        route.stops.remove(st)
        db().delete(st)
    db().flush()
    db().delete(route)
    db().flush()
    audit(user, "RUTA_ELIMINADA", "Route", rid, detalle)
    if ids:
        try:
            alerts.emit("RUTA_CLIENTE_CANCELADO", f"Se eliminó la ruta #{rid} del {detalle['fecha'][8:10]}/{detalle['fecha'][5:7]}",
                        f"Motivo: {motivo}. Ya no aparece en «Mi ruta».", "Route", rid, extra_users=ids,
                        dedup_key=f"ELIMINA:{rid}", creado_por=user)
        except Exception:  # noqa: BLE001
            pass
    return detalle
