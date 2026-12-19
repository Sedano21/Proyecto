"""V257 (19-dic-2026): eliminar un registro de Calidad con aprobación de la Jefatura. V262: la Supervisión y la
Jefatura de Calidad eliminan directamente, siempre con un motivo (ya no se pide autorización).

«Que el supervisor de calidad pueda eliminar registrando un motivo y le llegue la solicitud al jefe de calidad; con su
aprobación se elimina el registro.»

- La Supervisión de Calidad pide eliminar el registro con un motivo: queda «eliminación solicitada» y llega una alerta
  (tarea) a la Jefatura de Calidad.
- La Jefatura aprueba (el registro se elimina) o rechaza (queda como estaba). Si la Jefatura elimina uno, lo hace con
  su motivo, sin solicitud.
- Antes de eliminar, el registro completo (todos sus datos, fotos y quién lo registró) queda copiado en la auditoría
  «CALIDAD_REGISTRO_ELIMINADO», por si hay que recuperarlo. Lo que el registro ya cambió (p. ej. el estado de un lote
  fumigado) no se revierte solo: lo ajusta Calidad."""
from ..db import db
from ..models import now
from . import alerts
from .core import BusinessError, audit, has_perm

PERM_SOLICITAR = "calidad.eliminar_solicitar"
PERM_APROBAR = "calidad.eliminar_aprobar"


def pendiente(rec):
    e = (rec.datos or {}).get("_eliminacion") or {}
    return e if e.get("estado") == "SOLICITADA" else None


def _copia(rec):
    cols = {c.name: getattr(rec, c.name) for c in rec.__table__.columns}
    return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in cols.items()}


def solicitar(user, rec, motivo):
    if has_perm(user, PERM_APROBAR):
        return eliminar(user, rec, motivo)  # la Jefatura elimina directamente (con su motivo)
    if not has_perm(user, PERM_SOLICITAR):
        raise BusinessError("Pide eliminar un registro la Supervisión de Calidad; lo aprueba la Jefatura de Calidad.")
    motivo = (motivo or "").strip()
    if len(motivo) < 5:
        raise BusinessError("Indique el motivo para eliminar el registro.")
    if pendiente(rec):
        raise BusinessError("Ya hay una solicitud para eliminar este registro: espera la aprobación del Jefe de Calidad.")
    datos = dict(rec.datos or {})
    datos["_eliminacion"] = {"estado": "SOLICITADA", "motivo": motivo, "user": user.nombre, "user_id": user.id,
                             "ts": now().isoformat(timespec="seconds")}
    rec.datos = datos
    alerts.emit("CALIDAD_ELIMINAR_REGISTRO", f"Aprobar eliminación: registro #{rec.id} ({rec.codigo_formato or rec.formato})",
                f"{user.nombre} pide eliminar el registro #{rec.id} del {rec.fecha:%d/%m/%Y} "
                f"({rec.product_code or ''} {rec.lote or ''}). Motivo: {motivo}.", "QualityRecord", rec.id,
                creado_por=user, dedup_key=f"CAL_ELIMINAR:{rec.id}")
    audit(user, "CALIDAD_ELIMINACION_SOLICITADA", "QualityRecord", rec.id, {"motivo": motivo})
    return "SOLICITADA"


def resolver(user, rec, aprobar, comentario=""):
    if not has_perm(user, PERM_APROBAR):
        raise BusinessError("Autorizan la eliminación la Supervisión y la Jefatura de Calidad.")
    sol = pendiente(rec)
    if sol is None:
        raise BusinessError("Este registro no tiene una solicitud de eliminación pendiente.")
    if aprobar:
        return eliminar(user, rec, f"Solicitado por {sol['user']}: {sol['motivo']}. Aprobado por {user.nombre}"
                        + (f": {comentario.strip()}" if (comentario or "").strip() else "."), sol)
    if not (comentario or "").strip():
        raise BusinessError("Indique por qué no se elimina.")
    datos = dict(rec.datos or {})
    datos["_eliminacion"] = dict(sol, estado="RECHAZADA", resuelto_por=user.nombre, comentario=comentario.strip(),
                                 resuelto_ts=now().isoformat(timespec="seconds"))
    rec.datos = datos
    alerts.close_by_system(f"CAL_ELIMINAR:{rec.id}", f"No se elimina: {comentario.strip()}")
    audit(user, "CALIDAD_ELIMINACION_RECHAZADA", "QualityRecord", rec.id, {"comentario": comentario.strip()})
    return "RECHAZADA"


def eliminar(user, rec, motivo, sol=None):
    if not has_perm(user, PERM_APROBAR):
        raise BusinessError("Eliminan registros la Supervisión y la Jefatura de Calidad.")
    motivo = (motivo or "").strip()
    if len(motivo) < 5:
        raise BusinessError("Indique el motivo para eliminar el registro.")
    rid = rec.id
    audit(user, "CALIDAD_REGISTRO_ELIMINADO", "QualityRecord", rid, {"motivo": motivo, "solicitud": sol,
                                                                     "registro": _copia(rec)})
    alerts.close_by_system(f"CAL_ELIMINAR:{rid}", "Registro eliminado")
    db().delete(rec)
    db().flush()
    return "ELIMINADO"
