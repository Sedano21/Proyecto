"""V73 (24-nov-2026): lo que piden los choferes y auxiliares de distribución (capacitación del 24-nov).

- **Checklist de carga por guía.** Por cada OV de la ruta, sus productos de la pre-guía con lote, FP y FV ya puestos. Se
  marca «está bien» o se corrige la cantidad cargada, y se puede anotar si la mercadería va mal paletizada. Lo que no
  cuadra se reporta como faltante o sobrante (Almacén lo resuelve antes de salir).
- **Paso a paso en el cliente.** Llegué → me están atendiendo → conformidad (conforme o con inconformidad) → salí. Así se
  mide cuánto se espera en cada cliente (para reducir el alquiler de unidades de terceros).
- **No me dejan ingresar.** El chofer activa la alerta; le llega a Comercial (el ejecutivo de la OV y la coordinación) y
  a Distribución para que habiliten el acceso.
- **Peaje o combustible.** Deuda de peajes o tarjeta de combustible sin saldo: alerta a Finanzas, a la Coordinación de
  Distribución y a la Jefatura de Operaciones.
- **Parqueo.** El gasto de parqueo, con o sin comprobante (los cuidadores no lo dan), queda registrado en la ruta para su
  reembolso.
- **Correo de coordinación (cita).** Quien arma la ruta adjunta el correo de la cita a la parada para que el chofer lo
  muestre a Seguridad del cliente."""
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select

from ..db import db
from ..models import Route, RouteStop, now
from . import alerts
from .core import BusinessError, audit, has_perm


def es_de_la_ruta(user, route):
    drv = route.driver
    return bool((drv is not None and drv.user_id == user.id) or user.id in (route.auxiliares or [])
                or route.auxiliar_id == user.id)


def rutas_de(user):
    """Rutas de ayer al siguiente día hábil (y las que siguen en ruta) donde el usuario va de chofer o de auxiliar.
    V134: un sábado también se ve la ruta del lunes (antes solo hasta «mañana», que era domingo)."""
    hoy = date.today()
    hasta = hoy + timedelta(days=1)
    try:
        from .dias_no_laborables import siguiente_habil
        hasta = max(hasta, siguiente_habil("Distribución", hoy))
    except Exception:  # noqa: BLE001 - sin calendario, hasta mañana
        pass
    rs = db().execute(select(Route).where(Route.estado.in_(("PROPUESTA", "CONFIRMADA", "EN_RUTA")),
                                          Route.fecha >= hoy - timedelta(days=1), Route.fecha <= hasta)
                      .order_by(Route.fecha, Route.id)).scalars()
    # V99: el panel muestra la programación cargada (Excel, imagen o a mano) y las rutas ya confirmadas
    out = [r for r in rs if (r.manual or r.estado != "PROPUESTA")
           and (es_de_la_ruta(user, r) or has_perm(user, "distribucion.programar"))]
    return sorted(out, key=lambda r: (r.fecha, r.viaje or 1, r.id))  # V111: 1er viaje, luego el 2do…


def _check_participa(user, route):
    if not (es_de_la_ruta(user, route) or has_perm(user, "distribucion.programar")):
        raise BusinessError("Lo registra el chofer o el auxiliar de la ruta.")


# ------------------------------------------------------------------ checklist de carga por guía
def checklist_guia(route, order_id):
    """Líneas de la pre-guía de una OV de la ruta, con lote, FP y FV."""
    from .despacho import preguia
    for g in preguia(route):
        if g["order"].id == int(order_id):
            return g
    return None


def registrar_checklist(user, route, order_id, lineas, observacion="", mal_paletizado=False, obs_calidad="", no_sale=False,
                        extras=None):
    """lineas: {order_line_id: {"ok": bool, "cantidad": cargado}}. Lo que no cuadra se reporta como faltante o sobrante.
    V143: no_sale = el cliente de esta guía no sale (todo queda como faltante); extras = [{producto, cantidad}] que suben
    y no están en la guía (se reportan como sobrante)."""
    from .carga_v70 import PUEDEN_REPORTAR, reportar_novedad
    if not any(has_perm(user, p) for p in PUEDEN_REPORTAR):
        raise BusinessError("Validan la carga Almacén, el Auxiliar de Despacho, el chofer, Seguridad o Calidad.")
    if route.estado not in ("PROPUESTA", "CONFIRMADA"):
        raise BusinessError("La ruta ya salió.")
    g = checklist_guia(route, order_id)
    if g is None:
        raise BusinessError("Esa OV no es de esta ruta.")
    detalle, novedades = [], []
    for it in g["items"]:
        v = lineas.get(str(it["order_line_id"])) or {}
        ok = v.get("ok") in (True, "1", "on", 1)
        if no_sale:  # V143: el cliente de esta guía no sale
            q = 0.0
        elif ok or v.get("cantidad") in (None, ""):
            q = it["cantidad"]
        else:
            try:
                q = float(str(v.get("cantidad")).replace(",", "."))
            except ValueError:
                raise BusinessError(f"{it['codigo']}: cantidad no válida.")
        dif = round(q - it["cantidad"], 6)
        detalle.append({"producto": it["codigo"], "preguia": it["cantidad"], "cargado": q, "ok": abs(dif) < 1e-9,
                        "lotes": [x["lote"] for x in it.get("lotes") or []]})
        if dif < -1e-9:
            novedades.append(reportar_novedad(user, route, "FALTANTE", -dif, it["order_line_id"],
                                              nota=f"Checklist de la guía. {observacion}".strip()))
        elif dif > 1e-9:
            novedades.append(reportar_novedad(user, route, "SOBRANTE", dif, it["order_line_id"],
                                              nota=f"Checklist de la guía. {observacion}".strip()))
    extras_ok = []
    for x in extras or []:  # V143: sube un producto que no está en la guía
        prod = str(x.get("producto") or "").strip().upper().split(" ")[0]
        cant = str(x.get("cantidad") or "").strip()
        if not prod and not cant:
            continue
        if not prod or not cant:
            raise BusinessError("Producto de más: indique el producto y la cantidad.")
        novedades.append(reportar_novedad(user, route, "SOBRANTE", cant, None, producto=prod,
                                          nota=f"Sube y no está en la guía. {observacion}".strip()))
        extras_ok.append({"producto": novedades[-1]["producto"], "cantidad": novedades[-1]["cantidad"]})
    ac = dict(route.aviso_carga or {})
    chk = dict(ac.get("checklists") or {})
    chk[str(order_id)] = {"ov": g["order"].numero, "user": user.nombre, "ts": now().isoformat(timespec="minutes"),
                          "no_sale": bool(no_sale), "extras": extras_ok,
                          "lineas": detalle, "observacion": (observacion or "").strip()[:300],
                          "mal_paletizado": bool(mal_paletizado), "obs_calidad": (obs_calidad or "").strip()[:300],
                          "conforme": not novedades and not mal_paletizado and not (obs_calidad or "").strip()}
    ac["checklists"] = chk
    route.aviso_carga = ac
    if (obs_calidad or "").strip():  # V74: Calidad aprueba la salida
        from .carga_v70 import reportar_obs_calidad
        reportar_obs_calidad(user, route, obs_calidad, g["order"].numero)
    if mal_paletizado:
        from .carga_v70 import almacenes_de, personal_de
        from .distribution import _incident
        _incident(user, "CARGA_MAL_PALETIZADA", route=route, order=g["order"],
                  descripcion=f"Mercadería mal paletizada (OV {g['order'].numero}). {observacion}".strip())
        alerts.emit("CARGA_INCONGRUENCIA", f"Ruta #{route.id}: mercadería mal paletizada (OV {g['order'].numero})",
                    (observacion or "").strip() or "Revisar y volver a paletizar antes de salir.", "Route", route.id,
                    extra_users=[u.id for k in almacenes_de(route) for u in personal_de(k)], creado_por=user)
    from .carga_v70 import _es_chofer
    if _es_chofer(route, user):  # V143: revisar todas las guías es la validación de la carga del chofer
        from .chofer_v143 import validacion_chofer
        validacion_chofer(route, user)
    audit(user, "CARGA_CHECKLIST_GUIA", "Route", route.id, chk[str(order_id)])
    return chk[str(order_id)], novedades


# ------------------------------------------------------------------ paso a paso en el cliente
TEXTO_HITO = {"LLEGADA": "llegó al cliente", "ATENCION": "está descargando", "DESCARGA_FIN": "terminó la descarga",
              "GUIA": "subió la guía firmada por el cliente", "SALIDA": "salió del cliente"}


def avisar_comercial(user, stop, hito, detalle=""):
    """V95: cada paso del chofer en el cliente le llega a Comercial: al vendedor de la OV y a Coordinación/Asistencia
    Comercial (aviso informativo, una vez por OV y paso)."""
    o = stop.order
    try:
        alerts.emit("ENTREGA_AVANCE_CLIENTE", f"OV {o.numero} · {o.customer.nombre}: el chofer {TEXTO_HITO.get(hito, hito.lower())}",
                    (f"Ruta #{stop.route_id} · {now():%H:%M}" + (f" · {detalle}" if detalle else "")), "SalesOrder", o.id,
                    dedup_key=f"AVANCE:{stop.id}:{hito}", extra_users=[o.vendedor_id] if o.vendedor_id else None,
                    creado_por=user)
    except Exception:  # noqa: BLE001 — el aviso no debe impedir registrar el paso
        pass


def marcar(user, stop, hito):
    """ATENCION (estoy descargando), DESCARGA_FIN (terminé la descarga) o SALIDA (salí del cliente)."""
    _check_participa(user, stop.route)
    hito = (hito or "").upper()
    h = dict(stop.hitos or {})
    if hito == "ATENCION":
        if stop.estado not in ("LLEGADA",):
            raise BusinessError("Primero marque «Llegué».")
        if h.get("atencion"):
            raise BusinessError("Ya se marcó que está descargando.")
    elif hito == "DESCARGA_FIN":  # V95
        if not h.get("atencion"):
            raise BusinessError("Primero marque «Estoy descargando».")
        if h.get("descarga_fin"):
            raise BusinessError("Ya se marcó el fin de la descarga.")
    elif hito == "SALIDA":
        if stop.estado not in ("ENTREGADO", "ENTREGA_PARCIAL", "RECHAZADO", "NO_ENTREGADO", "DEVUELTO", "LLEGADA"):
            raise BusinessError("Primero registre la entrega (o la incidencia).")
        if h.get("salida"):
            raise BusinessError("Ya se marcó la salida.")
    else:
        raise BusinessError("Hito no válido.")
    h[{"ATENCION": "atencion", "DESCARGA_FIN": "descarga_fin"}.get(hito, "salida")] = {
        "ts": now().isoformat(timespec="minutes"), "user": user.nombre}
    stop.hitos = h
    audit(user, "PARADA_" + hito, "RouteStop", stop.id, {})
    avisar_comercial(user, stop, hito)
    return h


def subir_guia_firmada(user, stop, archivos):
    """V95: el chofer sube la(s) foto(s) de la guía firmada por el cliente (también después de la conformidad, p. ej.
    si el cliente la firma al final). Queda en el expediente de la OV y se avisa a Comercial."""
    _check_participa(user, stop.route)
    archivos = [a for a in (archivos or []) if a]
    if not archivos:
        raise BusinessError("Tome la foto de la guía firmada.")
    h = dict(stop.hitos or {})
    h["guias_firmadas"] = list(h.get("guias_firmadas") or []) + [
        {"archivo": a, "user": user.nombre, "ts": now().isoformat(timespec="minutes")} for a in archivos]
    stop.hitos = h
    if not stop.guia_firmada_path:
        stop.guia_firmada_path = archivos[0]
    audit(user, "PARADA_GUIA_FIRMADA", "RouteStop", stop.id, {"fotos": len(archivos)})
    avisar_comercial(user, stop, "GUIA", f"{len(archivos)} foto(s)")
    return stop


def impedimento(user, stop, nota=""):
    """No le permiten el ingreso al cliente: alerta a Comercial y a Distribución."""
    _check_participa(user, stop.route)
    h = dict(stop.hitos or {})
    h["impedimentos"] = list(h.get("impedimentos") or []) + [{"ts": now().isoformat(timespec="minutes"), "user": user.nombre,
                                                                "nota": (nota or "").strip()[:300]}]
    stop.hitos = h
    o = stop.order
    alerts.emit("CHOFER_IMPEDIMENTO_INGRESO", f"No dejan ingresar a la unidad: {o.customer.nombre} (OV {o.numero})",
                f"Ruta #{stop.route_id}. {nota or ''} Habilitar el acceso con el cliente.".strip(), "Route", stop.route_id,
                prioridad="ALTA", extra_users=[o.vendedor_id] if o.vendedor_id else None, creado_por=user)
    audit(user, "PARADA_IMPEDIMENTO", "RouteStop", stop.id, {"nota": nota})


def adjuntar_correo_cita(user, stop, archivo, nota=""):
    if not has_perm(user, "distribucion.programar"):
        raise BusinessError("Adjunta el correo de la cita quien arma las rutas.")
    if not archivo:
        raise BusinessError("Adjunte el correo (foto, PDF o captura).")
    h = dict(stop.hitos or {})
    h["correos_cita"] = list(h.get("correos_cita") or []) + [{"archivo": archivo, "nota": (nota or "")[:200],
                                                                "user": user.nombre, "ts": now().isoformat(timespec="minutes")}]
    stop.hitos = h


# ------------------------------------------------------------------ gastos y avisos del trayecto
TIPOS_GASTO = {"PARQUEO": "Parqueo", "PEAJE": "Deuda de peaje", "COMBUSTIBLE": "Tarjeta de combustible sin saldo",
               "OTRO": "Otro gasto"}


def registrar_gasto(user, route, tipo, monto=None, lugar="", comprobante=False, foto="", nota=""):
    _check_participa(user, route)
    tipo = (tipo or "").upper()
    if tipo not in TIPOS_GASTO:
        raise BusinessError("Elija el tipo.")
    try:
        monto = float(str(monto).replace(",", ".")) if str(monto or "").strip() else None
    except ValueError:
        raise BusinessError("Monto no válido.")
    if tipo == "PARQUEO" and not monto:
        raise BusinessError("Indique cuánto pagó de parqueo.")
    reg = {"n": len(route.gastos or []) + 1, "tipo": tipo, "monto": monto, "lugar": (lugar or "").strip()[:120],
           "comprobante": bool(comprobante), "foto": foto or "", "nota": (nota or "").strip()[:300], "user": user.nombre,
           "user_id": user.id, "ts": now().isoformat(timespec="minutes")}
    route.gastos = list(route.gastos or []) + [reg]
    placa = route.vehicle.placa if route.vehicle else ""
    if tipo in ("PEAJE", "COMBUSTIBLE"):
        alerts.emit("FLOTA_PEAJE_COMBUSTIBLE", f"{TIPOS_GASTO[tipo]}: {placa or 'ruta #' + str(route.id)}",
                    f"Reportó {user.nombre}. {reg['nota']}".strip() + (f" Monto S/ {monto:g}." if monto else ""), "Route",
                    route.id, prioridad="ALTA", creado_por=user)
    else:
        alerts.emit("RUTA_GASTO", f"{TIPOS_GASTO[tipo]} en la ruta #{route.id}: S/ {monto or 0:g}"
                    + ("" if comprobante else " (sin comprobante)"), f"{reg['lugar']} · {user.nombre}. {reg['nota']}".strip(),
                    "Route", route.id, creado_por=user)
    audit(user, "RUTA_GASTO", "Route", route.id, reg)
    return reg


def exceso_peso(route):
    """kg de la ruta frente a la capacidad del vehículo: (peso, capacidad, excede)."""
    cap = route.vehicle.capacidad_kg if route.vehicle else None
    peso = route.peso_total or sum(s.peso_kg or 0 for s in route.stops)
    from .rutas_manual import pesos_por_viaje
    por_viaje = pesos_por_viaje(route)
    if len(por_viaje) > 1:  # V109: entre viajes la unidad vuelve a la base: se compara el viaje más cargado
        peso = max(por_viaje.values())
    return peso, cap, bool(cap and peso > cap + 1e-6)


# ------------------------------------------------------------------ demoras en clientes
def _ts(x):
    from datetime import datetime
    if not x:
        return None
    if isinstance(x, datetime):
        return x
    try:
        return datetime.fromisoformat(str(x))
    except ValueError:
        return None


def demoras(desde=None, hasta=None):
    """Por cliente: espera (de «Llegué» a «me están atendiendo»), atención (de ahí a la conformidad) y total en el
    cliente (de la llegada a la salida), en minutos."""
    desde = desde or date.today() - timedelta(days=30)
    hasta = hasta or date.today()
    acc = defaultdict(lambda: {"visitas": 0, "espera": [], "atencion": [], "total": []})
    from datetime import datetime
    for st in db().execute(select(RouteStop).where(RouteStop.llegada_ts >= datetime.combine(desde, datetime.min.time()),
                                                   RouteStop.llegada_ts < datetime.combine(hasta + timedelta(days=1),
                                                                                           datetime.min.time()))).scalars():
        lleg = _ts(st.llegada_ts)
        if lleg is None:
            continue
        h = st.hitos or {}
        aten = _ts((h.get("atencion") or {}).get("ts"))
        sal = _ts((h.get("salida") or {}).get("ts"))
        ent = _ts(st.entrega_ts)
        a = acc[st.order.customer.nombre if st.order and st.order.customer else "—"]
        a["visitas"] += 1
        if aten:
            a["espera"].append((aten - lleg).total_seconds() / 60)
        if aten and ent:
            a["atencion"].append((ent - aten).total_seconds() / 60)
        fin = sal or ent
        if fin:
            a["total"].append((fin - lleg).total_seconds() / 60)
    prom = (lambda xs: round(sum(xs) / len(xs)) if xs else None)
    filas = [{"cliente": c, "visitas": a["visitas"], "espera": prom(a["espera"]), "atencion": prom(a["atencion"]),
              "total": prom(a["total"]), "max_total": round(max(a["total"])) if a["total"] else None} for c, a in acc.items()]
    filas.sort(key=lambda f: -(f["total"] or 0))
    return {"desde": desde, "hasta": hasta, "filas": filas}


def certificados_de(routes):
    """{order_id: [certificados aprobados]} de las OV de las rutas."""
    from ..models import Certificate
    ids = [st.order_id for r in routes for st in r.stops] or [0]
    out = defaultdict(list)
    for c in db().execute(select(Certificate).where(Certificate.order_id.in_(ids), Certificate.estado == "APROBADO")).scalars():
        out[c.order_id].append(c)
    return dict(out)


# ------------------------------------------------------------------ V79: vista para el chofer y el auxiliar
PASOS = [("CARGA", "Cargar"), ("SALIDA", "Salir"), ("ENTREGA", "Entregar"), ("FIN", "Terminar")]


def _siguiente(s):
    h = s.hitos or {}
    if s.estado == "EN_CAMINO":
        return "llegada"
    if s.estado == "LLEGADA" and not h.get("atencion"):
        return "atencion"
    if s.estado == "LLEGADA" and not h.get("descarga_fin"):  # V95
        return "descarga_fin"
    if s.estado in ("EN_CAMINO", "LLEGADA"):
        return "conformidad"
    if not h.get("salida"):
        return "salida"
    return None


def guia_de(st):
    """V86: el chofer y el auxiliar se guían por la guía de remisión (no conocen la OV): número de la guía de la parada,
    la de SAP de la pre-guía o la guía SUNAT regularizada; si aún no se emite, «por emitir»."""
    if st.guia_numero:
        return st.guia_numero
    sap = ((st.order.preguia or {}).get("sap") or {})
    if sap.get("docnum"):
        return str(sap["docnum"])
    from ..models import SunatGuide
    g = db().execute(select(SunatGuide).where(SunatGuide.order_id == st.order_id, SunatGuide.estado != "ANULADA")
                     .order_by(SunatGuide.id.desc())).scalars().first()
    return f"{g.serie}-{g.numero}" if g is not None else "por emitir"


def vista_ruta(r, user):
    """Todo lo que la pantalla «Mi ruta» muestra, ya ordenado por paso. La plantilla no calcula nada."""
    peso, cap, excede = exceso_peso(r)
    chk = (r.aviso_carga or {}).get("checklists") or {}
    guias = []
    for st in sorted(r.stops, key=lambda x: x.orden or 0):
        g = checklist_guia(r, st.order.id) or {"items": []}
        hecho = chk.get(str(st.order.id))
        guias.append({"oid": st.order.id, "numero": st.order.numero, "guia": guia_de(st), "cliente": st.order.customer.nombre,
                      "items": g["items"], "hecho": hecho})
    paradas = []
    for s in sorted(r.stops, key=lambda x: x.orden or 0):
        h = s.hitos or {}
        paradas.append({"id": s.id, "orden": s.orden, "cliente": s.order.customer.nombre, "ov": s.order.numero,
                        "guia": guia_de(s),
                        "direccion": " · ".join(x for x in (s.order.direccion, s.order.distrito) if x),
                        "cita": s.order.hora_cita or "", "kg": s.peso_kg, "estado": s.estado, "stop": s,
                        "llegada": s.llegada_ts.strftime("%H:%M") if s.llegada_ts else "",
                        "atencion": (h.get("atencion") or {}).get("ts", "")[11:16],
                        "descarga_fin": (h.get("descarga_fin") or {}).get("ts", "")[11:16],
                        "guias_firmadas": h.get("guias_firmadas") or [],
                        "entrega": s.entrega_ts.strftime("%H:%M") if s.entrega_ts else "",
                        "salida": (h.get("salida") or {}).get("ts", "")[11:16],
                        "correos": h.get("correos_cita") or [], "impedimentos": h.get("impedimentos") or [],
                        "siguiente": _siguiente(s) if r.estado == "EN_RUTA" else None, "tipo": "OV",
                        "verde": s.estado in ("ENTREGADO", "ENTREGADA", "ENTREGA_PARCIAL")})
    # V99: también los clientes sin OV de la programación (Excel, imagen o a mano) y los cancelados, en su orden
    from .ruta_puntos import puntos as _puntos
    pts = _puntos(r)
    orden_de = {p["ref"]: p["orden"] for p in pts if p["tipo"] == "OV" and p["ref"] is not None}
    for pa in paradas:
        pa["orden_g"] = orden_de.get(pa["id"], pa["orden"] or 0)
    for p in pts:
        if p["tipo"] == "LIBRE" and p["ref"] is not None and p["color"] != "cancel":
            sig = None
            if r.estado == "EN_RUTA" and p["color"] != "ok":
                sig = "libre_entrega" if p.get("llegada") else "libre_llegada"
            paradas.append({"id": f"L{p['ref']}", "ref": p["ref"], "orden": p["n"], "orden_g": p["orden"], "tipo": "LIBRE",
                            "cliente": p["cliente"], "ov": "", "guia": "sin OV", "direccion": p["destino"], "cita": p["cita"],
                            "kg": p["kg"], "estado": p["estado"], "stop": None, "llegada": p.get("llegada", ""),
                            "entrega": p.get("entrega", ""), "atencion": "", "descarga_fin": "", "salida": "",
                            "guias_firmadas": p.get("fotos") or [], "correos": [], "impedimentos": [], "siguiente": sig,
                            "verde": p["color"] == "ok", "desc": p["cliente"], "rid": r.id})
        elif p["color"] == "cancel":
            c = p["cancelado"]
            paradas.append({"id": f"C{p['n']}", "orden": p["n"], "orden_g": p["orden"], "tipo": "CANCELADO",
                            "cliente": p["cliente"], "ov": p["ov"], "guia": "", "direccion": p["destino"], "cita": "",
                            "kg": p["kg"], "estado": "CANCELADO", "stop": None, "llegada": "", "entrega": "",
                            "atencion": "", "descarga_fin": "", "salida": "", "guias_firmadas": [], "correos": [],
                            "impedimentos": [], "siguiente": None, "motivo": c.get("motivo", ""), "cuando": c.get("ts", "")})
    # V109: el viaje de cada parada (entre viajes la unidad vuelve a la base)
    viaje_de = {}
    for p in pts:
        k = p["ref"] if p["tipo"] == "OV" and p["color"] != "cancel" else (
            f"L{p['ref']}" if p["tipo"] == "LIBRE" and p["color"] != "cancel" else f"C{p['n']}")
        viaje_de[k] = p["viaje"]
    for pa in paradas:
        pa["viaje"] = viaje_de.get(pa["id"], 1)
    paradas.sort(key=lambda x: (x["viaje"], x["orden_g"], x["tipo"] != "OV"))
    from .ruta_puntos import texto_viaje, viajes as _viajes
    hay_viajes = len({pa["viaje"] for pa in paradas}) > 1
    previo = None
    for n, pa in enumerate(paradas, 1):
        pa["orden"] = n
        pa["nuevo_viaje"] = hay_viajes and pa["viaje"] != previo
        pa["texto_viaje"] = texto_viaje(pa["viaje"]) if hay_viajes else ""
        previo = pa["viaje"]
    validadas = sum(1 for x in guias if x["hecho"])
    if r.estado in ("PROPUESTA", "CONFIRMADA"):
        paso = "CARGA" if validadas < len(guias) else "SALIDA"
    elif r.estado == "EN_RUTA" and any(p["siguiente"] for p in paradas):
        paso = "ENTREGA"
    else:
        paso = "FIN"
    actual = next((p for p in paradas if p["siguiente"]), None)
    return {"r": r, "id": r.id, "fecha": r.fecha, "estado": r.estado, "paso": paso, "validadas": validadas,
            "placa": r.vehicle.placa if r.vehicle else (r.transportista or {}).get("placa", ""),
            "chofer": r.driver.nombre if r.driver else (r.transportista or {}).get("nombre", "—"),
            "auxiliares": r.auxiliares or ([r.auxiliar_id] if r.auxiliar_id else []),
            "peso": peso or 0, "cap": cap, "excede": excede, "pct": min(100, round(100 * (peso or 0) / cap)) if cap else None,
            "guias": guias, "paradas": paradas, "actual": actual["id"] if actual else None, "gastos": r.gastos or [],
            "es_chofer": bool(r.driver and r.driver.user_id == user.id), "practica": False,
            "puntos": pts, "entregados": sum(1 for p in pts if p["color"] == "ok"),
            "viajes": _viajes(r, pts) if hay_viajes else [],
            "activos": sum(1 for p in pts if p["color"] != "cancel")}


def vista_practica():
    """V79: ruta de práctica para capacitar a choferes y auxiliares. Todo es ficticio y no se guarda nada."""
    hoy = date.today()
    items = [{"order_line_id": 1, "codigo": "PT-DEMO-1", "descripcion": "FRIJOL CANARIO * 500 G - MARCA DEMO", "cantidad": 120,
              "lotes": [{"lote": "L-DEMO-01", "fp": hoy - timedelta(days=20), "fv": hoy + timedelta(days=340), "cantidad": 120}]},
             {"order_line_id": 2, "codigo": "PT-DEMO-2", "descripcion": "LENTEJA BEBE * 1 KG - MARCA DEMO", "cantidad": 60,
              "lotes": [{"lote": "L-DEMO-07", "fp": hoy - timedelta(days=12), "fv": hoy + timedelta(days=350), "cantidad": 60}]}]
    items2 = [{"order_line_id": 3, "codigo": "PT-DEMO-3", "descripcion": "ARVEJA VERDE PARTIDA * 500 G - MARCA DEMO",
               "cantidad": 80, "lotes": [{"lote": "L-DEMO-11", "fp": hoy - timedelta(days=5), "fv": hoy + timedelta(days=360),
                                          "cantidad": 80}]}]
    guias = [{"oid": 1, "numero": "PRACTICA-01", "guia": "T999-0001", "cliente": "CLIENTE DE PRÁCTICA UNO", "items": items, "hecho": None},
             {"oid": 2, "numero": "PRACTICA-02", "guia": "T999-0002", "cliente": "CLIENTE DE PRÁCTICA DOS", "items": items2, "hecho": None}]
    paradas = [{"id": 1, "orden": 1, "cliente": "CLIENTE DE PRÁCTICA UNO", "ov": "PRACTICA-01", "guia": "T999-0001", "direccion": "AV. EJEMPLO 123 · DISTRITO DEMO",
                "cita": "08:00-12:00", "kg": 120, "estado": "EN_CAMINO", "stop": None, "llegada": "", "atencion": "",
                "entrega": "", "salida": "", "correos": [], "impedimentos": [], "siguiente": "llegada", "descarga_fin": "", "guias_firmadas": []},
               {"id": 2, "orden": 2, "cliente": "CLIENTE DE PRÁCTICA DOS", "ov": "PRACTICA-02", "guia": "T999-0002", "direccion": "JR. MUESTRA 456 · DISTRITO DEMO",
                "cita": "", "kg": 40, "estado": "EN_CAMINO", "stop": None, "llegada": "", "atencion": "", "entrega": "",
                "salida": "", "correos": [], "impedimentos": [], "siguiente": "llegada", "descarga_fin": "", "guias_firmadas": []}]
    return {"r": None, "id": 0, "fecha": hoy, "estado": "CONFIRMADA", "paso": "CARGA", "validadas": 0, "placa": "DEMO-000",
            "chofer": "Chofer de práctica", "auxiliares": [], "peso": 160, "cap": 1000, "excede": False, "pct": 16,
            "guias": guias, "paradas": paradas, "actual": 1, "gastos": [], "es_chofer": True, "practica": True}
