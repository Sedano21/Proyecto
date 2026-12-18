"""V242 (18-dic-2026): en la lista de OV se ve la hora en que la OV se subió (de SAP) o se registró en el módulo, no solo
la fecha de emisión. Datos ficticios."""
from .test_v64 import _cliente


def test_lista_de_ov_con_hora(app, s, U, new_order):
    o = new_order([("PT-905", 2)])
    c = _cliente(app, "coord.ventas")
    html = c.get("/ov/").get_data(as_text=True)
    assert f"registrada {o.creado_ts:%d/%m %H:%M}" in html or f"subida {o.creado_ts:%d/%m %H:%M}" in html
