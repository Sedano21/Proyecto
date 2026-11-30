"""V88 (01-dic-2026): plan de producción con el formato de la hoja PROGRAMACION, líneas nuevas y tipos de producto por
línea, receta en la programación por línea, prueba del escaneo (celular / RF) y datos internos de guías y facturas de
SAP. Solo datos ficticios."""
import io
from datetime import date, datetime

import pytest

from app.services.core import BusinessError

from .test_v64 import _cliente


def _excel_programacion(path, dia):
    from openpyxl import Workbook
    from app.services.plan_semanal import ENCABEZADOS
    wb = Workbook()
    wb.active.title = "REQ"
    wb.active.append(["otra hoja"])
    ws = wb.create_sheet("PROGRAMACION")
    for _ in range(6):
        ws.append(["PLAN DE PRODUCCION SEMANAL (DEMO)"])
    ws.append(ENCABEZADOS)
    d = datetime(dia.year, dia.month, dia.day)
    sem = dia.isocalendar()[1]
    ws.append([d, sem, 101, "R1&R2", True, "EN COLA", "CLIENTE DEMO", 50, 0.5, "UNIDADES", "PT-901",
               "ARVEJA VERDE PARTIDA * 500 G - MARCA DEMO", 50, 1, "ARVEJA VERDE PARTIDA", ""])
    ws.append([d, sem, None, "SELECCIÓN MANUAL", False, "", "", 1000, None, "KG", "MP-901", "ARVEJA VERDE PARTIDA", 50, 20,
               "ARVEJA VERDE PARTIDA", "fila de prueba"])
    ws.append([d, sem, None, "R3", False, "", "", 200, 5, "UNIDADES", "MP-902", "LENTEJA", 50, 4, "LENTEJA", ""])
    ws.append([d, sem, None, "ENVASADO MANUAL", False, "", "", 80, 1, "UNIDADES", "PT-999999", "PRODUCTO FICTICIO XYZ",
               50, "#DIV/0!", "QUINUA", ""])
    ws.append([None, sem, None, None, False, None, None, None, None, None, " ", None, None, "#DIV/0!", None, None])
    wb.save(path)


def test_lineas_nuevas_y_tipos_de_producto(app, s, U):
    from app.services import lineas_prod as lp
    from app.services import production as psvc
    jefe = U("jefe.produccion")
    hoy = date.today()
    with pytest.raises(BusinessError, match="solo genera PT y MQ"):
        psvc.add_plan(jefe, "DIA", hoy, "MP-901", 100, "R1")
    assert psvc.add_plan(jefe, "DIA", hoy, "PT-901", 10, "R1").line_code == "R1"
    assert psvc.add_plan(jefe, "DIA", hoy, "MP-901", 100, "SEL_MANUAL").line_code == "SEL_MANUAL"
    with pytest.raises(BusinessError):
        lp.guardar(U("vendedor1"), "R4", "RAUMAK 4", nueva=True)
    l = lp.guardar(jefe, "r4", "RAUMAK 4 (demo)", 1200, "ENVASADO", ["PT", "MQ"], ["RAUMAK 4", "R4"], True, nueva=True)
    s.commit()
    assert l.code == "R4" and "R4" in lp.codigos() and "R4" in lp.de_envasado()
    from app.services.parte import tipo_linea
    from app.services.plan_excel import _linea
    assert tipo_linea("R4") == "ENVASADO" and _linea("raumak 4") == "R4"
    with pytest.raises(BusinessError, match="R4 solo genera"):
        psvc.add_plan(jefe, "DIA", hoy, "MP-902", 5, "R4")
    with pytest.raises(BusinessError, match="Ya existe"):
        lp.guardar(jefe, "R4", "otra", nueva=True)
    c = _cliente(app, "jefe.produccion")
    html = c.get("/produccion/lineas").get_data(as_text=True)
    assert "RAUMAK 4 (demo)" in html and "Nueva línea" in html
    assert "R4" in c.get("/produccion/plan").get_data(as_text=True)


def test_plan_semanal_con_el_excel_de_produccion(app, s, U, tmp_path):
    from app.models import ProductionPlan, ProductionPlanRow
    from app.services import plan_semanal as ps
    hoy = date.today()
    p = tmp_path / "control_demo.xlsx"
    _excel_programacion(p, hoy)
    c = _cliente(app, "jefe.produccion")
    r = c.post("/produccion/plan", data={"accion": "excel", "periodo": "DIA", "archivo": (open(p, "rb"), "control_demo.xlsx")},
               content_type="multipart/form-data")
    assert r.status_code == 302 and "/plan/semanal" in r.headers["Location"]
    filas = list(s.query(ProductionPlanRow).order_by(ProductionPlanRow.fila))
    assert len(filas) == 4  # la fila vacía (solo fórmulas) no se guarda; las demás sí, aunque no coincidan
    pt, mp, r3, xyz = filas
    assert pt.op == "101" and pt.programado and pt.ejecutado == "EN COLA" and pt.line_code == "R1" and pt.plan_id
    assert s.get(ProductionPlan, pt.plan_id).cantidad == pytest.approx(100)  # 50 kg ÷ 0,5 kg por unidad
    assert mp.line_code == "SEL_MANUAL" and s.get(ProductionPlan, mp.plan_id).cantidad == pytest.approx(1000)
    assert r3.plan_id is None and any("solo genera PT y MQ" in a for a in r3.avisos)
    assert xyz.product_code == "" and xyz.cantidad is None and any("#DIV/0!" in a for a in xyz.avisos)
    # se vuelve a subir: reemplaza las filas del Excel en esas fechas (no duplica)
    with open(p, "rb") as fh:
        ps.importar(U("jefe.produccion"), fh.name, "control_demo.xlsx")
    s.commit()
    assert s.query(ProductionPlanRow).count() == 4
    html = c.get(f"/produccion/plan/semanal?desde={hoy.isoformat()}&hasta={hoy.isoformat()}").get_data(as_text=True)
    assert "PRODUCTO FICTICIO XYZ" in html and "PLANIFICADO MP- KG" in html and "CANTIDAD / SACOS" in html
    plan = c.get(f"/produccion/plan?periodo=DIA&dia={hoy.isoformat()}").get_data(as_text=True)
    assert "Plan semanal de Producción" in plan and "Receta de PT-901" in plan and "MP-901" in plan
    x = c.get(f"/produccion/plan/semanal?desde={hoy.isoformat()}&hasta={hoy.isoformat()}&formato=xlsx")
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(x.data)).active
    assert ws.max_row == 5 and ws.cell(1, 8).value == "PLANIFICADO MP- KG"
    # se agrega y se quita una fila desde el módulo
    nueva = ps.guardar(U("jefe.produccion"), None, {"fecha": hoy.isoformat(), "linea": "R3", "codigo": "PT-901",
                                                     "producto": "ARVEJA DEMO", "planificado_kg": "25", "um": "UNIDADES",
                                                     "presentacion": "0.5"})
    s.commit()
    assert nueva.origen == "MANUAL" and nueva.semana == hoy.isocalendar()[1] and nueva.plan_id
    with pytest.raises(BusinessError):
        ps.quitar(U("jefe.produccion"), nueva.id, "")
    ps.quitar(U("jefe.produccion"), nueva.id, "prueba")
    s.commit()
    assert s.get(ProductionPlanRow, nueva.id) is None
    with pytest.raises(BusinessError):
        ps.guardar(U("vendedor1"), None, {"fecha": hoy.isoformat(), "codigo": "PT-901"})


def test_probar_el_escaneo_como_rf(app, s, U):
    from app.models import StockLot
    c = _cliente(app, "lider.almacen")
    html = c.get("/almacen/escaneo-prueba").get_data(as_text=True)
    assert "Probar el escaneo" in html and "<svg" in html
    assert c.get("/almacen/escaneo-prueba/leer?codigo=PRUEBA-RF|LOTE-PRUEBA-01").get_json()["demo"] is True
    lot = s.query(StockLot).filter(StockLot.cantidad > 0).first()
    d = c.get(f"/almacen/escaneo-prueba/leer?codigo={lot.product_code}|{lot.lote}").get_json()
    assert d["ok"] and d["sku"] == lot.product_code and d["lotes"]
    assert c.get("/almacen/escaneo-prueba/leer?codigo=NOEXISTE-1|X").get_json()["ok"] is False


class _SLGuia:
    cfg = {}

    def login(self, *a, **k):
        pass

    def logout(self):
        pass

    def get_all(self, path, params=None):
        if path == "UserFieldsMD":
            return [{"Name": "SMC_PLACA", "Description": "Placa del vehículo"},
                    {"Name": "SMC_MODALIDAD", "Description": "Modalidad de traslado",
                     "ValidValuesMD": [{"Value": "02", "Description": "Transporte privado"}]},
                    {"Name": "SMC_FECINI", "Description": "Fecha inicio traslado"}]
        return []

    def _req(self, method, path, body=None):
        return {"DocEntry": 501, "Comments": "OC 123 · nota interna de quien registró (demo)", "Address2": "Dirección demo",
                "U_SMC_PLACA": "ABC-123", "U_SMC_MODALIDAD": "02", "U_SMC_FECINI": "2026-12-01T00:00:00Z", "U_VACIO": "",
                "DocumentLines": []}


def test_datos_internos_de_guias_y_facturas_de_sap(app, s, U, monkeypatch, new_order):
    from app.models import SapMovement
    from app.services import ov_sap, sap_sl
    o = new_order([("PT-901", 5)])
    s.add(SapMovement(clave="GUIA:501:0", tipo="GUIA", docentry=501, documento="T001-501", fecha=date.today(),
                      ov_numero=o.numero, cliente="CLIENTE DEMO", product_code="PT-901", cantidad=5))
    s.commit()
    monkeypatch.setattr(sap_sl, "configured", lambda: True)
    monkeypatch.setattr(sap_sl, "ServiceLayer", _SLGuia)
    g = ov_sap.guia_sap(501)
    campos = {c["descripcion"]: c["valor"] for c in g["internos"].campos}
    assert campos["Placa del vehículo"] == "ABC-123" and campos["Modalidad de traslado"].startswith("Transporte privado")
    assert campos["Fecha inicio traslado"] == "01/12/2026" and "U_VACIO" not in str(g["internos"].campos)
    assert "nota interna" in g["internos"].comentarios
    s.commit()
    c = _cliente(app, "jefe.distribucion") if False else _cliente(app, "coord.distribucion")
    html = c.get("/ov/guia-sap/501?sap=0").get_data(as_text=True)
    assert "Placa del vehículo" in html and "ABC-123" in html
    from app.services.sap_doc_extras import de_ov
    assert "Guía T001-501" in de_ov(o)
