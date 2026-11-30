"""V86 (30-nov-2026): planificación de fumigaciones para Seguridad.

Calidad registra cuándo viene la empresa fumigadora (fecha, hora prevista, tipo: producto, unidades, planta o almacén,
lugar y empresa). Al programar una solicitud de fumigación de producto, la visita se crea sola. Seguridad la ve en su
panel del día y registra a qué hora ingresa el equipo (personas y placa) y a qué hora sale. Así queda la trazabilidad
de quién ingresó a la planta y cuánto tiempo estuvo."""
from datetime import date, datetime, timedelta

from sqlalchemy import select

from ..db import db
from ..models import FumigationVisit, now
from . import alerts
from .core import BusinessError, audit, has_perm

TIPOS = {"PRODUCTO": "Producto (lotes)", "UNIDADES": "Unidades de transporte", "PLANTA": "Planta (áreas)",
         "ALMACEN": "Almacén"}


def _hora(v):
    t = (v or "").strip()
    if not t:
        return ""
    try:
        return datetime.strptime(t, "%H:%M").strftime("%H:%M")
    except ValueError:
        raise BusinessError("Hora no válida (use HH:MM).")


def planificar(user, fecha, hora="", tipo="PRODUCTO", lugar="", empresa="", observacion="", request_id=None):
    if not (has_perm(user, "fumigacion.aprobar") or has_perm(user, "calidad.registrar")):
        raise BusinessError("La fumigación la planifica Calidad.")
    if not isinstance(fecha, date):
        raise BusinessError("Indique la fecha de la fumigación.")
    tipo = (tipo or "PRODUCTO").upper()
    if tipo not in TIPOS:
        raise BusinessError("Elija qué se fumiga.")
    if not (lugar or "").strip():
        raise BusinessError("Indique el lugar de la fumigación.")
    v = FumigationVisit(fecha=fecha, hora_prevista=_hora(hora), tipo=tipo, lugar=lugar.strip()[:120],
                        empresa=(empresa or "").strip()[:120], observacion=(observacion or "").strip(),
                        request_id=request_id, user_id=user.id if user else None)
    db().add(v)
    db().flush()
    alerts.emit("FUMIGACION_PROGRAMADA_SEGURIDAD", f"Fumigación programada el {fecha:%d/%m}"
                + (f" a las {v.hora_prevista}" if v.hora_prevista else "") + f": {TIPOS[tipo].lower()}",
                f"Lugar: {v.lugar}." + (f" Empresa: {v.empresa}." if v.empresa else "")
                + " Registre en Seguridad la hora de ingreso y de salida del equipo de fumigación.",
                "FumigationVisit", v.id, dedup_key=f"FUMI_VIS:{v.id}", creado_por=user)
    audit(user, "FUMIGACION_PLANIFICADA", "FumigationVisit", v.id, {"fecha": fecha.isoformat(), "tipo": tipo, "lugar": v.lugar})
    return v


def registrar_ingreso(user, v, hora=None, personas="", placa="", observacion=""):
    if not has_perm(user, "distribucion.seguridad"):
        raise BusinessError("El ingreso lo registra Seguridad.")
    if v.estado == "ANULADA":
        raise BusinessError("La fumigación fue anulada.")
    if v.ingreso:
        raise BusinessError("El ingreso ya fue registrado.")
    ts = hora or now()
    v.ingreso = {"ts": ts.isoformat(timespec="minutes"), "user": user.nombre, "personas": (personas or "").strip()[:200],
                 "placa": (placa or "").strip().upper()[:15], "observacion": (observacion or "").strip()[:300]}
    v.estado = "EN_PLANTA"
    alerts.close_by_system(f"FUMI_VIS:{v.id}", f"Ingreso registrado por {user.nombre}")
    audit(user, "FUMIGACION_INGRESO_SEGURIDAD", "FumigationVisit", v.id, v.ingreso)


def registrar_salida(user, v, hora=None, observacion=""):
    if not has_perm(user, "distribucion.seguridad"):
        raise BusinessError("La salida la registra Seguridad.")
    if not v.ingreso:
        raise BusinessError("Primero registre el ingreso.")
    if v.salida:
        raise BusinessError("La salida ya fue registrada.")
    ts = hora or now()
    v.salida = {"ts": ts.isoformat(timespec="minutes"), "user": user.nombre, "observacion": (observacion or "").strip()[:300]}
    v.estado = "TERMINADA"
    audit(user, "FUMIGACION_SALIDA_SEGURIDAD", "FumigationVisit", v.id, v.salida)


def anular(user, v, motivo):
    if not (has_perm(user, "fumigacion.aprobar") or has_perm(user, "calidad.registrar")):
        raise BusinessError("La anula Calidad.")
    if not (motivo or "").strip():
        raise BusinessError("Indique el motivo.")
    if v.ingreso:
        raise BusinessError("El equipo ya ingresó: no se puede anular.")
    v.estado = "ANULADA"
    v.observacion = (v.observacion + "\n" if v.observacion else "") + f"Anulada: {motivo.strip()}"
    alerts.close_by_system(f"FUMI_VIS:{v.id}", "Anulada por Calidad")
    audit(user, "FUMIGACION_ANULADA", "FumigationVisit", v.id, {"motivo": motivo})


def del_dia(hoy=None, dias=1):
    """Las de hoy y las próximas (por defecto mañana), y las que siguen en planta."""
    hoy = hoy or date.today()
    q = select(FumigationVisit).where(FumigationVisit.estado != "ANULADA",
                                      ((FumigationVisit.fecha >= hoy) & (FumigationVisit.fecha <= hoy + timedelta(days=dias)))
                                      | (FumigationVisit.estado == "EN_PLANTA")).order_by(FumigationVisit.fecha,
                                                                                            FumigationVisit.hora_prevista)
    return list(db().execute(q).scalars())


def listar(desde=None):
    desde = desde or date.today() - timedelta(days=30)
    return list(db().execute(select(FumigationVisit).where(FumigationVisit.fecha >= desde)
                             .order_by(FumigationVisit.fecha.desc(), FumigationVisit.id.desc())).scalars())
