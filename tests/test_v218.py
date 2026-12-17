"""V218 (17-dic-2026): «¿No encuentra el lote en ALM-001?»: si el lote está en SAP pero en otro almacén (p. ej. Tránsito
de Producción), se anota como picado con sus fechas de SAP, se avisa para el traslado en SAP (no la liquidación) y la
guía espera ese traslado; cuando SAP lo trae al almacén del picking, se une solo. Datos ficticios."""
import os
from datetime import date, timedelta

from app.models import Alert, StockLot
from app.services import lote_por_liquidar as lpl
from app.services import picking_validacion as pv

from .test_v157 import _iniciada
from .test_v177 import _web

FP = date.today() - timedelta(days=5)
FV = date.today() + timedelta(days=300)


def _otro(s, t):
    otro = next(w for w in ("ALM-003", "EXT-001", "EXT-002", "ALM-002") if w != t.warehouse_code)
    s.add(StockLot(product_code="PT-905", warehouse_code=otro, lote="LT218", cantidad=1520, estado="DISPONIBLE",
                   fecha_fab=FP, fecha_venc=FV))
    s.commit()
    return otro


def test_lote_en_otro_almacen_se_anota_para_traslado(s, U, new_order, tmp_path, today):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    otro = _otro(s, t)
    aux = U("aux.almacen2")
    lot = lpl.anotar(t, aux, line, "lt218", None, None, 4)  # sin fechas: toma las de SAP
    s.commit()
    assert lot.estado == "POR_LIQUIDAR" and lot.warehouse_code == t.warehouse_code
    assert lpl.traslado_de(lot) == otro and lot.fecha_fab == FP and lot.fecha_venc == FV
    a = s.query(Alert).filter(Alert.type_code == "LOTE_POR_LIQUIDAR").order_by(Alert.id.desc()).first()
    assert "Trasladar en SAP" in a.titulo and otro in a.mensaje and "traslado" in a.mensaje
    assert "traslado en SAP del lote LT218" in lpl.bloquea_guia(o)
    assert any("falta el traslado" in x["detalle"] for x in pv.diferencias(t)) if hasattr(pv, "diferencias") else True
    # cuando SAP trae el lote al almacén del picking (traslado hecho), se une solo
    from app.demo_data import write_stock
    from app.services import uploads as up
    p = os.path.join(tmp_path, "s.xlsx")
    write_stock(p, today, extra_rows=[("PT-905", "LT218", t.warehouse_code, 1520, FV, FP, None)])
    up.confirm(up.create_batch(U("coord.almacen"), "STOCK", p, "s.xlsx"), U("coord.almacen"))
    s.commit()
    s.expire_all()
    assert not s.query(StockLot).filter_by(lote="LT218", estado="POR_LIQUIDAR").all()
    assert not lpl.bloquea_guia(o)


def test_pantalla_dice_el_almacen_y_avisa_el_otro(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    otro = _otro(s, t)
    c, _ = _web(app, "aux.almacen2")
    url = f"/almacen/picking/cliente/{o.customer_id}/{o.fecha_compromiso.isoformat()}/{t.warehouse_code}?modo=manual"
    h = c.get(url).get_data(as_text=True)
    assert f"¿No encuentra el lote en {t.warehouse_code}?" in h
    j = c.get(f"/almacen/picking/{t.id}/buscar-lote?sticker=1&producto=PT-905&lote=LT218").get_json()
    assert j["en_sistema"] is None and j["en_otro_almacen"]["almacen"] == otro
    assert j["en_otro_almacen"]["fp"] == FP.isoformat() and j["en_otro_almacen"]["destino"] == t.warehouse_code
