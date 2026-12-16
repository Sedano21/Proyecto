"""V193 (16-dic-2026): en «Capacidad por almacén», al lado de las toneladas del módulo, las que dice la última carga de
stock de SAP (y la diferencia). V194: en el picking figura qué usuario picó cada SKU. Datos ficticios."""
from app.services import picking as pk
from app.services import picking_cliente as pc
from app.services.semaforo_lotes import capacidad, kg_sap_ultima_carga

from .test_v157 import _iniciada
from .test_v164 import _dos_ov
from .test_v64 import _cliente


def test_capacidad_con_lo_de_sap(app, s, U, tmp_path, today):
    import os
    from app.demo_data import write_stock
    from app.services import uploads as up
    p = os.path.join(tmp_path, "s.xlsx")
    write_stock(p, today)
    b = up.create_batch(U("coord.almacen"), "STOCK", p, "s.xlsx")
    up.confirm(b, U("coord.almacen"))
    s.commit()
    kg, ts = kg_sap_ultima_carga()
    assert kg and ts is not None
    cap = capacidad("TODOS")
    filas = cap["filas"] + cap.get("adicionales", [])
    assert any(f.get("sap") is not None for f in filas)
    html = _cliente(app, "lider.almacen").get("/almacen/semaforo?vista=capacidad&alcance=TODOS").get_data(as_text=True)
    assert "SAP:" in html


def test_quien_pico_cada_sku(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pk.assign(t, U("lider.almacen"), [U("aux.almacen2").id, U("aux.almacen3").id])
    pk.record(t, U("aux.almacen2"), line.id, 6, res.lot.lote)
    pk.record(t, U("aux.almacen3"), line.id, 4, res.lot.lote)
    s.commit()
    q = pk.quien_pico([line])
    assert q == {U("aux.almacen2").nombre: 6, U("aux.almacen3").nombre: 4}
    html = _cliente(app, "lider.almacen").get(f"/almacen/picking/{t.id}").get_data(as_text=True)
    assert U("aux.almacen3").nombre in html and "v194-quien" in html


def test_quien_pico_en_el_conjunto(app, s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)
    lote = pc.consolidado(ts)[0]["lote"]
    r = pc.escaneo_sumar(U("aux.almacen2"), ts, "PT-905", lote, 3)
    assert r["quien"] == {U("aux.almacen2").nombre: 3}
    assert pc.consolidado(ts)[0]["quien"] == {U("aux.almacen2").nombre: 3}
