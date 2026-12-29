"""V27 (11-nov-2026): desempeño por persona para Gestión Humana (y los jefes): lo que hizo cada persona en el periodo
(picking, movimientos, tareas completadas, picking a tiempo) junto con su disponibilidad (vacaciones, descansos médicos y
faltas). Solo consulta; usa los mismos registros que el desempeño del equipo."""
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select

from ..db import db
from ..models import Absence, PickingTask, User
from .seguimiento import team_performance

TIPOS_AUSENCIA = {"VACACIONES": "Vacaciones", "DESCANSO_MEDICO": "Descanso médico", "FALTA_JUSTIFICADA": "Falta justificada",
                  "FALTA_INJUSTIFICADA": "Falta injustificada"}


def _dias(a, desde, hasta):
    ini, fin = max(a.desde, desde), min(a.hasta, hasta)
    return max(0, (fin - ini).days + 1)


def actividad_calidad(desde, hasta):
    """V416: «Piero es Calidad: debe medirse su desempeño en base a sus actividades, no a las de almacén»: por persona,
    registros de calidad por formato, controles de proceso en los partes y lotes liberados (pasados a «Disponible»)."""
    from datetime import datetime, time
    from ..models import AuditLog, QualityRecord
    from .quality import FORMATOS
    ini, fin = datetime.combine(desde, time.min), datetime.combine(hasta, time.max)
    out = defaultdict(lambda: {"registros": defaultdict(int), "controles": 0, "liberados": 0})
    for uid, formato in db().execute(select(QualityRecord.user_id, QualityRecord.formato).where(
            QualityRecord.fecha >= desde, QualityRecord.fecha <= hasta, QualityRecord.user_id.is_not(None))).all():
        from ..catalogs import CHECKLIST_CALIDAD, HIGIENE_PERSONAL
        nombre = ((FORMATOS.get(formato) or CHECKLIST_CALIDAD.get(formato) or (None, ""))[1]
                  or (HIGIENE_PERSONAL[1] if formato == "HIGIENE_PERSONAL" else "")
                  or formato.replace("_", " ").capitalize())
        out[uid]["registros"][nombre] += 1
    for a in db().execute(select(AuditLog.user_id, AuditLog.accion, AuditLog.detalle).where(  # solo 3 columnas: rápido
            AuditLog.accion.in_(("CALIDAD_CONTROL_PROCESO", "LOTE_ESTADO", "LOTE_ESTADO_PARCIAL")),
            AuditLog.ts >= ini, AuditLog.ts <= fin, AuditLog.user_id.is_not(None))).all():
        if a.accion == "CALIDAD_CONTROL_PROCESO":
            out[a.user_id]["controles"] += 1
        elif (a.detalle or {}).get("a") == "DISPONIBLE":
            out[a.user_id]["liberados"] += 1
    return out


def actividad_comercial(desde, hasta):
    """V417: «para Comercial mide las OV registradas y facturadas»: por vendedor responsable de la OV (el de SAP; si la
    OV no tiene vendedor, quien la registró), las OV emitidas en el periodo (sin anuladas) y cuántas de ellas ya tienen
    factura (una guía de SAP de la OV con factura)."""
    from ..models import SalesOrder, SapMovement
    ovs = list(db().execute(select(SalesOrder.id, SalesOrder.numero, SalesOrder.sap_docnum, SalesOrder.vendedor_id,
                                   SalesOrder.creado_por, SalesOrder.estado).where(
        SalesOrder.fecha_emision >= desde, SalesOrder.fecha_emision <= hasta)).all())
    ovs = [x for x in ovs if x.estado not in ("ANULADA", "CANCELADA")]
    nums = {n for x in ovs for n in (x.numero, x.sap_docnum) if n}
    facturadas = {ov for (ov,) in db().execute(select(SapMovement.ov_numero).where(
        SapMovement.tipo == "GUIA", SapMovement.factura.is_not(None), SapMovement.factura != "",
        SapMovement.ov_numero.in_(list(nums) or [""]))).all()}
    out = defaultdict(lambda: {"registradas": 0, "facturadas": 0})
    for x in ovs:
        uid = x.vendedor_id or x.creado_por
        if not uid:
            continue
        out[uid]["registradas"] += 1
        if x.numero in facturadas or (x.sap_docnum and x.sap_docnum in facturadas):
            out[uid]["facturadas"] += 1
    return out


def por_persona(desde=None, hasta=None, area=""):
    hasta = hasta or date.today()
    desde = desde or hasta - timedelta(days=29)
    equipo = {f["user"].id: f for f in team_performance(desde, hasta)["filas"]}
    aus = defaultdict(lambda: defaultdict(int))
    for a in db().execute(select(Absence).where(Absence.persona_tipo == "USER", Absence.anulada.is_(False),
                                                Absence.desde <= hasta, Absence.hasta >= desde)).scalars():
        aus[a.persona_id][a.tipo] += _dias(a, desde, hasta)
    # picking terminado a tiempo: tareas LISTO cuyo cierre fue a más tardar en su fecha programada
    a_tiempo = defaultdict(lambda: [0, 0])
    for t in db().execute(select(PickingTask).where(PickingTask.fecha >= desde, PickingTask.fecha <= hasta,
                                                    PickingTask.estado == "LISTO")).scalars():
        fin = getattr(t, "fin_ts", None)
        for uid in t.asignados or []:
            a_tiempo[uid][1] += 1
            if fin is None or fin.date() <= t.fecha:
                a_tiempo[uid][0] += 1
    cal = actividad_calidad(desde, hasta)
    com = actividad_comercial(desde, hasta)
    users = list(db().execute(select(User).where(User.activo.is_(True)).order_by(User.nombre)).scalars())
    filas = []
    for u in users:
        if u.username.startswith("sim."):
            continue
        ar = u.role.area if u.role else ""
        if area and ar != area:
            continue
        e = equipo.get(u.id, {})
        at = a_tiempo.get(u.id, [0, 0])
        ausencias = dict(aus.get(u.id, {}))
        c = cal.get(u.id)
        es_calidad = ar == "Calidad"
        calidad = None
        if es_calidad:
            c = c or {"registros": {}, "controles": 0, "liberados": 0}
            calidad = {"registros": dict(sorted(c["registros"].items(), key=lambda kv: -kv[1])),
                       "n_registros": sum(c["registros"].values()), "controles": c["controles"],
                       "liberados": c["liberados"]}
        comercial = None
        if ar == "Comercial":
            cm = com.get(u.id) or {"registradas": 0, "facturadas": 0}
            comercial = dict(cm, pct=round(100 * cm["facturadas"] / cm["registradas"]) if cm["registradas"] else None)
        actividad = (e.get("ov", 0) + e.get("movimientos", 0) + e.get("tareas", 0)
                     + ((calidad["n_registros"] + calidad["controles"] + calidad["liberados"]) if calidad else 0)
                     + (comercial["registradas"] if comercial else 0))
        if not actividad and not ausencias:
            continue
        filas.append({"user": u, "area": ar, "ov": e.get("ov", 0), "clientes": e.get("clientes", 0),
                      "unidades": e.get("unidades", 0), "kg": e.get("kg", 0), "movimientos": e.get("movimientos", 0),
                      "mov_prom_min": e.get("mov_prom_min"), "tareas": e.get("tareas", 0),
                      "picking_a_tiempo": round(100 * at[0] / at[1]) if at[1] else None, "picking_total": at[1],
                      "ausencias": ausencias, "faltas_injust": ausencias.get("FALTA_INJUSTIFICADA", 0),
                      "calidad": calidad, "comercial": comercial, "actividad": actividad})
    filas.sort(key=lambda f: (f["area"], -f["actividad"], f["user"].nombre))
    areas = sorted({(u.role.area if u.role else "") for u in users} - {""})
    # V420: «clasifícalo por área para que los encabezados sean personalizados por las actividades de cada área»
    grupos = []
    for f in filas:
        if not grupos or grupos[-1]["area"] != f["area"]:
            tipo = "calidad" if f["calidad"] is not None else "comercial" if f["comercial"] is not None else (
                "almacen" if f["area"] == "Almacén" else "otra")
            grupos.append({"area": f["area"] or "Sin área", "tipo": tipo, "filas": []})
        grupos[-1]["filas"].append(f)
    return {"desde": desde, "hasta": hasta, "filas": filas, "grupos": grupos, "areas": areas, "tipos": TIPOS_AUSENCIA}
