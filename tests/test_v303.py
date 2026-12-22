"""V303: «no estás agarrando bien la facturación y notas de crédito»: el documento de cancelación que crea SAP al anular
una factura o NC no se suma. Solo datos ficticios."""
from datetime import date


class _SL:
    def __init__(self, hoy, con_campo=True):
        self.hoy, self.con_campo, self.pedidos = hoy, con_campo, []

    def get_all(self, path, params=None):
        self.pedidos.append((path, (params or {}).get("$select", "")))
        if not self.con_campo and "CancelStatus" in (params or {}).get("$select", ""):
            raise RuntimeError("Property 'CancelStatus' is invalid")
        d = self.hoy.isoformat()
        if path == "Invoices":
            return [{"DocEntry": 1, "DocNum": 10, "CardCode": "C1", "CardName": "CLIENTE FICTICIO", "DocDate": d,
                     "DocTotal": 1180.0, "VatSum": 180.0, "Cancelled": "tNO", "CancelStatus": "csNo"},
                    # factura anulada y su documento de cancelación (SAP lo crea al anular)
                    {"DocEntry": 2, "DocNum": 11, "CardCode": "C2", "CardName": "ANULADA", "DocDate": d,
                     "DocTotal": 500.0, "VatSum": 76.27, "Cancelled": "tYES", "CancelStatus": "csYes"},
                    {"DocEntry": 3, "DocNum": 12, "CardCode": "C2", "CardName": "ANULADA", "DocDate": d,
                     "DocTotal": 500.0, "VatSum": 76.27, "Cancelled": "tNO", "CancelStatus": "csCancellation"}]
        if path == "CreditNotes":
            return [{"DocEntry": 7, "DocNum": 70, "CardCode": "C1", "CardName": "CLIENTE FICTICIO", "DocDate": d,
                     "DocTotal": 118.0, "VatSum": 18.0, "Cancelled": "tNO", "CancelStatus": "csNo"},
                    {"DocEntry": 8, "DocNum": 71, "CardCode": "C1", "CardName": "CLIENTE FICTICIO", "DocDate": d,
                     "DocTotal": 50.0, "VatSum": 7.63, "Cancelled": "tNO", "CancelStatus": "csCancellation"}]
        return []


def test_documento_de_cancelacion_no_se_suma(app, s, U):
    from app.services import facturacion_sap
    hoy = date.today()
    sl = _SL(hoy)
    facturacion_sap.sync(U("sistemas"), sl=sl)
    s.commit()
    assert any("CancelStatus" in sel for _, sel in sl.pedidos)
    fx = facturacion_sap.resumen(hoy.replace(day=1), hoy)
    assert fx["facturas"] == 1180 and fx["notas_credito"] == 118 and fx["neto"] == 1062


def test_sap_sin_el_campo_sigue_leyendo(app, s, U):
    from app.services import facturacion_sap
    hoy = date.today()
    r = facturacion_sap.sync(U("sistemas"), sl=_SL(hoy, con_campo=False))
    assert r["leidas"] == 5
