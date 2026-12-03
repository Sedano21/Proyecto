"""V80 (28-nov-2026): el Coordinador de Distribución sube su programación de rutas en Excel (placa, chofer, auxiliares),
también para el día siguiente. Solo datos ficticios."""
import io
from datetime import date, timedelta

import pytest

from app.services.core import BusinessError

from .test_v64 import _cliente


def _xlsx(tmp_path, filas, nombre="prog.xlsx"):
    from openpyxl import Workbook
    from app.services.rutas_excel import COLUMNAS
    wb = Workbook()
    ws = wb.active
    ws.title = "Programacion"
    ws.append(COLUMNAS)
    idx = {c: i for i, c in enumerate(COLUMNAS)}
    for f in filas:
        row = [None] * len(COLUMNAS)
        for k, v in f.items():
            row[idx[k]] = v
        ws.append(row)
    p = tmp_path / nombre
    wb.save(p)
    return str(p)


def _ovs(new_order):
    return new_order([("PT-901", 5)], ruc="20000000001"), new_order([("PT-905", 20)], ruc="20000000002")


def test_plantilla_trae_las_ov_y_las_listas(s, U, new_order):
    from openpyxl import load_workbook
    from app.services import rutas_excel as rx
    o1, o2 = _ovs(new_order)
    s.commit()
    wb = load_workbook(io.BytesIO(rx.plantilla(date.today() + timedelta(days=5))))
    assert wb.sheetnames == ["Programacion", "Datos", "Instrucciones"]
    ovs = [r[3] for r in wb["Programacion"].iter_rows(min_row=2, values_only=True)]
    assert o1.numero in ovs and o2.numero in ovs
    assert any(r[0] == "DEM-4T5" for r in wb["Datos"].iter_rows(min_row=2, values_only=True))
    assert wb["Programacion"].data_validations.dataValidation  # listas desplegables


def test_revisar_no_guarda_y_aplicar_crea_las_rutas_del_dia_siguiente(s, U, new_order, tmp_path):
    from app.models import Route
    from app.services import rutas_excel as rx
    o1, o2 = _ovs(new_order)
    s.commit()
    man = date.today() + timedelta(days=1)
    p = _xlsx(tmp_path, [
        {"Fecha despacho": man, "Ruta": "1", "Orden": 2, "OV": o1.numero, "Placa": "dem-4t5", "Chofer": "chofer 1",
         "Auxiliar 1": U("aux.despacho").nombre, "Auxiliar 2": U("aux.despacho2").nombre, "Hora salida": "730"},
        {"Fecha despacho": man, "Ruta": "1", "Orden": 1, "OV": o2.numero},
    ])
    antes = s.query(Route).count()
    res = rx.procesar(U("coord.distribucion"), p, aplicar=False)
    s.rollback()
    assert res["ok"] == 1 and not res["con_error"] and s.query(Route).count() == antes
    assert res["rutas"][0]["ov"] == [o2.numero, o1.numero]  # respeta el orden de visita
    res = rx.procesar(U("coord.distribucion"), p, aplicar=True, nombre_archivo="prog.xlsx")
    s.commit()
    r = s.get(Route, res["creadas"][0])
    assert r.fecha == man and r.manual and r.vehicle.placa == "DEM-4T5" and r.hora_salida_prog == "07:30"
    assert r.auxiliares == [U("aux.despacho").id, U("aux.despacho2").id] and len(r.stops) == 2
    assert any("Excel" in a for a in r.advertencias)
    # V96: subirlo de nuevo no duplica: lo subido prima y reemplaza la ruta de la carga anterior (aún no confirmada)
    res = rx.procesar(U("coord.distribucion"), p, aplicar=True)
    s.commit()
    assert res["ok"] == 1 and s.get(Route, r.id).estado == "ANULADA"
    assert s.query(Route).filter(Route.estado == "PROPUESTA", Route.id == res["creadas"][0]).count() == 1


def test_errores_por_fila_y_entre_rutas(s, U, new_order, tmp_path):
    from app.services import rutas_excel as rx
    o1, o2 = _ovs(new_order)
    s.commit()
    man = date.today() + timedelta(days=1)
    p = _xlsx(tmp_path, [
        {"Fecha despacho": man, "Ruta": "A", "OV": o1.numero, "Placa": "DEM-4T5", "Chofer": "Chofer 1"},
        {"Fecha despacho": man, "Ruta": "B", "OV": o2.numero, "Placa": "DEM-4T5", "Chofer": "Chofer 2"},
        {"Fecha despacho": man, "Ruta": "C", "OV": "OV-NO-EXISTE", "Placa": "DEM-10T"},
        {"Fecha despacho": man, "Ruta": "D", "OV": o1.numero, "Placa": "DEM-10T"},
        {"Fecha despacho": man, "Ruta": "E", "OV": o2.numero, "Placa": "ZZZ999", "Chofer": "Nadie Ficticio"},
    ])
    res = rx.procesar(U("coord.distribucion"), p)
    # V107: una OV que no está en el módulo ya no es error: la fila va como entrega sin OV, con aviso en su ruta.
    # V112: «permite subir la ruta y solo alerta los errores»: la misma OV o la misma placa en dos rutas, una placa que
    # no está en Flota o un chofer no registrado tampoco detienen la carga: son avisos y todas las rutas se crean
    assert not res["errores"] and res["con_error"] == 0 and res["ok"] == 5, res
    por = {r["ruta"]: r for r in res["rutas"]}
    assert any("OV-NO-EXISTE" in a for a in por["C"]["avisos"]) and any("OV-NO-EXISTE" in x for x in por["C"]["libre"])
    assert any("dos rutas del archivo" in a for a in por["B"]["avisos"])  # placa DEM-4T5 repetida: B sin unidad
    assert any("dos rutas del archivo" in a for a in por["D"]["avisos"]) and any(o1.numero in x for x in por["D"]["libre"])
    assert any("ZZZ999 no está en Flota" in a for a in por["E"]["avisos"]) and por["E"]["placa"] == "ZZZ999"
    with pytest.raises(BusinessError, match="Distribución"):
        rx.procesar(U("vendedor1"), p)


def test_fecha_pasada_y_cabecera(s, U, new_order, tmp_path):
    from app.services import rutas_excel as rx
    o1, _ = _ovs(new_order)
    s.commit()
    p = _xlsx(tmp_path, [{"Fecha despacho": date.today() - timedelta(days=1), "Ruta": "1", "OV": o1.numero,
                          "Placa": "DEM-4T5", "Chofer": "Chofer 1"}])
    res = rx.procesar(U("coord.distribucion"), p)
    assert "fechas pasadas" in res["rutas"][0]["errores"][0]
    from openpyxl import Workbook
    wb = Workbook()
    wb.active.append(["Algo", "Otra"])
    wb.active.append([1, 2])
    q = tmp_path / "malo.xlsx"
    wb.save(q)
    with pytest.raises(BusinessError, match="Placa"):
        rx.procesar(U("coord.distribucion"), str(q))


def test_pantalla_y_boton(app, s, U, new_order, tmp_path):
    o1, o2 = _ovs(new_order)
    s.commit()
    c = _cliente(app, "coord.distribucion")
    assert "Subir mi programación en Excel" in c.get("/distribucion/").get_data(as_text=True)
    html = c.get("/distribucion/programacion-excel").get_data(as_text=True)
    assert "Descargar plantilla" in html and "Revisar archivo" in html
    rv = c.get("/distribucion/programacion-excel?descargar=1")
    assert rv.status_code == 200 and rv.data[:2] == b"PK"
    assert _cliente(app, "vendedor1").get("/distribucion/programacion-excel").status_code == 403


def test_plantilla_trae_la_propuesta_del_sistema_y_el_excel_la_reemplaza(s, U, new_order, tmp_path):
    from openpyxl import load_workbook
    from app.models import Route
    from app.services import rutas_excel as rx
    from app.services.rutas_manual import automatic_proposal
    o1, o2 = _ovs(new_order)
    s.commit()
    st = automatic_proposal(o1)
    if st is None:
        pytest.skip("la OV no quedó en una propuesta automática en este escenario")
    prop = st.route
    if prop.fecha < date.today():
        pytest.skip("propuesta en fecha pasada")
    wb = load_workbook(io.BytesIO(rx.plantilla(prop.fecha)))
    fila = next(r for r in wb["Programacion"].iter_rows(min_row=2, values_only=True) if r[3] == o1.numero)
    assert fila[1] == f"R{prop.id}" and fila[8] == (prop.vehicle.placa if prop.vehicle else None or "")
    p = _xlsx(tmp_path, [{"Fecha despacho": prop.fecha, "Ruta": "X", "OV": o1.numero, "Placa": "DEM-10T", "Chofer": "Chofer 2"}])
    res = rx.procesar(U("coord.distribucion"), p, aplicar=True)
    s.commit()
    assert res["creadas"], res
    nueva = s.get(Route, res["creadas"][0])
    assert nueva.stops[0].order_id == o1.id and automatic_proposal(o1) is None  # la OV pasó a la ruta del Excel


def test_ruta_de_practica_en_el_menu(app, s, U):
    for u, texto in (("coord.distribucion", "Ruta de práctica (capacitar choferes)"), ("aux.despacho", "Practicar mi ruta (ejemplo)")):
        html = _cliente(app, u).get("/").get_data(as_text=True)
        assert texto in html and "/distribucion/mi-ruta/practica" in html, u
