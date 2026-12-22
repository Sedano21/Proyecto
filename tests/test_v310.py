"""V310: las facturas de SAP de una OV salen aunque solo estén relacionadas con la guía o con la OC. Datos ficticios."""
from datetime import date


def test_facturas_por_ov_guia_u_oc(app, s, U):
    from app.models import SapBilling, SapMovement, SapOrderLine
    from app.services import despachos_sap
    hoy = date.today()
    s.add(SapOrderLine(docnum="800777", product_code="PT-905", cantidad=10, entregado=10, total=100, fecha=hoy,
                       fecha_entrega=hoy, estado="CERRADA", cliente="CLIENTE FICTICIO S.A.C."))
    s.add(SapMovement(clave="GUIA:5555:0", tipo="GUIA", docentry=5555, documento="T001-36432", fecha=hoy,
                      ov_numero="800777", product_code="PT-905", cantidad=10, cliente="CLIENTE FICTICIO S.A.C."))
    # factura copiada de la guía (sin la OV en sus líneas)
    s.add(SapBilling(clave="FACTURA:1", tipo="FACTURA", numero="F001-100", fecha=hoy, cliente="CLIENTE FICTICIO S.A.C.",
                     total=118, igv=18, origenes={"guias": [5555], "ovs": [], "leido": True}))
    # otra sin nada en común
    s.add(SapBilling(clave="FACTURA:2", tipo="FACTURA", numero="F001-101", fecha=hoy, cliente="OTRO CLIENTE",
                     total=50, igv=0, origenes={"guias": [9999], "ovs": ["123"], "leido": True}))
    s.commit()
    r = despachos_sap.conciliar_historial(situacion="TODAS")
    f = next(x for x in r["filas"] if x["ov"] == "800777")
    assert f["facturas"] == ["F001-100"]
    from app.services.facturacion_sap import facturas_de_ov
    s.add(SapBilling(clave="FACTURA:3", tipo="FACTURA", numero="F001-102", fecha=hoy, cliente="Cliente Ficticio S.A.C.",
                     total=10, igv=0, origenes={"guias": [], "ovs": [], "oc": "OC-77", "leido": True}))
    s.commit()
    assert facturas_de_ov("800777", [], "oc-77", "CLIENTE FICTICIO S.A.C.") == {"F001-102"}
