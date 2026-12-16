"""V216 (16-dic-2026): riesgo de no entregar (cruce de producción con picking), límite de picking por peso y plan en PDF
o imagen como respaldo. Datos ficticios."""
import io
from datetime import date, timedelta

from app.models import ProductionPlan
from app.services import riesgo_entrega as re_

from .test_v64 import _cliente
from .test_web import csrf


def test_clasificacion_sin_stock(app, s, new_order):
    """Producto sin stock libre: a tiempo / en riesgo / no programado según la programación."""
    o1 = new_order([("PT-905", 3000)], dias=5)
    o2 = new_order([("PT-905", 3000)], dias=6)
    o3 = new_order([("PT-905", 3000)], dias=7)
    assert o1.estado not in re_.ESTADOS_FUERA, o1.estado
    lin = {x["ov"]: x for x in re_.calcular(q="PT-905")}
    antes = sum(x["falta_picar"] - x["con_stock"] for x in lin.values()
                if x["ov"] not in (o1.numero, o2.numero, o3.numero) and x["despacho"] <= o3.fecha_compromiso)
    s.add(ProductionPlan(periodo="DIA", fecha=date.today(), product_code="PT-905", cantidad=antes + 1e6))
    s.commit()
    lin = {x["ov"]: x for x in re_.calcular(q="PT-905")}
    assert all(lin[o.numero]["estado"] == "A_TIEMPO" for o in (o1, o2, o3))
    s.query(ProductionPlan).filter_by(product_code="PT-905").delete()
    s.add(ProductionPlan(periodo="DIA", fecha=o3.fecha_compromiso + timedelta(days=1), product_code="PT-905",
                         cantidad=antes + 1e6))
    s.commit()
    lin = {x["ov"]: x for x in re_.calcular(q="PT-905")}
    assert lin[o1.numero]["estado"] == "EN_RIESGO"
    s.query(ProductionPlan).filter_by(product_code="PT-905").delete()
    s.commit()
    lin = {x["ov"]: x for x in re_.calcular(q="PT-905")}
    assert lin[o3.numero]["estado"] == "NO_PROGRAMADO" and lin[o3.numero]["no_programado"] > 0
    estados, fechas = re_.resumen(list(lin.values()))
    assert any(e["estado"] == "NO_PROGRAMADO" and e["ovs"] >= 1 for e in estados) and fechas
    h = _cliente(app, "jefe.operaciones")
    html = h.get("/produccion/riesgo-entrega?q=PT-905").get_data(as_text=True)
    assert "Riesgo de no entregar" in html and o3.numero in html
    assert h.get("/produccion/riesgo-entrega?q=PT-905&excel=1").status_code == 200


def test_plan_en_pdf_se_guarda_como_respaldo(app, s, U):
    from app.services import plan_respaldo
    c = _cliente(app, "jefe.produccion")
    r = c.post("/produccion/plan", data={"_csrf": csrf(c, "/produccion/plan"), "accion": "excel", "periodo": "SEMANA",
                                         "archivo": (io.BytesIO(b"%PDF-1.4 ficticio"), "plan.pdf")},
               content_type="multipart/form-data")
    assert r.status_code in (200, 302)
    assert plan_respaldo.recientes() and plan_respaldo.recientes()[0]["nombre"] == "plan.pdf"
