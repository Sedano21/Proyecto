"""V153/V154 (10-dic-2026): en el consolidado del picking, TODOS los clientes tienen el botón «Asignar auxiliares» con
el mismo modal de Programación de picking; si una OV aún no tiene tarea de picking (p. ej. va sin reserva), se crea al
asignar. Datos ficticios."""
import re


def _form(html):
    tok = re.search(r'name="_csrf" value="([^"]+)"', html).group(1)
    return tok


def test_boton_y_modal_de_asignacion_en_el_consolidado(app, s, U, new_order):
    from app.models import PickingTask
    from .test_web import login
    from .test_v105 import _manana
    man = _manana()
    o = new_order([("PT-901", 3)])
    o.fecha_compromiso = man
    s.add(PickingTask(order_id=o.id, warehouse_code="ALM-001", fecha=man, estado="PROGRAMADO"))
    s.commit()
    c = app.test_client()
    login(c, "lider.almacen")
    html = c.get(f"/almacen/consolidado?fecha={man.isoformat()}").get_data(as_text=True)
    assert "Asignar auxiliares" in html and "Asignar picking ·" in html and 'name="persona"' in html
    aux = U("aux.almacen")
    r = c.post("/almacen/consolidado/asignar", data={"_csrf": _form(html), "ov": o.numero, "persona": str(aux.id),
                                                      "volver": f"/almacen/consolidado?fecha={man.isoformat()}"})
    assert r.status_code == 302 and "/almacen/consolidado" in r.headers["Location"]
    s.expire_all()
    assert any(aux.id in (t.asignados or []) for t in s.query(PickingTask).filter_by(order_id=o.id))
    c2 = app.test_client()
    login(c2, "asist.calidad")  # solo ve el picking: sin botón
    assert "Asignar auxiliares" not in c2.get(f"/almacen/consolidado?fecha={man.isoformat()}").get_data(as_text=True)


def test_todos_los_clientes_tienen_el_boton_aunque_la_ov_no_tenga_tarea(app, s, U, new_order):
    from app.models import PickingTask
    from app.services import picking as pk
    from .test_web import login
    from .test_v105 import _manana
    man = _manana()
    o = new_order([("PT-901", 3)])
    o.fecha_compromiso = man
    for t in pk.tasks_of(o):  # sin picking programado (p. ej. va sin reserva)
        s.delete(t)
    s.commit()
    c = app.test_client()
    login(c, "lider.almacen")
    html = c.get(f"/almacen/consolidado?fecha={man.isoformat()}").get_data(as_text=True)
    n_clientes = html.count('<div class="card"><div class="card-head"><h3>')
    assert n_clientes >= 1 and html.count("Asignar auxiliares") >= n_clientes
    aux = U("aux.almacen")
    r = c.post("/almacen/consolidado/asignar", data={"_csrf": _form(html), "ov": o.numero, "persona": str(aux.id),
                                                      "almacen": aux.almacen or "ALM-001"})
    assert r.status_code == 302
    s.expire_all()
    ts = s.query(PickingTask).filter_by(order_id=o.id).all()
    assert ts and all(aux.id in (t.asignados or []) for t in ts)
