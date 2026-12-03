"""V107 (03-dic-2026): programación en Excel (plantilla) sin bloqueos — placa con marca, varias filas por OV, «MUCHAS» o
OV no registrada como entrega sin OV —, el SOAT no bloquea pero se pide registrar, y las alertas atendidas salen del
panel. Solo datos ficticios."""
from datetime import date, datetime, timedelta

from openpyxl import Workbook
from sqlalchemy import select

from .test_v64 import _cliente


def _manana():
    man = date.today() + timedelta(days=1)
    while man.weekday() == 6:
        man += timedelta(days=1)
    return man


def _plantilla(path, man, filas):
    wb = Workbook()
    ws = wb.active
    ws.title = "Programacion"
    ws.append(["Fecha despacho", "Ruta", "OV", "Cliente (referencia)", "Peso kg (referencia)", "Placa", "Chofer"])
    for ov, cli, kg, placa, chofer in filas:
        ws.append([datetime(man.year, man.month, man.day), None, ov, cli, kg, placa, chofer])
    wb.save(path)
    return str(path)


def test_placa_con_marca_ov_repetida_y_muchas_sin_ov(app, s, U, new_order, tmp_path):
    from app.models import Route
    from app.services import rutas_excel as rx
    man = _manana()
    o1 = new_order([("PT-901", 5)])
    o1.fecha_compromiso = man
    s.commit()
    cli = o1.customer.nombre
    p = _plantilla(tmp_path / "prog.xlsx", man, [
        (o1.numero, cli, 40, "MITSUBISHI DEM 4T5", "Chofer 1"),   # la placa viene con la marca y sin guion
        (o1.numero, cli, 60, "MITSUBISHI DEM 4T5", "Chofer 1"),   # otro producto de la misma OV: no es error
        ("MUCHAS", "CLIENTE VARIOS DEMO", 25, "MITSUBISHI DEM 4T5", "Chofer 1"),
        ("8888888", "CLIENTE NUEVO DEMO", 10, "MITSUBISHI DEM 4T5", "Chofer 1"),
    ])
    res = rx.procesar(U("coord.distribucion"), p, aplicar=False)
    assert not res["errores"] and res["ok"] == 1 and res["con_error"] == 0, res
    r = res["rutas"][0]
    assert r["placa"] == "DEM-4T5" and r["ov"] == [o1.numero]
    assert len(r["libre"]) == 2 and any("MUCHAS" in x for x in r["libre"]) and any("8888888" in x for x in r["libre"])
    assert not any("no registrada" in a for a in r["avisos"])
    res = rx.procesar(U("coord.distribucion"), p, aplicar=True)
    s.commit()
    ruta = s.get(Route, res["creadas"][0])
    assert ruta.vehicle.placa == "DEM-4T5" and len(ruta.stops) == 1 and len(ruta.carga_libre) == 2


def test_soat_no_bloquea_y_pide_registrarlo(app, s, U):
    from app.models import Alert, Vehicle, VehicleDocument
    from app.services import fleet
    from app.services.core import param
    assert param("exigir_soat_vigente", True) is False
    v = s.execute(select(Vehicle).where(Vehicle.placa == "DEM-4T5")).scalar_one()
    s.query(VehicleDocument).filter_by(vehicle_id=v.id, tipo="SOAT").delete()
    s.commit()
    aviso = fleet.check_soat(v)  # no lanza error
    s.commit()
    assert "Registre el SOAT de DEM-4T5" in aviso
    a = s.execute(select(Alert).where(Alert.dedup_key == f"SOAT_REGISTRAR:{v.id}")).scalar_one()
    assert a.estado not in ("COMPLETADA", "RECONOCIDA")
    fleet.add_document(U("coord.distribucion"), v, "SOAT", "SOAT-DEMO-1", vencimiento=date.today() + timedelta(days=300))
    s.commit()
    s.refresh(a)
    assert a.estado in ("COMPLETADA", "RECONOCIDA") and a.cerrado_ts is not None  # se resolvió: cambia de estado
    assert fleet.check_soat(v) == ""


def test_panel_de_alertas_solo_muestra_las_abiertas(app, s, U):
    from app.services import alerts
    a1 = alerts.emit("FLOTA_DOCUMENTO", "Alerta abierta demo V107", "detalle", dedup_key="V107-ABIERTA")
    a2 = alerts.emit("FLOTA_DOCUMENTO", "Alerta resuelta demo V107", "detalle", dedup_key="V107-RESUELTA")
    s.commit()
    alerts.close_by_system("V107-RESUELTA", "resuelta en su pantalla")
    s.commit()
    assert a1 is not None and a2 is not None
    c = _cliente(app, "coord.distribucion")
    html = c.get("/alertas?vista=lista").get_data(as_text=True)
    assert "Alerta abierta demo V107" in html and "Alerta resuelta demo V107" not in html
    html = c.get("/alertas?vista=lista&historial=1").get_data(as_text=True)
    assert "Alerta resuelta demo V107" in html  # no se borra: queda en el historial
    assert "Alerta resuelta demo V107" in c.get(f"/alertas?estado={a2.estado}").get_data(as_text=True)
