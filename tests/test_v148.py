"""V148 (07-dic-2026): el ejecutivo con canales asignados ve solo los clientes de sus canales (un cliente puede tener
varios); sin canales sigue viendo todo y al Jefe Comercial le llega un aviso; el Coordinador ve todo. Grupo y revisión
del canal desde SAP (solo lectura). Datos ficticios."""
import re

import pytest

from app.services.core import BusinessError, set_param


@pytest.fixture
def canales_demo(s):
    set_param("canales_adicionales", ["CANAL DEMO A", "CANAL DEMO B"])
    s.commit()


def _cli(s, ruc, nombre, canales=(), canal_precio=""):
    from app.models import Customer
    c = Customer(ruc=ruc, nombre=nombre, canales=list(canales), canal_precio=canal_precio, condicion_estado="APROBADA")
    s.add(c)
    s.flush()
    return c


def test_el_ejecutivo_ve_solo_los_clientes_de_sus_canales(s, U, canales_demo):
    from app.services import canales_ejecutivo as ce
    a = _cli(s, "20999148001", "CLIENTE DEMO A", ["CANAL DEMO A"])
    ab = _cli(s, "20999148002", "CLIENTE DEMO AB", ["CANAL DEMO A", "CANAL DEMO B"])
    b = _cli(s, "20999148003", "CLIENTE DEMO B", canal_precio="CANAL DEMO B")  # el canal de precios cuenta
    sin = _cli(s, "20999148004", "CLIENTE DEMO SIN CANAL")
    v = U("vendedor1")
    todos = [a, ab, b, sin]
    assert ce.filtrar(v, todos) == todos  # sin canales: ve lo de hoy
    ce.asignar(U("jefe.ventas"), v, ["CANAL DEMO A"])
    assert ce.filtrar(v, todos) == [a, ab] and not ce.ve_cliente(v, b) and not ce.ve_cliente(v, sin)
    for quien in ("coord.ventas", "jefe.ventas"):  # el Coordinador y el Jefe ven todo
        ce.asignar(U("jefe.ventas"), U(quien), ["CANAL DEMO B"])
        assert ce.filtrar(U(quien), todos) == todos
    assert sin in ce.clientes_sin_canal() and a not in ce.clientes_sin_canal()


def test_asignar_canales_al_cliente(s, U, canales_demo):
    from app.services import canales_ejecutivo as ce
    c = _cli(s, "20999148011", "CLIENTE DEMO 11")
    assert ce.asignar_canales_cliente(U("coord.ventas"), c, ["canal demo a", "CANAL DEMO B"]) == ["CANAL DEMO A", "CANAL DEMO B"]
    with pytest.raises(BusinessError, match="Jefe o el Coordinador"):
        ce.asignar_canales_cliente(U("vendedor1"), c, ["CANAL DEMO A"])
    d = _cli(s, "20999148012", "CLIENTE DEMO 12")
    assert ce.asignar_en_bloque(U("jefe.ventas"), [str(d.id)], ["CANAL DEMO B"]) == 1 and d.canales == ["CANAL DEMO B"]


def test_aviso_al_jefe_por_ejecutivos_sin_canal(app, s, U, canales_demo):
    from app.models import Alert
    from app.seed import sync_catalogs
    from app.services import canales_ejecutivo as ce
    sync_catalogs()
    assert ce.avisar_pendientes() >= 1
    s.flush()
    assert s.query(Alert).filter_by(type_code="EJECUTIVO_SIN_CANAL").count() == 1


def test_pantallas_del_ejecutivo(app, s, U, canales_demo):
    from app.services import canales_ejecutivo as ce
    a = _cli(s, "20999148021", "CLIENTE DEMO VISIBLE", ["CANAL DEMO A"])
    b = _cli(s, "20999148022", "CLIENTE DEMO AJENO", ["CANAL DEMO B"])
    ce.asignar(U("jefe.ventas"), U("vendedor1"), ["CANAL DEMO A"])
    s.commit()
    from .test_web import login
    c = app.test_client()
    login(c, "vendedor1")
    lista = c.get("/ov/clientes?q=CLIENTE DEMO").get_data(as_text=True)
    assert "CLIENTE DEMO VISIBLE" in lista and "CLIENTE DEMO AJENO" not in lista
    assert c.get(f"/ov/clientes/{a.id}").status_code == 200 and c.get(f"/ov/clientes/{b.id}").status_code == 403
    nueva = c.get("/ov/nueva").get_data(as_text=True)
    assert "CLIENTE DEMO VISIBLE" in nueva and "CLIENTE DEMO AJENO" not in nueva
    j = app.test_client()
    login(j, "jefe.ventas")
    ficha = j.get(f"/ov/clientes/{b.id}").get_data(as_text=True)
    assert "Canales del cliente" in ficha and 'value="canales_cliente"' in ficha
    pag = j.get("/ov/canales-ejecutivos").get_data(as_text=True)
    assert "Clientes sin canal" in pag


class _SL:
    def __init__(self):
        self.llamadas = []

    def get_all(self, path, params=None):
        self.llamadas.append(path)
        if path == "BusinessPartnerGroups":
            return [{"Code": 100, "Name": "Mayoristas demo"}, {"Code": 101, "Name": "Autoservicios demo"}]
        return [{"CardCode": "C1", "CardName": "CLIENTE DEMO", "FederalTaxID": "20999148031", "GroupCode": 101,
                 "Country": "PE", "BPAddresses": []}]

    def _req(self, method, path, body=None, headers=None):
        assert method == "GET"
        return {"value": [{"CardCode": "C1", "GroupCode": 100, "U_CANAL": "MAYORISTA", "U_OTRO": ""},
                          {"CardCode": "C2", "GroupCode": 101, "U_CANAL": "MODERNO"}]}


def test_sap_trae_el_grupo_y_revisa_el_canal(app, s):
    from app.services import sap_sl
    filas = sap_sl.rows_clientes(_SL())
    assert filas[0]["Grupo de cliente"] == "AUTOSERVICIOS DEMO"
    r = sap_sl.canales_clientes(_SL())
    assert {x["grupo"] for x in r["grupos"]} == {"MAYORISTAS DEMO", "AUTOSERVICIOS DEMO"}
    assert r["campos"][0]["campo"] == "U_CANAL" and set(r["campos"][0]["valores"]) == {"MAYORISTA", "MODERNO"}
