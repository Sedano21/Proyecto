"""V200 (16-dic-2026): Pendiente por producto con totales por grupo (en su unidad y en kg), valorizado de lo pendiente,
«Programado» y «En proceso (partes)» por separado y cuánto GR y MP se necesita para producir lo pendiente.
Datos ficticios."""
from app.models import BOMLine, BOMVersion
from app.services import pendiente_producto as pp

from .test_v64 import _cliente


def test_grupos_valorizado_y_componentes(app, s, U, new_order):
    o = new_order([("PT-905", 50)], precio=2.5)
    for v in s.query(BOMVersion).filter_by(activa=True):
        v.activa = False
    v = BOMVersion(version=99, archivo="bom_ficticia.xlsx", activa=True)
    s.add(v)
    s.flush()
    s.add_all([BOMLine(version_id=v.id, padre="PT-905", padre_desc="PT FICTICIO", cantidad_bom=1, componente="GR-905",
                       componente_desc="GRANO FICTICIO", cantidad=0.5, um="KG"),
               BOMLine(version_id=v.id, padre="PT-905", padre_desc="PT FICTICIO", cantidad_bom=1, componente="MP-905",
                       componente_desc="MP FICTICIA", cantidad=0.1, um="KG")])
    s.commit()
    filas = pp.calcular(q="PT-905")
    f = next(x for x in filas if x["codigo"] == "PT-905")
    assert f["grupo"] == "PT" and f["valor"].get("SOLES", 0) >= 50 * 2.5 - 1e-6
    grupos, total = pp.resumen(filas)
    assert grupos[0]["grupo"] == "PT" and total["valor"]["SOLES"] >= 125
    comps, hay = pp.componentes([{"codigo": "PT-905", "a_producir": 100.0}])  # 100 unidades por producir
    assert hay and {c["codigo"] for c in comps} == {"GR-905", "MP-905"}
    gr = next(c for c in comps if c["codigo"] == "GR-905")
    # V206 (regla del usuario): al grano se le suma la merma (sin partes ni maestro: ≈3 %)
    assert abs(gr["necesario"] - 50 * 1.03) < 1e-6 and gr["falta"] == max(gr["necesario"] - gr["libre"], 0)
    assert pp.componentes([{"codigo": "PT-905", "a_producir": 0.0}]) == ([], True)
    html = _cliente(app, "jefe.operaciones").get("/almacen/pendiente-producto?q=PT-905").get_data(as_text=True)
    assert "Por grupo" in html and "GR y MP necesarios" in html and "Valorizado" in html and "En proceso ahora (partes)" in html  # V208: solo partes corriendo
    r = _cliente(app, "jefe.operaciones").get("/almacen/pendiente-producto?q=PT-905&excel=1")
    assert r.status_code == 200
