"""V153 (10-dic-2026): en el consolidado del picking, cada cliente tiene el botón «Asignar auxiliares» con el mismo
modal de Programación de picking. Datos ficticios."""
import re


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
    accion = re.search(r'action="(/almacen/picking/cliente/[^"]+)"', html).group(1)
    tok = re.search(r'name="_csrf" value="([^"]+)"', html).group(1)
    aux = U("aux.almacen")
    r = c.post(accion, data={"_csrf": tok, "accion": "asignar", "persona": str(aux.id),
                             "volver": f"/almacen/consolidado?fecha={man.isoformat()}"})
    assert r.status_code == 302 and "/almacen/consolidado" in r.headers["Location"]
    s.expire_all()
    assert any(aux.id in (t.asignados or []) for t in s.query(PickingTask).filter_by(order_id=o.id))
    c2 = app.test_client()
    login(c2, "asist.calidad")  # solo ve el picking: sin botón
    assert "Asignar auxiliares" not in c2.get(f"/almacen/consolidado?fecha={man.isoformat()}").get_data(as_text=True)
