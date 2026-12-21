"""V279: lote de otro almacén (Tránsito de Producción) anotado como picado: se puede anotar más y EDITAR lo picado
(subir o bajar la cantidad) sin «solo se pueden tomar 0»."""
from app.models import PickingRecord, StockLot
from app.services import lote_por_liquidar as lpl
from app.services import picking_correccion as pcorr

from .test_v157 import _iniciada
from .test_v218 import _otro


def test_anotar_mas_y_editar_lote_de_otro_almacen(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    _otro(s, t)
    aux = U("aux.almacen2")
    lpl.anotar(t, aux, line, "LT218", None, None, 1)
    s.commit()
    lpl.anotar(t, aux, line, "LT218", None, None, 1)  # anotar más del mismo lote
    s.commit()
    lot = s.query(StockLot).filter_by(lote="LT218", warehouse_code=t.warehouse_code, estado="POR_LIQUIDAR").one()
    assert lot.cantidad == 2
    rec = s.query(PickingRecord).filter_by(task_id=t.id, lote="LT218").order_by(PickingRecord.id).first()
    pcorr.editar_auxiliar(t, aux, rec.id, "LT218", 3)  # editar de 1 a 3
    s.commit()
    s.expire_all()
    lot = s.get(StockLot, lot.id)
    picado = sum(r.cantidad for r in s.query(PickingRecord).filter_by(task_id=t.id, lote="LT218"))
    assert picado == 4 and lot.cantidad == 4
    rec = s.query(PickingRecord).filter_by(task_id=t.id, lote="LT218").order_by(PickingRecord.id.desc()).first()
    pcorr.editar_auxiliar(t, aux, rec.id, "LT218", 0)  # eliminar
    s.commit()
    s.expire_all()
    picado = sum(r.cantidad for r in s.query(PickingRecord).filter_by(task_id=t.id, lote="LT218"))
    assert s.get(StockLot, lot.id).cantidad == picado
