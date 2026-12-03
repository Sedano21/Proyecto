"""V109 (03-dic-2026): viajes de una unidad en la programación subida. «Cliente X, cliente Y y luego cliente Z en el
segundo viaje» = al terminar con Y vuelve a la base y sale con el 2do viaje. Cada cliente guarda su viaje; la ruta, la
revisión y «Mi ruta» los muestran separados y la capacidad se mide por viaje. Solo datos ficticios."""
from datetime import datetime

from openpyxl import Workbook
from sqlalchemy import select

from .test_v105 import _archivo_empresa, _manana
from .test_v64 import _cliente


def _plantilla_viajes(path, man, filas):
    wb = Workbook()
    ws = wb.active
    ws.title = "Programacion"
    ws.append(["Fecha despacho", "OV", "Cliente (referencia)", "Peso kg (referencia)", "Placa", "Chofer", "Viaje"])
    for ov, cli, kg, viaje in filas:
        ws.append([datetime(man.year, man.month, man.day), ov, cli, kg, "MITSUBISHI DEM 4T5", "Chofer 1", viaje])
    wb.save(path)
    return str(path)


def test_viajes_en_la_plantilla_vuelve_a_la_base(app, s, U, new_order, tmp_path):
    from app.models import Route
    from app.services import rutas_excel as rx
    from app.services.ruta_puntos import puntos
    man = _manana()
    ox, oz = new_order([("PT-901", 2)]), new_order([("PT-901", 3)])
    ox.fecha_compromiso = oz.fecha_compromiso = man
    s.commit()
    p = _plantilla_viajes(tmp_path / "prog.xlsx", man, [
        (ox.numero, ox.customer.nombre, 10, ""),                 # cliente X: 1er viaje
        ("", "CLIENTE Y DEMO", 20, ""),                          # cliente Y: 1er viaje (vuelve a la base)
        (oz.numero, oz.customer.nombre, 30, "SEGUNDO VIAJE"),    # cliente Z: 2do viaje
        ("", "CLIENTE W DEMO", 40, ""),                          # sigue en el 2do viaje
        ("", "CLIENTE V DEMO", 50, "3ER VIAJE"),
    ])
    res = rx.procesar(U("coord.distribucion"), p, aplicar=False)
    assert not res["errores"] and res["ok"] == 1, res
    r = res["rutas"][0]
    assert [v["texto"] for v in r["viajes"]] == ["1er viaje", "2do viaje", "3er viaje"]
    assert r["viajes"][0]["clientes"] == [f"OV {ox.numero}", "CLIENTE Y DEMO"]
    assert r["viajes"][1]["clientes"] == [f"OV {oz.numero}", "CLIENTE W DEMO"] and r["viajes"][2]["clientes"] == ["CLIENTE V DEMO"]
    assert any("vuelve a la base" in a for a in r["avisos"])
    res = rx.procesar(U("coord.distribucion"), p, aplicar=True)
    s.commit()
    ruta = s.get(Route, res["creadas"][0])
    assert {st.order_id: st.viaje for st in ruta.stops} == {ox.id: 1, oz.id: 2}
    pts = puntos(ruta)
    assert [(p["cliente"][:14], p["viaje"]) for p in pts] == [
        (ox.customer.nombre[:14], 1), ("CLIENTE Y DEMO", 1), (oz.customer.nombre[:14], 2), ("CLIENTE W DEMO", 2),
        ("CLIENTE V DEMO", 3)]
    assert [p["nuevo_viaje"] for p in pts] == [True, False, True, False, True]
    html = _cliente(app, "coord.distribucion").get(f"/distribucion/ruta/{ruta.id}").get_data(as_text=True)
    assert "Vuelve a la base y sale con el <b>2do viaje</b>" in html and "3er viaje" in html
    # «Mi ruta» del chofer: las paradas por viaje
    from app.services.ruta_chofer_v73 import vista_ruta
    v = vista_ruta(ruta, U("coord.distribucion"))
    assert [pa["viaje"] for pa in v["paradas"]] == [1, 1, 2, 2, 3] and [x["texto"] for x in v["viajes"]][1] == "2do viaje"


def test_capacidad_por_viaje(app, s, U, tmp_path):
    from app.models import Vehicle
    from app.services import rutas_excel as rx
    from app.services.rutas_manual import overload
    man = _manana()
    veh = s.execute(select(Vehicle).where(Vehicle.placa == "DEM-4T5")).scalar_one()
    cap = veh.capacidad_kg
    kg = round(cap * 0.8)  # cada viaje cabe; la suma de los dos no
    p = _plantilla_viajes(tmp_path / "a.xlsx", man, [("", "CLIENTE A DEMO", kg, "1ER VIAJE"),
                                                       ("", "CLIENTE B DEMO", kg, "2DO VIAJE")])
    r = rx.procesar(U("coord.distribucion"), p, aplicar=False)["rutas"][0]
    assert not any("Sobrecarga" in a for a in r["avisos"]) and not any(v["excede"] for v in r["viajes"])
    res = rx.procesar(U("coord.distribucion"), p, aplicar=True)
    s.commit()
    from app.models import Route
    assert overload(s.get(Route, res["creadas"][0])) is None  # sin alerta de sobrecarga por la suma
    p = _plantilla_viajes(tmp_path / "b.xlsx", man, [("", "CLIENTE A DEMO", kg, "1ER VIAJE"),
                                                       ("", "CLIENTE B DEMO", kg, "2DO VIAJE"),
                                                       ("", "CLIENTE C DEMO", kg, "")])  # el 2do viaje se pasa
    r = rx.procesar(U("coord.distribucion"), p, aplicar=False)["rutas"][0]
    assert any("Sobrecarga en el 2do viaje" in a for a in r["avisos"])


def test_cambiar_el_viaje_desde_la_ruta(app, s, U, new_order, tmp_path):
    from app.models import Route
    from app.services import rutas_excel as rx
    from app.services.rutas_manual import modify
    man = _manana()
    o1 = new_order([("PT-901", 2)])
    o1.fecha_compromiso = man
    s.commit()
    p = _plantilla_viajes(tmp_path / "prog.xlsx", man, [(o1.numero, o1.customer.nombre, 10, ""),
                                                          ("", "CLIENTE Y DEMO", 20, "")])
    res = rx.procesar(U("coord.distribucion"), p, aplicar=True)
    s.commit()
    r = s.get(Route, res["creadas"][0])
    st = r.stops[0]
    modify(r, U("coord.distribucion"), "el cliente va en la segunda salida",
           datos={f"viaje_{st.id}": "2", "libre_enviado": "1", "libre_desc": ["CLIENTE Y DEMO"],
                  "libre_destino": [""], "libre_kg": ["20"], "libre_viaje": ["1"]})
    s.commit()
    assert st.viaje == 2 and r.carga_libre[0]["viaje"] == 1
    from app.services.ruta_puntos import puntos
    assert [p["viaje"] for p in puntos(r)] == [1, 2]  # primero el 1er viaje
    assert any("viaje" in (c.get("campo") or "") for c in r.cambios or [])


def test_formato_empresa_filas_antes_del_segundo_viaje(app, s, U, new_order, tmp_path):
    from app.models import Route
    from app.services import rutas_excel as rx
    man = _manana()
    o1, o2 = new_order([("PT-901", 2)]), new_order([("PT-901", 3)])
    o1.fecha_compromiso = o2.fecha_compromiso = man
    s.commit()
    p = _archivo_empresa(tmp_path / "prog.xlsx", man, "HYUNDAI DEM-4T5", "UNIDAD",
                         [(o1.numero, o1.customer.nombre, 10, "ATE", "", "Chofer 1"),
                          ("", "CLIENTE Y DEMO", 20, "ATE", "", ""),
                          (o2.numero, o2.customer.nombre, 30, "LIMA", "2DO VIAJE", "")])
    res = rx.procesar(U("coord.distribucion"), p, aplicar=True)
    s.commit()
    r = s.get(Route, res["creadas"][0])
    assert {st.order_id: st.viaje for st in r.stops} == {o1.id: 1, o2.id: 2} and r.carga_libre[0]["viaje"] == 1
    assert any("2 viajes" in a and "vuelve a la base" in a for a in res["rutas"][0]["avisos"])


def test_viaje_en_palabras():
    from app.services.rutas_excel import _viaje
    assert [_viaje(x) for x in ("SEGUNDO VIAJE", "Tercer viaje", "2º viaje", "2° VIAJE", "VIAJE 4", "PRIMER VIAJE")] == [2, 3, 2, 2, 4, 1]
    assert _viaje("RUTA SUR") is None


def test_mi_ruta_de_practica_sigue_funcionando(app, s, U):
    c = _cliente(app, "aux.despacho")
    assert c.get("/distribucion/mi-ruta/practica").status_code == 200
