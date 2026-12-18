"""V242 (18-dic-2026): en la lista de OV se ve la hora en que la OV se subió (de SAP) o se registró en el módulo, no solo
la fecha de emisión. Datos ficticios."""
from .test_v64 import _cliente


def test_lista_de_ov_con_hora(app, s, U, new_order):
    o = new_order([("PT-905", 2)])
    c = _cliente(app, "coord.ventas")
    html = c.get("/ov/").get_data(as_text=True)
    assert f"registrada {o.creado_ts:%d/%m %H:%M}" in html or f"subida {o.creado_ts:%d/%m %H:%M}" in html


class _SLHora:
    """Service Layer de prueba: con «rechazar» no acepta DocTime (la carga debe seguir sin la hora)."""
    cfg = {}

    def __init__(self, ords, rechazar=False):
        self.ords, self.rechazar, self.pedidos = ords, rechazar, []

    def get_all(self, path, params=None):
        self.pedidos.append((params or {}).get("$select", ""))
        if path == "Orders" and "bost_Open" in (params or {}).get("$filter", ""):
            if self.rechazar and "DocTime" in (params or {}).get("$select", ""):
                raise RuntimeError("Property 'DocTime' is invalid")
            return self.ords
        return []


def _ov(num, hora=None):
    from datetime import date, timedelta
    hoy = date.today()
    d = {"DocNum": num, "DocDate": hoy.isoformat(), "DocDueDate": (hoy + timedelta(days=5)).isoformat(),
         "CardCode": "C20000000098", "CardName": "CLIENTE DEMO V243", "DocType": "dDocument_Items", "Series": 13,
         "DocumentLines": [{"ItemCode": "PT-901", "Quantity": 4, "RemainingOpenQuantity": 4, "Price": 2}]}
    if hora is not None:
        d["DocTime"] = hora
    return d


def test_hora_de_creacion_en_sap(app, s, U, tmp_path):
    from app.models import SalesOrder
    from app.services import sap_sl
    sl = _SLHora([_ov(1993001, "15:29:00"), _ov(1993002, "0915")])
    sap_sl.sync("OV", U("sistemas"), str(tmp_path), sl=sl, autoconfirmar=True)
    s.commit()
    assert "DocTime" in sl.pedidos[1] or any("DocTime" in p for p in sl.pedidos)
    os_ = {o.sap_docnum or o.numero: o for o in s.query(SalesOrder)}
    o1, o2 = os_["1993001"], os_["1993002"]
    assert o1.sap_creado_ts.strftime("%H:%M") == "15:29" and o2.sap_creado_ts.strftime("%H:%M") == "09:15"
    html = _cliente(app, "coord.ventas").get("/ov/").get_data(as_text=True)
    assert "creada en SAP" in html and "15:29" in html


def test_si_sap_no_acepta_la_hora_la_carga_sigue(app, s, U, tmp_path):
    from app.models import SalesOrder
    from app.services import sap_sl
    sl = _SLHora([_ov(1993003, "10:00:00")], rechazar=True)
    filas = sap_sl.rows_ov(sl)
    assert filas and filas[0]["Hora de creación"] == "10:00:00"  # (la prueba devuelve la hora igual)
    sl2 = _SLHora([_ov(1993004)], rechazar=True)
    sap_sl.sync("OV", U("sistemas"), str(tmp_path), sl=sl2, autoconfirmar=True)
    s.commit()
    o = next(o for o in s.query(SalesOrder) if "1993004" in (o.sap_docnum or o.numero))
    assert o.sap_creado_ts is None
