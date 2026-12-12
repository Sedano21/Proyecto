"""V162 (12-dic-2026): al cambiar de lote la FP y la FV se completan solas (sin tocar el lote elegido) y «Marcar listo»
está bloqueado mientras falte picar: se declara si la OV sale con menos productos o si no sale. Datos ficticios."""
import pytest

from app.services import picking as pk
from app.services import picking_cliente as pc
from app.services.core import BusinessError

from .test_v157 import _iniciada
from .test_v64 import _cliente


def test_fechas_del_lote_se_completan_en_las_casillas(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order)
    html = _cliente(app, "lider.almacen").get(f"/almacen/picking/{t.id}").get_data(as_text=True)
    assert "querySelector('input[data-fp]')" in html and "querySelector('[data-fp]')" not in html


def test_marcar_listo_bloqueado_y_declarar_lo_que_falta(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    html = _cliente(app, "lider.almacen").get(f"/almacen/picking/{t.id}").get_data(as_text=True)
    assert "<b>Bloqueado:</b>" in html and 'value="NO_SALE"' in html  # nada picado: «la OV no sale»
    with pytest.raises(BusinessError, match="falta picar"):
        pk.finish(t, U("aux.almacen2"), "fin.jpg", "listo")
    with pytest.raises(BusinessError, match="No se picó nada"):
        pk.finish(t, U("aux.almacen2"), "fin.jpg", "faltó", "INCOMPLETO")
    pk.record(t, U("aux.almacen2"), line.id, 3, res.lot.lote)
    s.commit()
    html = _cliente(app, "lider.almacen").get(f"/almacen/picking/{t.id}").get_data(as_text=True)
    assert 'value="INCOMPLETO"' in html
    with pytest.raises(BusinessError, match="Ya se picó parte"):
        pk.finish(t, U("aux.almacen2"), "", "nada", "NO_SALE")
    with pytest.raises(BusinessError, match="foto"):
        pk.finish(t, U("aux.almacen2"), "", "faltó", "INCOMPLETO")
    assert pk.finish(t, U("aux.almacen2"), "fin.jpg", "solo 3 en el rack", "INCOMPLETO") == "POR_VALIDAR"
    assert t.validacion_final["declarado"] == "INCOMPLETO"


def test_consolidado_declara_cada_ov_segun_lo_picado(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    with pytest.raises(BusinessError, match="falta picar"):
        pc.finalizar(U("aux.almacen2"), [t], "fin.jpg", "listo")
    out = pc.finalizar(U("aux.almacen2"), [t], "", "no había producto", falta=True)
    assert out[o.numero] == "POR_VALIDAR" and t.validacion_final["declarado"] == "NO_SALE"
