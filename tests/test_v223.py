"""V223 (17-dic-2026): el plan semanal del Jefe de Producción en PDF se lee (días, líneas, productos y cantidades) y se
carga como el Excel. Se arma un PDF ficticio con el mismo formato (productos y cantidades inventados)."""
import io
import os
from datetime import date

from app.models import ProductionPlanRow
from app.services import plan_pdf, plan_semanal

from .test_v64 import _cliente
from .test_web import csrf


def _pdf(path, producto="QUINUA * 250 G - MARCA DEMO"):
    from fpdf import FPDF
    pdf = FPDF(orientation="L", unit="pt", format="A4")
    pdf.add_page()
    pdf.set_font("Helvetica", size=2.4)

    def txt(x, y, t):
        pdf.text(x, y, t)
    dias = [("LUNES", "14/12/2026", 107), ("MARTES", "15/12/2026", 180), ("MIERCOLES", "16/12/2026", 251)]
    for nombre, f, x in dias:
        txt(x + 8, 50, nombre)
        txt(x + 6, 55, f)
        txt(x, 60, "PROYECTADO")
    txt(145, 60, "EJECUTADO")
    nombre_pdf = producto.replace(" * ", " X ").replace(" - ", " ")
    # línea Truer (kg)
    txt(86, 70, "GRANO FICTICIO X 50KG SUPERIOR")
    txt(129, 70, "5,000.00KG")
    txt(146, 70, "4,800.00KG")
    txt(159, 70, "GRANO FICTICIO X 50KG EXTRA")
    txt(201, 70, "2,500.00KG")
    txt(72, 78, "Cuota Truer")
    txt(72, 82, "24,000.00")
    txt(129, 82, "5,000.00KG")
    # línea Raumak 1 y 2 (unidades), con el producto pegado al número como en el PDF real
    txt(86, 92, nombre_pdf)
    txt(129, 92, "300.00UND")
    txt(146, 92, "280.00UND" + nombre_pdf)
    txt(201, 92, "150.00UND")
    txt(70, 100, "Cuota Raumak's")
    txt(72, 104, "46,080.00")
    pdf.output(path)


def test_lee_el_pdf_por_dia_y_linea(tmp_path):
    p = os.path.join(tmp_path, "plan.pdf")
    _pdf(p)
    filas, hoja = plan_pdf.leer(p)
    assert hoja == "PDF"
    t = [(f["fecha"], f["linea"], f["producto"], f["planificado_kg"] or f["cantidad"], f["um"]) for f in filas]
    assert (date(2026, 12, 14), "TRUER", "GRANO FICTICIO * 50KG SUPERIOR", 5000.0, "KG") in t
    assert (date(2026, 12, 15), "TRUER", "GRANO FICTICIO * 50KG EXTRA", 2500.0, "KG") in t
    assert (date(2026, 12, 14), "R1", "QUINUA * 250 G MARCA DEMO", 300.0, "UND") in t
    assert (date(2026, 12, 15), "R1", "QUINUA * 250 G MARCA DEMO", 150.0, "UND") in t  # pegado al número: día siguiente
    lunes = next(f for f in filas if f["producto"].startswith("GRANO FICTICIO * 50KG SUPERIOR"))
    assert "ejecutado 4800" in lunes["observacion"]


def test_se_carga_desde_planeamiento(app, s, U, tmp_path):
    p = os.path.join(tmp_path, "plan.pdf")
    _pdf(p)
    res = plan_semanal.importar(U("jefe.produccion"), p, "plan.pdf")
    s.commit()
    assert res["filas"] == 4 and res["desde"] == date(2026, 12, 14)
    assert s.query(ProductionPlanRow).filter(ProductionPlanRow.archivo == "plan.pdf").count() == 4
    c = _cliente(app, "jefe.produccion")
    with open(p, "rb") as fh:
        r = c.post("/produccion/plan", data={"_csrf": csrf(c, "/produccion/plan"), "accion": "excel", "periodo": "SEMANA",
                                             "archivo": (io.BytesIO(fh.read()), "plan2.pdf")},
                   content_type="multipart/form-data")
    assert r.status_code == 302
    assert s.query(ProductionPlanRow).filter(ProductionPlanRow.archivo == "plan2.pdf").count() == 4
