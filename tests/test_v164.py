"""V164 (14-dic-2026): una sola validación (la final del líder); el auxiliar entra directo a picar y pica todas las OV
del cliente juntas (escaneo y manual en la misma pantalla). Datos ficticios."""
from app.services import picking as pk
from app.services import picking_cliente as pc

from .test_v64 import _cliente


def _dos_ov(s, U, new_order):
    o1 = new_order([("PT-905", 4)])
    o2 = new_order([("PT-905", 3)])
    o2.customer_id, o2.fecha_compromiso = o1.customer_id, o1.fecha_compromiso
    s.commit()
    ts = pc.tareas(o1.customer_id, o1.fecha_compromiso, pk.tasks_of(o1)[0].warehouse_code)
    pc.asignar(U("lider.almacen"), ts, [U("aux.almacen2").id])
    pc.iniciar(U("aux.almacen2"), ts, "ini.jpg")
    s.commit()
    return o1, o2, ts


def test_sin_validacion_al_inicio_y_escaneo_reparte_entre_las_ov(s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)
    assert len(ts) == 2 and not o1.plan_picking_validado and not o2.plan_picking_validado
    lote = pc.consolidado(ts)[0]["lote"]
    r = pc.escaneo_sumar(U("aux.almacen2"), ts, "PT-905", lote, 5)  # se reparte: 4 a la 1.ª OV, 1 a la 2.ª
    assert r["picado"] == 5 and r["pedido"] == 7
    assert o1.lines[0].preparado == 4 and o2.lines[0].preparado == 1
    r = pc.escaneo_quitar(U("aux.almacen2"), ts, "PT-905", lote, 1)
    assert r["picado"] == 4 and o2.lines[0].preparado == 0
    pc.escaneo_sumar(U("aux.almacen2"), ts, "PT-905", lote, 3)
    assert pc.estado_escaneo(ts, "PT-905")["avance"] == 100
    out = pc.finalizar(U("aux.almacen2"), ts, "fin.jpg")
    assert set(out.values()) == {"POR_VALIDAR"}  # V183: todo picking terminado lo valida el líder (aunque coincida)
    for t in ts:
        __import__("app.services.picking_validacion", fromlist=["x"]).validar(t, U("lider.almacen"))
    assert o1.estado == "PREPARADA" and o2.estado == "PREPARADA"


def test_el_auxiliar_entra_directo_a_la_pantalla_conjunta(app, s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)
    c = _cliente(app, "aux.almacen2")
    r = c.get(f"/almacen/picking/{ts[0].id}")
    assert r.status_code == 302 and "/picking/cliente/" in r.headers["Location"]
    html = c.get(r.headers["Location"]).get_data(as_text=True)
    assert "Validar la planificación" not in html and 'id="formato"' in html and 'data-modo="escaneo"' in html
    assert 'id="v163-panel"' in html and "/escaneo" in html
    lote = pc.consolidado(ts)[0]["lote"]
    url = r.headers["Location"].split("#")[0] + "/escaneo"
    j = c.post(url, data={"accion": "sumar", "line_id": "PT-905", "lote": lote, "unidades": "2"}).get_json()
    assert j["ok"] and j["picado"] == 2
    # el líder sigue viendo la OV suelta (para validar al final)
    assert _cliente(app, "lider.almacen").get(f"/almacen/picking/{ts[0].id}").status_code == 200
