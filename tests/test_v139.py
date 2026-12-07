"""V139 (05-dic-2026), respuestas del área Comercial: las direcciones de entrega de cada cliente se traen de SAP y se
crean como lugares de entrega de su ficha (las que no están en SAP se siguen agregando en el sistema), y una revisión de
solo lectura de las listas de precios de SAP para saber si el precio mínimo se registra allí. SAP se simula: datos
ficticios."""
from app.models import Customer, CustomerSite


def _bp(code, ruc, nombre, direcciones):
    return {"CardCode": code, "CardName": nombre, "FederalTaxID": ruc, "Address": "AV. FICTICIA 100", "City": "LIMA",
            "County": "ATE", "Phone1": "", "EmailAddress": "", "ContactPerson": "", "Country": "PE",
            "BPAddresses": direcciones}


def _dir(tipo, nombre, calle, bloque="", distrito="", provincia=""):
    return {"AddressType": tipo, "AddressName": nombre, "Street": calle, "Block": bloque, "County": distrito, "City": provincia}


class _SL:
    def __init__(self, bps=None, listas=None, items=None):
        self.bps, self.listas, self.items, self.llamadas = bps or [], listas or [], items or [], []

    def get_all(self, path, params=None):
        self.llamadas.append((path, params))
        return {"BusinessPartners": self.bps, "PriceLists": self.listas}[path]

    def _req(self, method, path, body=None, headers=None):
        self.llamadas.append((method, path))
        assert method == "GET"  # solo lectura
        return {"value": self.items}


BPS = [
    _bp("C20999000111", "20999000111", "CLIENTE DEMO V139 SAC", [
        _dir("bo_BillTo", "FISCAL", "AV. FICTICIA 100", distrito="ATE", provincia="LIMA"),
        _dir("bo_ShipTo", "ALMACEN NORTE", "CALLE DEMO 1", "URB. PRUEBA", "COMAS", "LIMA"),
        _dir("bo_ShipTo", "ALMACEN SUR", "CALLE DEMO 2", "", "LURIN", "LIMA"),
        _dir("bo_ShipTo", "REPETIDA", "calle demo 2", "", "LURIN", "LIMA"),  # la misma dirección: no se duplica
    ]),
    _bp("C20999000222", "20999000222", "OTRO CLIENTE DEMO V139", []),  # sin direcciones de entrega
]


def test_rows_clientes_trae_las_direcciones_de_entrega():
    from app.services import sap_sl
    sl = _SL(BPS)
    filas = sap_sl.rows_clientes(sl)
    assert "BPAddresses" in next(p for path, p in sl.llamadas if path == "BusinessPartners")["$select"]
    uno = [f for f in filas if f["RUC"] == "20999000111"]
    assert [(f["Lugar de entrega"], f["Dirección de entrega"], f["Distrito de entrega"]) for f in uno] == [
        ("ALMACEN NORTE", "CALLE DEMO 1 URB. PRUEBA", "COMAS"), ("ALMACEN SUR", "CALLE DEMO 2", "LURIN")]
    assert all(f["Nombre de cliente"] == "CLIENTE DEMO V139 SAC" for f in uno)
    otro = [f for f in filas if f["RUC"] == "20999000222"]
    assert len(otro) == 1 and "Dirección de entrega" not in otro[0]  # el cliente igual se trae


def test_la_carga_de_clientes_crea_los_lugares_de_entrega_sin_duplicar(app, s, U, tmp_path):
    from app.services import sap_sl
    for _ in range(2):  # traer dos veces no duplica los lugares
        b = sap_sl.sync("CLIENTES", U("sistemas"), str(tmp_path), sl=_SL(BPS), autoconfirmar=True)
        s.commit()
        assert b.estado == "CONFIRMADO"
    c = s.query(Customer).filter_by(ruc="20999000111").one()
    sitios = {x.nombre: x for x in s.query(CustomerSite).filter_by(customer_id=c.id)}
    assert set(sitios) == {"ALMACEN NORTE", "ALMACEN SUR"}
    assert sitios["ALMACEN NORTE"].distrito == "COMAS" and sitios["ALMACEN SUR"].direccion == "CALLE DEMO 2"
    otro = s.query(Customer).filter_by(ruc="20999000222").one()
    assert s.query(CustomerSite).filter_by(customer_id=otro.id).count() == 0  # se agrega en el sistema


def test_revision_de_listas_de_precios_de_sap_solo_lectura(app, s):
    from app.services import sap_sl
    from app.services.core import param
    listas = [{"PriceListNo": 1, "PriceListName": "LISTA DEMO MAYORISTA", "BasePriceList": 1, "Factor": 1.0},
              {"PriceListNo": 2, "PriceListName": "LISTA DEMO MINIMO", "BasePriceList": 1, "Factor": 0.9}]
    items = [{"ItemCode": "PT-901", "ItemName": "DEMO", "UpdateDate": "2026-12-01",
              "ItemPrices": [{"PriceList": 1, "Price": 12.5, "Currency": "SOL"}, {"PriceList": 2, "Price": 0}]},
             {"ItemCode": "PT-902", "ItemName": "DEMO 2", "UpdateDate": "2026-11-20",
              "ItemPrices": [{"PriceList": 1, "Price": 8, "Currency": "SOL"}]}]
    sl = _SL(listas=listas, items=items)
    r = sap_sl.listas_precios(sl)
    assert r["muestra"] == 2 and r["ultima_modificacion"] == "2026-12-01"
    por = {x["nombre"]: x for x in r["listas"]}
    assert por["LISTA DEMO MAYORISTA"]["con_precio"] == 2 and por["LISTA DEMO MAYORISTA"]["ejemplo"] == "PT-901: 12.5 SOL"
    assert por["LISTA DEMO MINIMO"]["con_precio"] == 0 and por["LISTA DEMO MINIMO"]["factor"] == 0.9
    assert all(m == "GET" for m, *_ in [x for x in sl.llamadas if len(x) == 2 and x[0] in ("GET", "POST", "PATCH")])
    assert param("sap_listas_precios")["listas"][1]["nombre"] == "LISTA DEMO MINIMO"


def test_pantalla_sap_muestra_la_revision_al_jefe_comercial(app, s):
    from app.services.core import set_param
    set_param("sap_listas_precios", {"ts": "2026-12-05T10:00:00", "muestra": 2, "ultima_modificacion": "2026-12-01",
                                     "listas": [{"numero": 2, "nombre": "LISTA DEMO MINIMO", "base": 1, "factor": 0.9,
                                                 "con_precio": 0, "ejemplo": ""}]})
    s.commit()
    from app.services import sap_sl
    from .test_web import login
    orig = sap_sl.configured
    sap_sl.configured = lambda: True
    try:
        c = app.test_client()
        login(c, "jefe.ventas")
        r = c.get("/almacen/cargas/sap")
    finally:
        sap_sl.configured = orig
    html = r.get_data(as_text=True)
    assert r.status_code == 200, html[:300]
    assert "Revisar listas de precios en SAP" in html and "LISTA DEMO MINIMO" in html
