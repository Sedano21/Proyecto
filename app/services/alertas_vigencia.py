"""V110 (03-dic-2026): las alertas cuya condición ya se resolvió se cierran solas y salen del panel.

«Las alertas no se están actualizando en el sistema: deben actualizarse cuando se resuelve… ya no deberían aparecer si
está resuelto. Revisa que todos los cambios en el sistema se reflejen a tiempo a los demás roles.»

Cada alerta de condición (no las tareas que una persona debe atender) se vuelve a revisar contra el estado actual de su
documento: si la condición desapareció, se cierra con `alerts.close_by_system` (queda en el historial con el motivo).
Se ejecuta en las verificaciones periódicas y, para los precios, en el momento en que se carga o edita la lista o se
asigna el canal de un cliente. No borra alertas ni toca las que tienen una incidencia abierta.
"""
from datetime import date

from sqlalchemy import select

from ..db import db
from ..models import Alert, Route, SalesOrder, StockLot
from . import alerts

# OV en estos estados ya no está «por despachar» (salió, se entregó o se cerró)
YA_SALIO = ("EN_RUTA", "DESPACHADA", "ENTREGADA", "ENTREGA_PARCIAL", "CERRADA", "REGULARIZADA_CERRADA", "RECHAZADA",
            "DEVUELTA")
TERMINADA = ("CANCELADA", "ENTREGADA", "CERRADA", "REGULARIZADA_CERRADA", "RECHAZADA", "DEVUELTA")


def _abiertas(prefijo):
    q = select(Alert).where(Alert.dedup_key.like(prefijo + "%"), Alert.estado.notin_(alerts.CERRADOS))
    return list(db().execute(q).scalars())


def _id(a, pos=1):
    try:
        return int(str(a.dedup_key).split(":")[pos])
    except (IndexError, ValueError):
        return None


def _orden(a):
    oid = _id(a)
    return db().get(SalesOrder, oid) if oid else None


def _cerrar(a, motivo):
    """Cierra una alerta sin clave de duplicado (misma regla que close_by_system: no toca las de incidencia abierta)."""
    from ..models import now
    if a.estado == "INCIDENCIA":
        return
    a.estado = "COMPLETADA" if alerts.is_task(a) else "RECONOCIDA"
    a.resultado = a.resultado or "SISTEMA"
    a.cerrado_ts = now()
    a.motivo_cierre = motivo
    a.accion_tomada = "Cierre automático por el sistema: la condición ya se cumplió."


def revalidar_precios(user=None):
    """«Falta precio mínimo»: con la lista cargada o el canal asignado se vuelve a validar la OV (se cierra sola si ya
    tiene mínimo; si queda bajo el mínimo, se avisa como siempre). En OV ya despachadas o cerradas deja de aplicar."""
    from .prices import check_order_prices
    n = 0
    for a in _abiertas("PRECIO_FALTA:"):
        o = _orden(a)
        if o is None or o.estado in YA_SALIO or o.estado == "CANCELADA":
            alerts.close_by_system(a.dedup_key, "La OV ya no está por despachar")
            n += 1
            continue
        _, faltantes = check_order_prices(o, user)
        n += 0 if faltantes else 1
    return n


def revalidar(today=None):
    """Revisión periódica (verificaciones). Devuelve cuántas alertas se cerraron por condición resuelta."""
    today = today or date.today()
    n = revalidar_precios()
    for prefijo in ("OV_RETRASO:", "OV_RETRASO_EJ:"):
        for a in _abiertas(prefijo):
            o = _orden(a)
            if o is None or o.estado in YA_SALIO or o.estado == "CANCELADA" or (o.fecha_compromiso and o.fecha_compromiso >= today):
                alerts.close_by_system(a.dedup_key, "La OV ya se despachó, se cerró o se reprogramó")
                n += 1
    for a in _abiertas("OV_RIESGO:"):
        o = _orden(a)
        if o is None or o.estado in YA_SALIO or o.estado == "CANCELADA":
            alerts.close_by_system(a.dedup_key, "La OV ya se despachó o se cerró")
            n += 1
    for prefijo in ("PRECIO:", "PRECIO_LIM:", "COSTO:"):  # precios de una OV cancelada o cerrada
        for a in _abiertas(prefijo):
            o = _orden(a)
            if o is None or o.estado in TERMINADA:
                alerts.close_by_system(a.dedup_key, "La OV se canceló o se cerró")
                n += 1
    for prefijo, motivo in (("VENC:", "El lote ya no tiene saldo"), ("TMAX:", "El lote ya no está disponible")):
        for a in _abiertas(prefijo):
            lot = db().get(StockLot, _id(a)) if _id(a) else None
            if lot is None or (lot.cantidad or 0) <= 0 or (prefijo == "TMAX:" and lot.estado != "DISPONIBLE"):
                alerts.close_by_system(a.dedup_key, motivo)
                n += 1
    from .rutas_manual import overload
    for a in _abiertas("SOBRECARGA:"):
        r = db().get(Route, _id(a)) if _id(a) else None
        if r is None or r.estado in ("ANULADA", "FINALIZADA", "CERRADA") or overload(r) is None:
            alerts.close_by_system(a.dedup_key, "La ruta ya no tiene sobrecarga")
            n += 1
    from .production import marcar_partes_liquidados  # V113: partes liquidados en SAP: ya no se pide liquidar
    marcar_partes_liquidados()
    # V113: las alertas de una solicitud de producción ya liquidada (lo pedido ya se produjo y se liquidó) se cumplieron
    from ..models import ProductionRequest
    tipos = ("PRODUCCION_SOLICITUD", "REQUERIMIENTO_PRODUCCION", "PRODUCCION_REPOSICION", "PRODUCCION_PLAZO_RIESGO",
             "BOM_OBSERVADA")
    q = select(Alert).where(Alert.entidad == "ProductionRequest", Alert.type_code.in_(tipos),
                            Alert.estado.notin_(alerts.CERRADOS))
    for a in list(db().execute(q).scalars()):
        req = db().get(ProductionRequest, int(a.entidad_id)) if str(a.entidad_id or "").isdigit() else None
        if req is not None and req.estado == "LIQUIDADA":
            if a.dedup_key:
                alerts.close_by_system(a.dedup_key, "La producción solicitada ya se liquidó")
            else:
                _cerrar(a, "La producción solicitada ya se liquidó")
            n += 1
    from .fleet import soat_status
    from ..models import Vehicle
    for prefijo in ("SOAT_REGISTRAR:", "SOAT_BLOQUEO:"):
        for a in _abiertas(prefijo):
            v = db().get(Vehicle, _id(a)) if _id(a) else None
            if v is None or soat_status(v)[0]:
                alerts.close_by_system(a.dedup_key, "SOAT vigente registrado")
                n += 1
    n += cerrar_merma_lineas_sin_merma()
    n += quitar_destinatarios_retirados()
    return n


# V125: «a calidad no le debe llegar estas alertas, toda vez que no le compete»: las alertas ya enviadas de estos tipos
# dejan de estar en la bandeja de esos roles (los avisos nuevos ya no se les envían: ALERTAS_ROLES_CAMBIO)
ROLES_RETIRADOS = {"DIST_PROGRAMACION": ("JEFE_CALIDAD", "SUPERV_CALIDAD", "ASIST_CALIDAD")}


def quitar_destinatarios_retirados():
    n = 0
    q = select(Alert).where(Alert.type_code.in_(list(ROLES_RETIRADOS)), Alert.estado.notin_(alerts.CERRADOS))
    for a in db().execute(q).scalars():
        quitar = ROLES_RETIRADOS[a.type_code]
        if any(r in quitar for r in (a.roles or [])):
            a.roles = [r for r in (a.roles or []) if r not in quitar]
            n += 1
    return n


def cerrar_merma_lineas_sin_merma():
    """V124: «les sigue apareciendo alerta de merma de la RAUMAK cuando la RAUMAK no tiene merma». Las alertas de merma
    (fuera de parámetro o por validar) de las líneas que no botan merma (parámetro «lineas_sin_merma», RAUMAK 1 y 2) se
    cierran: incluidas las que quedaron abiertas de antes."""
    import re
    from ..models import MermaValidation
    from .parte import sin_merma
    n = 0
    q = select(Alert).where(Alert.type_code.in_(("MERMA_FUERA_PARAMETRO", "MERMA_VALIDAR")), Alert.estado.notin_(alerts.CERRADOS))
    for a in list(db().execute(q).scalars()):
        linea = None
        if a.entidad == "MermaValidation" and str(a.entidad_id or "").isdigit():
            mv = db().get(MermaValidation, int(a.entidad_id))
            linea = mv.report.linea if mv is not None and mv.report is not None else None
        else:
            m = re.search(r"(?: en | de )(\S+) \(OF", a.titulo or "")
            linea = m.group(1) if m else None
        if linea and sin_merma(linea):
            motivo = f"La línea {linea} no bota merma (solo deja remanente de MP)"
            if a.dedup_key:
                alerts.close_by_system(a.dedup_key, motivo)
            else:
                _cerrar(a, motivo)
            n += 1
    return n
