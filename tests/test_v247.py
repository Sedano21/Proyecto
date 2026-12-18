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


def test_otra_parte_del_lote_con_otras_fechas(s, U, new_order, today):
    """«En físico se tiene ese lote con la fecha de SAP y también otra cantidad con diferente fecha»: no es corregir SAP,
    es registrar en SAP esa otra parte."""
    from app.services import lote_por_liquidar as lpl
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    lot = res.lot
    antes = lot.cantidad
    fp, fv = today - timedelta(days=3), today + timedelta(days=400)
    assert (fp, fv) != (lot.fecha_fab, lot.fecha_venc)
    pc.anotar_sticker(U("aux.almacen2"), [t], line.product_code, lot.lote, fp, fv, 4)
    s.commit()
    r = s.query(PickingRecord).filter_by(line_id=line.id).one()
    assert r.lote == lot.lote and r.fecha_produccion == fp and r.fecha_venc == fv and r.cantidad == 4
    assert line.preparado == 4
    parte = s.query(StockLot).filter_by(estado="POR_LIQUIDAR").one()
    assert lpl.otra_fecha(parte) and parte.fecha_venc == fv and parte.cantidad == 4
    assert lot.cantidad == antes  # la parte que SAP sí tiene no se toca
    a = s.query(Alert).filter_by(type_code="LOTE_POR_LIQUIDAR").one()
    assert "Registrar en SAP" in a.titulo and "Registre en SAP" in a.mensaje
    assert not s.query(Alert).filter_by(type_code="PICKING_FECHAS_STICKER").all()  # no es «corregir fechas»
    assert "falta registrar en SAP" in lpl.falta_txt(parte)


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


def test_cuando_sap_trae_esa_fecha_se_une_sola(s, U, new_order, today):
    from app.services import lote_por_liquidar as lpl
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    lot = res.lot
    fp, fv = today - timedelta(days=3), today + timedelta(days=400)
    pc.anotar_sticker(U("aux.almacen2"), [t], line.product_code, lot.lote, fp, fv, 4)
    s.commit()
    assert lpl.al_cargar_stock(__import__("types").SimpleNamespace(id=0), U("sistemas"), [lot.warehouse_code]) == 0  # SAP aún no tiene esa fecha
    lot.variantes = [{"fp": lot.fecha_fab.isoformat(), "fv": lot.fecha_venc.isoformat(), "cantidad": lot.cantidad},
                     {"fp": fp.isoformat(), "fv": fv.isoformat(), "cantidad": 4.0}]
    lot.cantidad = (lot.cantidad or 0) + 4
    s.commit()
    assert lpl.al_cargar_stock(__import__("types").SimpleNamespace(id=0), U("sistemas"), [lot.warehouse_code]) == 1
    s.commit()
    assert not s.query(StockLot).filter_by(estado="POR_LIQUIDAR").all()
    r = s.query(PickingRecord).filter_by(line_id=line.id).one()
    assert r.fecha_venc == fv  # conserva las fechas del sticker
