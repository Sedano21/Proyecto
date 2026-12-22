"""V298: en Pendiente por producto, las OV de «Por fecha de entrega» y «A qué clientes» se pueden abrir."""


def test_ov_con_enlace_en_pendiente_por_producto(app, s, U, new_order):
    from .test_web import login
    o = new_order([("PT-905", 5)], dias=2)
    s.commit()
    c = app.test_client(); login(c, "jefe.operaciones")
    from flask import url_for
    with app.test_request_context():
        url = url_for("alm.pending_by_product")
        ov_url = url_for("com.order_detail", oid=o.id)
    h = c.get(url).get_data(as_text=True)
    assert f'href="{ov_url}"' in h and (o.sap_docnum or o.numero) in h
