"""V152 (10-dic-2026): lo que Calidad observa del proceso lo levanta Producción.

«Cuando Calidad observa o reporta un problema en el proceso, la alerta debe llegarle como tarea al Jefe de Producción y
al asistente que ingresó el proceso para que pueda levantar la observación; Calidad no resuelve, solo cumple con
alertar. Igual cuando hay desviación de peso: Producción es quien debe tomar una medida, no Calidad; Calidad solo
reporta. Igual cuando se trate de merma fuera de rango: Producción debe indicar la acción correctiva o el motivo de la
merma alta.»

- Control no conforme en el proceso (incluye la desviación de peso de las 4 muestras): tarea CALIDAD_CONTROL_PROCESO al
  Jefe de Producción y a quien ingresó el parte; Producción la levanta con la acción correctiva (`levantar_control`).
- Observación de Calidad en la línea: tarea OBS_LINEA a los mismos; la levanta Producción (`quality_v13.advance_observation`).
- Merma fuera de rango: además de la validación de Calidad (grano bueno y dañado), tarea MERMA_ACCION_PRODUCCION a los
  mismos para que registren la acción correctiva o el motivo (`registrar_accion_merma`).
- Si la tarea se completa desde la alerta, la acción queda también en el parte (`al_completar`).
"""
from sqlalchemy import select

from ..db import db
from ..models import LineObservation, MermaValidation, ProductionReport, now
from . import alerts
from .core import BusinessError, audit

ROLES_PRODUCCION = ("JEFE_PRODUCCION", "ASIST_PRODUCCION", "JEFE_OPERACIONES")


def autores(rep=None, linea=""):
    """Quien ingresó el parte (o, para una observación de línea sin parte, quienes ingresaron los partes en curso de
    esa línea)."""
    if rep is not None:
        return [rep.user_id] if rep.user_id else []
    q = select(ProductionReport).where(ProductionReport.linea == linea,
                                       ProductionReport.estado.in_(("EN PROCESO", "PAUSADO", "PROGRAMADO")))
    return sorted({r.user_id for r in db().execute(q).scalars() if r.user_id})


def puede_levantar(user, rep=None):
    """Levanta Producción: el Jefe de Producción, quien ingresó el parte, el Asistente de Producción o la Jefatura de
    Operaciones. Calidad no levanta: solo reporta."""
    if user is None:
        return False
    if rep is not None and rep.user_id == user.id:
        return True
    return user.role_code in ROLES_PRODUCCION


def _exigir(user, rep=None):
    if not puede_levantar(user, rep):
        raise BusinessError("La levanta Producción (Jefe de Producción o quien ingresó el parte). Calidad solo la reporta.")


# ------------------------------------------------------------------ controles no conformes (incluye pesos)
def clave_control(rep, n):
    return f"CTRL_PROC:{rep.id}:{n}"


def avisar_control(user, rep, c):
    pesos = ""
    if c.get("pesos"):
        pesos = " · pesos " + " / ".join(f"{x:g}" for x in c["pesos"] if x is not None) + f" {c.get('unidad') or ''}"
    return alerts.emit("CALIDAD_CONTROL_PROCESO", f"Calidad observó el proceso en {rep.linea}: {c['parametro']} no conforme",
                       f"Parte #{rep.id} · {rep.product_code} · lote {rep.lote_pt or rep.lote or '-'}"
                       + (f" · OF {rep.of}" if rep.of else "") + f". {c['parametro']}"
                       + (f" = {c['valor']}" if c.get("valor") else "") + pesos + f": {c.get('observacion') or ''} "
                       f"(reportó {user.nombre}). Producción: registre la acción correctiva para levantar la observación.",
                       "ProductionReport", rep.id, prioridad="ALTA", extra_users=autores(rep) or None,
                       dedup_key=clave_control(rep, c["n"]), creado_por=user)


def levantar_control(user, rep, n, accion, _desde_alerta=False):
    if not _desde_alerta:
        _exigir(user, rep)
    accion = (accion or "").strip()
    if not accion:
        raise BusinessError("Indique la acción correctiva tomada.")
    lst = list(rep.controles_calidad or [])
    i = next((k for k, x in enumerate(lst) if str(x.get("n")) == str(n)), None)
    if i is None:
        raise BusinessError("Control no encontrado.")
    if lst[i].get("conforme"):
        raise BusinessError("Ese control está conforme: no hay observación que levantar.")
    if lst[i].get("levantada"):
        raise BusinessError("La observación ya fue levantada.")
    lst[i] = dict(lst[i], levantada={"accion": accion[:500], "user": user.nombre, "user_id": user.id,
                                     "ts": now().isoformat(timespec="minutes")})
    rep.controles_calidad = lst
    if not _desde_alerta:
        alerts.close_by_system(clave_control(rep, n), f"Levantada por Producción: {accion[:200]}")
    audit(user, "CONTROL_PROCESO_LEVANTADO", "ProductionReport", rep.id, {"n": n, "accion": accion})
    return lst[i]


# ------------------------------------------------------------------ merma fuera de rango
def clave_merma(mv):
    return f"MERMA_ACCION:{mv.id}"


def avisar_merma_fuera(mv, rep, user=None):
    from ..models import Product
    p = db().get(Product, rep.product_code) if rep.product_code else None
    return alerts.emit("MERMA_ACCION_PRODUCCION",
                       f"Merma fuera de rango en {rep.linea}: {mv.merma_pct or 0:g} % (límite {mv.limite_pct:g} %) · "
                       f"{rep.product_code} lote {rep.lote_pt or rep.lote or '-'}",
                       f"Parte #{rep.id}" + (f" · OF {rep.of}" if rep.of else "")
                       + f" · {rep.product_code}{' · ' + p.descripcion if p and p.descripcion else ''}. Producción: "
                       "indique la acción correctiva o el motivo de la merma alta.", "MermaValidation", mv.id,
                       prioridad="ALTA", extra_users=autores(rep) or None, dedup_key=clave_merma(mv), creado_por=user)


def registrar_accion_merma(user, mv, texto, _desde_alerta=False):
    rep = db().get(ProductionReport, mv.report_id)
    if not _desde_alerta:
        _exigir(user, rep)
    texto = (texto or "").strip()
    if not texto:
        raise BusinessError("Indique la acción correctiva o el motivo de la merma alta.")
    mv.accion_produccion = {"texto": texto[:600], "user": user.nombre, "user_id": user.id,
                            "ts": now().isoformat(timespec="minutes")}
    if not _desde_alerta:
        alerts.close_by_system(clave_merma(mv), f"Producción indicó: {texto[:200]}")
    audit(user, "MERMA_ACCION_PRODUCCION", "MermaValidation", mv.id, {"texto": texto})
    return mv.accion_produccion


# ------------------------------------------------------------------ la tarea completada desde la alerta
def al_completar(alerta, user, motivo, accion):
    """Si Producción completa la tarea desde la alerta, la acción queda también en el parte."""
    texto = " — ".join(x for x in ((accion or "").strip(), (motivo or "").strip()) if x)
    try:
        if alerta.type_code == "CALIDAD_CONTROL_PROCESO" and (alerta.dedup_key or "").startswith("CTRL_PROC:"):
            _, rid, n = alerta.dedup_key.split(":")
            rep = db().get(ProductionReport, int(rid))
            if rep is not None:
                levantar_control(user, rep, n, texto, _desde_alerta=True)
        elif alerta.type_code == "MERMA_ACCION_PRODUCCION" and str(alerta.entidad_id).isdigit():
            mv = db().get(MermaValidation, int(alerta.entidad_id))
            if mv is not None and not mv.accion_produccion:
                registrar_accion_merma(user, mv, texto, _desde_alerta=True)
        elif alerta.type_code == "OBS_LINEA" and str(alerta.entidad_id).isdigit():
            o = db().get(LineObservation, int(alerta.entidad_id))
            if o is not None and o.fase != "CERRADA":
                o.motivo_cierre = texto[:600]
                o.fase = "CERRADA"
                o.historial = list(o.historial or []) + [{"fase": "CERRADA", "user": user.nombre, "motivo": texto,
                                                          "ts": now().isoformat(timespec="minutes")}]
    except BusinessError:
        pass  # ya estaba levantada: la tarea se completa igual


def parte_de_alerta(alerta):
    """Id del parte al que lleva la alerta (para «Ir al parte»)."""
    if alerta.entidad == "ProductionReport" and str(alerta.entidad_id).isdigit():
        return int(alerta.entidad_id)
    if alerta.entidad == "MermaValidation" and str(alerta.entidad_id).isdigit():
        mv = db().get(MermaValidation, int(alerta.entidad_id))
        return mv.report_id if mv else None
    if alerta.entidad == "LineObservation" and str(alerta.entidad_id).isdigit():
        o = db().get(LineObservation, int(alerta.entidad_id))
        return o.report_id if o else None
    return None


def pendientes_del_parte(rep):
    """Lo que Producción tiene que levantar en este parte: observaciones de línea abiertas y la merma fuera de rango."""
    obs = list(db().execute(select(LineObservation).where(LineObservation.report_id == rep.id)
                            .order_by(LineObservation.id.desc())).scalars())
    mv = db().execute(select(MermaValidation).where(MermaValidation.report_id == rep.id)).scalars().first()
    fuera = mv is not None and mv.merma_pct is not None and mv.limite_pct is not None and mv.merma_pct > mv.limite_pct
    return {"obs": obs, "merma": mv if fuera else None, "puede": None}

