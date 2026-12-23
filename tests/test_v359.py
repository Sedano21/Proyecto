"""V359 (23-dic-2026): rendimiento u OEE mayores que 100 % son datos mal escritos: se avisan y no se guardan al
finalizar. Datos ficticios."""
from datetime import date

from app.models import ProductionReport
from app.services import parte as ptsvc


def test_datos_imposibles(app, s):
    r = ProductionReport(linea="CIMBRIA", tipo="SELECCION", fecha=date.today(), product_code="PT-905",
                         peso_entrada_kg=9072, granel_kg=30754, rendimiento_pct=339.0, indicadores={"oee": 1797.5})
    msgs = ptsvc.datos_imposibles(r)
    assert len(msgs) == 2 and "Rendimiento 339" in msgs[0] and "OEE 1797.5" in msgs[1]
    ok = ProductionReport(linea="CIMBRIA", tipo="SELECCION", fecha=date.today(), product_code="PT-905",
                          peso_entrada_kg=1000, granel_kg=980, rendimiento_pct=98.0, indicadores={"oee": 70})
    assert ptsvc.datos_imposibles(ok) == []
    assert ptsvc.datos_imposibles(ProductionReport(rendimiento_pct=101.5, indicadores={})) == []  # dentro del margen
