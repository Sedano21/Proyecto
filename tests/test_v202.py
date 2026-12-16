"""V202 (16-dic-2026): la OV toma la fecha de despacho que Comercial cambió en SAP (y su picking no iniciado se mueve);
las OV con cobertura incompleta también tienen picking programado, así la programación tiene todas las OV del despacho.
Datos ficticios."""
from datetime import date, timedelta

from app.models import SapOrderLine
from app.services import ov_sap
from app.services import picking as pk

from .conftest import alerts_of


def _sap(s, o, fecha, estado="ABIERTA"):
    for l in o.lines:
        s.add(SapOrderLine(docnum=o.numero, clase="VENTA", serie="", fecha=date.today(), fecha_entrega=fecha,
                           cliente=o.customer.nombre, estado=estado, product_code=l.product_code, descripcion="",
                           cantidad=l.cantidad, entregado=0, linea_cerrada=False))
    s.commit()


def test_fecha_de_despacho_cambiada_en_sap(app, s, U, new_order):
    o = new_order([("PT-905", 5)])
    t = pk.tasks_of(o)[0]
    nueva = o.fecha_compromiso + timedelta(days=2)
    _sap(s, o, nueva)
    r = ov_sap.sincronizar(None, [o])
    s.commit()
    assert o.numero in r["fechas"] and o.fecha_compromiso == nueva
    assert t.fecha >= o.fecha_compromiso - timedelta(days=3) and t.estado == "PROGRAMADO"
    assert alerts_of(s, "OV_FECHA_CAMBIADA_SAP", o.id)
    assert ov_sap.sincronizar(None, [o])["fechas"] == []  # ya igual: no repite


def test_ov_con_cobertura_incompleta_tiene_picking(app, s, U, new_order):
    from app.services.stock import _release
    o = new_order([("PT-905", 5)])
    for t in pk.tasks_of(o):
        s.delete(t)
    for l in o.lines:
        for r in list(l.reservations):
            if r.estado == "ACTIVA":
                _release(r, "prueba: sin stock reservado")
    o.estado_stock = "SIN_STOCK"
    s.commit()
    assert o.estado in ("EVALUADA", "EN_PREPARACION") and not pk.tasks_of(o)
    assert pk.programar_pendientes(None, dias=30) >= 1
    s.commit()
    ts = pk.tasks_of(o)
    assert ts and ts[0].warehouse_code  # el almacén principal del producto


def test_asignar_por_ov(app, s, U, new_order):
    from app.services import picking_cliente as pc
    from .test_v64 import _cliente
    from .test_web import csrf
    o1 = new_order([("PT-905", 2)])
    o2 = new_order([("PT-905", 3)])
    o2.customer_id, o2.fecha_compromiso = o1.customer_id, o1.fecha_compromiso
    s.commit()
    ts = pc.tareas(o1.customer_id, o1.fecha_compromiso, pk.tasks_of(o1)[0].warehouse_code)
    t1 = next(t for t in ts if t.order_id == o1.id)
    t2 = next(t for t in ts if t.order_id == o2.id)
    for t in ts:
        t.fecha = date.today()
    s.commit()
    c = _cliente(app, "lider.almacen")
    html = c.get("/almacen/picking").get_data(as_text=True)
    assert 'name="tid"' in html
    url = f"/almacen/picking/cliente/{o1.customer_id}/{o1.fecha_compromiso.isoformat()}/{t1.warehouse_code}"
    r = c.post(url, data={"_csrf": csrf(c, "/almacen/picking"), "accion": "asignar", "persona": U("aux.almacen2").id,
                          "con_tid": "1", "tid": t1.id})
    assert r.status_code == 302
    r = c.post(url, data={"_csrf": csrf(c, "/almacen/picking"), "accion": "asignar", "persona": U("aux.almacen3").id,
                          "con_tid": "1", "tid": t2.id})
    s.expire_all()
    assert t1.asignados == [U("aux.almacen2").id] and t2.asignados == [U("aux.almacen3").id]
