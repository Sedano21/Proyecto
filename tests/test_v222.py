"""V222 (17-dic-2026): buscador por cliente y número de OV en «Preparación (picking)». Datos ficticios."""
from .test_v64 import _cliente


def test_buscador_por_cliente_y_ov(app, s, new_order):
    o = new_order([("PT-905", 5)])
    c = _cliente(app, "lider.almacen")
    h = c.get("/ov/preparacion").get_data(as_text=True)
    assert "Buscar cliente u OV" in h
    h = c.get(f"/ov/preparacion?q={o.numero}").get_data(as_text=True)
    assert 'value="' + o.numero + '"' in h
    h = c.get("/ov/preparacion?q=CLIENTE-QUE-NO-EXISTE-222").get_data(as_text=True)
    assert "Ningún cliente u OV coincide" in h
