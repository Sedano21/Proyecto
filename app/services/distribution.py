"""Distribución y despacho (IF §12).

Propuesta de rutas: prioriza (fecha, completitud, urgencia), agrupa por zona/distrito, respeta capacidad
(kg) de unidades disponibles (propias primero), ordena paradas por horario de cita y advierte citas no
confirmadas o pesos desconocidos. Si no hay unidad propia suficiente propone transporte externo.
El Coordinador de Distribución ajusta y confirma; nada sale sin verificación.
"""
import os
import uuid
from datetime import date

from sqlalchemy import select

from ..db import db
from ..models import Driver, Incident, Route, RouteStop, SalesOrder, Vehicle, now
from . import alerts
from .catalogs_helpers import incident_type_name
from .core import BusinessError, audit, has_perm, param
from .orders import order_weight_kg
from .stock import consume_order, priority_key, release_order

CHECKLIST = [("cantidades", "Cantidades verificadas"), ("documentos", "Documentos (guías, facturas, certificados)"),
             ("carga_fisica", "Carga física verificada"), ("vehiculo", "Vehículo verificado"),
             ("conductor", "Conductor verificado")]
ACTIVE_ROUTE = ("PROPUESTA", "CONFIRMADA", "EN_RUTA")


def _zone(order):
    zonas = param("zonas_distrito", {}) or {}
    d = (order.distrito or order.customer.distrito or "SIN DISTRITO").upper()
    for zona, distritos in zonas.items():
        if d in [x.upper() for x in distritos]:
            return zona
    return d


def orders_in_active_route():
    q = select(RouteStop.order_id).join(Route).where(Route.estado.in_(ACTIVE_ROUTE))
    return set(db().execute(q).scalars())


def dispatchable_orders(fecha=None, require_prepared=True):
    estados = ["PREPARADA"] if require_prepared else ["EVALUADA", "EN_PREPARACION", "PREPARADA"]
    q = select(SalesOrder).where(SalesOrder.estado.in_(estados))
    out = []
    usados = orders_in_active_route()
    for o in db().execute(q).scalars():
        if o.id in usados or o.modalidad_entrega == "RECOJO":  # V17: el cliente recoge en almacén: no va a ruta
            continue
        if not (o.estado_stock == "COMPLETA" or o.decision_parcial == "APROBADA") or o.retenida_precio:
            continue
        if fecha and o.fecha_compromiso and o.fecha_compromiso > fecha:
            continue
        out.append(o)
    return sorted(out, key=priority_key)


def _busy(fecha):
    rs = db().execute(select(Route).where(Route.fecha == fecha, Route.estado.in_(ACTIVE_ROUTE))).scalars()
    vs, ds = set(), set()
    for r in rs:
        if r.vehicle_id:
            vs.add(r.vehicle_id)
        if r.driver_id:
            ds.add(r.driver_id)
    return vs, ds


def active_stop(order):
    q = select(RouteStop).join(Route).where(RouteStop.order_id == order.id, Route.estado.in_(ACTIVE_ROUTE))
    return db().execute(q).scalars().first()


def sync_order_route(order, user, listo):
    """TO-BE: 'Programar automáticamente la mejor ruta para el despacho' al quedar la OV completa
    (o con parcial aprobado). Mantiene el peso de la parada al día y retira la OV de rutas propuestas si deja de estar lista."""
    stop = active_stop(order)
    if stop is not None:
        route = stop.route
        if not listo and route.estado == "PROPUESTA":
            route.stops.remove(stop)
            db().delete(stop)
            route.peso_total = sum(x.peso_kg for x in route.stops)
            if not route.stops:
                route.estado = "ANULADA"
            return None
        peso = order_weight_kg(order)[0]
        editado = any(str(c.get("campo", "")).startswith(f"peso OV {order.numero}") for c in (route.cambios or []))
        if abs(peso - stop.peso_kg) > 1e-9 and not editado:  # V97: el peso editado a mano en la ruta se respeta
            route.peso_total += peso - stop.peso_kg
            stop.peso_kg = peso
            if route.vehicle and route.peso_total > route.vehicle.capacidad_kg + 1e-9:
                route.advertencias = (route.advertencias or []) + [
                    f"OV {order.numero} cambió su peso: carga {route.peso_total:,.0f} kg supera la capacidad de la unidad."]
        return route
    if listo and param("programar_ruta_automatica", True) and order.estado in ("EVALUADA", "EN_PREPARACION", "PREPARADA"):
        rutas = propose_routes(order.fecha_compromiso, user, orders=[order], require_prepared=False, automatico=True)
        return rutas[0] if rutas else None
    return None


def _merge_into_existing(order, fecha, peso):
    zona = _zone(order)
    for r in db().execute(select(Route).where(Route.fecha == fecha, Route.estado == "PROPUESTA", Route.zona == zona)
                          .order_by(Route.id)).scalars():
        cap = r.vehicle.capacidad_kg if r.vehicle else None
        if cap is not None and r.peso_total + peso <= cap + 1e-9:
            r.stops.append(RouteStop(order=order, orden=len(r.stops) + 1, peso_kg=peso))
            r.peso_total += peso
            ordered = sorted(r.stops, key=lambda st: ((st.order.hora_cita or "99:99"), priority_key(st.order)))
            for i, st in enumerate(ordered, 1):
                st.orden = i
            if order.customer.requiere_cita and not order.cita_confirmada:
                r.advertencias = (r.advertencias or []) + [f"OV {order.numero}: cliente requiere cita y no está confirmada."]
            return r
    return None


def propose_routes(fecha, user, orders=None, require_prepared=True, automatico=False):
    """Genera rutas PROPUESTA para la fecha. Devuelve la lista de rutas creadas o ampliadas.
    automatico=True: programación del sistema (TO-BE); intenta sumar a una ruta propuesta existente."""
    if not automatico and user is not None and not (has_perm(user, "distribucion.programar") or has_perm(user, "ov.aprobar_parcial")):
        raise BusinessError("Su rol no genera programación de distribución.")
    if automatico and orders:
        ampliadas = []
        pendientes = []
        for o in orders:
            r = _merge_into_existing(o, fecha, order_weight_kg(o)[0])
            if r is not None:
                ampliadas.append(r)
                audit(user, "RUTA_AMPLIADA_AUTOMATICA", "Route", r.id, {"ov": o.numero})
            else:
                pendientes.append(o)
        if not pendientes:
            return ampliadas
        orders = pendientes
    s = db()
    from .dias_no_laborables import es_no_laborable
    if es_no_laborable("Distribución", fecha):
        if automatico:
            return []
        raise BusinessError(f"Distribución no labora el {fecha:%d/%m/%Y} (día no laborable registrado): elija otra fecha.")
    candidates = orders if orders is not None else dispatchable_orders(fecha, require_prepared)
    usados = orders_in_active_route()
    candidates = [o for o in candidates if o.id not in usados]
    if not candidates:
        return []
    groups = {}
    for o in sorted(candidates, key=priority_key):
        groups.setdefault(_zone(o), []).append(o)
    busy_v, busy_d = _busy(fecha)
    from .fleet import soat_status
    vehicles = [v for v in s.execute(select(Vehicle).where(Vehicle.disponible.is_(True))).scalars() if v.id not in busy_v
                and (not param("exigir_soat_vigente", True) or soat_status(v, fecha)[0])]  # sin SOAT vigente no se asigna
    from .ausencias import unavailable_driver_ids
    ausentes = unavailable_driver_ids(fecha)  # V22: vacaciones, descanso médico o faltas
    drivers = [d for d in s.execute(select(Driver).where(Driver.disponible.is_(True))).scalars() if d.id not in busy_d
               and d.id not in ausentes]
    rutas = []
    # zonas en orden de la mejor prioridad que contienen
    for zona, ords in sorted(groups.items(), key=lambda kv: priority_key(kv[1][0])):
        pending = [(o, *order_weight_kg(o)) for o in ords]
        while pending:
            total = sum(p[1] for p in pending)
            restr = (param("vehiculos_por_zona", {}) or {}).get(zona)
            aptos = [v for v in vehicles if not restr or v.placa in restr]
            grupos_flota = {"PROPIO": sorted([v for v in aptos if v.propio], key=lambda v: v.capacidad_kg),
                            "TERCERO": sorted([v for v in aptos if not v.propio], key=lambda v: v.capacidad_kg)}
            orden = [g for g in (param("orden_asignacion_flota", ["PROPIO", "TERCERO", "EXTERNO"]) or []) if g in grupos_flota]
            vehicle = None
            for g in orden:
                vehicle = next((v for v in grupos_flota[g] if v.capacidad_kg >= total), None)
                if vehicle is not None:
                    break
            disponibles = [v for g in orden for v in grupos_flota[g]]
            if vehicle is None and disponibles:
                vehicle = max(disponibles, key=lambda v: v.capacidad_kg)
            carga, resto, peso = [], [], 0.0
            cap = vehicle.capacidad_kg if vehicle else float((param("capacidad_externo_kg", [2000, 25000]) or [0, 25000])[-1])
            for item in pending:
                if peso + item[1] <= cap + 1e-9 or not carga:
                    carga.append(item)
                    peso += item[1]
                else:
                    resto.append(item)
            adv = []
            if vehicle is None:
                adv.append("No hay unidad disponible: evaluar contratación de transporte externo (IF §12.1).")
            elif peso > vehicle.capacidad_kg + 1e-9:
                adv.append(f"Un pedido supera la capacidad de la unidad ({peso:,.0f} > {vehicle.capacidad_kg:,.0f} kg); dividir o usar externo.")
            for o, _, sin_peso in carga:
                if sin_peso:
                    adv.append(f"OV {o.numero}: productos sin peso unitario ({', '.join(sin_peso)}); peso subestimado.")
                if o.customer.requiere_cita and not o.cita_confirmada:
                    adv.append(f"OV {o.numero}: cliente requiere cita y no está confirmada.")
            driver = None
            if vehicle is not None:
                if vehicle.conductor_habitual_id and any(d.id == vehicle.conductor_habitual_id for d in drivers):
                    driver = next(d for d in drivers if d.id == vehicle.conductor_habitual_id)
                elif drivers:
                    driver = drivers[0]
                if driver is None:
                    adv.append("Sin conductor disponible.")
            route = Route(fecha=fecha, vehicle_id=vehicle.id if vehicle else None, driver_id=driver.id if driver else None,
                          requiere_externo=(vehicle is None or not vehicle.propio), zona=zona, peso_total=peso,
                          advertencias=adv, creado_por=user.id if user else None)
            carga.sort(key=lambda it: ((it[0].hora_cita or "99:99"), priority_key(it[0])))
            for i, (o, w, _) in enumerate(carga, 1):
                route.stops.append(RouteStop(order_id=o.id, orden=i, peso_kg=w))
            s.add(route)
            s.flush()
            rutas.append(route)
            if vehicle is not None:
                vehicles.remove(vehicle)
            if driver is not None:
                drivers.remove(driver)
            pending = resto
    for r in rutas:
        audit(user, "RUTA_PROPUESTA_AUTOMATICA" if automatico else "RUTA_PROPUESTA", "Route", r.id,
              {"zona": r.zona, "peso": r.peso_total, "paradas": len(r.stops)})
        if r.requiere_externo:
            alerts.emit("RUTA_EXTERNO_VALIDAR", f"Ruta #{r.id}: validar transporte externo",
                        f"{r.zona} · {r.peso_total:,.0f} kg · {len(r.stops)} parada(s)"
                        + (f" · unidad {r.vehicle.placa}" if r.vehicle else " · sin unidad propia con capacidad"),
                        "Route", r.id, dedup_key=f"EXTERNO:{r.id}", creado_por=user)
    if automatico:
        return rutas
    alerts.emit("DIST_PROGRAMACION", f"Programación de distribución {fecha:%d/%m/%Y}: {len(rutas)} ruta(s) propuesta(s)",
                "; ".join(f"Ruta #{r.id} {r.zona} {r.peso_total:,.0f} kg ({len(r.stops)} paradas)"
                          + (" EXTERNO" if r.requiere_externo else "") for r in rutas),
                "Route", rutas[0].id, creado_por=user)
    return rutas


def _req(user, perm="distribucion.programar"):
    if not has_perm(user, perm):
        raise BusinessError("Su rol no puede realizar esta acción de distribución.")


def update_route(route, user, vehicle_id=None, driver_id=None, auxiliar_id=None):
    _req(user)
    if route.estado not in ("PROPUESTA", "CONFIRMADA"):
        raise BusinessError("La ruta ya salió.")
    if vehicle_id:
        v = db().get(Vehicle, int(vehicle_id))
        if v is None:
            raise BusinessError("Unidad no válida.")
        from .fleet import check_soat
        check_soat(v, route.fecha)
        if not v.capacidad_kg or v.capacidad_kg <= 0:
            raise BusinessError(f"Registre la capacidad (kg) de {v.placa} en Flota antes de asignarla.")
        if route.peso_total > v.capacidad_kg + 1e-9:
            raise BusinessError(f"La carga ({route.peso_total:,.0f} kg) supera la capacidad de {v.placa} ({v.capacidad_kg:,.0f} kg).")
        busy_v, _ = _busy(route.fecha)
        if v.id in busy_v and v.id != route.vehicle_id:
            raise BusinessError("La unidad ya está asignada a otra ruta ese día.")
        if route.vehicle_id != v.id:
            route.externo_validacion = {}
        route.vehicle = v  # la relación, no solo la columna: así no queda cargado el vehículo anterior en la sesión
        route.requiere_externo = not v.propio
    if driver_id:
        d = db().get(Driver, int(driver_id))
        if d is None or not d.disponible:
            raise BusinessError("Conductor no disponible.")
        from .ausencias import texto, unavailable_driver_ids
        if d.id in unavailable_driver_ids(route.fecha):  # V22
            from .ausencias import ausencia_de
            a = ausencia_de("DRIVER", d.id, route.fecha) or ausencia_de("USER", d.user_id, route.fecha)
            raise BusinessError(f"{d.nombre} no está disponible el {route.fecha:%d/%m/%Y}: {texto(a)}.")
        _, busy_d = _busy(route.fecha)
        if d.id in busy_d and d.id != route.driver_id:
            raise BusinessError("El conductor ya está asignado a otra ruta ese día.")
        if route.driver_id != d.id:
            route.carga_chofer = {}
        route.driver = d
    if auxiliar_id is not None:
        from ..models import User
        if auxiliar_id == "":
            route.auxiliar_id = None
        else:
            a = db().get(User, int(auxiliar_id))
            if a is None or a.role_code != "AUX_DESPACHO" or not a.activo:
                raise BusinessError("Elija un auxiliar de distribución activo.")
            route.auxiliar_id = a.id
            route.auxiliares = [a.id] + [x for x in (route.auxiliares or []) if x != a.id]
    audit(user, "RUTA_AJUSTADA", "Route", route.id, {"vehicle": vehicle_id, "driver": driver_id, "auxiliar": auxiliar_id})


def validate_external(route, user, aprobar, comentario=""):
    """El sistema puede asignar transporte externo, pero lo valida el Coordinador de Distribución (13-oct)."""
    if not has_perm(user, "distribucion.validar_externo"):
        raise BusinessError("El transporte externo lo valida el Coordinador de Distribución.")
    if not route.requiere_externo:
        raise BusinessError("La ruta no usa transporte externo.")
    if route.estado not in ("PROPUESTA", "CONFIRMADA"):
        raise BusinessError("La ruta ya salió.")
    if not aprobar and not (comentario or "").strip():
        raise BusinessError("Indique por qué no se valida el transporte externo.")
    route.externo_validacion = {"validado": bool(aprobar), "user": user.nombre, "ts": now().isoformat(timespec="minutes"),
                                "comentario": (comentario or "").strip(),
                                "vehiculo": route.vehicle.placa if route.vehicle else None}
    if aprobar:
        alerts.close_by_system(f"EXTERNO:{route.id}", f"Validado por {user.nombre}")
    audit(user, "RUTA_EXTERNO_VALIDACION", "Route", route.id, route.externo_validacion)


def move_stop(stop, user, target_route):
    _req(user)
    if stop.route.estado not in ("PROPUESTA", "CONFIRMADA") or target_route.estado not in ("PROPUESTA", "CONFIRMADA"):
        raise BusinessError("Solo se mueven paradas entre rutas no despachadas.")
    if target_route.vehicle and target_route.peso_total + stop.peso_kg > target_route.vehicle.capacidad_kg + 1e-9:
        raise BusinessError("La ruta destino excede la capacidad de su unidad.")
    origin = stop.route
    origin.stops.remove(stop)
    origin.peso_total -= stop.peso_kg
    stop.orden = len(target_route.stops) + 1
    target_route.stops.append(stop)
    target_route.peso_total += stop.peso_kg
    audit(user, "PARADA_MOVIDA", "Route", target_route.id, {"stop": stop.id, "desde": origin.id})


def needs_auxiliar(route):
    """V8 (D01): la ruta lleva auxiliar acompañante si supera N paradas o N kg, o si algún cliente lo pide."""
    motivos = []
    max_paradas = int(param("auxiliar_si_paradas_mayor_a", 3) or 0)
    max_kg = float(param("auxiliar_si_kg_mayor_a", 2000) or 0)
    if max_paradas and len(route.stops) > max_paradas:
        motivos.append(f"{len(route.stops)} paradas (más de {max_paradas})")
    if max_kg and (route.peso_total or 0) > max_kg:
        motivos.append(f"{route.peso_total:,.0f} kg (más de {max_kg:,.0f})")
    pide = sorted({st.order.customer.nombre for st in route.stops if st.order.customer.requiere_auxiliar})
    if pide:
        motivos.append("lo pide el cliente: " + ", ".join(pide))
    return motivos


def confirm_route(route, user):
    _req(user)
    if route.estado != "PROPUESTA":
        raise BusinessError("Solo se confirman rutas propuestas.")
    from .rutas_manual import route_transfers
    if not route.stops and not route_transfers(route) and not (route.carga_libre or []):  # V90: carga sin OV
        raise BusinessError("La ruta no tiene paradas.")
    if route.vehicle_id is None and (route.transportista or {}).get("tipo") != "TRABAJADOR":
        raise BusinessError("Asigne una unidad (propia o tercera registrada) antes de confirmar.")
    trabajador = (route.transportista or {}).get("tipo") == "TRABAJADOR"  # V22: la lleva un vendedor u otro trabajador
    from .fleet import check_soat
    if route.vehicle is not None:
        check_soat(route.vehicle, route.fecha)
    if route.driver_id is None and not trabajador:
        raise BusinessError("Asigne un conductor antes de confirmar.")
    if route.requiere_externo and not (route.externo_validacion or {}).get("validado"):
        raise BusinessError("La ruta usa transporte externo: debe validarlo el Coordinador de Distribución antes de confirmar.")
    motivos = [] if trabajador else needs_auxiliar(route)
    if motivos and not route.auxiliar_id:
        from ..models import User
        ocupados = {r.auxiliar_id for r in db().execute(select(Route).where(Route.fecha == route.fecha,
                                                                          Route.id != route.id,
                                                                          Route.estado != "ANULADA")).scalars()}
        libre = next((u for u in db().execute(select(User).where(User.role_code == "AUX_DESPACHO", User.activo.is_(True))
                                              .order_by(User.nombre)).scalars() if u.id not in ocupados), None)
        if libre is None:
            raise BusinessError("La ruta requiere auxiliar acompañante (" + "; ".join(motivos) + ") y no hay uno libre ese "
                                "día: asígnelo en «Ajustar».")
        route.auxiliar_id = libre.id
        route.auxiliares = [libre.id] + [x for x in (route.auxiliares or []) if x != libre.id]
        audit(user, "RUTA_AUXILIAR_AUTOMATICO", "Route", route.id, {"auxiliar": libre.nombre, "motivos": motivos})
    route.estado = "CONFIRMADA"
    for st in route.stops:
        if st.order.estado == "PREPARADA":
            st.order.estado = "PROGRAMADA"
    tr = route.transportista or {}
    placa = route.vehicle.placa if route.vehicle else (f"{tr.get('vehiculo', '')} {tr.get('placa', '')}".strip() or "-")
    quien = route.driver.nombre if route.driver else (tr.get("nombre") or "-")
    alerts.emit("DIST_PROGRAMACION", f"Ruta #{route.id} aprobada ({route.fecha:%d/%m/%Y})",
                f"Unidad {placa}; lleva {quien}; {len(route.stops)} paradas.",
                "Route", route.id, creado_por=user)
    # TO-BE: alerta al chofer y a los auxiliares de las rutas asignadas, y al montacarguista para el traslado a despacho
    destinatarios = [route.driver.user_id if route.driver else tr.get("user_id")] + list(route.auxiliares or [route.auxiliar_id])
    alerts.emit("RUTA_ASIGNADA", f"Ruta #{route.id} asignada: {route.fecha:%d/%m/%Y} · {placa}",
                ", ".join(f"{st.order.numero} ({st.order.customer.nombre})" for st in route.stops), "Route", route.id,
                extra_users=[x for x in destinatarios if x] or None, creado_por=user)
    alerts.emit("MONTACARGUISTA_DESPACHO", f"Trasladar mercadería de la ruta #{route.id} a la zona de despacho",
                ", ".join(st.order.numero for st in route.stops), "Route", route.id, creado_por=user)
    audit(user, "RUTA_CONFIRMADA", "Route", route.id)


def register_security_check(route, user, guia_numero, lineas):
    """Seguridad valida cantidades/presentación contra guía (IF §12.2, §13).
    lineas: [{order_line_id, producto, esperado, guia, cargado, presentacion_ok}]"""
    _req(user, "distribucion.seguridad")
    if route.estado not in ("CONFIRMADA",):
        raise BusinessError("La validación de carga se hace sobre rutas confirmadas antes de salir.")
    discrepancias = []
    tol = float(param("tolerancia_discrepancia_guia", 0) or 0) + 1e-9
    for ln in lineas:
        # obs. demo v0.7: Seguridad marca cada ítem conforme o no conforme; si no es conforme, registra el motivo
        if ln.get("conforme") is False:
            if not (ln.get("motivo") or "").strip():
                raise BusinessError(f"{ln['producto']}: indique el motivo de la no conformidad.")
            discrepancias.append(f"{ln['producto']}: no conforme – {ln['motivo'].strip()}")
        if abs((ln.get("guia") or 0) - (ln.get("cargado") or 0)) > tol:
            discrepancias.append(f"{ln['producto']}: guía {ln.get('guia')} vs cargado {ln.get('cargado')}")
        if abs((ln.get("esperado") or 0) - (ln.get("guia") or 0)) > tol:
            discrepancias.append(f"{ln['producto']}: preparado {ln.get('esperado')} vs guía {ln.get('guia')}")
        if ln.get("presentacion_ok") is False:
            discrepancias.append(f"{ln['producto']}: presentación no coincide con la guía")
    route.guia_numero = guia_numero
    route.seguridad = {"user": user.nombre, "ts": now().isoformat(), "lineas": lineas, "discrepancias": discrepancias,
                       "conforme": not discrepancias}
    if discrepancias:
        alerts.emit("GUIA_DISCREPANCIA", f"Discrepancia carga vs guía en ruta #{route.id}", "; ".join(discrepancias)
                    + (". La salida queda bloqueada hasta corregir o que Logística la apruebe (Q8)."
                       if param("bloquear_salida_con_discrepancia", True) else ""),
                    "Route", route.id, dedup_key=f"GUIA:{route.id}", creado_por=user)
    else:
        alerts.close_by_system(f"GUIA:{route.id}", "Nueva validación de Seguridad conforme")
        route.aprobacion_discrepancia = {}
    audit(user, "SEGURIDAD_VALIDACION", "Route", route.id, route.seguridad)
    return discrepancias


def expected_lines(route):
    out = []
    for st in route.stops:
        for l in st.order.lines:
            if l.activa:
                esperado = l.preparado if l.preparado > 0 else sum(r.cantidad for r in l.reservations if r.estado == "ACTIVA")
                out.append({"order_line_id": l.id, "ov": st.order.numero, "producto": l.product_code,
                            "descripcion": l.product.descripcion, "esperado": esperado})
    return out


def _faltante_sin_picar(order, user, route):
    """V187: si la OV sale con su faltante aún sin picar, lo que falta pasa a OV de saldo (como el despacho parcial)."""
    from .picking import tasks_of
    ts = tasks_of(order)
    abiertas = [t for t in ts if t.estado != "LISTO"]
    if not abiertas or not any(x.estado == "LISTO" for x in ts):
        return False
    for t in abiertas:
        t.estado = "LISTO"
        t.validacion_final = {"estado": "REPROGRAMADO", "motivo": "La OV salió sin su faltante: pasó a OV de saldo",
                              "user": user.nombre, "ts": now().isoformat()}
    if order.decision_parcial != "APROBADA":
        order.decision_parcial = "APROBADA"
        order.fecha_saldo = max(abiertas[-1].fecha, date.today())
    route.advertencias = list(route.advertencias or []) + [
        f"OV {order.numero} salió sin su faltante: lo que falta pasa a OV de saldo al {order.fecha_saldo:%d/%m/%Y}."]
    audit(user, "FALTANTE_A_SALDO", "SalesOrder", order.numero, {"tareas": [t.id for t in abiertas]})
    return True


def confirm_departure(route, user, checklist):
    """El Líder Operativo autoriza y confirma la salida (decisión Q16, 12-oct-2026) con la verificación del IF §12.2."""
    if not has_perm(user, "distribucion.confirmar_salida"):
        raise BusinessError("La salida del camión la autoriza el Líder Operativo (Q16).")
    if route.estado != "CONFIRMADA":
        raise BusinessError("La ruta debe estar confirmada.")
    faltan = [lbl for k, lbl in CHECKLIST if not checklist.get(k)]
    if faltan:
        raise BusinessError("Antes de la salida verifique: " + ", ".join(faltan) + " (IF §12.2).")
    retenidas = [st.order.numero for st in route.stops if st.order.retenida_precio]
    if retenidas:
        raise BusinessError("OV detenidas por precio (requieren confirmación comercial): " + ", ".join(retenidas))
    no_prep = [st.order.numero for st in route.stops if st.order.estado not in ("PREPARADA", "PROGRAMADA")]
    if no_prep:
        raise BusinessError("Pedidos sin preparación completa: " + ", ".join(no_prep))
    # V111 (candado de salida, respuesta del usuario): «bloquean solo el chofer y el almacén, más el auxiliar si va en
    # la ruta. Lo que haga Seguridad queda registrado, pero no bloquea» (parámetro «seguridad_bloquea_salida»)
    seg_bloquea = bool(param("seguridad_bloquea_salida", False))
    sin_seguridad = []
    if not route.seguridad:
        if seg_bloquea:
            raise BusinessError("Falta la validación de Seguridad de carga contra guía.")
        sin_seguridad.append("validación de la carga contra la guía")
    if not route.carga_validada:  # «camión cargado»: lo confirma el almacén o el auxiliar (candado del almacén)
        raise BusinessError("Falta la validación de la carga por el auxiliar (camión cargado).")
    if not route.autorizacion_seguridad:
        if seg_bloquea:
            raise BusinessError("Falta la revisión de documentos de Seguridad (documentos completos).")
        sin_seguridad.append("revisión de documentos")
    from .despacho import VB_LABEL, missing_exit_approvals
    faltan_vb = missing_exit_approvals(route)
    if faltan_vb:
        raise BusinessError("Falta el visto bueno de: " + ", ".join(VB_LABEL.get(r, r) for r in faltan_vb) + " (Q16).")
    if param("exigir_checklist_vehicular", True):  # V12: checklist CP-OPE-004 del chofer validado por Seguridad
        from .vehicle_checklist import can_depart
        motivo = can_depart(route)
        if motivo and motivo.startswith("Seguridad") and not seg_bloquea:
            sin_seguridad.append("validación del checklist vehicular")  # el chofer ya lo llenó: Seguridad no bloquea
        elif motivo:
            raise BusinessError(motivo)
    from .carga_v70 import falta_para_salir  # V70: fotos del antes y después de la carga (si se exigen)
    faltan_ev = falta_para_salir(route)
    if faltan_ev:
        raise BusinessError("Antes de la salida falta: " + ", ".join(faltan_ev) + ".")
    from .despacho import needs_vehicle_photos
    if needs_vehicle_photos(route) and not (route.fotos or {}).get("vehiculo_salida"):
        raise BusinessError("El chofer debe subir la foto de cómo saca el vehículo antes de la salida.")
    discrepancias = (route.seguridad or {}).get("discrepancias") or []
    if discrepancias and seg_bloquea:
        if param("bloquear_salida_con_discrepancia", True) and not route.aprobacion_discrepancia:
            raise BusinessError("Salida bloqueada: discrepancias entre carga y guía. Corrija y vuelva a validar, o el Jefe "
                                "o Coordinador de Logística puede aprobar la salida mientras se resuelve la guía (Q8).")
    route.checklist = {k: bool(checklist.get(k)) for k, _ in CHECKLIST}
    route.checklist["advertencia_discrepancias"] = bool(discrepancias)
    if sin_seguridad or (discrepancias and not seg_bloquea and not route.aprobacion_discrepancia):
        # V111: queda registrado (en la ruta y con aviso a Seguridad y Logística), pero no detuvo la salida
        route.checklist["salio_sin_seguridad"] = sin_seguridad
        txt = ("Salió sin " + ", ".join(sin_seguridad) + " de Seguridad" if sin_seguridad else "") + \
              (("; " if sin_seguridad else "") + "con discrepancias carga vs guía registradas por Seguridad: "
               + "; ".join(discrepancias) if discrepancias else "")
        route.advertencias = list(route.advertencias or []) + [txt[:400]]
        alerts.emit("SALIDA_SIN_SEGURIDAD", f"Ruta #{route.id} salió sin la revisión completa de Seguridad",
                    txt + ". La salida la autorizan el chofer y almacén (y el auxiliar si va); Seguridad no la detiene.",
                    "Route", route.id, dedup_key=f"SALIDA_SIN_SEG:{route.id}", creado_por=user)
    if route.aprobacion_discrepancia:
        route.checklist["salida_aprobada_por_logistica"] = route.aprobacion_discrepancia.get("user")
    if (route.viaje or 1) > 1 and route.vehicle_id:  # V111: el viaje anterior de la unidad debería haber vuelto
        previo = [r for r in db().execute(select(Route).where(Route.vehicle_id == route.vehicle_id, Route.fecha == route.fecha,
                                                                 Route.estado == "EN_RUTA", Route.id != route.id)).scalars()
                  if (r.viaje or 1) < route.viaje]
        if previo:  # no se detiene la salida: queda registrado para que se cierre el viaje anterior
            route.advertencias = list(route.advertencias or []) + [
                f"Salió con el {route.texto_viaje} cuando la ruta #{previo[0].id} ({previo[0].texto_viaje or '1er viaje'}) "
                "aún figuraba en ruta: registre su retorno."]
    vb = dict(route.vistos_buenos or {})
    vb["LIDER_ALMACEN"] = {"user": user.nombre, "user_id": user.id, "ts": now().isoformat(), "detalle": "Autoriza la salida"}
    route.vistos_buenos = vb
    route.estado = "EN_RUTA"
    route.salida_ts = now()
    route.salida_confirmada_por = user.id
    saldos = []
    for st in route.stops:
        _faltante_sin_picar(st.order, user, route)  # V187
        consume_order(st.order, user)
        st.order.estado = "DESPACHADA"
        st.order.salida_ts = now()
        st.estado = "EN_CAMINO"
        if st.order.decision_parcial == "APROBADA":
            from .orders import create_saldo
            sal = create_saldo(st.order, user)  # decisión Q3: el saldo se reprograma
            if sal is not None:
                saldos.append(sal.numero)
    if saldos:
        route.advertencias = (route.advertencias or []) + [f"Saldos reprogramados: {', '.join(saldos)}"]
    alerts.emit("DIST_AVANCE_RUTA", f"Ruta #{route.id} salió ({route.vehicle.placa})",
                ", ".join(f"OV {st.order.numero}" for st in route.stops), "Route", route.id, creado_por=user)
    audit(user, "SALIDA_CONFIRMADA", "Route", route.id, route.checklist)


def register_arrival(stop, user):
    _req(user, "distribucion.entrega")
    if stop.estado != "EN_CAMINO":
        raise BusinessError("La parada no está en camino.")
    drv = stop.route.driver
    if drv is not None and drv.user_id and drv.user_id != user.id:  # V7: la llegada la registra el chofer
        raise BusinessError(f"La llegada la registra el chofer de la ruta ({drv.nombre}).")
    stop.estado = "LLEGADA"
    stop.llegada_ts = now()
    alerts.emit("DIST_LLEGADA", f"Llegada al punto de entrega: OV {stop.order.numero}", stop.order.customer.nombre, "Route",
                stop.route_id, creado_por=user)
    from .ruta_chofer_v73 import avisar_comercial  # V95: también le llega a Comercial
    avisar_comercial(user, stop, "LLEGADA")


def save_upload(file_storage, upload_dir, prefix):
    if file_storage is None or not getattr(file_storage, "filename", ""):
        return ""
    ext = os.path.splitext(file_storage.filename)[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".pdf", ".webp", ".heic"):
        raise BusinessError("Formato de evidencia no permitido (jpg, png, pdf, webp, heic).")
    os.makedirs(upload_dir, exist_ok=True)
    name = f"{prefix}_{uuid.uuid4().hex[:10]}{ext}"
    file_storage.save(os.path.join(upload_dir, name))
    return name


VIDEO_EXT = (".mp4", ".mov", ".webm", ".3gp", ".m4v")


def save_evidences(files, upload_dir, prefix, videos=True, maximo=None):
    """V22: varias fotos (y videos si videos=True) de evidencia. Devuelve los nombres guardados.
    V94: sin límite de cantidad (regla general: se suben todas las fotos que se tomen)."""
    out = []
    for fs in (files or []) if maximo is None else (files or [])[:maximo]:
        if fs is None or not getattr(fs, "filename", ""):
            continue
        ext = os.path.splitext(fs.filename)[1].lower()
        if ext in VIDEO_EXT and videos:
            os.makedirs(upload_dir, exist_ok=True)
            name = f"{prefix}_{uuid.uuid4().hex[:10]}{ext}"
            fs.save(os.path.join(upload_dir, name))
            out.append(name)
        else:
            out.append(save_upload(fs, upload_dir, prefix))
    return [x for x in out if x]


def es_video(nombre):
    return os.path.splitext(nombre or "")[1].lower() in VIDEO_EXT


def register_delivery(stop, user, foto_path, guia_path, entregas=None, observacion="", receptor_nombre="", receptor_dni="",
                      firma_path="", receptor_tipo="DNI", receptor_foto="", receptor_motivo="", recepcion=None,
                      novedades=None):
    """Conformidad de entrega digital (ronda UX 24-oct-2026): la valida el chofer de la ruta con el nombre y DNI de quien
    recibe, su firma en pantalla, la fotografía de la entrega y la guía de remisión firmada. entregas: {order_line_id: cantidad}."""
    _req(user, "distribucion.conformidad")
    if stop.estado not in ("EN_CAMINO", "LLEGADA"):
        raise BusinessError("La parada no está en ruta.")
    drv = stop.route.driver
    if drv is not None and drv.user_id and drv.user_id != user.id:
        raise BusinessError(f"La conformidad la registra el chofer de la ruta ({drv.nombre}).")
    nombre = " ".join((receptor_nombre or "").split())
    dni = (receptor_dni or "").strip().upper()
    tipo = (receptor_tipo or "DNI").upper()
    if len(nombre) < 3:
        raise BusinessError("Indique el nombre de quien recibe.")
    # V8 (D05): DNI, carné de extranjería o pasaporte; sin documento: foto de quien recibe y motivo detallado
    if tipo == "DNI" and not (dni.isdigit() and len(dni) == 8):
        raise BusinessError("DNI inválido: 8 dígitos.")
    if tipo == "CE" and not (dni.isalnum() and 9 <= len(dni) <= 12):
        raise BusinessError("Carné de extranjería inválido: 9 a 12 caracteres.")
    if tipo == "PASAPORTE" and not (dni.isalnum() and 6 <= len(dni) <= 12):
        raise BusinessError("Pasaporte inválido: 6 a 12 caracteres.")
    if tipo == "SIN_DOCUMENTO":
        if not receptor_foto:
            raise BusinessError("Sin documento: tome la foto de quien recibe.")
        if len((receptor_motivo or "").strip()) < 15:
            raise BusinessError("Sin documento: detalle el motivo (por ejemplo, quién es y por qué no muestra documento).")
        dni = ""
    elif tipo not in ("DNI", "CE", "PASAPORTE"):
        raise BusinessError("Tipo de documento no válido.")
    if not firma_path:
        raise BusinessError("Falta la firma de quien recibe.")
    if not foto_path or not guia_path:
        raise BusinessError("La conformidad requiere la fotografía de la entrega y la guía de remisión firmada.")
    stop.receptor_nombre, stop.receptor_dni, stop.firma_path = nombre.upper(), dni, firma_path
    stop.receptor_tipo_doc, stop.receptor_foto = tipo, receptor_foto or ""
    stop.receptor_motivo = (receptor_motivo or "").strip()[:250] if tipo == "SIN_DOCUMENTO" else ""
    order = stop.order
    parcial = False
    # V70: el cliente recibe conforme o con inconformidad (faltante, producto observado o devolución) por SKU
    rec_dada = recepcion is not None  # sin indicarla (llamadas anteriores): solo las cantidades, como antes
    recepcion = (recepcion or ("INCONFORME" if novedades else "CONFORME")).upper()
    novedades = {str(k): v for k, v in (novedades or {}).items() if (v or {}).get("tipo")}
    if rec_dada and recepcion == "CONFORME" and entregas and any(
            str(l.id) in entregas and float(entregas[str(l.id)] or 0) < (l.despachado or 0) - 1e-9 for l in order.lines if l.activa):
        raise BusinessError("Si el cliente no recibió todo, marque «Con inconformidad» e indique qué SKU y por qué.")
    if recepcion == "INCONFORME" and not novedades:
        raise BusinessError("Indique al menos un SKU con su inconformidad (faltante, producto observado o devolución).")
    detalle_nov, devolver = [], []
    for l in order.lines:
        if not l.activa:
            continue
        q = l.despachado if not entregas or str(l.id) not in entregas else float(entregas[str(l.id)])
        if q > l.despachado + 1e-9:
            raise BusinessError(f"{l.product_code}: lo entregado no puede superar lo despachado ({l.despachado:g}).")
        if q < 0:
            raise BusinessError(f"{l.product_code}: cantidad recibida no válida.")
        nv = novedades.get(str(l.id))
        if nv:
            tipo = str(nv.get("tipo")).upper()
            if tipo not in ("FALTANTE", "OBSERVADO", "DEVOLUCION"):
                raise BusinessError(f"{l.product_code}: tipo de inconformidad no válido.")
            dif = round((l.despachado or 0) - q, 6)
            try:
                obs = float(str(nv.get("observado") or 0).replace(",", "."))
            except ValueError:
                obs = 0.0
            if tipo in ("FALTANTE", "DEVOLUCION") and dif <= 1e-9:
                raise BusinessError(f"{l.product_code}: indique cuánto recibió el cliente (menos de lo despachado).")
            if tipo == "OBSERVADO" and obs <= 0 and dif <= 1e-9:
                raise BusinessError(f"{l.product_code}: indique la cantidad observada.")
            detalle_nov.append({"tipo": tipo, "line_id": l.id, "producto": l.product_code, "despachado": l.despachado or 0,
                                "recibido": q, "observado": obs or (dif if tipo == "OBSERVADO" else 0),
                                "faltante": dif if tipo == "FALTANTE" else 0,
                                "devuelto": dif if tipo in ("OBSERVADO", "DEVOLUCION") else 0,
                                "motivo": str(nv.get("motivo") or "").strip()[:250]})
            if tipo in ("OBSERVADO", "DEVOLUCION") and dif > 1e-9:
                devolver.append({"line_id": l.id, "devuelto": dif})
        l.entregado = q
        if q < l.cantidad - 1e-9:
            parcial = True
    stop.foto_path = foto_path
    stop.guia_firmada_path = guia_path
    stop.entrega_ts = now()
    stop.observacion = observacion
    stop.estado = "ENTREGA_PARCIAL" if parcial else "ENTREGADO"
    order.estado = "ENTREGA_PARCIAL" if parcial else "ENTREGADA"
    order.entrega_ts = now()
    stop.recepcion = {"resultado": recepcion, "novedades": detalle_nov, "user": user.nombre,
                      "ts": now().isoformat(timespec="minutes")}
    if detalle_nov:
        nombres = {"FALTANTE": ("FALTANTE_ENTREGA", "Faltante"), "OBSERVADO": ("PRODUCTO_OBSERVADO", "Producto observado"),
                   "DEVOLUCION": ("DEVOLUCION", "Devolución parcial")}
        inc_dev = None
        for t in ("FALTANTE", "OBSERVADO", "DEVOLUCION"):
            items = [x for x in detalle_nov if x["tipo"] == t]
            if not items:
                continue
            cod, nom = nombres[t]
            desc = f"{nom} en la entrega: " + "; ".join(
                f"{x['producto']} despachado {x['despachado']:g}, recibido {x['recibido']:g}"
                + (f", observado {x['observado']:g}" if t == "OBSERVADO" else "") + (f" ({x['motivo']})" if x["motivo"] else "")
                for x in items)
            inc = _incident(user, cod, stop, desc, cantidad=sum(x["faltante"] or x["devuelto"] or x["observado"] for x in items))
            if t in ("OBSERVADO", "DEVOLUCION") and inc_dev is None:
                inc_dev = inc
        if devolver:  # lo que el cliente no recibió por mal estado o devolución vuelve al almacén
            from .devoluciones import create_for
            create_for(order, user, "PARCIAL", inc_dev, stop, devolver)
    elif parcial:
        _incident(user, "ENTREGA_PARCIAL", stop, f"Entrega parcial registrada. {observacion}")
    # V70: la guía firmada y la foto quedan en el expediente de la OV (y del cliente)
    from ..models import OrderAttachment
    db().add(OrderAttachment(order_id=order.id, tipo="GUIA_FIRMADA", nombre=f"Guía firmada por el cliente ({stop.receptor_nombre})",
                             archivo=guia_path, observacion=observacion or "", user_id=user.id))
    db().add(OrderAttachment(order_id=order.id, tipo="ENTREGA", nombre="Foto de la entrega", archivo=foto_path,
                             user_id=user.id))
    alerts.emit("DIST_ENTREGADO", f"OV {order.numero} {'entregada parcialmente' if parcial else 'entregada con conformidad'}",
                f"{order.customer.nombre}. Recibió {stop.receptor_nombre} ({_doc_txt(stop)}). Evidencia: firma, foto y "
                "guía firmada.", "Route", stop.route_id, creado_por=user)
    audit(user, "ENTREGA_REGISTRADA", "SalesOrder", order.numero, {"parcial": parcial, "receptor": stop.receptor_nombre,
                                                                    "dni": stop.receptor_dni})
    from .penalties import detect_for_order
    detect_for_order(order, user)  # V7: penalidad calculada según las condiciones del cliente
    _maybe_close_route(stop.route)


def _doc_txt(stop):
    t = {"DNI": "DNI", "CE": "CE", "PASAPORTE": "pasaporte"}.get(stop.receptor_tipo_doc or "DNI")
    return f"{t} {stop.receptor_dni}" if t else f"sin documento: {stop.receptor_motivo}"


def _maybe_close_route(route):
    if all(s.estado in ("ENTREGADO", "ENTREGA_PARCIAL", "RECHAZADO", "DEVUELTO", "NO_ENTREGADO") for s in route.stops):
        route.estado = "CERRADA"
        route.cierre_ts = now()


def _incident(user, tipo, stop=None, descripcion="", order=None, route=None, cantidad=None):
    order = order or (stop.order if stop else None)
    route = route or (stop.route if stop else None)
    from .catalogs_helpers import incident_group
    inc = Incident(tipo=tipo, grupo=incident_group(tipo), route_id=route.id if route else None, stop_id=stop.id if stop else None,
                   order_id=order.id if order else None, descripcion=descripcion, cantidad_afectada=cantidad,
                   user_id=user.id if user else None)
    db().add(inc)
    db().flush()
    code = "INC_RECHAZO_CALIDAD" if inc.grupo == "CALIDAD" else "INC_GENERAL"
    a = alerts.emit(code, f"{incident_type_name(tipo)}: {('OV ' + order.numero) if order else ('Ruta #' + str(route.id) if route else '')}",
                    descripcion, "Incident", inc.id, extra_users=[order.vendedor_id] if order and order.vendedor_id else None,
                    creado_por=user)
    inc.alert_id = a.id if a else None
    return inc


def save_signature(data_url, upload_dir, prefix):
    """Guarda la firma dibujada en pantalla (data URL PNG) y devuelve el nombre del archivo."""
    import base64
    import os
    import uuid
    data_url = (data_url or "").strip()
    if not data_url.startswith("data:image/png;base64,"):
        return ""
    raw = base64.b64decode(data_url.split(",", 1)[1], validate=True)
    if len(raw) < 200 or len(raw) > 2_000_000 or not raw.startswith(b"\x89PNG"):
        raise BusinessError("La firma no es válida; vuelva a firmar.")
    os.makedirs(upload_dir, exist_ok=True)
    name = f"{prefix}_firma_{uuid.uuid4().hex[:10]}.png"
    with open(os.path.join(upload_dir, name), "wb") as fh:
        fh.write(raw)
    return name


def orders_on_route():
    """OV en ruta ahora (ruta EN_RUTA y parada sin cerrar) para la incidencia del Asistente de Distribución."""
    out = []
    for r in db().execute(select(Route).where(Route.estado == "EN_RUTA").order_by(Route.fecha, Route.id)).scalars():
        out += [st for st in r.stops if st.estado in ("PENDIENTE", "EN_CAMINO", "LLEGADA")]
    return out


def driver_stops(user, fecha=None):
    """Paradas del chofer (usuario vinculado al conductor) en rutas confirmadas o en ruta."""
    from ..models import Driver as _D
    ids = [d.id for d in db().execute(select(_D).where(_D.user_id == user.id)).scalars()]
    if not ids:
        return []
    q = select(Route).where(Route.driver_id.in_(ids), Route.estado.in_(("CONFIRMADA", "EN_RUTA")))
    if fecha:
        q = q.where(Route.fecha == fecha)
    return [(r, list(r.stops)) for r in db().execute(q.order_by(Route.fecha, Route.id)).scalars()]


def todays_orders(fecha=None):
    """OV llevadas en rutas del día (para elegirlas en la incidencia)."""
    fecha = fecha or date.today()
    out = []
    for r in db().execute(select(Route).where(Route.fecha == fecha, Route.estado.in_(("EN_RUTA", "CERRADA", "CONFIRMADA")))).scalars():
        for st in r.stops:
            out.append(st)
    return out


def register_incident(user, tipo, descripcion, stop=None, order=None, route=None, cantidad=None, entrega="", lineas=None):
    """Registro de incidencias por el Auxiliar de Despacho (IF §12.3) y su efecto operativo. 'entrega' TOTAL / PARCIAL /
    NINGUNA y, si es parcial, 'lineas' con lo recibido y lo devuelto por producto y su motivo (obs. demo v0.6)."""
    _req(user, "distribucion.incidencia")
    entrega = (entrega or "").upper()
    if entrega and entrega not in ("TOTAL", "PARCIAL", "NINGUNA"):
        raise BusinessError("Indique si la entrega fue total, parcial o no se entregó.")
    novedades = [x for x in (lineas or []) if (x.get("devuelto") or 0) > 0 or (x.get("novedad") or "").strip()]
    lineas = [x for x in novedades if (x.get("devuelto") or 0) > 0]
    if entrega == "PARCIAL":
        if not lineas:
            raise BusinessError("En una entrega parcial seleccione los productos devueltos y su cantidad.")
        if any(not (x.get("motivo") or "").strip() for x in lineas):
            raise BusinessError("Indique el motivo de cada producto devuelto.")
    from ..catalogs import INCIDENT_ALIASES, INCIDENT_TYPES
    tipo = INCIDENT_ALIASES.get(tipo, tipo)
    if tipo not in dict(INCIDENT_TYPES):
        raise BusinessError("Subtipo de incidencia no válido.")
    if not descripcion.strip():
        raise BusinessError("Describa la incidencia.")
    if stop is None and order is not None and entrega:
        stop = active_stop(order) or db().execute(select(RouteStop).where(RouteStop.order_id == order.id)
                                                   .order_by(RouteStop.id.desc())).scalars().first()
    inc = _incident(user, tipo, stop, descripcion, order, route, cantidad)
    inc.entrega = entrega
    inc.lineas = novedades
    o = inc.order
    if entrega == "PARCIAL" and o is not None:
        _return_lines(o, user, lineas, incident_type_name(tipo))
        if stop is not None:
            stop.estado = "ENTREGA_PARCIAL"
            _maybe_close_route(stop.route)
    elif stop is not None:
        if tipo in ("RECHAZO_CALIDAD", "RECHAZO_OTRO"):
            stop.estado = "RECHAZADO"
            o.estado = "RECHAZADA"
            _return_goods(o, user, f"Rechazo ({incident_type_name(tipo)})")
        elif tipo == "DEVOLUCION":
            stop.estado = "DEVUELTO"
            o.estado = "DEVUELTA"
            _return_goods(o, user, "Devolución")
        elif tipo in ("PARTICULARIDAD_DESCARGA", "INFESTACION_INTERNA", "INFESTACION_EXTERNA", "FUERA_CARACTERISTICAS",
                      "PRODUCTO_ROTO"):
            pass  # se registra sobre la entrega; Calidad evalúa (alerta de incidencia de calidad)
        elif tipo in ("CLIENTE_AUSENTE", "CLIENTE_NO_RETIRA") or (tipo == "LLEGADA_TARDE" and stop.estado != "ENTREGADO"):
            # llegada tarde = rechazo por cita fuera de hora: si no se recibió, el pedido vuelve
            stop.estado = "NO_ENTREGADO"
            o.estado = "DEVUELTA"
            _return_goods(o, user, incident_type_name(tipo))
        _maybe_close_route(stop.route)
    # V22: lo que vuelve queda por recibir en Almacén (contraste con la guía)
    if o is not None and (entrega == "PARCIAL" or (stop is not None and stop.estado in ("RECHAZADO", "DEVUELTO", "NO_ENTREGADO"))):
        from . import devoluciones
        devoluciones.create_for(o, user, "PARCIAL" if entrega == "PARCIAL" else "TOTAL", inc, stop,
                                lineas if entrega == "PARCIAL" else None)
    if tipo == "CONDUCTOR_NO_DISPONIBLE" and route is not None and route.driver is not None:
        route.driver.disponible = False
        route.advertencias = (route.advertencias or []) + [f"Conductor {route.driver.nombre} no disponible: reasignar."]
    audit(user, "INCIDENCIA", "Incident", inc.id, {"tipo": tipo, "descripcion": descripcion})
    return inc


def _return_lines(order, user, lineas, motivo):
    """Rechazo parcial: lo devuelto de cada línea regresa como 'Pendiente de revisión'; lo recibido queda entregado."""
    from .stock import add_or_increase_lot
    por_id = {l.id: l for l in order.lines}
    for x in lineas:
        l = por_id.get(int(x["line_id"]))
        if l is None:
            raise BusinessError("Producto no pertenece a la OV.")
        dev = float(x["devuelto"])
        if dev > l.despachado + 1e-9:
            raise BusinessError(f"{l.product_code}: lo devuelto supera lo despachado ({l.despachado:g}).")
        l.entregado = max(l.despachado - dev, 0)
        x["producto"] = l.product_code
        x["recibido"] = l.entregado
        lotes = [r for r in l.reservations if r.estado == "CONSUMIDA"]
        if lotes:
            ref = lotes[0].lot
            add_or_increase_lot(l.product_code, ref.warehouse_code, ref.lote, dev, "PENDIENTE_REVISION", ref.fecha_venc,
                                ref.fecha_fab, origen=f"RETORNO-{order.numero}")
    # Simulación integral (07-nov-2026): las líneas que no se devolvieron se recibieron completas (antes quedaban con
    # «entregado» en 0: ni entregadas ni de vuelta en el almacén)
    devueltas = {int(x["line_id"]) for x in lineas}
    for l in order.lines:
        if l.activa and l.id not in devueltas and (l.despachado or 0) > 0:
            l.entregado = l.despachado
    if order.estado not in ("ENTREGADA", "ENTREGA_PARCIAL"):
        order.estado = "ENTREGA_PARCIAL"
    alerts.emit("STOCK_PENDIENTE_REVISION", f"Rechazo parcial de OV {order.numero}: {motivo}",
                "; ".join(f"{x['producto']}: devuelto {float(x['devuelto']):g} ({x['motivo']})" for x in lineas),
                "SalesOrder", order.id, creado_por=user,
                extra_users=[order.vendedor_id] if order.vendedor_id else None)  # V64: el ejecutivo se entera del rechazo


def _return_goods(order, user, motivo):
    """Producto que regresa: ingresa como 'Pendiente de revisión' para evaluación de Calidad (propuesto)."""
    from .stock import add_or_increase_lot
    for l in order.lines:
        devuelto = l.despachado - l.entregado
        if devuelto <= 1e-9:
            continue
        lotes = [r for r in l.reservations if r.estado == "CONSUMIDA"]
        if not lotes:
            continue
        ref = lotes[0].lot
        add_or_increase_lot(l.product_code, ref.warehouse_code, ref.lote, devuelto, "PENDIENTE_REVISION", ref.fecha_venc,
                            ref.fecha_fab, origen=f"RETORNO-{order.numero}")
    alerts.emit("STOCK_PENDIENTE_REVISION", f"Retorno de OV {order.numero}: {motivo}",
                "Producto devuelto ingresó como Pendiente de revisión.", "SalesOrder", order.id, creado_por=user,
                extra_users=[order.vendedor_id] if order.vendedor_id else None)


# ------------------- Seguridad: horas del despacho (obs. demo v0.7) -------------------
HORAS_SEGURIDAD = {"inicio_despacho": "Inicio del despacho", "partida": "Partida del vehículo", "retorno": "Retorno del vehículo"}


def register_security_time(route, user, evento, hora=""):
    """Seguridad registra la hora en que inició el despacho, en que partió el vehículo y en que retornó."""
    from datetime import datetime as _dt
    _req(user, "distribucion.seguridad")
    if evento not in HORAS_SEGURIDAD:
        raise BusinessError("Evento no válido.")
    if route.estado not in ("CONFIRMADA", "EN_RUTA", "CERRADA"):
        raise BusinessError("Las horas se registran sobre rutas confirmadas.")
    hora = (hora or "").strip() or f"{now():%H:%M}"
    try:
        _dt.strptime(hora, "%H:%M")
    except ValueError:
        raise BusinessError("Hora inválida (HH:MM, 24 horas).") from None
    orden = list(HORAS_SEGURIDAD)
    actuales = dict(route.horas_seguridad or {})
    for previo in orden[:orden.index(evento)]:
        if previo not in actuales:
            raise BusinessError(f"Primero registre: {HORAS_SEGURIDAD[previo].lower()}.")
    actuales[evento] = {"hora": hora, "user": user.nombre, "ts": now().isoformat()}
    route.horas_seguridad = actuales
    audit(user, "SEGURIDAD_HORA", "Route", route.id, {"evento": evento, "hora": hora})
