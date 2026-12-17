"""V224 (17-dic-2026): el «Avance del picking por cliente» se puede achicar y solo muestra los despachos del mes.
Datos ficticios."""
from datetime import date, timedelta

from app.services import picking as pk
from app.views.almacen import _tablero_picking

from .test_v64 import _cliente


def test_solo_despachos_del_mes(app, s, U, new_order):
    o = new_order([("PT-905", 5)], dias=1)
    viejo = new_order([("PT-905", 5)], dias=-120)
    for x in (o, viejo):
        if not pk.tasks_of(x):
            pk.preschedule(x, U("lider.almacen"))
    s.commit()
    with app.test_request_context():
        tab = _tablero_picking(pk.tasks_of(o) + pk.tasks_of(viejo))
    fechas = {g["fecha"] for g in tab}
    assert all(f is None or f >= date.today() for f in fechas)  # V225: de hoy en adelante
    assert viejo.fecha_compromiso not in fechas
    h = _cliente(app, "lider.almacen").get("/almacen/picking").get_data(as_text=True)
    assert "Avance del picking por cliente" in h
