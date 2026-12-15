"""V186 (15-dic-2026): una sola pre-guía (y una sola guía) por cliente, fecha de despacho y almacén: Distribución ve
todas las OV del despacho juntas y las valida de una vez. Datos ficticios."""
import pytest

from app.services import guides
from app.services import picking as pk
from app.services import picking_cliente as pc
from app.services import picking_validacion as pv
from app.services.core import BusinessError

from .test_v164 import _dos_ov
from .test_v64 import _cliente


def _listas(s, U, ts):
    for f in pc.consolidado(ts):
        pc.registrar(U("aux.almacen2"), ts, f["producto"], f["lote"], f["pendiente"])
    pc.finalizar(U("aux.almacen2"), ts, "fin.jpg")
    for t in ts:
        pv.validar(t, U("lider.almacen"))
    s.commit()


def test_una_preguia_por_despacho_del_cliente(app, s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)
    _listas(s, U, ts)
    grs = [g for g in guides.grupos_pendientes() if g["customer"].id == o1.customer_id]
    assert len(grs) == 1 and {o.numero for o in grs[0]["ordenes"]} == {o1.numero, o2.numero}
    html = _cliente(app, "asist.distribucion").get("/distribucion/preguias").get_data(as_text=True)
    assert "2 OV en una sola guía" in html and "Validar la guía del despacho" in html
    guides.validate_group(U("coord.distribucion"), grs[0]["clave"], True, "ok")
    s.commit()
    assert o1.preguia["estado"] == "VALIDADA" and o2.preguia["estado"] == "VALIDADA"


def test_ov_aun_en_picking_pide_motivo(app, s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)
    t1 = pk.tasks_of(o1)[0]
    lote = pc.consolidado([t1])[0]["lote"]
    pc.registrar(U("aux.almacen2"), [t1], "PT-905", lote, 4)
    pc.finalizar(U("aux.almacen2"), [t1], "fin.jpg")
    pv.validar(t1, U("lider.almacen"))
    s.commit()
    gr = next(g for g in guides.grupos_pendientes() if g["customer"].id == o1.customer_id)
    assert [o.numero for o in gr["ordenes"]] == [o1.numero] and [t.order.numero for t in gr["en_picking"]] == [o2.numero]
    with pytest.raises(BusinessError, match="en picking"):
        guides.validate_group(U("coord.distribucion"), gr["clave"], True, "")
    guides.validate_group(U("coord.distribucion"), gr["clave"], True, "la otra OV sale mañana")
    s.commit()
    assert o1.preguia["estado"] == "VALIDADA"
