"""V144 (07-dic-2026): informe de estibas con varias mercaderías (cada una con cantidad y peso), exportación en PDF y
cuadrillas de la lista del usuario en el desplegable. Datos ficticios salvo la lista de cuadrillas autorizada."""
import io
import re

from werkzeug.datastructures import MultiDict

from app.services.core import param

BASE = [("fecha", "2026-12-07"), ("costo_tn", "10"), ("cuadrilla", "PANDA"), ("tipo_operacion", "ESTIBA - CARGA"),
        ("motivo", "VENTA"), ("estado", "REGISTRADO"), ("tipo_documento", "FACTURA")]


def _form(lineas, extra=()):
    d = MultiDict(BASE + list(extra))
    for p, c, w in lineas:
        d.add("producto", p)
        d.add("cantidad", c)
        d.add("peso_presentacion", w)
    return d


def test_varias_mercaderias_suman_kg(app, s, U):
    from app.services import estibas as es
    r = es.guardar(U("aux.almacen"), _form([("SERVICIO DEMO A", "100", "50"), ("SERVICIO DEMO B", "40", "25"), ("", "", "")]))
    s.commit()
    assert [x["descripcion"] for x in es.lineas_de(r)] == ["SERVICIO DEMO A", "SERVICIO DEMO B"]
    c = es.calculo(r)
    assert c["kg"] == 6000 and c["tn"] == 6 and c["neto"] == 60 and c["total"] == 70.8
    assert r.descripcion == "SERVICIO DEMO A" and r.cantidad == 100  # la primera sigue en los campos del formato


def test_informe_anterior_de_una_sola_mercaderia(app, s, U):
    from app.models import EstibaReport
    from app.services import estibas as es
    from datetime import date
    r = EstibaReport(numero="002 - 999", fecha=date.today(), descripcion="DEMO", cantidad=10, peso_presentacion=50,
                     costo_tn=12, lineas=[])
    assert es.lineas_de(r)[0]["cantidad"] == 10 and es.calculo(r)["kg"] == 500


def test_excel_y_pdf_con_varias_mercaderias(app, s, U):
    import openpyxl
    from app.services import estibas as es
    r = es.guardar(U("aux.almacen"), _form([("SERVICIO DEMO A", "100", "50"), ("SERVICIO DEMO B", "40", "25")]))
    ws = openpyxl.load_workbook(io.BytesIO(es.excel(r, app.static_folder))).active
    assert ws["B8"].value == "SERVICIO DEMO A" and ws["B9"].value == "SERVICIO DEMO B" and ws["C9"].value == 40
    assert ws["D16"].value == "12. TOTAL KG" and ws["D17"].value == 6000  # lo de abajo baja una fila
    pdf = es.pdf(r, app.static_folder)
    assert pdf[:5] == b"%PDF-" and len(pdf) > 1000
    assert es.pdf_lista([r])[:5] == b"%PDF-"


def test_cuadrillas_de_la_lista_y_pantalla(app, s, U):
    from app.seed import sync_catalogs
    sync_catalogs()
    s.commit()
    cs = param("estibas_cuadrillas")
    for n in ("ELIAS QUISPE", "ANIBAL PEREZ", "PANDA", "PELAYO", "JUNIOR", "MONTACARGAS J & R"):
        assert n in cs
    from .test_web import login
    c = app.test_client()
    login(c, "coord.almacen")
    html = c.get("/almacen/estibas/nuevo").get_data(as_text=True)
    assert "Agregar otra mercadería" in html and "MONTACARGAS J &amp; R" in html and "Otros…" in html
    tok = re.search(r'name="_csrf" value="([^"]+)"', html).group(1)
    data = MultiDict(BASE + [("_csrf", tok), ("producto", "SERVICIO DEMO A"), ("cantidad", "10"), ("peso_presentacion", "50"),
                             ("producto", "SERVICIO DEMO B"), ("cantidad", "5"), ("peso_presentacion", "40")])
    r = c.post("/almacen/estibas/nuevo", data=data, follow_redirects=False)
    assert r.status_code == 302
    from app.models import EstibaReport
    e = s.query(EstibaReport).order_by(EstibaReport.id.desc()).first()
    assert len(e.lineas) == 2
    assert c.get(f"/almacen/estibas/{e.id}/pdf").data[:5] == b"%PDF-"
    assert c.get("/almacen/estibas?formato=pdf").data[:5] == b"%PDF-"
    lista = c.get("/almacen/estibas").get_data(as_text=True)
    assert "Relación en PDF" in lista and "SERVICIO DEMO B" in lista
