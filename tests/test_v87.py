"""V87 (01-dic-2026): preprogramaciones (facturas de reserva) en preparación y picking; importaciones desde el
reporte RE001 (BD-IMPO). Solo datos ficticios."""
from datetime import date, timedelta

import pytest

from app.services.core import BusinessError

from .test_v64 import _cliente


def test_factura_de_reserva_aprobada_pasa_a_preparacion_y_picking(app, s, U, cust):
    from app.models import SapReserveInvoiceLine, SalesOrder
    from app.services import facturas_reserva as fr
    c = cust("20000000001")
    c.codigo_sap = "C20000000001"
    s.add(SapReserveInvoiceLine(clave="9001:0", numero="F001-900", docnum="900", fecha=date.today(),
                                fecha_entrega=date.today() + timedelta(days=2), cliente=c.nombre, codigo_cliente="C20000000001",
                                ov_numero="1999001", product_code="PT-901", descripcion="DEMO", cantidad=5, pendiente=5,
                                vigente=True, aprobacion={"estado": "APROBADA"}))
    s.commit()
    assert "F001-900" in fr.por_preparar()
    html = _cliente(app, "lider.almacen").get("/ov/preparacion").get_data(as_text=True)
    assert "facturas de reserva por entregar" in html and "F001-900" in html
    with pytest.raises(BusinessError):
        fr.crear_ov_entrega(U("vendedor1"), "F001-900")
    o = fr.crear_ov_entrega(U("lider.almacen"), "F001-900")
    s.commit()
    assert o.numero == "FR-F001-900" and o.origen == "RESERVA_SAP" and o.lines[0].cantidad == 5
    assert "F001-900" not in fr.por_preparar()
    with pytest.raises(BusinessError):
        fr.crear_ov_entrega(U("lider.almacen"), "F001-900")
    from app.services.orders import preparation_queue, ready_for_preparation
    assert ready_for_preparation(o) and o in preparation_queue()
    assert s.query(SalesOrder).filter_by(numero="FR-F001-900").count() == 1


def test_ov_lista_sin_picking_se_programa(app, s, U, new_order):
    from app.models import PickingTask
    from app.services import picking as pk
    from app.services.orders import ready_for_preparation
    o = new_order([("PT-901", 2)])
    for t in pk.tasks_of(o):
        s.delete(t)
    s.commit()
    c = _cliente(app, "lider.almacen")
    html = c.get("/almacen/picking").get_data(as_text=True)
    assert ready_for_preparation(o)
    if True:
        assert "OV listas sin picking programado" in html and o.numero in html
        tok = __import__("re").search(r'name="_csrf" value="([^"]+)"', html).group(1)
        c.post("/almacen/picking/preprogramar", data={"oid": o.id, "_csrf": tok})
        s.expire_all()
        assert s.query(PickingTask).filter_by(order_id=o.id).count() >= 1
