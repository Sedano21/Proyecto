"""V85 (30-nov-2026): mapa de seguimiento lineal de la OV y su historial legible.

El mapa muestra, en una sola línea, por dónde va el pedido: registrada → precio aprobado (si hizo falta) → stock
evaluado → preparación (picking) → despacho con guía → entrega al cliente → factura → cobro. Cada paso dice si está
hecho, en curso o pendiente, con la fecha y quién lo hizo (según la auditoría). El historial lista cada acción con la
persona y su perfil, para saber quién gestionó la OV."""
from sqlalchemy import select

from ..db import db
from ..models import AuditLog, CustomerInvoice

# acción de la auditoría -> texto legible
ACCIONES = {
    "OV_CREADA": "Registró la OV", "OV_BORRADOR_REGISTRADA": "Registró la OV como borrador",
    "OV_MODIFICADA": "Modificó la OV", "OV_MODIF_SOLICITADA": "Solicitó una modificación",
    "OV_PRECIO_CONFIRMADO": "Aprobó el precio", "OV_PRECIO_DESAPROBADO": "Desaprobó el precio",
    "OV_CANCELADA": "Canceló la OV", "OV_CERRADA": "Cerró la OV", "OV_REACTIVADA": "Reactivó la OV",
    "OV_COMPROMISO": "Registró el compromiso de entrega", "OV_AVISO_ATRASO": "Avisó que la OV no llegará a tiempo",
    "OV_DECISION_GG": "Gerencia General decidió", "OV_DECISION_GG_SOLICITADA": "Pidió decisión de Gerencia General",
    "OV_OC_ADJUNTA": "Adjuntó la orden de compra", "OV_DOCUMENTO": "Adjuntó un documento",
    "OV_CAMBIO_FECHA_SOLICITADO": "Solicitó cambio de fecha", "OV_FUERA_HORARIO_SOLICITADA": "Solicitó atención fuera de horario",
    "OV_FUERA_HORARIO_ELEVADA": "Elevó el pedido fuera de horario", "OV_FUERA_HORARIO_GG": "Gerencia decidió el pedido fuera de horario",
    "OV_PARCIAL_APROBACION": "Aprobó el despacho parcial", "OV_PARCIAL_RECHAZADA": "Rechazó el despacho parcial",
    "OV_SALDO_CREADA": "Creó la OV de saldo", "OV_VALIDACION_ALMACEN": "Almacén validó el pedido grande",
    "OV_VALIDACION_ALMACEN_PEDIDA": "Pidió validación de Almacén", "OV_REGULARIZACION": "Regularizó la OV",
    "OV_ESTADO_DESDE_SAP": "Estado actualizado desde SAP", "OV_CERRADA_EN_SAP": "Cerrada en SAP",
    "PICKING_ASIGNADO": "Asignó el picking", "PICKING_INICIADO": "Inició el picking", "PICKING_LISTO": "Terminó el picking",
    "PICKING_CAMBIO_LOTE": "Cambió un lote en el picking", "PICKING_LOTE_ADICIONAL": "Agregó un lote en el picking",
    "PLAN_PICKING_VALIDADO": "Validó el plan de picking", "PREGUIA_REVISADA": "Revisó la pre-guía",
    "GUIA_REGISTRADA": "Registró la guía", "GUIA_APROBADA": "Aprobó la guía", "GUIA_MODIFICADA": "Modificó la guía",
    "ENTREGA_REGISTRADA": "Registró la entrega al cliente", "OV_RECOJO_ENTREGADA": "Entregó en recojo",
    "FACTURA_CARGADA": "Cargó la factura", "NOTA_CREDITO_SOLICITADA": "Solicitó una nota de crédito",
    "NOTA_CREDITO_APROBADA": "Aprobó la nota de crédito", "NOTA_CREDITO_DESAPROBADA": "Desaprobó la nota de crédito",
}


def _hist(o):
    return list(db().execute(select(AuditLog).where(AuditLog.entidad == "SalesOrder", AuditLog.entidad_id == o.numero)
                             .order_by(AuditLog.id)).scalars())


def historial(o, limite=80):
    """[{ts, persona, perfil, accion}] lo más reciente primero."""
    out = []
    for h in reversed(_hist(o)[-limite:]):
        u = h.user
        out.append({"ts": h.ts, "persona": u.nombre if u else "Sistema",
                    "perfil": (u.role.nombre if u and u.role else ("" if u else "automático")),
                    "accion": ACCIONES.get(h.accion, h.accion.replace("_", " ").capitalize()), "codigo": h.accion,
                    "detalle": h.detalle})
    return out


def _quien(hist, acciones):
    for h in hist:
        if h.accion in acciones:
            return h
    return None


def pasos(o):
    """[{paso, estado: hecho|actual|pendiente|omitido, fecha, quien, detalle}] del pedido de principio a fin."""
    from .ov_sap import guias_de
    hist = _hist(o)
    cerr = o.estado in ("CANCELADA", "RECHAZADA")
    out = []

    def add(paso, hecho, fecha=None, h=None, detalle="", omitido=False):
        out.append({"paso": paso, "estado": "omitido" if omitido else ("hecho" if hecho else "pendiente"),
                    "fecha": fecha or (h.ts if h else None), "quien": (h.user.nombre if h and h.user else ""),
                    "detalle": detalle})

    h = _quien(hist, ("OV_CREADA", "OV_BORRADOR_REGISTRADA", "OV_REGULARIZACION", "OV_CARGA_VALIDADA"))
    add("Registrada", True, o.creado_ts, h, f"OV {o.numero}" + (f" · SAP {o.sap_docnum}" if o.sap_docnum else ""))
    if o.retenida_precio or o.aprobacion_precio:
        ap = o.aprobacion_precio or {}
        add("Precio aprobado", bool(ap) and not o.retenida_precio, None, _quien(hist, ("OV_PRECIO_CONFIRMADO",)),
            (f"por {ap.get('user')}" if ap.get("user") else "detenida por precio, espera aprobación"))
    add("Stock evaluado", bool(o.evaluado_ts), o.evaluado_ts, None,
        {"COMPLETA": "stock completo", "INCOMPLETA": "stock incompleto", "SIN_STOCK": "sin stock"}.get(o.estado_stock, ""))
    hp = _quien(hist, ("PICKING_LISTO",)) or _quien(hist, ("PICKING_INICIADO",))
    add("Preparación (picking)", bool(o.prep_fin), o.prep_fin or o.prep_inicio, hp,
        "terminada" if o.prep_fin else ("en curso" if o.prep_inicio else ""))
    gs = guias_de([o]).get(o.id, [])
    tipos = ", ".join(("Guía SAP " if g.get("tipo") == "SAP" else "Guía SUNAT ") + g["documento"] for g in gs[:3])
    add("Despacho con guía", bool(gs) or bool(o.salida_ts), o.salida_ts or (gs[0]["fecha"] if gs else None),
        _quien(hist, ("GUIA_APROBADA", "GUIA_REGISTRADA")), tipos)
    add("Entregada al cliente", bool(o.entrega_ts) or o.estado in ("ENTREGADA",), o.entrega_ts,
        _quien(hist, ("ENTREGA_REGISTRADA", "OV_RECOJO_ENTREGADA")))
    facts = list(db().execute(select(CustomerInvoice).where(CustomerInvoice.order_id == o.id,
                                                            CustomerInvoice.tipo != "NOTA_CREDITO")).scalars())
    fsap = [g.get("factura") for g in gs if g.get("factura")]
    add("Facturada", bool(facts or fsap), facts[0].fecha if facts else None, _quien(hist, ("FACTURA_CARGADA",)),
        ", ".join([f.numero for f in facts] + fsap)[:120])
    cobr = bool(facts) and all((f.saldo or 0) <= 0.005 for f in facts)
    add("Cobrada", cobr, None, None, "" if cobr else ("saldo pendiente" if facts else ""))
    if cerr:
        for x in out[1:]:
            if x["estado"] == "pendiente":
                x["estado"] = "omitido"
    else:
        for x in out:
            if x["estado"] == "pendiente":
                x["estado"] = "actual"
                break
    return out
