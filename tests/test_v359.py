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


def test_v395_parte_de_unos_minutos_no_calcula_oee_y_avisa(app, s, U):
    from datetime import date, datetime, timedelta
    from app.models import ProductionReport
    from app.services import parte as ptsvc
    ini = datetime.now() - timedelta(minutes=2)
    r = ProductionReport(linea="R1", tipo="ENVASADO", fecha=date.today(), product_code="PT-905", peso_entrada_kg=1400,
                         unidades=270, presentacion_kg=5, estado="PENDIENTE", hora_inicio=f"{ini:%H:%M}", inicio_ts=ini,
                         fin_ts=ini + timedelta(minutes=2), hora_fin=f"{ini + timedelta(minutes=2):%H:%M}")
    s.add(r)
    ptsvc.compute(r)
    s.commit()
    assert (r.indicadores or {}).get("oee") is None and r.ratio_kg_hora is None and r.indicadores.get("duracion_corta")
    msgs = ptsvc.datos_imposibles(r)
    assert msgs and msgs[0].startswith("El parte duró solo")
    ptsvc._validar_porcentajes(r)  # la duración corta no impide finalizar
    from .test_web import login
    c = app.test_client(); login(c, "jefe.produccion")
    h = c.get(f"/produccion/parte/{r.id}").get_data(as_text=True)
    assert "El parte duró solo" in h


def test_v400_programacion_sin_fechas_pasadas(app, s, U):
    from datetime import date, timedelta
    from app.models import ProductionReport
    from .test_web import login
    viejo = ProductionReport(linea="ENV_MANUAL", tipo="ENVASADO", fecha=date.today() - timedelta(days=30),
                             product_code="PT-905", peso_entrada_kg=0, estado="PROGRAMADO")
    nuevo = ProductionReport(linea="ENV_MANUAL", tipo="ENVASADO", fecha=date.today() + timedelta(days=1),
                             product_code="PT-901", peso_entrada_kg=0, estado="PROGRAMADO")
    s.add_all([viejo, nuevo])
    s.commit()
    c = app.test_client(); login(c, "jefe.produccion")
    h = c.get("/produccion/partes").get_data(as_text=True)
    prog = h.split('id="programados"')[1] if 'id="programados"' in h else ""
    prog = prog.split("</section>")[0] if "</section>" in prog else prog
    assert f'data-set-parte-id="{nuevo.id}"' in prog and f'data-set-parte-id="{viejo.id}"' not in prog
