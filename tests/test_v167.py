"""V167 (14-dic-2026): en el semáforo de inventarios los lotes en cero van ocultos (se pueden mostrar al final) y no
cuentan; primero los que tienen existencias; los lotes sin peso en el maestro se marcan. En «Capacidad por almacén»
aparece el ALM-001 con su stock aunque no tenga capacidad registrada. Datos ficticios."""
from datetime import date, timedelta

from app.models import Product, StockLot
from app.services import semaforo_lotes as sl

from .test_v64 import _cliente


def _lotes(s):
    s.add(Product(code="GR-9167", descripcion="GRANO DEMO * GRANEL", tipo="GR", um="KILOGRAMO"))
    s.add(Product(code="PT-9167", descripcion="PRODUCTO DEMO SIN PESO", tipo="PT", um="UNIDAD"))
    s.flush()
    hace = date.today() - timedelta(days=400)
    s.add_all([StockLot(product_code="GR-9167", lote="CERO167", warehouse_code="EXT-001", cantidad=1e-9, estado="DISPONIBLE",
                        fecha_admision=hace, fecha_venc=hace),
               StockLot(product_code="GR-9167", lote="LLENO167", warehouse_code="EXT-001", cantidad=1200, estado="DISPONIBLE",
                        fecha_admision=hace, fecha_venc=date.today() + timedelta(days=200)),
               StockLot(product_code="PT-9167", lote="SINPESO167", warehouse_code="EXT-001", cantidad=10, estado="DISPONIBLE",
                        fecha_admision=hace)])
    s.commit()


def test_lotes_en_cero_ocultos_y_al_final(app, s):
    _lotes(s)
    d = sl.lotes("stock", "EXTERNOS")
    lotes = [f["lote"] for f in d["filas"]]
    assert "CERO167" not in lotes and "LLENO167" in lotes and d["ceros"] >= 1
    sp = next(f for f in d["filas"] if f["lote"] == "SINPESO167")
    assert sp["sin_peso"] and d["sin_peso"] >= 1
    d2 = sl.lotes("stock", "EXTERNOS", ver_cero=True)
    assert d2["filas"][-1]["cero"] and "CERO167" in [f["lote"] for f in d2["filas"]]
    assert d2["total"] == d["total"]  # los ceros no cuentan


def test_capacidad_muestra_alm_001_sin_sumar_a_los_externos(app, s, U):
    _lotes(s)
    cap = sl.capacidad("EXTERNOS")
    assert [x["w"].code for x in cap["adicionales"]] == ["ALM-001"] and cap["adicionales"][0]["stock"] > 0
    assert all(x["w"].code.startswith("EXT") for x in cap["filas"])
    assert next(x for x in cap["filas"] if x["w"].code == "EXT-001")["sin_peso"] >= 1
    c = _cliente(app, "jefe.operaciones")
    html = c.get("/almacen/semaforo?vista=capacidad").get_data(as_text=True)
    assert "ALM-001" in html and "no suma al total de externos" in html and "sin peso" in html
    html = c.get("/almacen/semaforo?vista=stock").get_data(as_text=True)
    assert "CERO167" not in html and "en cero (sin existencias) ocultos" in html
    assert "CERO167" in c.get("/almacen/semaforo?vista=stock&ceros=1").get_data(as_text=True)
