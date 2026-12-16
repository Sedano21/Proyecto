"""V197 (16-dic-2026): pendiente por producto: lo que falta despachar, lo picado, el stock libre, lo en producción y lo
que falta producir, con el detalle por cliente y OV. Datos ficticios."""
from app.services import pendiente_producto as pp
from app.services import picking as pk

from .test_v157 import _iniciada
from .test_v64 import _cliente


def test_por_producto_con_detalle_por_cliente(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pk.record(t, U("aux.almacen2"), line.id, 4, res.lot.lote)
    s.commit()
    f = next(x for x in pp.calcular(q="PT-905") if x["codigo"] == "PT-905")
    assert f["pendiente"] >= 10 and f["picado"] >= 4
    assert any(d["ov"] == o.numero and d["picado"] == 4 and d["pendiente"] == 10 for d in f["detalle"])
    assert f["a_producir"] == max(f["pendiente"] - f["picado"] - f["libre"] - f["en_produccion"], 0)
    c = _cliente(app, "jefe.operaciones")
    html = c.get("/almacen/pendiente-producto?q=PT-905").get_data(as_text=True)
    assert "Pendiente por producto" in html and o.numero in html and "A producir" in html
    r = c.get("/almacen/pendiente-producto?q=PT-905&excel=1")
    assert r.status_code == 200 and "spreadsheet" in r.mimetype


def test_partes_sin_liquidar_en_tiempo_real(app, s, U, new_order):
    from datetime import date
    from app.models import ProductionReport
    o = new_order([("PT-905", 50)])
    s.add(ProductionReport(linea="R1", tipo="ENVASADO", fecha=date.today(), product_code="PT-905", peso_entrada_kg=10,
                           granel_kg=10, unidades=20, estado="EN PROCESO"))
    s.add(ProductionReport(linea="R1", tipo="ENVASADO", fecha=date.today(), product_code="PT-905", peso_entrada_kg=10,
                           granel_kg=10, unidades=99, estado="LIQUIDADO"))
    s.commit()
    f = next(x for x in pp.calcular(q="PT-905") if x["codigo"] == "PT-905")
    assert f["en_partes"] == 20
    assert f["a_producir"] == max(f["pendiente"] - f["picado"] - f["libre"] - max(f["en_produccion"], 20), 0)
