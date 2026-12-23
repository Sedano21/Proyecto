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


def test_v347_una_sola_foto_para_dos_personas(app, s, U, new_order):
    from app.services import picking as pk
    o1, o2, ts = _dos_ov(s, U, new_order)
    a, b = U("aux.almacen2"), U("aux.almacen")
    for t in ts:  # OV repartidas: la primera para A, la segunda para B
        t.estado, t.foto_inicio = "PROGRAMADO", ""
    ts[0].asignados, ts[1].asignados = [a.id], [b.id]
    s.flush()
    pc.iniciar(a, ts, "ini.jpg")
    assert all(t.estado == "EN_PROCESO" and t.foto_inicio == "ini.jpg" for t in ts)
    # si B entra a un despacho ya iniciado por A (su OV aún programada), sigue al paso 2 sin foto
    ts[1].estado, ts[1].foto_inicio = "PROGRAMADO", ""
    s.flush()
    assert pc.unir_nuevas(b, ts) and ts[1].estado == "EN_PROCESO" and ts[1].foto_inicio == "ini.jpg"


def test_v348_avance_poco_no_es_cero(app, s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)
    o1.lines[0].cantidad = 1000
    o1.lines[0].preparado = 3  # 3 de 1003 = 0.3 %
    s.commit()
    c = _cliente(app, "lider.almacen")
    html = c.get("/almacen/picking").get_data(as_text=True)
    assert "0.3 %" in html and "prod.</small>" not in html  # sin «x/y prod.» (pedido del usuario)


def test_v349_lote_reservado_no_usado_no_se_muestra(app, s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)
    for t in ts:
        for l in t.order.lines:
            l.preparado = l.cantidad  # completo (como si se picara con otro lote)
    s.commit()
    c = _cliente(app, "lider.almacen")
    url = f"/almacen/picking/cliente/{o1.customer_id}/{o1.fecha_compromiso.isoformat()}/{ts[0].warehouse_code}?modo=manual"
    html = c.get(url).get_data(as_text=True)
    assert 'name="producto" value="PT-905"><input type="hidden" name="lote"' not in html


def test_v350_manual_muestra_el_lote_realmente_picado(app, s, U, new_order):
    from app.models import PickingRecord
    o1, o2, ts = _dos_ov(s, U, new_order)
    l = o1.lines[0]
    s.add(PickingRecord(order_id=o1.id, line_id=l.id, task_id=ts[0].id, lote="LOTEFICT99", cantidad=4,
                        user_id=U("aux.almacen2").id))
    l.preparado = 4
    s.commit()
    c = _cliente(app, "lider.almacen")
    url = f"/almacen/picking/cliente/{o1.customer_id}/{o1.fecha_compromiso.isoformat()}/{ts[0].warehouse_code}?modo=manual"
    html = c.get(url).get_data(as_text=True)
    assert "LOTEFICT99" in html
