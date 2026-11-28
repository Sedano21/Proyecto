"""V79 (28-nov-2026): panel diario de Seguridad.

Pedido del usuario: Seguridad debe ver en un solo lugar, y validar con un botón:
1. Los checklists de inspección vehicular que suben los choferes, para hacer un segundo contraste ítem por ítem:
   si Seguridad ve algo distinto de lo que marcó el chofer, queda resaltado y se avisa a Distribución.
2. Las unidades programadas por Distribución para hoy: cantidad, estado de la mercadería, vehículo e incidente con
   foto.
3. Los traslados entre almacenes, con la misma validación.
4. Las llegadas de compras nacionales e importaciones, con la misma validación (reutiliza el control de llegadas).

Las validaciones de unidades y traslados se guardan en la misma tabla del control de llegadas (ArrivalCheck), con tipo
RUTA o TRASLADO, para tener un solo historial de Seguridad.
"""
from datetime import date, datetime, time, timedelta

from sqlalchemy import or_, select

from ..db import db
from ..models import ArrivalCheck, Route, Transfer, VehicleChecklist, now
from . import alerts
from . import security as ssvc
from . import vehicle_checklist as vc
from .core import BusinessError, audit, has_perm

TIPOS = {"RUTA": "Unidad programada", "TRASLADO": "Traslado", "COMPRA": "Compra nacional", "IMPORTACION": "Importación"}
ESTADOS_RUTA_HOY = ("PROPUESTA", "CONFIRMADA", "EN_RUTA")
ESTADOS_TRASLADO = ("AUTORIZADO", "EN_TRANSITO")


def puede_ver(user):
    return any(has_perm(user, p) for p in ("distribucion.seguridad", "seguridad.llegadas", "distribucion.checklist_validar"))


def checks_de(tipo, entidad_id):
    return list(db().execute(select(ArrivalCheck).where(ArrivalCheck.tipo == tipo, ArrivalCheck.entidad_id == int(entidad_id))
                             .order_by(ArrivalCheck.id)).scalars())


# ------------------------------------------------------------------ checklist: segundo contraste
def _nombres():
    return {c: (g, n, nn) for c, g, n, nn in vc.items()}


def contraste(c):
    """Ítems del checklist con lo que marcó el chofer y, si ya contrastó, lo que vio Seguridad."""
    nom = _nombres()
    seg = (c.items_seguridad or {}).get("items", {})
    orden = [k for k in nom if k in (c.items or {})] + [k for k in (c.items or {}) if k not in nom]
    return [{"codigo": k, "grupo": nom.get(k, ("", k, False))[0], "nombre": nom.get(k, ("", k, False))[1],
             "nn": nom.get(k, ("", k, False))[2], "chofer": (c.items or {}).get(k, ""), "seguridad": seg.get(k, ""),
             "difiere": bool(seg.get(k)) and seg.get(k) != (c.items or {}).get(k)} for k in orden]


def contrastar(user, c, valores, km_seguridad=None, nota=""):
    """Seguridad marca cada ítem por su cuenta (B / M / NA). Las diferencias con el chofer quedan registradas y avisadas;
    si hay diferencias o un punto no negociable en mal estado, el checklist queda OBSERVADO."""
    if not has_perm(user, "distribucion.checklist_validar"):
        raise BusinessError("El checklist lo valida Seguridad.")
    codigos = list((c.items or {}).keys())
    faltan = [k for k in codigos if valores.get(k) not in vc.VALORES]
    if faltan:
        nom = _nombres()
        raise BusinessError("Marque todos los ítems. Faltan: " + ", ".join(nom.get(k, ("", k))[1] for k in faltan[:6])
                            + ("…" if len(faltan) > 6 else ""))
    nom = _nombres()
    difs = [k for k in codigos if valores[k] != c.items.get(k)]
    nn_mal = [k for k in codigos if valores[k] == "M" and nom.get(k, ("", "", False))[2]]
    aprobar = not difs and not nn_mal
    txt = "; ".join(f"{nom.get(k, ('', k))[1]}: chofer {c.items.get(k) or '—'}, Seguridad {valores[k]}" for k in difs)
    nota_final = " ".join(x for x in [(nota or "").strip(), f"Diferencias con el chofer: {txt}." if difs else "",
                                     ("No negociables en mal estado: " + ", ".join(nom[k][1] for k in nn_mal) + ".")
                                     if nn_mal else ""] if x)
    vc.validate(user, c, aprobar, km_seguridad, nota_final)
    c.items_seguridad = {"items": {k: valores[k] for k in codigos}, "diferencias": difs, "user": user.nombre,
                         "ts": now().isoformat(timespec="minutes")}
    placa = c.vehicle.placa if c.vehicle else ""
    if difs or nn_mal:
        alerts.emit("CHECKLIST_CONTRASTE", f"Checklist de {placa}: Seguridad encontró diferencias con el chofer",
                    nota_final, "VehicleChecklist", c.id, dedup_key=f"CHKCONTRASTE:{c.id}", creado_por=user)
    audit(user, "SEGURIDAD_CONTRASTE", "VehicleChecklist", c.id, {"diferencias": difs, "nn": nn_mal})
    return c


# ------------------------------------------------------------------ unidades, traslados y llegadas
def _lineas_ruta(r):
    from .distribution import expected_lines
    return expected_lines(r)


def _lineas_traslado(t):
    return [{"order_line_id": t.id, "ov": "", "producto": t.lot.product_code if t.lot else "",
             "descripcion": (t.lot.product.descripcion if t.lot and t.lot.product else ""), "esperado": t.cantidad,
             "lote": t.lot.lote if t.lot else ""}]


def _lineas_llegada(tipo, doc):
    return [{"order_line_id": doc.id, "ov": "", "producto": doc.product_code, "descripcion": "",
             "esperado": doc.cantidad}]


def _doc(tipo, entidad_id):
    from ..models import ImportShipment, PurchaseRequest
    m = {"RUTA": Route, "TRASLADO": Transfer, "COMPRA": PurchaseRequest, "IMPORTACION": ImportShipment}.get(tipo)
    if m is None:
        raise BusinessError("Tipo de validación no válido.")
    d = db().get(m, int(entidad_id or 0))
    if d is None:
        raise BusinessError("Documento no encontrado.")
    return d


def lineas_de(tipo, d):
    if tipo == "RUTA":
        return _lineas_ruta(d)
    if tipo == "TRASLADO":
        return _lineas_traslado(d)
    return _lineas_llegada(tipo, d)


def validar(user, tipo, entidad_id, contados, estado_ok=True, estado_obs="", vehiculo_ok=True, vehiculo_obs="",
            placa="", chofer="", incidente="", fotos=None, hora=""):
    """Seguridad valida una unidad programada, un traslado o una llegada: cantidad (por producto), estado de la
    mercadería, vehículo y cualquier incidente con foto. Si algo no está conforme se avisa a quien corresponde.
    contados: {order_line_id: cantidad contada}."""
    perm = "seguridad.llegadas" if tipo in ("COMPRA", "IMPORTACION") else "distribucion.seguridad"
    if not has_perm(user, perm):
        raise BusinessError("Esta validación la registra Seguridad.")
    d = _doc(tipo, entidad_id)
    if tipo == "RUTA" and d.estado not in ("CONFIRMADA", "EN_RUTA"):
        raise BusinessError("La unidad se valida cuando Distribución confirma la ruta.")
    if tipo == "TRASLADO" and d.estado not in ESTADOS_TRASLADO:
        raise BusinessError("Solo se validan traslados autorizados o en tránsito.")
    fotos = [f for f in (fotos or []) if f]
    lineas, difs = [], []
    for e in lineas_de(tipo, d):
        q = contados.get(e["order_line_id"])
        if q is None:
            raise BusinessError(f"Registre la cantidad contada de {e['producto']}.")
        if q < 0:
            raise BusinessError("Cantidad inválida.")
        dif = round(q - (e["esperado"] or 0), 4)
        lineas.append({**e, "contado": q, "diferencia": dif})
        if abs(dif) > 1e-9:
            difs.append(f"{e['producto']}: esperado {e['esperado']:g}, contado {q:g}")
    placa = (placa or "").strip().upper()
    placa_prog = ""
    if tipo == "RUTA" and d.vehicle is not None:
        placa_prog = d.vehicle.placa
        if placa and placa.replace("-", "") != placa_prog.upper().replace("-", ""):
            vehiculo_ok = False
            vehiculo_obs = (f"Placa {placa} distinta de la programada {placa_prog}. " + (vehiculo_obs or "")).strip()
    if not estado_ok and not (estado_obs or "").strip():
        raise BusinessError("Indique qué observa en el estado de la mercadería.")
    if not vehiculo_ok and not (vehiculo_obs or "").strip():
        raise BusinessError("Indique qué observa en el vehículo.")
    incidente = (incidente or "").strip()
    conforme = not difs and estado_ok and vehiculo_ok and not incidente
    motivos = difs + ([f"Estado: {estado_obs.strip()}"] if not estado_ok else []) \
        + ([f"Vehículo: {vehiculo_obs.strip()}"] if not vehiculo_ok else []) + ([f"Incidente: {incidente}"] if incidente else [])
    motivo = "; ".join(motivos)
    if tipo in ("COMPRA", "IMPORTACION"):  # mismo control de llegadas de siempre, con los datos nuevos
        total = sum(x["contado"] for x in lineas)
        c = ssvc.register_arrival_check(user, tipo, d.id, total, conforme, motivo, fotos[0] if fotos else "", placa,
                                        chofer, hora)
    else:
        prod = lineas[0]["producto"] if len(lineas) == 1 else ""
        c = ArrivalCheck(tipo=tipo, entidad_id=d.id, product_code=prod,
                         cantidad_esperada=sum((x["esperado"] or 0) for x in lineas),
                         cantidad_ingresa=sum(x["contado"] for x in lineas), placa=placa or placa_prog,
                         chofer=(chofer or "").strip() or (d.driver.nombre if tipo == "RUTA" and d.driver else ""),
                         conforme=conforme, motivo=motivo, foto=fotos[0] if fotos else "",
                         hora=(hora or "").strip() or f"{now():%H:%M}", user_id=user.id)
        db().add(c)
        db().flush()
        if not conforme:
            ref = f"ruta #{d.id}" + (f" ({placa_prog})" if placa_prog else "") if tipo == "RUTA" else f"traslado #{d.id}"
            alerts.emit("SEGURIDAD_INCIDENTE", f"Seguridad: {ref} no conforme", motivo + (" Con foto." if fotos else ""),
                        "Route" if tipo == "RUTA" else "Transfer", d.id, creado_por=user)
    c.estado_ok, c.vehiculo_ok = bool(estado_ok), bool(vehiculo_ok)
    c.detalle = {"lineas": lineas, "estado_obs": (estado_obs or "").strip(), "vehiculo_obs": (vehiculo_obs or "").strip(),
                 "incidente": incidente, "fotos": fotos}
    if tipo == "RUTA" and d.estado == "CONFIRMADA":
        # deja también la validación de carga contra la guía, la que exige el despacho para salir
        from .distribution import register_security_check
        register_security_check(d, user, d.guia_numero or "", [
            {**x, "guia": x["esperado"], "cargado": x["contado"], "presentacion_ok": bool(estado_ok),
             "conforme": abs(x["diferencia"]) < 1e-9 and bool(estado_ok),
             "motivo": "" if abs(x["diferencia"]) < 1e-9 and estado_ok else (estado_obs or f"contado {x['contado']:g}")}
            for x in lineas])
    audit(user, "SEGURIDAD_VALIDACION_V79", tipo, d.id, {"conforme": conforme, "motivo": motivo, "fotos": fotos})
    return c


# ------------------------------------------------------------------ panel
def panel(hoy=None, dias_llegadas=3):
    hoy = hoy or date.today()
    ini, fin = datetime.combine(hoy, time.min), datetime.combine(hoy + timedelta(days=1), time.min)
    chk = list(db().execute(select(VehicleChecklist).where(VehicleChecklist.fecha == hoy)
                            .order_by(VehicleChecklist.estado != "REGISTRADO", VehicleChecklist.id.desc())).scalars())
    rutas = []
    for r in db().execute(select(Route).where(Route.fecha == hoy, Route.estado.in_(ESTADOS_RUTA_HOY))
                          .order_by(Route.id)).scalars():
        rutas.append({"r": r, "lineas": _lineas_ruta(r) if r.estado in ("CONFIRMADA", "EN_RUTA") else [],
                      "checks": checks_de("RUTA", r.id), "validable": r.estado in ("CONFIRMADA", "EN_RUTA")})
    tras = []
    q = select(Transfer).where(or_(Transfer.estado.in_(ESTADOS_TRASLADO),
                                   (Transfer.llegada_estimada >= ini) & (Transfer.llegada_estimada < fin),
                                   (Transfer.salida_ts >= ini) & (Transfer.salida_ts < fin),
                                   (Transfer.recibido_ts >= ini) & (Transfer.recibido_ts < fin))).order_by(Transfer.id.desc())
    for t in db().execute(q).scalars():
        tras.append({"t": t, "lineas": _lineas_traslado(t), "checks": checks_de("TRASLADO", t.id),
                     "validable": t.estado in ESTADOS_TRASLADO,
                     "origen": t.lot.warehouse_code if t.lot else ""})
    lleg = ssvc.arrivals(dias_llegadas, hoy)
    for a in lleg:
        a["lineas"] = [{"order_line_id": a["id"], "producto": a["product_code"], "descripcion": "", "esperado": a["cantidad"]}]
    pend = {"checklists": sum(1 for c in chk if c.estado == "REGISTRADO"),
            "rutas": sum(1 for x in rutas if x["validable"] and not x["checks"]),
            "traslados": sum(1 for x in tras if x["validable"] and not x["checks"]),
            "llegadas": sum(1 for a in lleg if not a["checks"] and a["fecha"] <= hoy)}
    return {"hoy": hoy, "checklists": chk, "rutas": rutas, "traslados": tras, "llegadas": lleg, "pendientes": pend,
            "contraste": contraste}
