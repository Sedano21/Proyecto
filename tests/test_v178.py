"""V178 (15-dic-2026): OV que llegan a un picking conjunto ya iniciado se suman a él (se ven y se pican en la misma
pantalla); la programación muestra juntas todas las OV del mismo despacho; en «Lo picado con el escaneo» se ve cuánto se
picó de cada OV. Datos ficticios."""
from datetime import date

from app.services import picking as pk
from app.services import picking_cliente as pc

from .test_v64 import _cliente


def _iniciado_y_nueva(s, U, new_order):
    o1 = new_order([("PT-905", 4)])
    wh = pk.tasks_of(o1)[0].warehouse_code
    ts = pc.tareas(o1.customer_id, o1.fecha_compromiso, wh)
    pc.asignar(U("lider.almacen"), ts, [U("aux.almacen2").id])
    pc.iniciar(U("aux.almacen2"), ts, "ini.jpg")
    s.commit()
    o2 = new_order([("PT-905", 3)])  # llega después, otra fecha de picking y otra persona
    o2.customer_id, o2.fecha_compromiso = o1.customer_id, o1.fecha_compromiso
    t2 = pk.tasks_of(o2)[0]
    t2.asignados = [U("aux.almacen").id]
    t2.fecha = date.today()
    s.commit()
    return o1, o2, wh


def test_ov_nueva_se_suma_al_picking_iniciado(app, s, U, new_order):
    o1, o2, wh = _iniciado_y_nueva(s, U, new_order)
    t2 = pk.tasks_of(o2)[0]
    assert t2.estado == "PROGRAMADO"
    c = _cliente(app, "aux.almacen2")
    url = f"/almacen/picking/cliente/{o1.customer_id}/{o1.fecha_compromiso.isoformat()}/{wh}"
    html = c.get(url).get_data(as_text=True)
    s.expire_all()
    t2 = pk.tasks_of(o2)[0]
    assert t2.estado == "EN_PROCESO" and t2.foto_inicio == "ini.jpg" and U("aux.almacen2").id in t2.asignados
    assert o2.numero in html
    ts = pc.tareas(o1.customer_id, o1.fecha_compromiso, wh)
    lote = pc.consolidado(ts)[0]["lote"]
    j = c.post(url + "/escaneo", data={"accion": "sumar", "line_id": "PT-905", "lote": lote, "unidades": "6"}).get_json()
    assert j["ok"] and j["picado"] == 6 and j["por_ov"] == {o1.numero: 4, o2.numero: 2}


def test_solo_ver_no_une_ni_cambia(app, s, U, new_order):
    o1, o2, wh = _iniciado_y_nueva(s, U, new_order)
    # V347 (regla nueva del usuario): su OV del despacho ya iniciado por el compañero sigue al paso 2 sin otra foto,
    # sin cambiar a quién está asignada
    unidas = pc.unir_nuevas(U("aux.almacen"), pc.tareas(o1.customer_id, o1.fecha_compromiso, wh))
    t2 = pk.tasks_of(o2)[0]
    assert unidas == [t2] and t2.estado == "EN_PROCESO" and t2.foto_inicio == "ini.jpg" and t2.asignados == [U("aux.almacen").id]
    # alguien que no está en el despacho no une nada
    assert pc.unir_nuevas(U("aux.almacen2"), [t2]) == []


def test_programacion_muestra_todas_las_ov_del_despacho(app, s, U, new_order):
    from datetime import timedelta
    o1, o2, wh = _iniciado_y_nueva(s, U, new_order)
    t1 = pk.tasks_of(o1)[0]
    t1.fecha = date.today() - timedelta(days=1)  # el primero se programó otro día
    s.commit()
    c = _cliente(app, "aux.almacen")  # ve solo la OV nueva asignada a él…
    html = c.get("/almacen/picking").get_data(as_text=True)
    assert o2.numero in html and o1.numero in html  # …pero el despacho completo sale junto
    assert "de las 2 OV" in html
