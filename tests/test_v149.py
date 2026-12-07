"""V149 (07-dic-2026): el informe de estibas en PDF y Excel igual al formato CP-LOG-002: logo sin «SAC» en su
recuadro, N° en rojo dentro del recuadro del código, bloque 1-4 con barra azul y logos de las marcas en el pie."""
import io
import os

from .test_v144 import _form


def test_excel_y_pdf_como_el_formato(app, s, U):
    import openpyxl
    from app.services import estibas as es
    assert os.path.isfile(os.path.join(app.static_folder, "img", "logo_corporacion_productiva_formato.png"))
    r = es.guardar(U("aux.almacen"), _form([("SERVICIO DEMO A", "500", "50")]))
    ws = openpyxl.load_workbook(io.BytesIO(es.excel(r, app.static_folder))).active
    assert ws["D5"].value == f"N° {r.numero}" and ws["D5"].font.color.rgb == "FFC00000"
    assert ws["A7"].fill.fgColor.rgb == "FF4472C4" and ws["A7"].font.bold
    assert len(ws._images) == 3  # logo del encabezado y las dos marcas del pie
    pdf = es.pdf(r, app.static_folder)
    assert pdf[:5] == b"%PDF-" and pdf.count(b"/Subtype /Image") >= 3
