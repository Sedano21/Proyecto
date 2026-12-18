"""V215 (16-dic-2026): totales claros por grupo y por marca, con el detalle de a qué clientes y cuánto. Ficticio."""
from app.services import pendiente_producto as pp

from .test_v64 import _cliente


def test_totales_por_grupo_y_marca_con_clientes(app, s, new_order):
    o = new_order([("PT-905", 30)], precio=2.0)
    filas = pp.calcular(q="PT-905")
    grupos, total = pp.resumen(filas)
    g = next(x for x in grupos if x["grupo"] == "PT")
    cli = o.customer.nombre
    c = next(x for x in g["clientes"] if x["cliente"] == cli)
    assert c["kg_por_picar"] > 0 and c["ovs"] >= 1
    assert abs(sum(x["kg_por_picar"] for x in g["clientes"]) - g["kg_por_picar"]) < 1e-2
    assert abs(sum(x["kg_por_picar"] for x in g["subtotales"]) - g["kg_por_picar"]) < 1e-2
    assert total["productos"] == len(filas) and total["subtotales"][0]["nombre"] == "PT"
    marcas = pp.por_marca(filas)
    assert marcas and abs(sum(m["kg_por_picar"] for m in marcas) - total["kg_por_picar"]) < 1e-2
    assert all(m["clientes"] for m in marcas)
    h = _cliente(app, "jefe.operaciones")
    html = h.get("/almacen/pendiente-producto?q=PT-905").get_data(as_text=True)
    assert "Por marca" in html and "A qué clientes y cuánto" in html and "TOTAL" in html and "v215-det" in html
    assert h.get("/almacen/pendiente-producto?q=PT-905&excel=1").status_code == 200


def test_v233_fechas_de_entrega_en_el_detalle(app, s, new_order):
    o = new_order([("PT-905", 30)], precio=2.0)
    grupos, total = pp.resumen(pp.calcular(q="PT-905"))
    g = next(x for x in grupos if x["grupo"] == "PT")
    f = next(x for x in g["fechas"] if x["fecha"] == o.fecha_compromiso)
    assert f["ovs"] >= 1 and o.customer.nombre in f["clientes"] and f["kg_por_picar"] > 0
    c = next(x for x in g["clientes"] if x["cliente"] == o.customer.nombre)
    assert c["fecha_min"] <= o.fecha_compromiso <= c["fecha_max"]
    html = _cliente(app, "jefe.operaciones").get("/almacen/pendiente-producto?q=PT-905").get_data(as_text=True)
    assert "Por fecha de entrega" in html
