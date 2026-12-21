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


def test_v280_lote_en_este_almacen_con_poco_y_el_resto_en_transito_es_traslado(s, U, new_order):
    """PT-072: el lote tiene 1 en el almacén del picking y 40 en ALM-003: lo de más es «falta el traslado», no
    «regularizar el stock»."""
    from datetime import date, timedelta
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    otro = _otro(s, t)
    s.add(StockLot(product_code="PT-905", warehouse_code=t.warehouse_code, lote="LT218", cantidad=1, estado="DISPONIBLE",
                   fecha_fab=date.today() - timedelta(days=5), fecha_venc=date.today() + timedelta(days=300)))
    s.commit()
    from app.services import picking as pk
    aux = U("aux.almacen2")
    pk.tomar_lote(t, aux, line, "LT218", 1)  # primero se pica lo que SAP sí tiene en este almacén (1)
    pk.record(t, aux, line.id, 1, "LT218")
    s.commit()
    lot = lpl.anotar(t, aux, line, "LT218", None, None, 3)
    assert lpl.traslado_de(lot) == otro and "falta el traslado" in lot.motivo_estado
