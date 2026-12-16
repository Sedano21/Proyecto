"""V191 (16-dic-2026): el ejecutivo solo ve en el listado de OV las suyas y las de clientes de su canal; los demás ven
todo. V192: en Stock y reservas, filtro por grupo de artículo (GR, MP, MQ, PT, AB) y orden por la cantidad de SAP.
Datos ficticios."""
import re

from app.models import StockLot

from .test_v64 import _cliente


def test_stock_por_grupo_y_ordenado_por_cantidad(app, s, U):
    c = _cliente(app, "lider.almacen")
    html = c.get("/almacen/stock?grupo=PT&orden=cant_desc").get_data(as_text=True)
    assert "Grupo:" in html and "Cant. SAP ▼" in html
    codigos = re.findall(r'<tr id="lote\d+"><td>([A-Z]{2})-', html)
    assert codigos and set(codigos) == {"PT"}
    ids = [int(x) for x in re.findall(r'<tr id="lote(\d+)"', html)]
    cants = [s.get(StockLot, i).cantidad for i in ids]
    assert cants == sorted(cants, reverse=True)
    html = c.get("/almacen/stock?orden=cant_asc").get_data(as_text=True)
    ids = [int(x) for x in re.findall(r'<tr id="lote(\d+)"', html)]
    cants = [s.get(StockLot, i).cantidad for i in ids]
    assert cants == sorted(cants)


def test_ejecutivo_ve_sus_ov_y_las_de_su_canal(app, s, U, new_order):
    o = new_order([("PT-905", 2)], vendedor="vendedor2")  # OV de otro ejecutivo
    c = _cliente(app, "vendedor1")
    u = U("vendedor1")
    u.canales = []
    s.commit()
    html = c.get("/ov/?mias=0").get_data(as_text=True)
    assert o.numero not in html  # sin canal: solo las suyas
    from app.services.canales_ejecutivo import canales_cliente
    u.canales = sorted(canales_cliente(o.customer)) or ["CANAL FICTICIO"]
    if not canales_cliente(o.customer):
        o.customer.canales = ["CANAL FICTICIO"]
    s.commit()
    html = c.get("/ov/?mias=0").get_data(as_text=True)
    assert o.numero in html  # cliente de su canal
    assert o.numero in _cliente(app, "coord.ventas").get("/ov/?mias=0").get_data(as_text=True)


def test_v198_grupos_en_y_me(app, s, U):
    html = _cliente(app, "lider.almacen").get("/almacen/stock?grupo=EN").get_data(as_text=True)
    assert ">EN</a>" in html and ">ME</a>" in html and ">SU</a>" in html
    codigos = re.findall(r'<tr id="lote\d+"><td>([A-Z]{2})-', html)
    assert set(codigos) <= {"EN"}
