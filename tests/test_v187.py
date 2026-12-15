"""V187 (15-dic-2026): picking parcial: el faltante sigue en la misma OV. Quien valida elige la fecha para volver a
picarlo (hasta la fecha de despacho); sale la guía de lo picado y Distribución hace guía aparte de lo que faltaba. Si la
OV sale sin su faltante, pasa a OV de saldo. Datos ficticios."""
from datetime import date, timedelta

import pytest

from app.services import guides
from app.services import picking as pk
from app.services import picking_validacion as pv
from app.services.core import BusinessError

from .test_v157 import _iniciada
from .test_v64 import _cliente


def _parcial(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pk.record(t, U("aux.almacen2"), line.id, 6, res.lot.lote)
    assert pk.finish(t, U("aux.almacen2"), "fin.jpg", "solo había 6 en el rack", "INCOMPLETO") == "POR_VALIDAR"
    s.commit()
    return o, t, line, res


def test_faltante_en_la_misma_ov_y_guia_aparte(app, s, U, new_order):
    o, t, line, res = _parcial(s, U, new_order)
    with pytest.raises(BusinessError, match="fecha"):
        pv.validar(t, U("lider.almacen"), faltante=True)
    with pytest.raises(BusinessError, match="hasta esa fecha"):
        pv.validar(t, U("lider.almacen"), faltante=True, fecha_faltante=o.fecha_compromiso + timedelta(days=1))
    pv.validar(t, U("lider.almacen"), comentario="llega más producción", faltante=True, fecha_faltante=date.today())
    s.commit()
    assert o.decision_parcial != "APROBADA" and o.estado == "PREPARADA"
    pg1 = o.preguia
    assert pg1["items"][0]["preparado"] == 6 and "guía aparte" in pg1["diferencias"][0]
    ts = pk.tasks_of(o)
    assert len(ts) == 2 and ts[1].estado == "PROGRAMADO" and ts[1].fecha == date.today()
    assert sum(r.cantidad for r in line.reservations if r.estado == "ACTIVA") >= 6
    # Distribución valida la guía de lo picado
    guides.validate(U("coord.distribucion"), o, True, "sale lo picado; el resto en guía aparte")
    s.commit()
    assert o.preguia["estado"] == "VALIDADA"
    # se vuelve a picar el faltante en la misma OV
    t2 = ts[1]
    pk.start(t2, U("aux.almacen2"), "ini2.jpg")
    otro = next(r for r in line.reservations if r.estado == "ACTIVA" and r.lot_id != res.lot_id) if any(
        r.estado == "ACTIVA" and r.lot_id != res.lot_id for r in line.reservations) else None
    lote2 = otro.lot.lote if otro else res.lot.lote
    pk.escaneo_sumar(t2, U("aux.almacen2"), line.id, lote2, 4)
    assert line.preparado == 10 and pv.avance(o) == 100
    assert pk.finish(t2, U("aux.almacen2"), "fin2.jpg") == "POR_VALIDAR"
    pv.validar(t2, U("lider.almacen"))
    s.commit()
    pg2 = o.preguia
    assert pg2["estado"] == "POR_VALIDAR" and pg2.get("n") == 2 and len(pg2["anteriores"]) == 1
    assert pg2["items"][0]["preparado"] == 4 and pg2["items"][0]["pedido"] == 4 and not pg2["diferencias"]
    assert sum(x["cantidad"] for x in pg2["items"][0]["lotes"]) == 4


def test_pantalla_del_lider_ofrece_faltante_o_saldo(app, s, U, new_order):
    o, t, line, res = _parcial(s, U, new_order)
    html = _cliente(app, "lider.almacen").get(f"/almacen/picking/{t.id}").get_data(as_text=True)
    assert 'value="FALTANTE"' in html and 'value="SALDO"' in html and 'name="fecha_faltante"' in html


def test_saldo_en_otra_ov_sigue_igual(s, U, new_order):
    o, t, line, res = _parcial(s, U, new_order)
    pv.validar(t, U("lider.almacen"), date.today() + timedelta(days=2))
    s.commit()
    assert o.decision_parcial == "APROBADA" and len(pk.tasks_of(o)) == 1


def test_si_sale_sin_el_faltante_pasa_a_saldo(s, U, new_order):
    from app.services.distribution import _faltante_sin_picar

    class R:
        advertencias = []
    o, t, line, res = _parcial(s, U, new_order)
    pv.validar(t, U("lider.almacen"), faltante=True, fecha_faltante=date.today())
    s.commit()
    ruta = R()
    assert _faltante_sin_picar(o, U("lider.almacen"), ruta)
    assert o.decision_parcial == "APROBADA" and all(x.estado == "LISTO" for x in pk.tasks_of(o))
    assert "sin su faltante" in ruta.advertencias[0]
