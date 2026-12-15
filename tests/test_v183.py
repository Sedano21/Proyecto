"""V183 (15-dic-2026): «por seguridad» todo picking marcado «Todo listo» lo valida el Líder Operativo (o quien valida),
aunque coincida con lo asignado. Datos ficticios."""
from app import catalogs as C
from app.services import picking as pk
from app.services import picking_validacion as pv

from .conftest import alerts_of
from .test_v157 import _iniciada
from .test_v64 import _cliente


def test_aunque_coincida_queda_por_validar(app, s, U, new_order):
    assert next(p for p in C.PARAMS if p[0] == "picking_validar_siempre")[1] is True
    o, t, line, res = _iniciada(s, U, new_order)
    pk.record(t, U("aux.almacen2"), line.id, res.cantidad, res.lot.lote)
    assert pk.finish(t, U("aux.almacen2"), "fin.jpg") == "POR_VALIDAR"
    s.commit()
    assert t.estado == "EN_PROCESO" and o.estado != "PREPARADA" and t.validacion_final["coincide"]
    a = alerts_of(s, "PICKING_POR_VALIDAR", o.id)
    assert a and "coincide con lo asignado" in a[0].titulo and a[0].prioridad != "ALTA"
    html = _cliente(app, "lider.almacen").get(f"/almacen/picking/{t.id}").get_data(as_text=True)
    assert "Coincide con lo asignado · confirme" in html
    pv.validar(t, U("lider.almacen"))
    s.commit()
    assert t.estado == "LISTO" and o.estado == "PREPARADA" and o.preguia
