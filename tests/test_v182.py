"""V182 (15-dic-2026): en la programación de picking, debajo del estado de cada OV se ve cómo quedó la validación
final (por validar, devuelto, coincide sin revisión o validado por quién). Datos ficticios."""
from datetime import date

from app.services import picking as pk
from app.services import picking_validacion as pv

from .test_v157 import _iniciada
from .test_v64 import _cliente


def test_programacion_muestra_la_validacion(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    t.fecha = date.today()
    s.commit()
    c = _cliente(app, "lider.almacen")
    assert "aún no marcan «Todo listo»" in c.get("/almacen/picking").get_data(as_text=True)
    pk.record(t, U("aux.almacen2"), line.id, 6, res.lot.lote)
    pk.finish(t, U("aux.almacen2"), "fin.jpg", "solo había 6", "INCOMPLETO")
    s.commit()
    assert "por validar" in c.get("/almacen/picking").get_data(as_text=True)
    pv.validar(t, U("lider.almacen"), date.today(), "ok")
    s.commit()
    assert f"validado por {U('lider.almacen').nombre}" in c.get("/almacen/picking").get_data(as_text=True)
