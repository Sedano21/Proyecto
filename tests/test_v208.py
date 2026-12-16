"""V208 (16-dic-2026): pendiente por producto más didáctico: pendiente descontando lo picado, suma por cliente, filtro
por cliente y «en proceso» solo con los partes que están corriendo (los terminados se muestran aparte, no se
descuentan). Datos ficticios."""
from datetime import date

from app.models import ProductionReport
from app.services import pendiente_producto as pp
from app.services import picking as pk

from .test_v157 import _iniciada
from .test_v64 import _cliente


def test_pendiente_sin_lo_picado_y_suma_por_cliente(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pk.record(t, U("aux.almacen2"), line.id, 4, res.lot.lote)
    s.commit()
    f = next(x for x in pp.calcular(q="PT-905") if x["codigo"] == "PT-905")
    assert abs(f["por_picar"] - (f["pendiente"] - f["picado"])) < 1e-6
    d = next(d for d in f["detalle"] if d["ov"] == o.numero)
    assert d["por_picar"] == 6
    cli = o.customer.nombre
    x = next(x for x in f["por_cliente"] if x["cliente"] == cli)
    assert x["por_picar"] == sum(d["por_picar"] for d in f["detalle"] if d["cliente"] == cli)
    assert f["a_producir"] == round(max(f["por_picar"] - f["libre"] - max(f["en_produccion"], f["en_partes"]), 0), 6)
    # filtro por cliente: solo lo de ese cliente
    solo = pp.calcular(q="PT-905", cliente=cli[:6])
    assert solo and all(d["cliente"].upper().find(cli[:6].upper()) >= 0 for r in solo for d in r["detalle"])
    assert pp.calcular(q="PT-905", cliente="CLIENTE-QUE-NO-EXISTE-208") == []
    c = _cliente(app, "jefe.operaciones")
    html = c.get(f"/almacen/pendiente-producto?q=PT-905&cliente={cli[:6]}").get_data(as_text=True)
    assert "¿Cómo se calcula?" in html and "Clientes (suma de cada uno)" in html and "= Pendiente" in html
    assert c.get("/almacen/pendiente-producto?q=PT-905&excel=1").status_code == 200


def test_partes_terminados_no_se_descuentan(s, new_order):
    new_order([("PT-905", 50)])
    for est, u in (("EN PROCESO", 7), ("PENDIENTE", 30), ("LIQ. EXT. PENDIENTE", 5)):
        s.add(ProductionReport(linea="R1", tipo="ENVASADO", fecha=date.today(), product_code="PT-905",
                               peso_entrada_kg=10, granel_kg=10, unidades=u, estado=est))
    s.commit()
    f = next(x for x in pp.calcular(q="PT-905") if x["codigo"] == "PT-905")
    assert f["en_partes"] == 7 and f["partes_terminados"] == 35
    assert f["a_producir"] == round(max(f["por_picar"] - f["libre"] - max(f["en_produccion"], 7), 0), 6)
