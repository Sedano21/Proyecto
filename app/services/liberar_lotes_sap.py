"""V158 (11-dic-2026, autorizado por el usuario): liberar una sola vez los lotes que quedaron «Pendiente de revisión» solo
porque llegaron en una carga de SAP (regla anterior a V156), y reevaluar las OV con faltante.

«Si, los lotes que se traen o actualizan del SAP al módulo sí libéralo, pero fíjate si están pasando por algún proceso
dentro del módulo, allí debes estar mosca.»

Se libera un lote solo si TODO esto se cumple; si no, se deja como está y queda listado con el motivo:
- vino de una carga de SAP (origen CARGA_SAP) y nunca cambió de estado (sin estado anterior, sin motivo, sin cambios de
  estado en la auditoría);
- no tiene nada de fumigación (ni datos de fumigación ni fumigación programada) ni observación de Calidad;
- no tiene solicitud de liberación a Calidad ni revisión de Calidad;
- no está en ningún proceso del módulo: registros de Calidad, certificados, reempaque, desembalaje, traslado,
  liquidación, conteo físico, entrega de materiales a producción ni reservas.
"""
from sqlalchemy import or_, select

from ..db import db
from ..models import AuditLog, StockLot, now

MARCA = "V158_LIBERAR_LOTES_SAP"


def _en_proceso(lot):
    """Motivo por el que el lote está tomado por algún proceso del módulo ('' si está libre)."""
    from .. import models as M
    s = db()
    if lot.estado_anterior or (lot.motivo_estado or "").strip():
        return "cambió de estado en el módulo"
    if lot.fumigacion or lot.fumigacion_programada:
        return "tiene fumigación registrada o programada"
    if lot.observacion:
        return "tiene una observación"
    if getattr(lot, "liberacion_solicitada", None):
        return "se pidió su liberación a Calidad"
    if s.execute(select(AuditLog.id).where(AuditLog.accion == "LOTE_ESTADO", AuditLog.entidad == "StockLot",
                                           AuditLog.entidad_id == str(lot.id))).first():
        return "cambió de estado en el módulo"
    refs = [("registro de Calidad", M.QualityRecord, [M.QualityRecord.lot_id]),
            ("certificado", M.Certificate, [M.Certificate.lot_id]),
            ("revisión de Calidad", M.ReviewRequest, [M.ReviewRequest.lot_id]),
            ("reempaque", M.RepackRequest, [M.RepackRequest.lot_id, M.RepackRequest.lot_resultante_id]),
            ("desembalaje", M.Unpacking, [M.Unpacking.lot_resultante_id]),
            ("traslado", M.Transfer, [M.Transfer.origen_lot_id]),
            ("liquidación de producción", M.Liquidation, [M.Liquidation.lot_id]),
            ("conteo físico", M.PhysicalCountLine, [M.PhysicalCountLine.lot_id]),
            ("entrega de materiales a producción", M.PlanMaterialDelivery, [M.PlanMaterialDelivery.lot_id]),
            ("reserva", M.Reservation, [M.Reservation.lot_id])]
    for nombre, modelo, cols in refs:
        if s.execute(select(modelo.id).where(or_(*[c == lot.id for c in cols])).limit(1)).first():
            return f"está en un proceso del módulo ({nombre})"
    return ""


def candidatos():
    """(liberables, omitidos[(lote, motivo)]) sin cambiar nada."""
    s = db()
    lotes = list(s.execute(select(StockLot).where(StockLot.estado == "PENDIENTE_REVISION", StockLot.origen == "CARGA_SAP",
                                                  StockLot.cantidad > 0).order_by(StockLot.id)).scalars())
    libres, omitidos = [], []
    for l in lotes:
        motivo = _en_proceso(l)
        (omitidos.append((l, motivo)) if motivo else libres.append(l))
    return libres, omitidos


def aplicar_una_vez():
    """Se ejecuta una sola vez (al actualizar el servidor); queda en la auditoría con lo liberado y lo omitido."""
    from .stock import reevaluate_pending
    s = db()
    if s.execute(select(AuditLog.id).where(AuditLog.accion == MARCA)).first():
        return 0
    libres, omitidos = candidatos()
    liberados = []
    for l in libres:
        destino = s.execute(select(StockLot).where(StockLot.product_code == l.product_code, StockLot.lote == l.lote,
                                                   StockLot.warehouse_code == l.warehouse_code,
                                                   StockLot.estado == "DISPONIBLE")).scalars().first()
        fila = {"id": l.id, "producto": l.product_code, "lote": l.lote, "almacen": l.warehouse_code, "cantidad": l.cantidad}
        if destino is not None:  # ya hay parte disponible del mismo lote: se suma ahí (un solo segmento por estado)
            destino.cantidad += l.cantidad
            if destino.cantidad_verificada is not None and l.verificado:
                destino.cantidad_verificada += l.cantidad
            fila["sumado_a"] = destino.id
            l.cantidad = 0
            l.motivo_estado = f"Liberado (V158): sumado al segmento disponible #{destino.id}"
        else:
            l.estado, l.estado_anterior = "DISPONIBLE", "PENDIENTE_REVISION"
            l.motivo_estado = "Liberado (V158): lote traído de SAP; la revisión de Calidad aplica solo tras la fumigación"
        liberados.append(fila)
    s.flush()
    reevaluadas = 0
    if liberados:  # si la reevaluación fallara, el lote igual queda liberado y la OV se reevalúa en la próxima carga
        try:
            with s.begin_nested():
                reevaluadas = reevaluate_pending(None, {f["producto"] for f in liberados})
        except Exception as e:  # noqa: BLE001 — no debe detener la actualización del servidor
            reevaluadas = f"no se pudo reevaluar ahora ({type(e).__name__}); se reevalúan con la próxima carga de SAP"
    s.add(AuditLog(user_id=None, accion=MARCA, entidad="StockLot", entidad_id="lotes_carga_sap",
                   detalle={"liberados": liberados, "ov_reevaluadas": reevaluadas, "ts": now().isoformat(),
                            "omitidos": [{"id": l.id, "producto": l.product_code, "lote": l.lote, "almacen": l.warehouse_code,
                                          "cantidad": l.cantidad, "motivo": m} for l, m in omitidos]}))
    if liberados or omitidos:
        from . import alerts
        txt = "; ".join(f"{f['producto']} lote {f['lote']} ({f['almacen']}) {f['cantidad']:g}" for f in liberados[:40])
        om = "; ".join(f"{l.product_code} lote {l.lote}: {m}" for l, m in omitidos[:40])
        alerts.emit("LOTES_SAP_LIBERADOS", f"Lotes de SAP liberados: {len(liberados)} (quedan {len(omitidos)} en revisión)",
                    (f"Liberados: {txt}." if liberados else "")
                    + (f" Se dejaron pendientes porque están en algún proceso del módulo: {om}." if omitidos else "")
                    + f" OV reevaluadas: {reevaluadas}.", "StockLot", "", dedup_key=MARCA)
    s.flush()
    return len(liberados)
