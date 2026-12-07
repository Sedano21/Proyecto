"""V146 (07-dic-2026): «todo lo que son reportes e informes que permita descarga en Excel y PDF». Cualquier descarga en
Excel sale también en PDF (?pdf=1) y cualquier informe en pantalla también en Excel (?xls=1). Datos ficticios."""
import io


def _xlsx():
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["Reporte demo"])
    ws.append(["Código", "Descripción", "Cantidad", "Fecha"])
    from datetime import date
    ws.append(["PT-DEMO", "PRODUCTO DEMO", 12.5, date(2026, 12, 7)])
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def test_excel_a_pdf():
    from app.services.pdfreport import xlsx_to_pdf
    pdf = xlsx_to_pdf(_xlsx(), "Reporte demo")
    assert pdf[:5] == b"%PDF-" and len(pdf) > 800


def test_descargas_en_el_otro_formato(app, s, U):
    from .test_web import login
    c = app.test_client()
    login(c, "coord.almacen")
    r = c.get("/almacen/contenedores?formato=xlsx&pdf=1")  # relación de contenedores (Excel) en PDF
    assert r.status_code == 200 and r.mimetype == "application/pdf" and r.data[:5] == b"%PDF-"
    assert ".pdf" in r.headers["Content-Disposition"]
    r = c.get("/almacen/contenedores?xls=1")  # la pantalla del informe en Excel
    assert r.status_code == 200 and r.data[:2] == b"PK"
    r = c.get("/almacen/contenedores?formato=xlsx")  # sin el parámetro, todo sigue igual
    assert r.data[:2] == b"PK"
    html = c.get("/almacen/contenedores").get_data(as_text=True)
    assert "/static/v146.js" in html


def test_documentos_quedan_solo_en_pdf(app):
    import os
    for f in ("quote_print.html", "v70_guia_sap.html", "v70_factura_sap.html"):
        t = open(os.path.join(app.root_path, app.template_folder, f), encoding="utf-8").read()
        assert "data-solo" in t, f
