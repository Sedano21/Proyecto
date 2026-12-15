"""V179 (15-dic-2026): la lista «Preparación (picking)» muestra también las OV que subieron o se actualizaron tarde y ya
tienen su picking programado aunque la cobertura no esté completa (se pica lo que hay, V169), igual que la programación
y el picking conjunto; el avance es lo picado frente a lo pedido. Datos ficticios."""
from app.services import orders as osvc
from app.services import picking as pk
from app.services.stock import _release

from .test_v64 import _cliente


def test_ov_con_picking_y_cobertura_incompleta_sale_en_preparacion(app, s, U, new_order):
    o = new_order([("PT-905", 10)])
    assert pk.tasks_of(o)
    for l in o.lines:
        for r in list(l.reservations):
            if r.estado == "ACTIVA":
                _release(r, "prueba: la OV se actualizó tarde y quedó sin reserva")
    o.estado_stock = "INCOMPLETA"
    s.commit()
    assert not osvc.ready_for_preparation(o) and osvc.puede_picar(o)
    assert o not in osvc.preparation_queue()  # la cola de siempre (OV sin programar) no cambia
    assert o in osvc.preparation_queue(con_picking=True)
    html = _cliente(app, "lider.almacen").get("/ov/preparacion").get_data(as_text=True)
    assert o.numero in html


def test_ov_sin_picking_ni_cobertura_no_sale(app, s, U, new_order):
    o = new_order([("PT-905", 10)])
    for t in pk.tasks_of(o):
        s.delete(t)
    for l in o.lines:
        for r in list(l.reservations):
            if r.estado == "ACTIVA":
                _release(r, "prueba")
    o.estado_stock = "SIN_STOCK"
    s.commit()
    assert o not in osvc.preparation_queue(con_picking=True)
