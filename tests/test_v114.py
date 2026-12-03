"""V114 (03-dic-2026): la programación de la empresa trae el viaje en «Nª VIAJE» (y «AUXILIAR(ES)», «HR SALIDA PROG»):
esos encabezados no se reconocían y todos los viajes de la unidad quedaban en una sola ruta. Regla: el 1er viaje sale de
la central, hace su ruta y vuelve; carga lo del 2do viaje y sale de nuevo. Solo datos ficticios."""
from datetime import datetime

from openpyxl import Workbook

from .test_v105 import _manana
from .test_v64 import _cliente


def _archivo(path, man, filas):
    """Mismo formato que la programación de Distribución: título, fecha, encabezados y la placa combinada."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Hoja1"
    ws.cell(2, 2, "MIÉRCOLES")
    ws.cell(3, 2, datetime(man.year, man.month, man.day))
    for j, h in enumerate(["PLACA", "OV", "CLIENTE", "PESO", "DIRECCIÓN", "HR CITA", "HR SALIDA PROG", "Nª VIAJE",
                           "CHÓFER", "AUXILIAR(ES)"], start=2):
        ws.cell(4, j, h)
    for i, (ov, cli, kg, viaje, hora) in enumerate(filas, start=5):
        for j, v in ((3, ov), (4, cli), (5, kg), (6, "SURQUILLO"), (8, hora), (9, viaje), (10, "Chofer 1"),
                     (11, "AUXILIAR DEMO")):
            ws.cell(i, j, v)
    ws.cell(5, 2, "MITSUBISHI DEM-4T5")
    ws.merge_cells(start_row=5, start_column=2, end_row=4 + len(filas), end_column=2)
    wb.save(path)
    return str(path)


def test_nro_viaje_separa_los_viajes_de_la_unidad(app, s, U, new_order, tmp_path):
    from app.models import Route
    from app.services import rutas_excel as rx
    man = _manana()
    o1, o2 = new_order([("PT-901", 2)]), new_order([("PT-901", 3)])
    o1.fecha_compromiso = o2.fecha_compromiso = man
    s.commit()
    p = _archivo(tmp_path / "prog.xlsx", man, [
        (o1.numero, o1.customer.nombre, 100, "1ER VIAJE", "07:30"),
        (o1.numero, o1.customer.nombre, 40, "1ER VIAJE", ""),
        ("", "", None, "", ""),                                   # fila vacía entre viajes
        (o2.numero, o2.customer.nombre, 6, "2DO VIAJE", ""),
        ("9999991", "CLIENTE SIN OV DEMO", 12, "2DO VIAJE", ""),
    ])
    res = rx.procesar(U("coord.distribucion"), p, fecha_defecto=man, aplicar=False)
    assert not res["errores"] and res["ok"] == 2 and res["con_error"] == 0, res
    r1, r2 = sorted(res["rutas"], key=lambda r: r["viaje"])
    assert r1["ruta"].endswith("· 1er viaje") and r2["ruta"].endswith("· 2do viaje") and "1er viaje · 2do" not in r2["ruta"]
    assert r1["ov"] == [o1.numero] and r2["ov"] == [o2.numero] and r1["hora"] == "07:30"
    assert any("AUXILIAR DEMO" in a for a in r1["avisos"])  # la columna AUXILIAR(ES) se lee (aquí no está registrado)
    res = rx.procesar(U("coord.distribucion"), p, fecha_defecto=man, aplicar=True)
    s.commit()
    rutas = sorted((s.get(Route, i) for i in res["creadas"]), key=lambda r: r.viaje)
    assert [r.viaje for r in rutas] == [1, 2] and rutas[0].vehicle_id == rutas[1].vehicle_id
    # Recorrido de los vehículos: cada viaje sale de la central y vuelve
    html = _cliente(app, "jefe.operaciones").get(f"/distribucion/recorridos?fecha={man.isoformat()}").get_data(as_text=True)
    assert "2 vuelta(s)" in html and "1ER VIAJE" in html and "2DO VIAJE" in html
    assert "fin del 1er viaje" in html and "carga el siguiente viaje" in html
