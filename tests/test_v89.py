"""V89 (01-dic-2026): las OV abiertas de SAP deben verse en la lista de OV como en «OV vs guías de SAP»; facturas
enlazadas también por la orden de compra. Solo datos ficticios."""
from datetime import date, timedelta

from .test_v64 import _cliente


class _SLOV:
    cfg = {}

    def __init__(self, ords):
        self.ords = ords

    def get_all(self, path, params=None):
        if path == "Orders" and "bost_Open" in (params or {}).get("$filter", ""):
            return self.ords
        return []


def _ov(num, lineas, cardcode="C20000000099"):
    hoy = date.today()
    return {"DocNum": num, "DocDate": hoy.isoformat(), "DocDueDate": (hoy + timedelta(days=5)).isoformat(),
            "CardCode": cardcode, "CardName": "CLIENTE DEMO V89", "DocType": "dDocument_Items", "Series": 13,
            "DocumentLines": lineas}


def test_ov_de_sap_entran_solas_aunque_otra_tenga_error(app, s, U, tmp_path):
    from app.models import SalesOrder
    from app.services import sap_sl
    buena = _ov(1990001, [{"ItemCode": "PT-901", "Quantity": 10, "RemainingOpenQuantity": 10, "Price": 2},
                          {"ItemCode": "", "Quantity": 0, "ItemDescription": "texto de la OV"},  # línea de texto
                          {"ItemCode": "PT-902", "Quantity": 0, "RemainingOpenQuantity": 0}])  # sin cantidad
    mala = _ov(1990002, [{"ItemCode": "PT-901", "Quantity": 5, "RemainingOpenQuantity": 5}])
    mala["DocDueDate"] = None  # sin fecha comprometida: la carga no la acepta
    filas = sap_sl.rows_ov(_SLOV([buena, mala]))
    assert [f["Código de Producto"] for f in filas if f["Número de documento"] == 1990001] == ["PT-901"]
    b = sap_sl.sync("OV", U("sistemas"), str(tmp_path), sl=_SLOV([buena, mala]), autoconfirmar=True)
    s.commit()
    assert b.estado == "CONFIRMADO"
    nums = {o.numero for o in s.query(SalesOrder)} | {o.sap_docnum for o in s.query(SalesOrder) if o.sap_docnum}
    assert "1990001" in nums and "1990002" not in nums
    excl = [r for r in b.rows if r.excluida]
    assert excl and "OV con error al traer de SAP" in excl[0].motivo_exclusion
    from app import catalogs as C
    assert any(k == "sap_autoconfirmar" and "OV" in v for k, v, _ in C.PARAMS_AGREGAR)  # se agrega a lo ya configurado


def test_lista_de_ov_dice_que_ov_de_sap_faltan_y_por_que(app, s, U):
    from app.models import SapOrderLine
    from app.services import ov_sap
    s.add(SapOrderLine(docnum="1990777", clase="VENTA", fecha=date.today(), fecha_entrega=date.today(),
                       cliente="CLIENTE DEMO FALTANTE", estado="ABIERTA", product_code="PT-901", cantidad=3))
    s.add(SapOrderLine(docnum="1990778", clase="SERVICIO", fecha=date.today(), cliente="SERVICIO DEMO", estado="ABIERTA",
                       product_code="SERVICIO", cantidad=1))
    s.commit()
    f = ov_sap.faltan_en_modulo()
    assert any(x["numero"] == "1990777" for x in f["filas"]) and not any(x["numero"] == "1990778" for x in f["filas"])
    html = _cliente(app, "jefe.logistica").get("/ov/").get_data(as_text=True)
    assert "OV abiertas en SAP aún no están en esta lista" in html and "1990777" in html


def test_factura_enlazada_por_orden_de_compra(app, s, U, new_order):
    from app.models import SapBilling
    from app.services import ov_sap
    o = new_order([("PT-901", 5)])
    o.oc_numero = "OC-DEMO-889"
    s.add(SapBilling(clave="FACTURA:88001", tipo="FACTURA", numero="F001-88001", fecha=date.today(), cardcode="",
                     cliente="CLIENTE DEMO", total=100, igv=18, origenes={"guias": [], "ovs": [], "oc": "oc demo 889"}))
    s.commit()
    assert [b.numero for b in ov_sap.facturas_de([o]).get(o.id, [])] == ["F001-88001"]
