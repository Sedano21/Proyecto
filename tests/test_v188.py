"""V188 (15-dic-2026): en Stock, «Reservado» es solo lo ya picado (se reserva al picar en tiempo real); lo solo
recomendado al evaluar la OV no aparta el stock: cuenta como libre y se muestra aparte. Datos ficticios."""
from app.services import picking as pk
from app.services.stock import libre_real, product_stock_summary, recomendado_qty, reservado_picado

from .test_v157 import _iniciada
from .test_v64 import _cliente


def test_reservado_solo_lo_picado(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    lot = res.lot
    assert recomendado_qty(lot) >= 10 and reservado_picado(lot) == 0
    assert libre_real(lot) >= 10
    antes = product_stock_summary(lot.product_code)
    pk.record(t, U("aux.almacen2"), line.id, 4, lot.lote)
    s.commit()
    assert reservado_picado(lot) == 4 and recomendado_qty(lot) == 6
    despues = product_stock_summary(lot.product_code)
    assert despues["RESERVADO"] - antes["RESERVADO"] == 4
    html = _cliente(app, "lider.almacen").get(f"/almacen/stock?q={lot.lote}").get_data(as_text=True)
    assert "recom." in html
