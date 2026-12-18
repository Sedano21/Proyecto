"""V245 (18-dic-2026): «en proceso solo es cuando están picando activamente»: el auxiliar cerró → «Cerrado completo /
incompleto · por validar» (aunque la tarea siga abierta esperando al validador); validado → «Completo / Incompleto ·
validado»; devuelto, reabierto y OV aún por picar del mismo despacho. Datos ficticios."""
from app.services import picking as pk

from .test_v157 import _iniciada
from .test_v236 import _estado
from .test_v64 import _cliente


def test_cerrado_por_el_auxiliar_no_es_en_proceso(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pk.record(t, U("aux.almacen2"), line.id, 4, res.lot.lote)
    pk.finish(t, U("aux.almacen2"), "fin.jpg", "no se encontró el resto", declarado="INCOMPLETO")
    s.commit()
    assert t.estado != "LISTO"  # sigue abierta esperando al validador…
    assert _estado(app, t)["estado"] == "CERRADO_INCOMPLETO"  # …pero ya no es «en proceso»
    html = _cliente(app, "lider.almacen").get(f"/almacen/picking?fecha={t.fecha.isoformat()}").get_data(as_text=True)
    assert "Cerrado incompleto · por validar" in html and "Picando ahora" not in html


def test_cerrado_completo_y_validado(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pk.record(t, U("aux.almacen2"), line.id, 10, res.lot.lote)
    pk.finish(t, U("aux.almacen2"), "fin.jpg")
    s.commit()
    assert _estado(app, t)["estado"] == "CERRADO"
    t.validacion_final = {"estado": "VALIDADO"}
    t.estado = "LISTO"
    s.commit()
    assert _estado(app, t)["estado"] == "VALIDADO"
    html = _cliente(app, "lider.almacen").get(f"/almacen/picking?fecha={t.fecha.isoformat()}").get_data(as_text=True)
    assert "Completo · validado" in html
