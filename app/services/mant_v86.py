"""V86 (30-nov-2026): Jefatura de Mantenimiento y técnicos.

1. **Zonas por tipo.**
   - Área común (oficinas, servicios higiénicos…): es lo único que se asigna al personal de limpieza. El jefe cambia el
     nombre y agrega áreas nuevas.
   - Planta: líneas, contenedores, almacenes.
   - Rack: las zonas A y B del almacén de PT, según el Jefe de Mantenimiento.
2. **Equipos por zona.** En cada zona o punto con bitácora se registra lo que contiene (compresores, tablero o máquina de
   luz, máquinas…), para mapear la planta por zona.
3. **Monitoreo de los técnicos.** El técnico solo ejecuta los trabajos que le asigna su jefe. El jefe ve por técnico lo
   asignado, lo que está en proceso, lo terminado y lo atrasado.
4. **Reporte diario del técnico** (formato «REPORTE DIARIO DE MANTENIMIENTO»: fecha, hora de inicio y de culminación,
   duración, línea, equipo, preventivo o correctivo, descripción de la labor y detalle general).
   - El sistema lo arma con los trabajos del día.
   - El técnico lo revisa, completa y valida; al validarlo le llega al jefe, que también lo descarga en PDF.
   - Si el técnico no lo valida, al día siguiente el sistema lo envía igual al jefe, marcado «sin validar».
"""
from datetime import date, datetime, timedelta

from sqlalchemy import select

from ..db import db
from ..models import MaintenanceDailyReport, SanitationZone, Worker, WorkOrder, ZoneEquipment, now
from . import alerts
from .core import BusinessError, audit, has_perm

TIPOS_ZONA = {"AREA_COMUN": "Área común (limpieza)", "PLANTA": "Planta", "RACK": "Racks"}
TIPOS_EQUIPO = {"COMPRESOR": "Compresor", "ELECTRICO": "Tablero / máquina de luz", "MAQUINA": "Máquina de producción",
                "RACK": "Rack", "EXTINTOR": "Extintor", "AIRE": "Aire acondicionado / ventilación", "OTRO": "Otro"}
ESTADOS_REPORTE = {"BORRADOR": "Por validar", "VALIDADO": "Validado por el técnico",
                   "SIN_VALIDAR": "Enviado sin validar", "REVISADO": "Revisado por el jefe"}


def _jefe(user):
    if not has_perm(user, "mantenimiento.gestionar"):
        raise BusinessError("Esto lo hace el Jefe de Mantenimiento.")


# ------------------------------------------------------------------ zonas
def zonas(tipo=None, activas=True):
    q = select(SanitationZone)
    if activas:
        q = q.where(SanitationZone.activo.is_(True))
    if tipo:
        q = q.where(SanitationZone.tipo_zona == tipo)
    return list(db().execute(q.order_by(SanitationZone.tipo_zona, SanitationZone.grupo, SanitationZone.nombre)).scalars())


def fijar_tipo(user, z, tipo):
    if not (has_perm(user, "mantenimiento.gestionar") or has_perm(user, "limpieza.gestionar")):
        raise BusinessError("El tipo de zona lo define el Jefe de Mantenimiento.")
    if tipo not in TIPOS_ZONA:
        raise BusinessError("Tipo de zona inválido.")
    ant, z.tipo_zona = z.tipo_zona, tipo
    audit(user, "ZONA_TIPO", "SanitationZone", z.id, {"antes": ant, "ahora": tipo})
    return z


# ------------------------------------------------------------------ equipos por zona
def equipos(zone_id=None):
    q = select(ZoneEquipment).where(ZoneEquipment.activo.is_(True))
    if zone_id:
        q = q.where(ZoneEquipment.zone_id == zone_id)
    return list(db().execute(q.order_by(ZoneEquipment.zone_id, ZoneEquipment.tipo, ZoneEquipment.nombre)).scalars())


def equipos_por_zona():
    out = {}
    for e in equipos():
        out.setdefault(e.zone_id, []).append(e)
    return out


def guardar_equipo(user, zone, datos, eq=None):
    if not (has_perm(user, "mantenimiento.gestionar") or has_perm(user, "saneamiento.registrar")):
        raise BusinessError("Los equipos de cada zona los registra Mantenimiento.")
    if zone is None:
        raise BusinessError("Elija la zona.")
    nombre = (datos.get("nombre") or "").strip()
    if not nombre:
        raise BusinessError("Indique qué hay en la zona (por ejemplo: Compresor 1).")
    tipo = (datos.get("tipo") or "OTRO").upper()
    if tipo not in TIPOS_EQUIPO:
        tipo = "OTRO"
    nuevo = eq is None
    if nuevo:
        eq = ZoneEquipment(zone_id=zone.id, nombre=nombre, user_id=user.id)
        db().add(eq)
    eq.zone_id, eq.nombre, eq.tipo = zone.id, nombre[:120], tipo
    eq.codigo = (datos.get("codigo") or "").strip()[:40]
    eq.marca = (datos.get("marca") or "").strip()[:80]
    eq.nota = (datos.get("nota") or "").strip()
    db().flush()
    audit(user, "EQUIPO_ZONA_" + ("NUEVO" if nuevo else "EDITADO"), "ZoneEquipment", eq.id,
          {"zona": zone.nombre, "nombre": nombre, "tipo": tipo})
    return eq


def quitar_equipo(user, eq):
    if not (has_perm(user, "mantenimiento.gestionar") or has_perm(user, "saneamiento.registrar")):
        raise BusinessError("Los equipos de cada zona los registra Mantenimiento.")
    eq.activo = False
    audit(user, "EQUIPO_ZONA_RETIRADO", "ZoneEquipment", eq.id, {"nombre": eq.nombre})


# ------------------------------------------------------------------ monitoreo de técnicos
def monitoreo(fecha=None):
    """[{worker, asignados, en_proceso, terminados, atrasados, trabajos, reporte}] del día por técnico."""
    from .mant_trabajos import technicians
    fecha = fecha or date.today()
    out = []
    for w in technicians():
        del_dia = list(db().execute(select(WorkOrder).where(WorkOrder.asignado_worker_id == w.id,
                                                            WorkOrder.fecha_programada == fecha,
                                                            WorkOrder.estado != "CANCELADA")).scalars())
        atrasados = list(db().execute(select(WorkOrder).where(WorkOrder.asignado_worker_id == w.id,
                                                              WorkOrder.fecha_programada < fecha,
                                                              WorkOrder.estado.in_(("PROGRAMADA", "ASIGNADA", "EN_PROCESO"))))
                         .scalars())
        rep = db().execute(select(MaintenanceDailyReport).where(MaintenanceDailyReport.worker_id == w.id,
                                                                MaintenanceDailyReport.fecha == fecha)).scalars().first()
        out.append({"worker": w, "asignados": len(del_dia),
                    "en_proceso": sum(1 for x in del_dia if x.estado == "EN_PROCESO"),
                    "terminados": sum(1 for x in del_dia if x.estado == "TERMINADA"),
                    "atrasados": atrasados, "trabajos": del_dia, "reporte": rep})
    return out


# ------------------------------------------------------------------ reporte diario
def _worker_de(user):
    return db().execute(select(Worker).where(Worker.user_id == user.id)).scalars().first()


def _hm(ts):
    return ts.strftime("%H:%M") if ts else ""


def _min(a, b):
    try:
        ha, hb = datetime.strptime(a, "%H:%M"), datetime.strptime(b, "%H:%M")
    except (TypeError, ValueError):
        return None
    d = int((hb - ha).total_seconds() // 60)
    return d if d >= 0 else d + 24 * 60


def _fila_de(wo):
    from .mant_trabajos import lugar
    ini, fin = _hm(wo.inicio_ts), _hm(wo.fin_ts)
    linea = wo.maquina and lugar(wo) or (wo.zone.nombre if wo.zone else "")
    desc = wo.titulo + (f". {wo.observacion}" if wo.observacion else "")
    if wo.estado != "TERMINADA":
        desc += f" (estado: {wo.estado.replace('_', ' ').lower()})"
    return {"work_order_id": wo.id, "hora_inicio": ini, "hora_fin": fin, "duracion_min": _min(ini, fin),
            "linea": linea, "equipo": wo.descripcion[:80] if wo.descripcion else "", "tipo": wo.tipo, "descripcion": desc}


def trabajos_del_dia(worker, fecha):
    """Trabajos del técnico que se programaron, iniciaron o terminaron ese día."""
    ini = datetime.combine(fecha, datetime.min.time())
    fin = ini + timedelta(days=1)
    q = select(WorkOrder).where(WorkOrder.asignado_worker_id == worker.id, WorkOrder.estado != "CANCELADA")
    filas = [w for w in db().execute(q).scalars()
             if w.fecha_programada == fecha or (w.inicio_ts and ini <= w.inicio_ts < fin) or (w.fin_ts and ini <= w.fin_ts < fin)]
    return sorted(filas, key=lambda w: (w.inicio_ts or datetime.max, w.id))


def generar(user, worker, fecha):
    """Arma (o actualiza) el reporte del día con los trabajos asignados. Las filas que el técnico agregó a mano se
    mantienen; las de los trabajos se actualizan mientras el reporte no esté validado."""
    if worker is None:
        raise BusinessError("Su usuario no está vinculado a un técnico de Mantenimiento.")
    yo = _worker_de(user) if user is not None else None
    if user is not None and not (has_perm(user, "mantenimiento.gestionar") or (yo is not None and yo.id == worker.id)):
        raise BusinessError("Cada técnico genera su propio reporte.")
    r = db().execute(select(MaintenanceDailyReport).where(MaintenanceDailyReport.worker_id == worker.id,
                                                          MaintenanceDailyReport.fecha == fecha)).scalars().first()
    if r is None:
        r = MaintenanceDailyReport(worker_id=worker.id, fecha=fecha, user_id=user.id if user else None, filas=[],
                                   estado="BORRADOR", detalle_general="")
        db().add(r)
    if r.estado != "BORRADOR":
        return r
    previas = {f.get("work_order_id"): f for f in (r.filas or []) if f.get("work_order_id")}
    manuales = [f for f in (r.filas or []) if not f.get("work_order_id")]
    filas = []
    for wo in trabajos_del_dia(worker, fecha):
        nueva = _fila_de(wo)
        p = previas.get(wo.id)
        if p and p.get("editada"):
            nueva = p
        filas.append(nueva)
    r.filas = filas + manuales
    db().flush()
    return r


def mio(user, fecha=None):
    w = _worker_de(user)
    return generar(user, w, fecha or date.today()) if w is not None else None


def _puede_editar(user, r):
    yo = _worker_de(user)
    if not ((yo is not None and yo.id == r.worker_id) or has_perm(user, "mantenimiento.gestionar")):
        raise BusinessError("El reporte lo completa el técnico.")
    if r.estado != "BORRADOR":
        raise BusinessError("El reporte ya fue validado.")


def guardar(user, r, form):
    """Guarda lo que el técnico corrige: filas (hora inicio/fin, línea, equipo, tipo, descripción) y el detalle general."""
    _puede_editar(user, r)
    filas = []
    g = form.getlist if hasattr(form, "getlist") else (lambda k: form.get(k) or [])
    for i, (wo, hi, hf, li, eq, ti, de) in enumerate(zip(g("wo"), g("hora_inicio"), g("hora_fin"), g("linea"), g("equipo"),
                                                         g("tipo"), g("descripcion"))):
        if not any((hi, hf, li, eq, de)):
            continue
        ti = (ti or "CORRECTIVO").upper()
        if ti not in ("PREVENTIVO", "CORRECTIVO"):
            ti = "CORRECTIVO"
        filas.append({"work_order_id": int(wo) if str(wo or "").isdigit() else None, "hora_inicio": (hi or "")[:5],
                      "hora_fin": (hf or "")[:5], "duracion_min": _min(hi, hf), "linea": (li or "").strip()[:120],
                      "equipo": (eq or "").strip()[:120], "tipo": ti, "descripcion": (de or "").strip(), "editada": True})
    r.filas = filas
    r.detalle_general = (form.get("detalle_general") or "").strip()
    audit(user, "REPORTE_MANT_GUARDADO", "MaintenanceDailyReport", r.id, {"filas": len(filas)})
    return r


def validar(user, r):
    _puede_editar(user, r)
    if not r.filas and not (r.detalle_general or "").strip():
        raise BusinessError("El reporte está vacío: agregue la labor realizada o el detalle general.")
    falta = [i + 1 for i, f in enumerate(r.filas) if not (f.get("hora_inicio") and f.get("hora_fin") and f.get("descripcion"))]
    if falta:
        raise BusinessError("Complete la hora de inicio, la de culminación y la descripción en la(s) fila(s) "
                            + ", ".join(map(str, falta)) + ".")
    r.estado, r.validado_ts = "VALIDADO", now()
    _avisar_jefe(r, validado=True, creado_por=user)
    audit(user, "REPORTE_MANT_VALIDADO", "MaintenanceDailyReport", r.id, {"fecha": str(r.fecha)})
    return r


def _avisar_jefe(r, validado, creado_por=None):
    estado = "validado" if validado else "SIN VALIDAR por el técnico"
    alerts.emit("REPORTE_MANTENIMIENTO_DIARIO", f"Reporte diario de mantenimiento · {r.worker.nombre} · {r.fecha:%d/%m/%Y}",
                f"Reporte {estado}: {len(r.filas or [])} labor(es), {duracion_total(r)} min.",
                "MaintenanceDailyReport", r.id, dedup_key=f"REP_MANT:{r.id}", creado_por=creado_por)


def revisar(user, r, observacion=""):
    _jefe(user)
    if r.estado == "BORRADOR":
        raise BusinessError("El técnico aún no valida el reporte.")
    r.estado, r.revisado_ts, r.revisado_por = "REVISADO", now(), user.nombre
    r.observacion_jefe = (observacion or "").strip()
    audit(user, "REPORTE_MANT_REVISADO", "MaintenanceDailyReport", r.id, {})
    return r


def duracion_total(r):
    return sum(f.get("duracion_min") or 0 for f in (r.filas or []))


def listar(desde, hasta, worker_id=None):
    q = select(MaintenanceDailyReport).where(MaintenanceDailyReport.fecha >= desde, MaintenanceDailyReport.fecha <= hasta)
    if worker_id:
        q = q.where(MaintenanceDailyReport.worker_id == worker_id)
    return list(db().execute(q.order_by(MaintenanceDailyReport.fecha.desc(), MaintenanceDailyReport.worker_id)).scalars())


def puede_ver(user, r):
    yo = _worker_de(user)
    return has_perm(user, "mantenimiento.gestionar") or has_perm(user, "mantenimiento.ver") or (yo is not None and yo.id == r.worker_id)


def pdf(r):
    from .pdfreport import table_pdf
    filas = [[f"{r.fecha:%d/%m/%Y}", f.get("hora_inicio", ""), f.get("hora_fin", ""),
              f"{f['duracion_min']} min" if f.get("duracion_min") is not None else "", f.get("linea", ""), f.get("equipo", ""),
              "X" if f.get("tipo") == "PREVENTIVO" else "", "X" if f.get("tipo") == "CORRECTIVO" else "",
              f.get("descripcion", "")] for f in r.filas or []]
    notas = [f"Técnico: {r.worker.nombre} · Estado: {ESTADOS_REPORTE.get(r.estado, r.estado)}"
             + (f" el {r.validado_ts:%d/%m/%Y %H:%M}" if r.validado_ts else "")
             + (f" · Revisado por {r.revisado_por}" if r.revisado_por else ""),
             f"Duración total: {duracion_total(r)} min"]
    if r.detalle_general:
        notas.append("Detalle general: " + r.detalle_general)
    if r.observacion_jefe:
        notas.append("Observación del jefe: " + r.observacion_jefe)
    return table_pdf("REPORTE DIARIO DE MANTENIMIENTO",
                     ["Fecha", "Hora inicio", "Hora culminación", "Duración", "Línea", "Equipo", "Preventivo", "Correctivo",
                      "Descripción de la labor"], filas, notas)


def cierre_diario(hoy=None):
    """Tarea programada: arma el reporte de ayer de cada técnico con trabajos y, si no lo validó, lo envía igual al
    jefe marcado «sin validar»."""
    from .mant_trabajos import technicians
    ayer = (hoy or date.today()) - timedelta(days=1)
    n = 0
    for w in technicians():
        if not trabajos_del_dia(w, ayer):
            continue
        r = generar(None, w, ayer)
        if r.estado == "BORRADOR":
            r.estado = "SIN_VALIDAR"
            _avisar_jefe(r, validado=False)
            n += 1
    return n
