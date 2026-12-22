"""V226 (17-dic-2026): el lote está en SAP en el almacén del picking, pero con menos stock del que hay en físico (SAP 31,
picaron 92). Se registra lo que dice SAP y lo que excede se anota en «¿No encuentra el lote en ALM-001?»; se avisa para
regularizar el stock en SAP y la guía espera. Datos ficticios."""
import pytest

from app.models import Alert, StockLot
from app.services import lote_por_liquidar as lpl
from app.services import picking as pk
from app.services.core import BusinessError

from .test_v157 import _iniciada
from .test_v177 import _web


def test_sap_con_menos_stock_se_anota_lo_que_excede(s, U, new_order, tmp_path, today):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    aux = U("aux.almacen2")
    real = res.lot
    # el lote solo tiene en SAP lo recomendado a esta OV: 6 (en físico hay más)
    real.cantidad = 6 + sum(r.cantidad or 0 for r in real.reservations if r.estado == "ACTIVA" and r.id != res.id)
    res.cantidad = 6
    s.commit()
    disp = lpl.disponible_en(t, line, real)
    with pytest.raises(BusinessError, match="regístrelos primero en la lista"):
        lpl.anotar(t, aux, line, real.lote, None, None, 4)
    pk.record(t, aux, line.id, disp, real.lote)
    s.commit()
    assert lpl.disponible_en(t, line, real) <= 1e-9
    lot = lpl.anotar(t, aux, line, real.lote, None, None, 10 - disp)
    s.commit()
    assert lot.estado == "POR_LIQUIDAR" and lpl.falta_stock(lot) and lot.fecha_venc == real.fecha_venc
    assert line.preparado == 10
    a = s.query(Alert).filter(Alert.type_code == "LOTE_POR_LIQUIDAR").order_by(Alert.id.desc()).first()
    assert "Regularizar stock en SAP" in a.titulo
    assert "regularice en SAP el stock" in lpl.bloquea_guia(o)
    # la actualización de SAP sin el stock no lo une; cuando SAP ya tiene el stock (regularizado), se une solo
    from types import SimpleNamespace
    lpl.al_cargar_stock(SimpleNamespace(id=0), U("coord.almacen"), [t.warehouse_code])
    s.commit()
    assert s.query(StockLot).filter_by(lote=real.lote, estado="POR_LIQUIDAR").count() == 1
    real.cantidad = (real.cantidad or 0) + 500
    s.commit()
    lpl.al_cargar_stock(SimpleNamespace(id=0), U("coord.almacen"), [t.warehouse_code])
    s.commit()
    s.expire_all()
    assert not s.query(StockLot).filter_by(lote=real.lote, estado="POR_LIQUIDAR").all()
    assert not lpl.bloquea_guia(o)


def test_busqueda_avisa_falta_stock(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    real = res.lot
    otras = sum(r.cantidad or 0 for r in real.reservations if r.estado == "ACTIVA" and r.id != res.id)
    real.cantidad = res.cantidad + otras
    s.commit()
    pk.record(t, U("aux.almacen2"), line.id, res.cantidad, real.lote)
    s.commit()
    c, _ = _web(app, "aux.almacen2")
    j = c.get(f"/almacen/picking/{t.id}/buscar-lote?sticker=1&producto=PT-905&lote={real.lote}").get_json()
    if lpl.disponible_en(t, line, real) <= 1e-9:
        assert j["en_sistema"] is None and j["falta_stock"]["lote"] == real.lote
    else:
        assert j["en_sistema"]["disponible"] > 0


def test_v308_mismo_lote_sin_stock_sap_y_otras_fechas_del_sticker(app, s, U, new_order):
    """«No está registrado ese PT: el mismo lote pero con fecha diferente, y no le deja editar la fecha» (lote 291011AS:
    SAP FP 25/11 · FV 25/11/2027 con todo usado; el sticker dice FP 19/11 · FV 19/11/2027)."""
    from datetime import timedelta
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    aux = U("aux.almacen2")
    real = res.lot
    # SAP solo tiene 6 de ese lote para esta OV (todo usado); faltan 4 que en físico tienen otras fechas
    real.cantidad = 6 + sum(r.cantidad or 0 for r in real.reservations if r.estado == "ACTIVA" and r.id != res.id)
    res.cantidad = 6
    s.commit()
    pk.record(t, aux, line.id, 6, real.lote)
    s.commit()
    assert lpl.disponible_en(t, line, real) <= 1e-9
    fp = (real.fecha_fab or real.fecha_venc - timedelta(days=365)) - timedelta(days=6)
    fv = real.fecha_venc - timedelta(days=6)
    falta = 4
    lot = lpl.anotar(t, aux, line, real.lote, fp, fv, falta)
    s.commit()
    assert lot.estado == "POR_LIQUIDAR" and lpl.otra_fecha(lot)  # otra parte del lote: falta registrarla en SAP
    assert lot.fecha_fab == fp and lot.fecha_venc == fv
    assert real.fecha_venc != fv  # la parte que SAP ya tiene no se toca
    # la pantalla ya no bloquea las fechas en este caso
    c, _ = _web(app, "aux.almacen2")
    h = c.get(f"/almacen/picking/{t.id}").get_data(as_text=True)
    if "v177-form" in h:
        assert "cámbielas abajo" in h
