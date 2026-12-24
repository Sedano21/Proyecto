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


def test_v369_stock_filtro_por_marca(app, s, U):
    from app.models import Product
    from app.services.logos_marca import marca_de
    cods = sorted({l.product_code for l in s.query(StockLot).filter(StockLot.cantidad > 0, StockLot.product_code.like("PT-%"))})
    assert len(cods) >= 2
    for cod in cods:
        s.get(Product, cod).marca = "OTRA"
    p1, p2 = s.get(Product, cods[0]), s.get(Product, cods[1])
    p1.marca, p2.marca = "", "VALLE NORTE"
    p1.descripcion = "QUINUA PERLADA 400 G - DON CHEF"
    s.commit()
    assert marca_de(p1.descripcion) == "DON CHEF"
    c = _cliente(app, "lider.almacen")
    html = c.get("/almacen/stock?grupo=PT").get_data(as_text=True)
    assert "Marca:" in html and ">DON CHEF</option>" in html and ">VALLE NORTE</option>" in html
    html = c.get("/almacen/stock?grupo=PT&marca=DON+CHEF").get_data(as_text=True)
    codigos = set(re.findall(r'<tr id="lote\d+"><td>([A-Z]{2}-\d+)', html))
    assert codigos == {p1.code}


def test_v370_marca_solo_mq_pt_gr_mp_y_sin_tamanos(app, s, U):
    from app.models import Product
    cods = sorted({l.product_code for l in s.query(StockLot).filter(StockLot.cantidad > 0, StockLot.product_code.like("PT-%"))})
    s.get(Product, cods[0]).marca = ""
    s.get(Product, cods[0]).descripcion = "BOLSA PEBD - 400 G / DIGESA"
    s.get(Product, cods[1]).marca = ""
    s.get(Product, cods[1]).descripcion = "PAN INTEGRAL - 7 SEMILLAS 180 G NUEVA"
    s.commit()
    c = _cliente(app, "lider.almacen")
    html = c.get("/almacen/stock?grupo=PT").get_data(as_text=True)
    assert ">7 SEMILLAS</option>" in html and "DIGESA</option>" not in html
    assert "Marca:" not in c.get("/almacen/stock?grupo=EN").get_data(as_text=True)
