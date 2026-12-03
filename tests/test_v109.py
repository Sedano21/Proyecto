"""V109 (03-dic-2026): viajes de una unidad en la programación subida. «Cliente X, cliente Y y luego cliente Z en el
segundo viaje» = al terminar con Y vuelve a la base y sale con el 2do viaje.
V111 (respuesta del usuario, opción B): cada viaje es una ruta propia de la misma unidad, con su revisión de carga y su
salida. Estas pruebas se actualizaron a esa regla. Solo datos ficticios."""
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


def test_cada_viaje_es_una_ruta_de_la_unidad(app, s, U, new_order, tmp_path):
    from app.models import Route
    from app.services import rutas_excel as rx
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
    assert not res["errores"] and res["ok"] == 3, res
    r1, r2, r3 = sorted(res["rutas"], key=lambda r: r["viaje"])
    assert r1["ov"] == [ox.numero] and any("CLIENTE Y DEMO" in x for x in r1["libre"])
    assert r2["ov"] == [oz.numero] and any("CLIENTE W DEMO" in x for x in r2["libre"]) and len(r3["libre"]) == 1
    assert "2do viaje" in r2["ruta"] and any("vuelve a la base" in a for a in r2["avisos"])
    assert r1["chofer"] == r2["chofer"] == r3["chofer"] == "Chofer 1"
    res = rx.procesar(U("coord.distribucion"), p, aplicar=True)
    s.commit()
    rutas = sorted((s.get(Route, i) for i in res["creadas"]), key=lambda r: r.viaje)
    assert [r.viaje for r in rutas] == [1, 2, 3] and len({r.vehicle_id for r in rutas}) == 1
    assert [r.texto_viaje for r in rutas] == ["1er viaje", "2do viaje", "3er viaje"]
    html = _cliente(app, "coord.distribucion").get(f"/distribucion/ruta/{rutas[1].id}").get_data(as_text=True)
    assert "2do viaje" in html
    # «Mi ruta»: cada viaje con su carga y su salida, en orden
    from app.services.ruta_chofer_v73 import rutas_de
    mias = [r for r in rutas_de(U("coord.distribucion")) if r.id in res["creadas"]]
    assert [r.viaje for r in mias] == [1, 2, 3]


def test_capacidad_por_viaje(app, s, U, tmp_path):
    from app.models import Route, Vehicle
    from app.services import rutas_excel as rx
    from app.services.rutas_manual import overload
    man = _manana()
    veh = s.execute(select(Vehicle).where(Vehicle.placa == "DEM-4T5")).scalar_one()
    kg = round(veh.capacidad_kg * 0.8)  # cada viaje cabe; la suma de los dos no
    p = _plantilla_viajes(tmp_path / "a.xlsx", man, [("", "CLIENTE A DEMO", kg, "1ER VIAJE"),
                                                       ("", "CLIENTE B DEMO", kg, "2DO VIAJE")])
    res = rx.procesar(U("coord.distribucion"), p, aplicar=False)
    assert not any("Sobrecarga" in a for r in res["rutas"] for a in r["avisos"])
    res = rx.procesar(U("coord.distribucion"), p, aplicar=True)
    s.commit()
    assert all(overload(s.get(Route, i)) is None for i in res["creadas"])
    p = _plantilla_viajes(tmp_path / "b.xlsx", man, [("", "CLIENTE A DEMO", kg, "1ER VIAJE"),
                                                       ("", "CLIENTE B DEMO", kg, "2DO VIAJE"),
                                                       ("", "CLIENTE C DEMO", kg, "")])  # el 2do viaje se pasa
    res = rx.procesar(U("coord.distribucion"), p, aplicar=False)
    r2 = next(r for r in res["rutas"] if r["viaje"] == 2)
    assert any("Sobrecarga" in a for a in r2["avisos"])


def test_unidad_y_chofer_en_dos_viajes_y_cambio_de_viaje(app, s, U, new_order):
    from datetime import date, timedelta
    import pytest
    from app.models import Driver, Vehicle
    from app.services.core import BusinessError
    from app.services.rutas_manual import create_manual, modify
    man = _manana()
    v = s.execute(select(Vehicle).where(Vehicle.placa == "DEM-10T")).scalar_one()
    d = s.execute(select(Driver).where(Driver.baja.is_(False))).scalars().first()
    datos = {"vehicle_id": v.id, "driver_id": d.id, "libre_desc": ["CARGA DEMO 1"], "libre_destino": ["ATE"], "libre_kg": ["10"]}
    r1 = create_manual(U("coord.distribucion"), man, datos)
    with pytest.raises(BusinessError, match="indique el n.° de viaje"):
        create_manual(U("coord.distribucion"), man, dict(datos, libre_desc=["CARGA DEMO 2"]))
    r2 = create_manual(U("coord.distribucion"), man, dict(datos, libre_desc=["CARGA DEMO 2"], viaje="2"))
    s.commit()
    assert r1.vehicle_id == r2.vehicle_id and r2.viaje == 2 and r2.texto_viaje == "2do viaje"
    with pytest.raises(BusinessError, match="ya tiene la ruta"):
        modify(r2, U("coord.distribucion"), "x", datos={"viaje_ruta": "1"})  # el 1er viaje ya existe
    modify(r2, U("coord.distribucion"), "es la tercera salida", datos={"viaje_ruta": "3"})
    s.commit()
    assert r2.viaje == 3 and any("viaje" in (c.get("campo") or "") for c in r2.cambios or [])


def test_formato_empresa_un_viaje_por_ruta(app, s, U, new_order, tmp_path):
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
    rutas = sorted((s.get(Route, i) for i in res["creadas"]), key=lambda r: r.viaje)
    assert [r.viaje for r in rutas] == [1, 2]
    assert [st.order_id for st in rutas[0].stops] == [o1.id] and len(rutas[0].carga_libre) == 1
    assert [st.order_id for st in rutas[1].stops] == [o2.id] and rutas[1].driver is not None  # el chofer de la unidad


def test_viaje_en_palabras():
    from app.services.rutas_excel import _viaje
    assert [_viaje(x) for x in ("SEGUNDO VIAJE", "Tercer viaje", "2º viaje", "2° VIAJE", "VIAJE 4", "PRIMER VIAJE")] == [2, 3, 2, 2, 4, 1]
    assert _viaje("RUTA SUR") is None


def test_mi_ruta_de_practica_sigue_funcionando(app, s, U):
    c = _cliente(app, "aux.despacho")
    assert c.get("/distribucion/mi-ruta/practica").status_code == 200
