"""V307: indicadores comerciales con las fórmulas de Comercial. Solo datos ficticios."""
from datetime import date, timedelta


def _linea(s, docnum, codigo, cant, entregado, total, emision, despacho, estado="ABIERTA", cliente="CLIENTE FICTICIO A",
           linea_cerrada=False):
    from app.models import SapOrderLine
    s.add(SapOrderLine(docnum=docnum, product_code=codigo, cantidad=cant, entregado=entregado, total=total, igv=0,
                       fecha=emision, fecha_entrega=despacho, estado=estado, cliente=cliente, linea_cerrada=linea_cerrada))


def _guia(s, docnum, codigo, cant, fecha, n):
    from app.models import SapMovement
    s.add(SapMovement(clave=f"G307-{n}", tipo="GUIA", documento=f"T001-{n}", docentry=9000 + n, fecha=fecha,
                      product_code=codigo, cantidad=cant, cliente="CLIENTE FICTICIO A", ov_numero=docnum))


def test_formulas_de_comercial(app, s, U):
    from app.services import indicadores_comerciales as ic
    hoy = date(2026, 12, 22)
    ini = date(2026, 12, 1)
    # 1) PT abierta, vencida (despacho 10/12), entregó 4 de 10 (precio 10): atrasado = 6 × 10 = 60
    _linea(s, "9001", "PT-905", 10, 4, 100, ini, date(2026, 12, 10))
    _guia(s, "9001", "PT-905", 4, date(2026, 12, 10), 1)
    # 2) GR abierta con despacho 24/12, nada entregado (200): pendiente 200
    _linea(s, "9002", "GR-901", 100, 0, 200, date(2026, 12, 5), date(2026, 12, 24))
    # 3) MP cerrada: entregó 50 de 80 (precio 2): perdido 30 × 2 = 60
    _linea(s, "9003", "MP-902", 80, 50, 160, date(2026, 12, 2), date(2026, 12, 8), estado="CERRADA")
    _guia(s, "9003", "MP-902", 50, date(2026, 12, 8), 3)
    # 4) PT completa en dos fechas, la segunda tarde: fill sí, OTIF no
    _linea(s, "9004", "PT-901", 10, 10, 50, date(2026, 12, 3), date(2026, 12, 12))
    _guia(s, "9004", "PT-901", 5, date(2026, 12, 12), 4)
    _guia(s, "9004", "PT-901", 5, date(2026, 12, 15), 5)
    # 5) PT completa a tiempo: fill sí, OTIF sí
    _linea(s, "9005", "PT-905", 2, 2, 20, date(2026, 12, 4), date(2026, 12, 11), estado="CERRADA")
    _guia(s, "9005", "PT-905", 2, date(2026, 12, 11), 6)
    s.commit()
    d = ic.calcular(ini, date(2026, 12, 31), hoy=hoy)
    dem, may, tot = d["grupos"]["DEMAS"], d["grupos"]["MAYORISTAS"], d["grupos"]["TOTAL"]
    assert dem["atrasado"] == 60 and dem["atrasado_ov"] == 1
    assert may["pendiente"] == 200 and may["perdido"] == 60 and may["atrasado"] == 0
    assert tot["por_despachar"] == 260 and tot["perdido"] == 60
    # fill rate: de las 5 subidas en diciembre, completas: 9004 y 9005
    assert tot["fill_n"] == (2, 5) and tot["fill_rate"] == 40.0
    assert dem["fill_n"] == (2, 3)
    # OTIF: con despacho hasta el 21/12: 9001, 9003, 9004, 9005 → solo 9005 completa y a tiempo
    assert tot["otif_n"] == (1, 4) and tot["otif"] == 25.0
    assert d["por"]["cliente"]["TOTAL"][0][0] == "CLIENTE FICTICIO A"


def test_pantalla(app, s, U):
    from .test_web import login
    _linea(s, "9101", "PT-905", 10, 4, 100, date.today().replace(day=1), date.today().replace(day=1))
    s.commit()
    c = app.test_client(); login(c, "jefe.operaciones")
    h = c.get("/gestion/indicadores-comerciales?ver=cliente&nombre=CLIENTE FICTICIO A").get_data(as_text=True)
    assert "Mayoristas (granel y MP)" in h and "Demás canales (MQ y PT)" in h and "Fill rate" in h and "OTIF" in h
    assert "OV de CLIENTE FICTICIO A" in h and "9101" in h


def test_v320_atrasados_anteriores_aparte_y_sin_facturar(app, s, U):
    from datetime import date as _d
    from app.services import indicadores_comerciales as ic
    from .test_web import login
    hoy = _d(2026, 12, 22)
    _linea(s, "9201", "PT-905", 10, 0, 100, _d(2026, 11, 1), _d(2026, 11, 20))   # atrasado de noviembre
    _linea(s, "9202", "PT-905", 10, 0, 50, _d(2026, 12, 1), _d(2026, 12, 10))    # atrasado de diciembre
    s.commit()
    d = ic.calcular(_d(2026, 12, 1), _d(2026, 12, 31), hoy=hoy)
    t = d["grupos"]["TOTAL"]
    assert t["atrasado"] == 50 and t["atrasado_anterior"] == 100 and t["atrasado_anterior_ov"] == 1
    c = app.test_client(); login(c, "jefe.operaciones")
    h = c.get("/gestion/indicadores-comerciales?desde=2026-12-01&hasta=2026-12-31&tipo=atrasado").get_data(as_text=True)
    assert "Atrasados de meses anteriores" in h
    assert c.get("/gestion/despachado-sin-facturar").status_code == 200


def test_v321_canal_con_nombre_distinto_en_sap(app, s, U, cust):
    from datetime import date as _d
    from app.services import indicadores_comerciales as ic
    c = cust if not callable(cust) else cust()
    c.canal_precio = "MAYORISTA FICTICIO"
    nombre_sap = c.nombre.replace(".", "").lower()  # «S.A.C.» en el maestro, «sac» en SAP
    _linea(s, "9301", "PT-905", 10, 0, 100, _d(2026, 12, 1), _d(2026, 12, 10), cliente=nombre_sap)
    s.commit()
    d = ic.calcular(_d(2026, 12, 1), _d(2026, 12, 31), hoy=_d(2026, 12, 22))
    assert [n for n, _ in d["por"]["canal"]["TOTAL"]] == ["MAYORISTA FICTICIO"]
