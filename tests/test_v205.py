"""V205 (16-dic-2026): los cambios de cantidades y productos de SAP se aplican a la OV; con el picking iniciado salen
aviso rojo en el picking y alerta urgente, nunca por debajo de lo picado (devolver al rack); reporte de cambios.
Datos ficticios."""
from app.services import ov_cambios_sap as ocs
from app.services import picking as pk

from .conftest import alerts_of
from .test_v157 import _iniciada
from .test_v64 import _cliente
from .test_web import csrf


def _lineas(o, **cant):
    return [{"product_code": k.replace("_", "-"), "cantidad": v, "precio_unitario": 10.0} for k, v in cant.items()]


def test_sin_picking_se_aplica_y_va_al_reporte(app, s, U, new_order):
    o = new_order([("PT-905", 10)])
    r = ocs.aplicar(o, None, _lineas(o, PT_905=14), origen="prueba")
    s.commit()
    assert r and not r["picking_iniciado"] and o.lines[0].cantidad == 14
    assert not alerts_of(s, "OV_CAMBIO_SAP_PICKING", o.id)
    filas = ocs.reporte(q=o.numero)
    assert filas and filas[0]["tipo"] == "AUMENTO" and filas[0]["antes"] == 10 and filas[0]["despues"] == 14
    assert ocs.aplicar(o, None, _lineas(o, PT_905=14)) is None  # sin diferencia


def test_con_picking_iniciado_aviso_alerta_y_no_baja_de_lo_picado(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pk.record(t, U("aux.almacen2"), line.id, 8, res.lot.lote)
    s.commit()
    o.preguia = {"estado": "POR_VALIDAR", "items": []}  # V237: la regla de V205 (no bajar de lo picado) queda con pre-guía
    s.commit()
    r = ocs.aplicar(o, None, _lineas(o, PT_905=5), origen="prueba")  # SAP bajó a 5 pero ya se picaron 8
    s.commit()
    assert r["picking_iniciado"] and r["cambios"][0]["devolver"] == 3
    assert line.cantidad == 8  # no por debajo de lo picado
    assert alerts_of(s, "OV_CAMBIO_SAP_PICKING", o.id)
    c = _cliente(app, "lider.almacen")
    html = c.get(f"/almacen/picking/{t.id}").get_data(as_text=True)
    assert "LA OV CAMBIÓ EN SAP CON EL PICKING INICIADO" in html and "DEVOLVER 3" in html
    aid = ocs.pendientes([o])[0].id
    rr = c.post(f"/almacen/ov-cambio-sap/{aid}/visto", data={"_csrf": csrf(c, f"/almacen/picking/{t.id}"),
                                                              "volver": f"/almacen/picking/{t.id}"})
    assert rr.status_code == 302
    s.expire_all()
    assert not ocs.pendientes([o])
    html = c.get("/almacen/cambios-sap-ov").get_data(as_text=True)
    assert "Cambios de SAP en las OV" in html and o.numero in html
    assert c.get("/almacen/cambios-sap-ov?excel=1").status_code == 200
