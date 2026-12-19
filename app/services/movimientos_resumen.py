"""V263 (19-dic-2026): Movimientos punto a punto: filtro por etapa, resumen en tabla, productividad por persona e
incidencias.

«Agrega para poder filtrar Atendido, en proceso y culminado; también para visualizar resumen en tabla, y ver luego la
productividad de cada persona y registro de incidencias.»

Etapas (de los estados del movimiento):
- SIN_ATENDER: solicitado y nadie asignado aún.   - ATENDIDO: ya tiene a alguien asignado, aún no empieza.
- EN_PROCESO: empezó (foto del origen).           - CULMINADO: terminó (foto del destino).   - ANULADO.
Productividad (del período): por persona (asignado o del equipo), movimientos culminados, minutos, promedio por
movimiento, kg movidos, en proceso e incidencias.
Incidencias: quien ejecuta, quien solicitó o la supervisión registra lo que pasó (demora, carga dañada, derrame…), con
foto opcional; queda en el movimiento y avisa a Almacén y a quien solicitó."""
from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import select

from ..db import db
from ..models import MoveRequest, User, now
from . import alerts
from .core import BusinessError, audit, has_perm, param

ETAPAS = {"SIN_ATENDER": "Sin atender", "ATENDIDO": "Atendido", "EN_PROCESO": "En proceso", "CULMINADO": "Culminado",
          "ANULADO": "Anulado"}
CLASE = {"SIN_ATENDER": "ALTA", "ATENDIDO": "warn", "EN_PROCESO": "info", "CULMINADO": "ok", "ANULADO": "muted"}
TIPOS_INCIDENCIA = ["Demora", "Carga dañada", "Derrame", "Montacarga o equipo averiado",
                    "Punto de origen o destino bloqueado", "Falta personal o equipo", "Otro"]


def tipos_incidencia():
    return param("movimiento_incidencia_tipos", TIPOS_INCIDENCIA) or TIPOS_INCIDENCIA


def etapa(m):
    if m.estado == "ANULADA":
        return "ANULADO"
    if m.estado == "COMPLETADA":
        return "CULMINADO"
    if m.estado == "EN_CURSO":
        return "EN_PROCESO"
    return "ATENDIDO" if (m.asignado_a or (m.equipo or [])) else "SIN_ATENDER"


def minutos(m):
    if m.inicio_ts and m.fin_ts:
        return round(max((m.fin_ts - m.inicio_ts).total_seconds() / 60.0, 0), 1)
    return None


def incidencias(m):
    return [h for h in (m.historial or []) if h.get("tipo") == "INCIDENCIA"]


def filtrar(rows, etapa_sel=""):
    return [m for m in rows if not etapa_sel or etapa(m) == etapa_sel]


def del_periodo(user, desde, hasta):
    from .supply import _area
    q = select(MoveRequest).where(MoveRequest.ts >= datetime.combine(desde, datetime.min.time()),
                                  MoveRequest.ts <= datetime.combine(hasta, datetime.max.time())).order_by(MoveRequest.ts.desc())
    rows = list(db().execute(q).scalars())
    if has_perm(user, "movimiento.ejecutar") or has_perm(user, "movimiento.ver_todos"):
        return rows
    area = _area(user)
    return [m for m in rows if m.solicitado_por == user.id or m.area == area]


def _kg(m):
    try:
        return float((m.carga or {}).get("kg") or 0)
    except (TypeError, ValueError):
        return 0.0


def productividad(rows):
    nombres = {u.id: u.nombre for u in db().execute(select(User)).scalars()}
    acc = defaultdict(lambda: {"culminados": 0, "minutos": 0.0, "kg": 0.0, "en_proceso": 0, "atendidos": 0,
                               "incidencias": 0})
    for m in rows:
        gente = [m.asignado_a] + [int(x) for x in (m.equipo or []) if str(x).isdigit()]
        gente = [x for x in dict.fromkeys(gente) if x]
        e = etapa(m)
        for uid in gente:
            a = acc[uid]
            if e == "CULMINADO":
                a["culminados"] += 1
                a["minutos"] += minutos(m) or 0
                a["kg"] += _kg(m)
            elif e == "EN_PROCESO":
                a["en_proceso"] += 1
            elif e == "ATENDIDO":
                a["atendidos"] += 1
            a["incidencias"] += len(incidencias(m))
    out = [{"nombre": nombres.get(uid, str(uid)), **v,
            "promedio": round(v["minutos"] / v["culminados"], 1) if v["culminados"] else None,
            "minutos": round(v["minutos"], 1), "kg": round(v["kg"], 2)} for uid, v in acc.items()]
    out.sort(key=lambda x: (-x["culminados"], x["promedio"] or 1e9))
    return out


def lista_incidencias(rows):
    out = []
    for m in rows:
        for h in incidencias(m):
            out.append({"m": m, **h})
    out.sort(key=lambda x: x.get("ts", ""), reverse=True)
    return out


def registrar_incidencia(user, m, tipo, descripcion, foto=""):
    if not (has_perm(user, "movimiento.ejecutar") or has_perm(user, "movimiento.solicitar")
            or has_perm(user, "movimiento.ver_todos") or user.id in (m.asignado_a, m.solicitado_por)):
        raise BusinessError("Registran incidencias quien ejecuta, quien solicita o la supervisión del movimiento.")
    if tipo not in tipos_incidencia():
        raise BusinessError("Elija el tipo de incidencia.")
    desc = (descripcion or "").strip()
    if len(desc) < 3:
        raise BusinessError("Describa qué pasó.")
    m.historial = list(m.historial or []) + [{"tipo": "INCIDENCIA", "incidencia": tipo, "descripcion": desc[:500],
                                              "foto": foto or "", "user": user.nombre, "user_id": user.id,
                                              "ts": now().isoformat(timespec="seconds"), "etapa": etapa(m)}]
    alerts.emit("MOVIMIENTO_INCIDENCIA", f"Incidencia en el movimiento #{m.id}: {tipo}",
                f"{m.origen} → {m.destino}. {desc} (registró {user.nombre}).", "MoveRequest", m.id,
                extra_users=[x for x in (m.solicitado_por,) if x], creado_por=user,
                dedup_key=f"MOV_INC:{m.id}:{len(m.historial)}")
    audit(user, "MOVIMIENTO_INCIDENCIA", "MoveRequest", m.id, {"tipo": tipo, "descripcion": desc})
    return m


def periodo(desde=None, hasta=None):
    hasta = hasta or date.today()
    desde = desde or hasta - timedelta(days=6)
    return (desde, hasta) if desde <= hasta else (hasta, desde)


# ------------------------------------------------------------------ V264: la lista por día
ABIERTOS = ("SOLICITADA", "EN_CURSO")


def fecha_de(m):
    """El día al que pertenece el movimiento: el programado, o el día en que se pidió."""
    return (m.programado_para or m.ts).date()


def _alcance(user, rows):
    from .supply import _area
    if has_perm(user, "movimiento.ejecutar") or has_perm(user, "movimiento.ver_todos"):
        return rows
    area = _area(user)
    return [m for m in rows if m.solicitado_por == user.id or m.area == area]


def _orden(m):
    return (m.estado not in ABIERTOS, m.estado != "EN_CURSO", m.prioridad != "ALTA", m.programado_para or m.ts)


def del_dia(user, dia):
    """V264 (19-dic-2026): «que esté filtrado por fecha actual y si hay movimientos programados para la fecha; que no
    se acumule». Devuelve {dia, lista (los del día: pedidos ese día para ahora y programados para ese día), previos
    (si el día es hoy: los que quedaron sin terminar de días anteriores, para que no se pierdan), proximos (cuántos hay
    programados para después)}. No se borra nada: los demás días se ven cambiando la fecha."""
    ini = datetime.combine(dia, datetime.min.time())
    fin = datetime.combine(dia, datetime.max.time())
    from sqlalchemy import and_, or_
    q = select(MoveRequest).where(or_(
        and_(MoveRequest.programado_para.is_(None), MoveRequest.ts >= ini, MoveRequest.ts <= fin),
        and_(MoveRequest.programado_para >= ini, MoveRequest.programado_para <= fin),
        MoveRequest.estado.in_(ABIERTOS)))
    rows = _alcance(user, list(db().execute(q).scalars()))
    lista = sorted([m for m in rows if fecha_de(m) == dia], key=_orden)
    previos = sorted([m for m in rows if m.estado in ABIERTOS and fecha_de(m) < dia], key=_orden) \
        if dia == date.today() else []
    proximos = sum(1 for m in rows if m.estado in ABIERTOS and fecha_de(m) > dia)
    return {"dia": dia, "lista": lista, "previos": previos, "proximos": proximos}


DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]


def dia_texto(d):
    """«Hoy, viernes 19 de diciembre de 2026» (fácil de leer)."""
    hoy = date.today()
    pre = {hoy: "Hoy, ", hoy - timedelta(days=1): "Ayer, ", hoy + timedelta(days=1): "Mañana, "}.get(d, "")
    return f"{pre}{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]} de {d.year}"
