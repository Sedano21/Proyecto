"""V217 (16-dic-2026): planificación automática por línea y día con las capacidades de la hoja del Jefe de Producción.
Datos ficticios."""
from datetime import date, timedelta

from app.models import ProductionPlan, ProductionReport
from app.services import plan_auto as pa

from .test_v64 import _cliente


def test_propone_en_la_linea_del_historico_y_pasa_al_plan(app, s, U, new_order):
    o = new_order([("PT-905", 3000)], dias=8)
    s.add(ProductionReport(linea="R2", tipo="ENVASADO", fecha=date.today() - timedelta(days=10), product_code="PT-905",
                           peso_entrada_kg=100, granel_kg=100, unidades=400, estado="LIQUIDADO"))
    s.commit()
    assert pa.linea_de("PT-905", 0.25) == "R1"  # R2 se planifica con Raumak 1 y 2
    p = pa.proponer(10)
    it = next(i for i in p["items"] if i["codigo"] == "PT-905" and o.numero in i["ovs"])
    assert it["linea"] == "R1" and it["dias"] and it["estado"] in ("A_TIEMPO", "DESPUES_DEL_LIMITE")
    assert abs(sum(d["cantidad"] for d in it["dias"]) - it["cantidad"]) < 1e-6
    assert all(d["fecha"].weekday() != 6 for d in it["dias"])  # domingo no se produce
    c = _cliente(app, "jefe.produccion")
    html = c.get("/produccion/plan-automatico").get_data(as_text=True)
    assert "Plan propuesto por línea y día" in html and "PT-905" in html
    n = pa.aplicar(U("jefe.produccion"), p, ["PT-905"])
    s.commit()
    assert n >= 1 and s.query(ProductionPlan).filter_by(product_code="PT-905", origen="SISTEMA").count() >= 1
    # ya programado: el cruce lo deja como programado y la nueva propuesta ya no lo repite
    p2 = pa.proponer(10)
    assert not any(i["codigo"] == "PT-905" and o.numero in i["ovs"] for i in p2["items"])


def test_sin_historico_queda_sin_linea(s, new_order):
    assert pa.linea_de("PT-NO-EXISTE-217", 1) == ""
