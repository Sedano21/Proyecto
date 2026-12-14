"""V165 (14-dic-2026): lo ideal es un solo lote por producto, pero si el reservado se acaba se completa con otro lote del
mismo producto (motivo «se acabó el lote reservado»); lo ya picado no se borra y el líder lo revisa al final. Datos
ficticios."""
from datetime import date, timedelta

from app.models import PickingRecord, StockLot
from app.services import picking as pk
from app.services import picking_cliente as pc

from .test_v157 import _iniciada
from .test_v64 import _cliente


def _otro(s, res):
    x = StockLot(product_code="PT-905", lote="L905V165", warehouse_code=res.lot.warehouse_code, cantidad=500,
                 estado="DISPONIBLE", fecha_venc=date.today() + timedelta(days=400), fecha_fab=date.today(), verificado=True)
    s.add(x)
    s.commit()
    return x


def test_completar_con_otro_lote_sin_borrar_lo_picado(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=6)
    otro = _otro(s, res)
    aux = U("aux.almacen2")
    lote_a = res.lot.lote
    pk.escaneo_sumar(t, aux, line.id, lote_a, 3)  # del reservado solo había 3
    pk.change_lot(t, aux, res.id, otro.id, 3, "LOTE_AGOTADO", "del lote reservado solo había 3")
    pk.escaneo_sumar(t, aux, line.id, "L905V165", 3)
    s.commit()
    recs = {r.lote: r.cantidad for r in s.query(PickingRecord).filter_by(task_id=t.id)}
    assert recs == {lote_a: 3, "L905V165": 3}  # lo picado del primer lote sigue registrado
    assert pk.finish(t, aux, "fin.jpg") == "POR_VALIDAR"
    assert t.validacion_final["diferencias"][0]["tipo"] == "LOTE_CAMBIADO"
    assert "Se acabó el lote reservado" in t.validacion_final["diferencias"][0]["detalle"]


def test_pantalla_conjunta_ofrece_completar_con_otro_lote(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=6)
    _otro(s, res)
    url = f"/almacen/picking/cliente/{o.customer_id}/{o.fecha_compromiso.isoformat()}/{t.warehouse_code}?modo=manual"
    html = _cliente(app, "aux.almacen2").get(url).get_data(as_text=True)
    assert "Completar con otro lote" in html and "L905V165" in html and 'value="LOTE_AGOTADO" selected' in html
