"""V196 (16-dic-2026): quienes validan validan (o devuelven) todo el despacho del cliente de una vez desde el picking
conjunto; la programación de picking muestra el avance % de cada cliente. Datos ficticios."""
from datetime import date

import pytest

from app.services import picking_cliente as pc
from app.services.core import BusinessError

from .test_v164 import _dos_ov
from .test_v64 import _cliente
from .test_web import csrf


def test_validar_todo_el_despacho(app, s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)
    lote = pc.consolidado(ts)[0]["lote"]
    pc.registrar(U("aux.almacen2"), ts, "PT-905", lote, 6)  # 4 + 2 de 3: la segunda incompleta
    pc.finalizar(U("aux.almacen2"), ts, "fin.jpg", "faltó 1", falta=True)
    s.commit()
    c = _cliente(app, "lider.almacen")
    url = f"/almacen/picking/cliente/{o1.customer_id}/{o1.fecha_compromiso.isoformat()}/{ts[0].warehouse_code}"
    html = c.get(url).get_data(as_text=True)
    assert "Validar todo el despacho (2 OV)" in html and 'name="fecha_faltante"' in html
    r = c.post(url, data={"_csrf": csrf(c, url), "accion": "validar_todas", "modo": "FALTANTE",
                          "fecha_faltante": date.today().isoformat(), "comentario": "ok"})
    assert r.status_code == 302
    s.expire_all()
    assert o1.estado == "PREPARADA" and o2.estado == "PREPARADA"
    from app.services import picking as pk
    assert len(pk.tasks_of(o2)) == 2  # el faltante de la segunda se vuelve a picar


def test_devolver_todo_y_avance_por_cliente(app, s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)
    lote = pc.consolidado(ts)[0]["lote"]
    pc.registrar(U("aux.almacen2"), ts, "PT-905", lote, 7)
    pc.finalizar(U("aux.almacen2"), ts, "fin.jpg")
    s.commit()
    with pytest.raises(BusinessError):
        pc.devolver_todas(U("lider.almacen"), ts, "")
    assert pc.devolver_todas(U("lider.almacen"), ts, "revisen el rack B") == 2
    s.commit()
    assert all(t.validacion_final["estado"] == "OBSERVADO" for t in ts)
    for t in ts:
        t.fecha = date.today()
    s.commit()
    html = _cliente(app, "jefe.operaciones").get("/almacen/picking").get_data(as_text=True)
    assert "v196-avance" in html and "100 %" in html


def test_v331_resumen_de_lo_picado_al_validar(app, s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)
    lote = pc.consolidado(ts)[0]["lote"]
    pc.registrar(U("aux.almacen2"), ts, "PT-905", lote, 6)
    pc.finalizar(U("aux.almacen2"), ts, "fin.jpg", "faltó 1", falta=True)
    s.commit()
    c = _cliente(app, "lider.almacen")
    url = f"/almacen/picking/cliente/{o1.customer_id}/{o1.fecha_compromiso.isoformat()}/{ts[0].warehouse_code}"
    html = c.get(url).get_data(as_text=True)
    assert html.count("Lo que picaron") == 2 and "v331-ok" in html and "v331-parcial" in html and lote in html
