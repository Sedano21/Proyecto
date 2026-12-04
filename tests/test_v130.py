"""V130 (04-dic-2026):
- Búsqueda de productos en todos los campos: listado propio bajo los campos con lista (v130.js) y sugerencias del
  servidor para los campos de producto sin lista; en Calidad, toda la mercadería (no solo la que tiene stock).
- Semáforo de inventario del modelo de Gerencia: por stock (tiempo en almacén), por vencimiento y capacidad por almacén.
Solo datos ficticios."""
from datetime import date, timedelta

from .test_v64 import _cliente


def test_sugerencias_de_productos(app, s):
    c = _cliente(app, "superv.calidad")
    xs = c.get("/api/productos/sugerencias?q=pt 901").get_json()
    assert xs and xs[0]["v"] == "PT-901" and all("v" in x and "l" in x for x in xs)
    assert c.get("/api/productos/sugerencias?q=zzzz-no-existe").get_json() == []
    html = c.get("/calidad/registro/nuevo/RECEPCION_IMPORTADO").get_data(as_text=True)
    assert "v130.js" in html and 'list="cal_prods"' in html and "PT-901" in html
    cons = _cliente(app, "lider.almacen").get("/almacen/consolidado").get_data(as_text=True)
    assert 'name="producto"' in cons and 'data-sug="productos"' in cons


def _lotes(s):
    from app.models import StockLot
    hoy = date.today()
    xs = [StockLot(product_code="GR-901", lote="SEM-V", warehouse_code="EXT-001", cantidad=1000, estado="DISPONIBLE",
                   fecha_admision=hoy - timedelta(days=30), fecha_venc=hoy + timedelta(days=400)),
          StockLot(product_code="GR-901", lote="SEM-A", warehouse_code="EXT-001", cantidad=2000, estado="DISPONIBLE",
                   fecha_admision=hoy - timedelta(days=120), fecha_venc=hoy + timedelta(days=60)),
          StockLot(product_code="GR-901", lote="SEM-R", warehouse_code="EXT-001", cantidad=500, estado="OBSERVADO",
                   fecha_admision=hoy - timedelta(days=200), fecha_venc=hoy + timedelta(days=10)),
          StockLot(product_code="GR-901", lote="SEM-VENC", warehouse_code="EXT-001", cantidad=100, estado="DISPONIBLE",
                   fecha_admision=hoy - timedelta(days=10), fecha_venc=hoy - timedelta(days=1))]
    s.add_all(xs)
    s.commit()
    return xs


def test_semaforo_por_stock_y_por_vencimiento(app, s):
    from app.services import semaforo_lotes as sl
    _lotes(s)
    d = sl.lotes("stock", "EXTERNOS")
    niv = {f["lote"]: f["nivel"] for f in d["filas"]}
    assert niv["SEM-V"] == "VERDE" and niv["SEM-A"] == "AMBAR" and niv["SEM-R"] == "ROJO" and niv["SEM-VENC"] == "ROJO"
    v = {f["lote"]: f["nivel"] for f in sl.lotes("vencimiento", "EXTERNOS")["filas"]}
    assert v["SEM-V"] == "VERDE" and v["SEM-A"] == "AMBAR" and v["SEM-R"] == "ROJO" and v["SEM-VENC"] == "ROJO"
    f = next(x for x in d["filas"] if x["lote"] == "SEM-R")
    assert f["estado_sap"] == "Cuarentena" and f["kg"] == 500
    html = _cliente(app, "coord.almacen").get("/almacen/semaforo").get_data(as_text=True)
    assert "Por stock (tiempo en almacén)" in html and "SEM-A" in html and "Tiempo en almacén (días)" in html  # V131: columnas del modelo
    venc = _cliente(app, "coord.almacen").get("/almacen/semaforo?vista=vencimiento&nivel=ROJO").get_data(as_text=True)
    assert "SEM-VENC" in venc and "SEM-V<" not in venc
    old = _cliente(app, "coord.almacen").get("/almacen/semaforo?vista=abastecimiento").get_data(as_text=True)
    assert "Abastecimiento (cobertura de OV)" in old and "Por producto" in old
    r = _cliente(app, "coord.almacen").get("/almacen/semaforo?vista=stock&formato=xlsx")
    assert r.status_code == 200 and r.mimetype.endswith("sheet")


def test_capacidad_por_almacen(app, s, U):
    import pytest
    from app.services import semaforo_lotes as sl
    from app.services.core import BusinessError
    _lotes(s)
    sl.guardar_capacidad(U("jefe.logistica"), "EXT-001", 4, "ALQUILADO", "Contrato demo")
    s.commit()
    cap = sl.capacidad("EXTERNOS")
    x = next(f for f in cap["filas"] if f["w"].code == "EXT-001")
    assert x["stock"] == 3.7 and x["estado"] == "CRITICO" and round(x["disponible"], 2) == 0.3
    assert sl.estado_capacidad(0.5) == "OPTIMO" and sl.estado_capacidad(0.8) == "ALERTA" and sl.estado_capacidad(1.2) == "SOBRECARGA"
    with pytest.raises(BusinessError):
        sl.guardar_capacidad(U("vendedor1"), "EXT-001", 4)
    html = _cliente(app, "jefe.logistica").get("/almacen/semaforo?vista=capacidad").get_data(as_text=True)
    assert "Contrato demo" in html and "Crítico" in html and 'data-open="cap-EXT-001"' in html
