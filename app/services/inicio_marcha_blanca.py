"""V92 (01-dic-2026): limpieza de los registros de prueba antes del inicio de la marcha blanca.

Pedido del usuario: «puedes eliminar los tickets de mantenimiento y sistemas, también las observaciones de la marcha
blanca, también los movimientos punto a punto de montacarguista, porque a partir de hoy 1 de diciembre recién va a ir la
marcha blanca».

- Solo Sistemas (permiso «usuarios.administrar»). Se eligen las categorías y la fecha de corte (por defecto el 01/12/2026):
  se eliminan los registros creados ANTES de esa fecha; lo registrado desde ese día no se toca.
- Primero se muestra cuántos registros hay; para eliminar hay que escribir ELIMINAR.
- Antes de eliminar se genera un respaldo completo de la base (Sistemas → Respaldos) para poder recuperarlo.
- Las alertas y tareas que apuntaban a esos registros se cierran (no se borran: quedan en el historial con el motivo); las
  órdenes de trabajo creadas desde un ticket se conservan, sin el enlace al ticket. Todo queda en la auditoría.
"""
from datetime import date, datetime

from sqlalchemy import select

from ..db import db
from ..models import now
from .core import BusinessError, audit, has_perm

INICIO = date(2026, 12, 1)
CATEGORIAS = {
    "tickets": ("Tickets de mantenimiento y sistemas", "Ticket"),
    "observaciones": ("Observaciones de la marcha blanca (botón «Reportar observación»)", "Observation"),
    "movimientos": ("Movimientos punto a punto del montacarguista", "MoveRequest"),
}


def _modelo(cat):
    from .. import models
    return getattr(models, CATEGORIAS[cat][1])


def _filas(cat, corte):
    m = _modelo(cat)
    return list(db().execute(select(m).where(m.ts < datetime.combine(corte, datetime.min.time()))).scalars())


def resumen(corte=None):
    corte = corte or INICIO
    out = []
    for cat, (texto, _) in CATEGORIAS.items():
        filas = _filas(cat, corte)
        extra = ""
        if cat == "tickets":
            extra = ", ".join(f"{d}: {sum(1 for t in filas if t.destino == d)}" for d in ("MANTENIMIENTO", "SISTEMAS"))
        out.append({"clave": cat, "texto": texto, "n": len(filas), "detalle": extra})
    return out


def limpiar(user, categorias, corte=None, confirmacion=""):
    """Respalda la base y elimina los registros de las categorías creados antes del corte. Devuelve {categoria: n}."""
    from ..models import Alert, WorkOrder
    from . import respaldo
    from .alerts import CERRADOS
    if not has_perm(user, "usuarios.administrar"):
        raise BusinessError("La limpieza de registros de prueba la hace Sistemas.")
    categorias = [c for c in categorias if c in CATEGORIAS]
    if not categorias:
        raise BusinessError("Elija qué registros eliminar.")
    if (confirmacion or "").strip().upper() != "ELIMINAR":
        raise BusinessError("Para eliminar, escriba ELIMINAR en el recuadro de confirmación.")
    corte = corte or INICIO
    if corte > date.today():
        raise BusinessError("La fecha de corte no puede ser futura.")
    filas = {c: _filas(c, corte) for c in categorias}
    if not any(filas.values()):
        raise BusinessError("No hay registros anteriores a la fecha de corte en lo elegido.")
    resp = respaldo.generar(user, motivo=f"antes de eliminar registros de prueba ({', '.join(categorias)})")
    res = {}
    for c, rows in filas.items():
        entidad = CATEGORIAS[c][1]
        ids = [r.id for r in rows]
        for i in range(0, len(ids), 500):
            parte = [str(x) for x in ids[i:i + 500]]
            for a in db().execute(select(Alert).where(Alert.entidad == entidad, Alert.entidad_id.in_(parte),
                                                      Alert.estado.notin_(CERRADOS))).scalars():
                a.estado = "RECONOCIDA"
                a.resultado = a.resultado or "SISTEMA"
                a.cerrado_ts = now()
                a.motivo_cierre = "Registro de prueba eliminado al iniciar la marcha blanca."
        if c == "tickets" and ids:
            for w in db().execute(select(WorkOrder).where(WorkOrder.ticket_id.in_(ids))).scalars():
                w.ticket_id = None
        for r in rows:
            db().delete(r)
        res[c] = len(rows)
    db().flush()
    audit(user, "LIMPIEZA_MARCHA_BLANCA", "Sistema", corte.isoformat(),
          {"eliminados": res, "corte": corte.isoformat(), "respaldo": resp if isinstance(resp, str) else str(resp)})
    return res
