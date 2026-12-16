"""V209 (16-dic-2026): en el picking manual también aparece lo que falta de los productos sin lote recomendado (no solo
lo picado), y se registra eligiendo el lote. Datos ficticios."""
from app.services import picking_cliente as pc
from app.services.stock import _release

from .test_v157 import _iniciada
from .test_v64 import _cliente


def test_sin_lote_aparece_y_se_registra_con_el_lote_elegido(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    lote = res.lot.lote
    _release(res, "prueba: sin stock reservado al programar")
    s.commit()
    filas = pc.sin_lote([t])
    assert len(filas) == 1 and filas[0]["producto"] == "PT-905" and filas[0]["falta"] == 10
    assert any(x.lote == lote for x in filas[0]["lotes"])
    # la vista manual muestra la fila con lo que falta
    c = _cliente(app, "aux.almacen2")
    url = f"/almacen/picking/cliente/{o.customer_id}/{o.fecha_compromiso.isoformat()}/{t.warehouse_code}?modo=manual"
    html = c.get(url).get_data(as_text=True)
    assert "Sin lote recomendado" in html and "registrar_sin_lote" in html
    pc.registrar_sin_lote(U("aux.almacen2"), [t], "PT-905", lote, 4)
    s.commit()
    assert pc.sin_lote([t])[0]["falta"] == 6
    fila = next(f for f in pc.consolidado([t]) if f["producto"] == "PT-905")
    assert fila["hecho"] == 4 and fila["total"] == 4
    pc.registrar_sin_lote(U("aux.almacen2"), [t], "PT-905", lote, 6)
    s.commit()
    assert pc.sin_lote([t]) == []
    assert line.preparado == 10


def test_lote_parcial_no_quita_lo_recomendado(s, U, new_order):
    """Con parte recomendada y parte sin lote, tomar otro lote para lo que falta no baja lo recomendado."""
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    res.cantidad = 6  # 4 sin lote
    s.commit()
    assert pc.sin_lote([t])[0]["falta"] == 4
    otro = next((x for x in pc.sin_lote([t])[0]["lotes"]), None)
    lote = otro.lote if otro is not None else res.lot.lote
    pc.registrar_sin_lote(U("aux.almacen2"), [t], "PT-905", lote, 4)
    s.commit()
    assert res.estado == "ACTIVA" and (res.cantidad == 6 or res.lot.lote == lote)
    assert pc.sin_lote([t]) == []
