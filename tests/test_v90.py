"""V90 (01-dic-2026): la programación de distribución se sube en el formato de la empresa (TRANSPORTE · CLIENTE · PESO ·
DIRECCIÓN · HR CITA · HR SALIDA PROGRAMADA · PERSONAL, un bloque por día) sin exigir placa ni OV. Solo datos ficticios."""
from datetime import date, datetime, time, timedelta

from .test_v64 import _cliente

CAB = ["CLIENTE", "PESO", "DIRECCIÓN", "HR CITA", "HR SALIDA PROGRAMADA", "PERSONAL"]


def _formato_empresa(path, dias, unidades):
    """dias: [fecha]; unidades: [(transporte, {fecha: [filas]})] con filas (cliente, peso, dirección, cita, salida, personal)."""
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "DICIEMBRE"
    ws.cell(1, 1, "TRANSPORTE")
    ws.merge_cells(start_row=1, start_column=1, end_row=3, end_column=1)
    for k, f in enumerate(dias):
        c0 = 2 + k * len(CAB)
        ws.cell(1, c0, ["LUNES", "MARTES", "MIÉRCOLES", "JUEVES", "VIERNES", "SÁBADO", "DOMINGO"][f.weekday()])
        ws.merge_cells(start_row=1, start_column=c0, end_row=1, end_column=c0 + len(CAB) - 1)
        ws.cell(2, c0, datetime(f.year, f.month, f.day))
        ws.merge_cells(start_row=2, start_column=c0, end_row=2, end_column=c0 + len(CAB) - 1)
        for j, h in enumerate(CAB):
            ws.cell(3, c0 + j, h)
    fila = 4
    for transporte, por_dia in unidades:
        alto = max(len(v) for v in por_dia.values()) + 2
        ws.cell(fila, 1, transporte)
        ws.merge_cells(start_row=fila, start_column=1, end_row=fila + alto - 1, end_column=1)
        for k, f in enumerate(dias):
            c0 = 2 + k * len(CAB)
            for i, vals in enumerate(por_dia.get(f, [])):
                for j, v in enumerate(vals):
                    ws.cell(fila + i, c0 + j, v)
        fila += alto
    wb.save(path)
    return str(path)


def test_programacion_en_el_formato_de_la_empresa(app, s, U, new_order, tmp_path):
    from app.models import Route
    from app.services import rutas_excel as rx
    hoy = date.today()
    man = hoy + timedelta(days=1)
    while man.weekday() == 6:
        man += timedelta(days=1)
    ayer = hoy - timedelta(days=1)
    o1 = new_order([("PT-901", 5)], ruc="20000000001")
    o1.fecha_compromiso = man
    s.commit()
    cli = o1.customer.nombre
    aux = U("aux.despacho").nombre
    p = _formato_empresa(tmp_path / "programacion.xlsx", [ayer, man], [
        ("HINO DEM-4T5", {ayer: [("CLIENTE DE AYER", 100, "ATE", None, None, "Chofer 1")],
                          man: [(cli, 140, "MIRAFLORES", None, time(6, 0), f"Chofer 1, {aux}"),
                                ("RECOJO DE MERCADERÍA DEMO", 25000, "LENTEJA DEMO", time(7, 0), None, "Chofer 1")]}),
        ("UNIDAD SIN PLACA XYZ", {man: [("CLIENTE SIN OV DEMO", 3900, "PUENTE PIEDRA", None, None, "PERSONA NO REGISTRADA"),
                                        ("UT DISPONIBLE", None, None, None, None, None)]}),
    ])
    antes = s.query(Route).count()
    res = rx.procesar(U("coord.distribucion"), p, aplicar=False)
    assert res["formato"] == "empresa" and not res["errores"] and res["ok"] == 2, res["rutas"]
    assert res["omitidos"] and res["omitidos"][0]["fecha"] == ayer  # los días pasados no se cargan
    r1, r2 = res["rutas"]
    assert r1["placa"] == "DEM-4T5" and r1["chofer"] == "Chofer 1" and r1["auxiliares"] == [aux] and r1["hora"] == "06:00"
    assert r1["ov"] == [o1.numero] and any("RECOJO DE MERCADERÍA DEMO" in x for x in r1["libre"])
    assert r2["placa"] == "" and r2["ov"] == [] and any("CLIENTE SIN OV DEMO" in x for x in r2["libre"])
    assert any("PERSONA NO REGISTRADA" in a for a in r2["avisos"])
    assert not any("DISPONIBLE" in x for x in r2["libre"])
    s.rollback()
    assert s.query(Route).count() == antes  # revisar no guarda
    res = rx.procesar(U("coord.distribucion"), p, aplicar=True, nombre_archivo="programacion.xlsx")
    s.commit()
    assert len(res["creadas"]) == 2
    sin = s.get(Route, res["creadas"][1])
    assert sin.vehicle_id is None and sin.carga_libre and any("Falta asignar la unidad" in a for a in sin.advertencias)
    con = s.get(Route, res["creadas"][0])
    assert [st.order.numero for st in con.stops] == [o1.numero]
    # la pantalla reconoce el formato
    c = _cliente(app, "coord.distribucion")
    with open(p, "rb") as fh:
        html = c.post(__import__("flask").url_for("dist.routes_excel") if False else "/distribucion/programacion-excel", data={"accion": "revisar", "fecha": man.isoformat(),
                                                         "archivo": (fh, "programacion.xlsx")},
                      content_type="multipart/form-data").get_data(as_text=True)
    assert "programación de Distribución" in html


def test_programacion_desde_una_imagen(app, s, U, new_order, tmp_path, monkeypatch):
    """V91: la foto o captura de la programación se lee (API de Claude, aquí simulada) y pasa por la misma revisión."""
    from app.models import Route
    from app.services import rutas_excel as rx
    from app.services import rutas_imagen as ri
    from app.services.core import BusinessError
    import pytest
    man = date.today() + timedelta(days=1)
    while man.weekday() == 6:
        man += timedelta(days=1)
    img = tmp_path / "programacion.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 100)  # imagen ficticia (la lectura está simulada)
    monkeypatch.setattr(ri, "configurado", lambda: False)
    with pytest.raises(BusinessError, match="no está activada"):
        rx.procesar(U("coord.distribucion"), str(img), aplicar=False)
    llamadas = []

    def falso(path):
        llamadas.append(path)
        return {"dias": [{"fecha": man.isoformat(), "unidades": [
            {"transporte": "HINO DEM-4T5", "filas": [
                {"cliente": "CLIENTE IMAGEN DEMO", "peso": "140", "direccion": "MIRAFLORES", "hr_cita": "",
                 "hr_salida": "6:00:00", "personal": "Chofer 1"},
                {"cliente": "UT DISPONIBLE", "peso": "", "direccion": "", "hr_cita": "", "hr_salida": "", "personal": ""}]}]}]}
    monkeypatch.setattr(ri, "configurado", lambda: True)
    monkeypatch.setattr(ri, "_llamar", falso)
    res = rx.procesar(U("coord.distribucion"), str(img), aplicar=False)
    s.rollback()
    assert res["formato"] == "imagen" and res["ok"] == 1 and not res["errores"]
    r = res["rutas"][0]
    assert r["placa"] == "DEM-4T5" and r["chofer"] == "Chofer 1" and r["hora"] == "06:00"
    assert any("CLIENTE IMAGEN DEMO" in x for x in r["libre"])
    antes = s.query(Route).count()
    res = rx.procesar(U("coord.distribucion"), str(img), aplicar=True, nombre_archivo="programacion.png")
    s.commit()
    assert len(llamadas) == 1  # confirmar usa lo leído en la revisión: la imagen no se vuelve a leer
    assert s.query(Route).count() == antes + 1


def test_lo_subido_prima_y_le_llega_al_chofer(app, s, U, new_order, tmp_path):
    """V96: la ruta del Excel reemplaza la propuesta no confirmada con la misma unidad y el aviso le llega al chofer."""
    from app.models import Alert, Driver, Route, Vehicle
    from app.services import rutas_excel as rx
    from app.services import rutas_manual as rm
    man = date.today() + timedelta(days=1)
    while man.weekday() == 6:
        man += timedelta(days=1)
    o1 = new_order([("PT-901", 5)], ruc="20000000001")
    o1.fecha_compromiso = man
    s.commit()
    v = s.query(Vehicle).filter_by(placa="DEM-4T5").one()
    d = s.query(Driver).filter_by(nombre="Chofer 1").first()
    vieja = rm.create_manual(U("coord.distribucion"), man, {"vehicle_id": v.id, "driver_id": d.id}, [o1.id])
    s.commit()
    p = _formato_empresa(tmp_path / "prog.xlsx", [man], [
        ("HINO DEM-4T5", {man: [(o1.customer.nombre, 140, "MIRAFLORES", None, None, "Chofer 1")]})])
    res = rx.procesar(U("coord.distribucion"), p, aplicar=True, nombre_archivo="prog.xlsx")
    s.commit()
    assert res["ok"] == 1 and not res["errores"], res["rutas"]
    assert s.get(Route, vieja.id).estado == "ANULADA"
    nueva = s.get(Route, res["creadas"][0])
    assert [st.order.numero for st in nueva.stops] == [o1.numero]
    aviso = s.query(Alert).filter_by(type_code="RUTA_ASIGNADA_PERSONAL", entidad_id=str(nueva.id)).one()
    assert d.user_id in (aviso.usuarios or [])
    # se vuelve a subir: reemplaza la ruta de la carga anterior (no duplica)
    res2 = rx.procesar(U("coord.distribucion"), p, aplicar=True, nombre_archivo="prog.xlsx")
    s.commit()
    assert res2["ok"] == 1 and s.get(Route, nueva.id).estado == "ANULADA"
    assert "Mi ruta" in aviso.mensaje
