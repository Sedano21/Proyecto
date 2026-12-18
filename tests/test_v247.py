"""V247 (18-dic-2026): el lote del sticker está en SAP pero con OTRA FP/FV (esa fecha no está en SAP ni en el módulo):
desde «¿No encuentra el lote?» se pica de ese mismo lote con las fechas del sticker y se avisa para corregirlas en SAP.
Datos ficticios."""
from datetime import timedelta

import pytest

from app.models import Alert, PickingRecord, StockLot
from app.services import picking_cliente as pc
from app.services.core import BusinessError

from .test_v157 import _iniciada
from .test_v64 import _cliente
from .test_web import csrf


def test_mismo_lote_con_otras_fechas_se_pica(s, U, new_order, today):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    lot = res.lot
    fp, fv = today - timedelta(days=3), today + timedelta(days=400)
    assert (fp, fv) != (lot.fecha_fab, lot.fecha_venc)
    pc.anotar_sticker(U("aux.almacen2"), [t], line.product_code, lot.lote, fp, fv, 4)
    s.commit()
    r = s.query(PickingRecord).filter_by(line_id=line.id).one()
    assert r.lote == lot.lote and r.fecha_produccion == fp and r.fecha_venc == fv and r.cantidad == 4
    assert line.preparado == 4
    assert not s.query(StockLot).filter_by(estado="POR_LIQUIDAR").all()  # no es un lote nuevo: es el de SAP
    assert s.query(Alert).filter_by(type_code="PICKING_FECHAS_STICKER").all()  # corregir las fechas en SAP


def test_mismas_fechas_de_sap_se_registran_en_la_lista(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    lot = res.lot
    with pytest.raises(BusinessError, match="regístrelos primero en la lista"):
        pc.anotar_sticker(U("aux.almacen2"), [t], line.product_code, lot.lote, lot.fecha_fab, lot.fecha_venc, 4)


def test_el_formulario_ya_no_bloquea(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    c = _cliente(app, "aux.almacen2")
    html = c.get(f"/almacen/picking/{t.id}", follow_redirects=True).get_data(as_text=True)
    assert "Si el sticker dice <b>otras fechas</b>" in html
