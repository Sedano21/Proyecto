"""V273: «uq_lote_estado» al anotar un lote del sticker: el mismo número de lote ya anotado (por liquidar) con otras
fechas o como otra parte no debe romper el guardado."""
from datetime import date, timedelta

from .test_v157 import _iniciada


def test_dos_partes_del_mismo_lote_con_fechas_distintas_no_revientan(s, U, new_order):
    from app.models import StockLot
    from app.services import lote_por_liquidar as lpl
    o, t, line, res = _iniciada(s, U, new_order, q=30)
    lot = res.lot
    aux = U("aux.almacen2")
    hoy = date.today()
    fp1, fv1 = (lot.fecha_fab or hoy - timedelta(days=30)) - timedelta(days=3), (lot.fecha_venc or hoy + timedelta(days=300)) + timedelta(days=3)
    fp2, fv2 = fp1 - timedelta(days=2), fv1 + timedelta(days=2)
    lpl.anotar(t, aux, line, lot.lote, fp1, fv1, 2)
    s.flush()
    # V280: con OTRAS fechas se anota en el MISMO lote (sin punto), con esas fechas como variante; con las mismas, se suma
    v = lpl.anotar(t, aux, line, lot.lote, fp2, fv2, 2)
    s.flush()
    assert v.lote == lot.lote and (fp2, fv2) in lpl.fechas_de_parte(v) and (fp1, fv1) in lpl.fechas_de_parte(v)
    lpl.anotar(t, aux, line, lot.lote, fp1, fv1, 1)
    s.flush()
    n = s.query(StockLot).filter_by(product_code=lot.product_code, warehouse_code=lot.warehouse_code, lote=lot.lote,
                                    estado="POR_LIQUIDAR").count()
    assert n == 1
    assert s.query(StockLot).filter_by(product_code=lot.product_code, warehouse_code=lot.warehouse_code, lote=lot.lote,
                                       estado="POR_LIQUIDAR").one().cantidad == 5
    pl = s.query(StockLot).filter_by(product_code=lot.product_code, warehouse_code=lot.warehouse_code, lote=lot.lote,
                                     estado="POR_LIQUIDAR").one()
    assert sorted(v["cantidad"] for v in pl.variantes) == [2, 3]
    assert not s.query(StockLot).filter_by(lote=lot.lote + ".").all()
    # lo picado cuenta en su parte (las dos fechas) y no en el lote de SAP
    from app.models import PickingRecord
    from app.services.picking import _picado_en
    assert _picado_en(line, pl) == 5
