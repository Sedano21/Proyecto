"""V105 (03-dic-2026): programación de distribución en Excel con viajes (1er, 2do, 3er) de una misma unidad en una celda
combinada, columna OV con varias filas por OV y auxiliares que se completan después. V111: cada viaje es una ruta propia
(respuesta del usuario: opción B). Solo datos ficticios."""
from datetime import date, datetime, timedelta

from openpyxl import Workbook


def _manana():
    man = date.today() + timedelta(days=1)
    while man.weekday() == 6:
        man += timedelta(days=1)
    return man


def _archivo_empresa(path, man, unidad, cab_unidad, filas):
    """Formato de la empresa con columnas OV y VIAJE; la unidad combinada en todas las filas (todos sus viajes)."""
    wb = Workbook()
    ws = wb.active
    ws.title = "DICIEMBRE"
    ws.cell(1, 2, datetime(man.year, man.month, man.day))
    cab = [cab_unidad, "OV", "CLIENTE", "PESO", "DIRECCIÓN", "HR CITA", "HR SALIDA PROGRAMADA", "VIAJE", "PERSONAL"]
    for j, h in enumerate(cab, 1):
        ws.cell(2, j, h)
    for i, (ov, cli, peso, dire, viaje, pers) in enumerate(filas, start=3):
        for j, val in ((2, ov), (3, cli), (4, peso), (5, dire), (8, viaje), (9, pers)):
            ws.cell(i, j, val if val not in ("",) else None)
    ws.cell(3, 1, unidad)
    ws.merge_cells(start_row=3, start_column=1, end_row=2 + len(filas), end_column=1)
    wb.save(path)
    return str(path)


def test_viajes_de_una_unidad_combinada_con_ov_y_auxiliar_pendiente(app, s, U, new_order, tmp_path):
    from app.models import Route
    from app.services import rutas_excel as rx
    man = _manana()
    o1 = new_order([("PT-901", 5)])
    o2 = new_order([("PT-901", 3)])
    for o in (o1, o2):
        o.fecha_compromiso = man
    o2.sap_docnum = "1636937"  # la programación usa el número de SAP
    s.commit()
    cli = o1.customer.nombre
    filas = [(o1.numero, cli, 48, "HUACHIPA", "1ER VIAJE", "Chofer 1"),
             (o1.numero, cli, 72, "HUACHIPA", "1ER VIAJE", ""),        # otro producto de la misma OV
             (o1.numero, cli, 12, "HUACHIPA", "", ""),                 # sin viaje escrito: sigue en el 1er viaje
             ("1636937", cli, 100, "SANTA ANITA", "2DO VIAJE", ""),
             ("9999999", "CLIENTE SIN OV DEMO", 60, "PUENTE PIEDRA", "", ""),
             ("", "", None, "", "3ER VIAJE", ""),                      # fila vacía
             ("", "CLIENTE OTRO DEMO", 1.5, "LA VICTORIA", "3ER VIAJE", "AUXILIAR NO REGISTRADO")]
    p = _archivo_empresa(tmp_path / "prog.xlsx", man, "HYUNDAI DEM-4T5", "UNIDAD", filas)
    res = rx.procesar(U("coord.distribucion"), p, aplicar=False)
    # V111: cada viaje de la unidad es una ruta propia (1er: o1; 2do: o2 y la OV no registrada; 3er: cliente sin OV)
    assert res["formato"] == "empresa" and not res["errores"] and res["ok"] == 3 and res["con_error"] == 0, res
    r1, r2, r3 = sorted(res["rutas"], key=lambda r: r["viaje"])
    assert all(r["placa"] == "DEM-4T5" and r["chofer"] == "Chofer 1" for r in (r1, r2, r3))  # la unidad combinada vale para todas
    assert r1["ov"] == [o1.numero] and r2["ov"] == [o2.numero]              # una parada por OV, sin duplicados
    assert any("OV 9999999 · CLIENTE SIN OV DEMO" in x for x in r2["libre"])
    assert any("CLIENTE OTRO DEMO" in x for x in r3["libre"]) and len(r3["libre"]) == 1
    av = " ".join(r2["avisos"] + r3["avisos"] + r1["avisos"])
    assert "OV 9999999 no está en el módulo" in av and "de 3 de la unidad" in av and "AUXILIAR NO REGISTRADO" in av
    assert "1er viaje" in r1["ruta"] and "3er viaje" in r3["ruta"]
    res = rx.procesar(U("coord.distribucion"), p, aplicar=True, nombre_archivo="prog.xlsx")
    s.commit()
    rutas = sorted((s.get(Route, i) for i in res["creadas"]), key=lambda r: r.viaje)
    assert [r.viaje for r in rutas] == [1, 2, 3] and all(r.vehicle.placa == "DEM-4T5" for r in rutas)
    assert [st.order.numero for st in rutas[0].stops] == [o1.numero] and [st.order.numero for st in rutas[1].stops] == [o2.numero]
    assert len(rutas[1].carga_libre) == 1 and len(rutas[2].carga_libre) == 1 and not rutas[0].auxiliares


def test_encabezado_transporte_sigue_igual(app, s, U, new_order, tmp_path):
    from app.services import rutas_excel as rx
    man = _manana()
    o1 = new_order([("PT-901", 5)])
    o1.fecha_compromiso = man
    s.commit()
    p = _archivo_empresa(tmp_path / "prog.xlsx", man, "HINO DEM-4T5", "TRANSPORTE",
                         [("", o1.customer.nombre, 48, "ATE", "", "Chofer 1"),
                          ("", o1.customer.nombre, 12, "ATE", "", "")])  # sin columna OV llena: por nombre del cliente
    r = rx.procesar(U("coord.distribucion"), p, aplicar=False)["rutas"][0]
    assert r["ov"] == [o1.numero] and r["libre"] == []  # la 2.ª fila del mismo cliente no se duplica


def test_plantilla_con_placa_combinada_y_viajes(app, s, U, new_order, tmp_path):
    """Plantilla del módulo (OV y Placa): la placa combinada vale para sus filas y «1ER VIAJE» no es una ruta."""
    from app.services import rutas_excel as rx
    man = _manana()
    o1, o2 = new_order([("PT-901", 5)]), new_order([("PT-901", 2)])
    for o in (o1, o2):
        o.fecha_compromiso = man
    s.commit()
    wb = Workbook()
    ws = wb.active
    ws.title = "Programacion"
    ws.append(["Fecha despacho", "Ruta", "OV", "Placa", "Chofer", "Auxiliar 1"])
    ws.append([datetime(man.year, man.month, man.day), "1ER VIAJE", o1.numero, "DEM-4T5", "Chofer 1", "AUXILIAR NO REGISTRADO"])
    ws.append([datetime(man.year, man.month, man.day), "2DO VIAJE", o2.numero, None, None, None])
    ws.merge_cells("D2:D3")
    p = tmp_path / "plantilla.xlsx"
    wb.save(p)
    res = rx.procesar(U("coord.distribucion"), str(p), aplicar=False)
    # V111: los dos viajes son dos rutas de la misma unidad (la placa combinada vale para ambas)
    assert res["formato"] == "plantilla" and not res["errores"] and res["ok"] == 2, res
    r1, r2 = sorted(res["rutas"], key=lambda r: r["viaje"])
    assert r1["placa"] == r2["placa"] == "DEM-4T5" and r1["ov"] == [o1.numero] and r2["ov"] == [o2.numero]
    av = " ".join(r1["avisos"] + r2["avisos"])
    assert "AUXILIAR NO REGISTRADO" in av and "viaje" in av and r2["chofer"] == "Chofer 1"


def test_viaje_reconoce_las_formas_habituales():
    from app.services.rutas_excel import _viaje
    assert [_viaje(x) for x in ("1ER VIAJE", "2do viaje", "3ER  VIAJE", "VIAJE 2", "4TO VIAJE")] == [1, 2, 3, 2, 4]
    assert _viaje("R1") is None and _viaje("RUTA NORTE") is None
