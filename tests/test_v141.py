"""V141 (07-dic-2026): informe de trabajos de externos – estiba (CP-LOG-002). Lo completan todos los perfiles de
Almacén, el Jefe de Logística, el Jefe de Operaciones y el Coordinador y el Asistente de Distribución. Factura: costo neto
más IGV; recibo: con o sin retención del impuesto a la renta. Datos ficticios."""
import io
import re
from datetime import date

import pytest
from werkzeug.datastructures import MultiDict

from app.services.core import BusinessError, param

BASE = {"fecha": "2026-12-07", "producto": "SERVICIO DEMO DE ESTIBA", "cantidad": "1000", "peso_presentacion": "50",
        "costo_tn": "12", "cuadrilla": "OTROS", "cuadrilla_otro": "Cuadrilla Demo Uno",
        "tipo_operacion": "ESTIBA - DESCARGA", "motivo": "IMPORTACIONES", "cliente_proveedor": "proveedor demo",
        "estado": "REGISTRADO", "documento_numero": "e001-1", "observacion": "prueba"}


def _form(**k):
    return MultiDict(dict(BASE, **k))


def test_quienes_registran(app, s, U):
    from app.services import estibas as es
    for u in ("coord.almacen", "coord.almacen.mp", "superv.almacen", "lider.almacen", "asist.almacen", "aux.almacen",
              "montacarguista", "jefe.logistica", "jefe.operaciones", "coord.distribucion", "asist.distribucion"):
        assert es.puede(U(u)), u
    for u in ("conductor1", "jefe.ventas", "vendedor1"):
        assert not es.puede(U(u)), u
    with pytest.raises(BusinessError, match="Almacén, Logística"):
        es.guardar(U("conductor1"), _form())


def test_factura_neto_mas_igv_y_cuadrilla_nueva_en_la_lista(app, s, U):
    from app.services import estibas as es
    r = es.guardar(U("aux.almacen"), _form(tipo_documento="FACTURA"))
    s.commit()
    c = es.calculo(r)
    assert (c["kg"], c["tn"], c["neto"]) == (50000, 50, 600)  # 1000 sacos × 50 kg = 50 TN × S/ 12
    assert c["igv"] == 108 and c["total"] == 708 and c["retencion"] is None
    assert r.numero.startswith("002 - ") and r.cuadrilla == "CUADRILLA DEMO UNO" and r.documento_numero == "E001-1"
    assert "CUADRILLA DEMO UNO" in param("estibas_cuadrillas")  # la próxima vez ya está en la lista


def test_recibo_con_y_sin_retencion(app, s, U):
    from app.services import estibas as es
    r = es.guardar(U("coord.distribucion"), _form(tipo_documento="RECIBO", con_retencion="1"))
    c = es.calculo(r)
    assert c["neto"] == 600 and c["retencion"] == 48 and c["total"] == 552 and c["igv"] is None
    r = es.guardar(U("coord.distribucion"), _form(tipo_documento="RECIBO", con_retencion="0"), r)
    c = es.calculo(r)
    assert c["retencion"] is None and c["total"] == 600
    r = es.guardar(U("coord.distribucion"), _form(tipo_documento="FACTURA", con_retencion="1"), r)
    assert not r.con_retencion  # la retención solo aplica al recibo


def test_costo_otro_y_validaciones(app, s, U):
    from app.services import estibas as es
    r = es.guardar(U("jefe.logistica"), _form(costo_tn="OTROS", costo_tn_otro="13,5", cuadrilla=""))
    assert r.costo_tn == 13.5 and es.calculo(r)["neto"] == 675
    with pytest.raises(BusinessError, match="no puede ser negativo"):
        es.guardar(U("jefe.logistica"), _form(cantidad="-1"))
    with pytest.raises(BusinessError, match="fecha"):
        es.guardar(U("jefe.logistica"), _form(fecha=""))
    with pytest.raises(BusinessError, match="Tipo de documento"):
        es.guardar(U("jefe.logistica"), _form(tipo_documento="BOLETA"))


def test_excel_con_el_diseno_del_formato(app, s, U):
    import openpyxl
    from app.services import estibas as es
    r = es.guardar(U("aux.almacen"), _form(tipo_documento="FACTURA"))
    wb = openpyxl.load_workbook(io.BytesIO(es.excel(r, app.static_folder)))
    ws = wb.active
    assert ws["B1"].value == "INFORME DE TRABAJOS DE EXTERNOS - ESTIBA" and ws["D1"].value == "CP- LOG - 002"
    assert ws["A7"].value == "1. FECHA DE SERVICIO" and ws["D15"].value == "12. TOTAL KG" and ws["D16"].value == 50000
    assert ws["B20"].value == 600 and ws["C19"].value == "15. COSTO * TN + IGV" and ws["C20"].value == 708
    assert ws["A24"].value == "E001-1" and ws["B24"].value == "FACTURA" and "IGV" in ws["C24"].value
    lista = openpyxl.load_workbook(io.BytesIO(es.excel_lista([r]))).active
    assert lista["R2"].value == 708 and lista["A1"].value == "N°"


def test_pantallas(app, s, U):
    from .test_web import login
    c = app.test_client()
    login(c, "asist.distribucion")
    html = c.get("/almacen/estibas/nuevo").get_data(as_text=True)
    assert "Informe de trabajos de externos" in html and "ESTIBA - TRASEGADO" in html and "ORDEN Y ACOMODO" in html
    assert "S/ 15.00" in html and "Con retención (8 %)" in html
    tok = re.search(r'name="_csrf" value="([^"]+)"', html).group(1)
    r = c.post("/almacen/estibas/nuevo", data=dict(BASE, _csrf=tok, tipo_documento="FACTURA"), follow_redirects=True)
    assert r.status_code == 200 and "guardado" in r.get_data(as_text=True)
    lista = c.get("/almacen/estibas").get_data(as_text=True)
    assert "SERVICIO DEMO DE ESTIBA" in lista and "S/ 708.00" in lista
    assert c.get("/almacen/estibas?formato=xlsx").status_code == 200
    from app.models import EstibaReport
    eid = s.query(EstibaReport).order_by(EstibaReport.id.desc()).first().id
    assert c.get(f"/almacen/estibas/{eid}/excel").status_code == 200
    menu = c.get("/").get_data(as_text=True)
    assert "Informe de estibas" in menu
    c2 = app.test_client()
    login(c2, "conductor1")
    assert c2.get("/almacen/estibas").status_code in (302, 403)
