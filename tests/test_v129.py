"""V129 (04-dic-2026): el informe de recepción de compras e importaciones registra varias fechas de llegada (cada una con
su cantidad, mismo lote) y se contrasta con lo ingresado en SAP (entradas de mercancía de compra) ese día; si no
coincide, alerta al Coordinador de Logística, al Jefe de Logística y al Jefe de Operaciones. Solo datos ficticios."""
import io
import re
from datetime import date, timedelta

import pytest

from app.services.core import BusinessError
from .test_v64 import _cliente


def test_varias_fechas_por_la_web(app, s, U):
    from app.models import QualityRecord
    cl = _cliente(app, "superv.calidad")
    html = cl.get("/calidad/informes-recepcion").get_data(as_text=True)
    assert 'name="ing_fecha"' in html and 'data-addrow="#v129-ing"' in html
    tok = re.search(r'name="_csrf" value="([^"]+)"', html).group(1)
    d1, d2 = date.today() - timedelta(days=2), date.today() - timedelta(days=1)
    rv = cl.post("/calidad/informes-recepcion", data={
        "_csrf": tok, "tipo": "suelto", "tipo_compra": "IMPORTACION", "producto": "GR-901 · demo", "lote": "DEMO129AA",
        "proveedor": "Proveedor Demo SAC", "ing_fecha": [d1.isoformat(), d2.isoformat()], "ing_cantidad": ["1000", "500"],
        "archivo": (io.BytesIO(b"%PDF-1.4 demo"), "informe_demo.pdf")}, content_type="multipart/form-data",
        follow_redirects=True)
    assert "Informe de recepción guardado" in rv.get_data(as_text=True)
    rec = s.query(QualityRecord).filter_by(lote="DEMO129AA").one()
    assert rec.datos["ingresos"] == [{"fecha": d1.isoformat(), "cantidad": 1000}, {"fecha": d2.isoformat(), "cantidad": 500}]
    assert rec.datos["total_ingresos"] == 1500 and rec.fecha == d1 and rec.product_code == "GR-901"


def test_ingresos_validacion():
    from app.services.calidad_v74 import leer_ingresos
    assert leer_ingresos(["", ""], ["", ""]) == []
    with pytest.raises(BusinessError):
        leer_ingresos(["2026-12-01"], [""])
    with pytest.raises(BusinessError):
        leer_ingresos(["2026-12-01"], ["-3"])


def test_contraste_con_sap(app, s, U):
    from app.models import Alert, QualityRecord, SapPurchaseLine
    from app.services import calidad_v74 as c74
    d1, d2 = date.today() - timedelta(days=2), date.today() - timedelta(days=1)
    rec = c74.subir_informe_recepcion(U("superv.calidad"), "IMPORTACION", "x.pdf", "x.pdf", "Proveedor Demo SAC", "GR-901",
                                      "DEMO129BB", ingresos=[{"fecha": d1.isoformat(), "cantidad": 1000},
                                                             {"fecha": d2.isoformat(), "cantidad": 500}])
    s.add_all([SapPurchaseLine(clave="R:1:0", docentry=1, docnum="9001", fecha=d1, proveedor="PROVEEDOR DEMO S.A.C.",
                               product_code="GR-901", cantidad=1000, tipo="RECEPCION"),
               SapPurchaseLine(clave="R:2:0", docentry=2, docnum="9002", fecha=d2, proveedor="PROVEEDOR DEMO S.A.C.",
                               product_code="GR-901", cantidad=420, tipo="RECEPCION"),
               SapPurchaseLine(clave="R:3:0", docentry=3, docnum="9003", fecha=d2, proveedor="OTRO PROVEEDOR",
                               product_code="GR-901", cantidad=80, tipo="RECEPCION")])
    s.flush()
    assert c74.contrastar_ingresos_sap() == 1
    s.flush()
    cs = s.get(QualityRecord, rec.id).datos["contraste_sap"]
    assert [c["estado"] for c in cs] == ["OK", "DIFERENCIA"] and cs[1]["sap"] == 420 and cs[1]["diferencia"] == 80
    a = s.query(Alert).filter_by(type_code="RECEPCION_DIFERENCIA_SAP").one()
    assert {"COORD_LOGISTICA", "JEFE_LOGISTICA", "JEFE_OPERACIONES"} <= set(a.roles) and "9002" in a.mensaje
    assert c74.contrastar_ingresos_sap() == 1 and s.query(Alert).filter_by(type_code="RECEPCION_DIFERENCIA_SAP").count() == 1
    html = _cliente(app, "superv.calidad").get("/calidad/informes-recepcion").get_data(as_text=True)
    assert "SAP 420.00 (+80.00)" in html


def test_pendiente_en_sap(app, s, U):
    from app.models import QualityRecord
    from app.services import calidad_v74 as c74
    rec = c74.subir_informe_recepcion(U("superv.calidad"), "NACIONAL", "x.pdf", "x.pdf", "", "GR-901", "DEMO129CC",
                                      ingresos=[{"fecha": date.today().isoformat(), "cantidad": 10}])
    s.flush()
    assert c74.contrastar_ingresos_sap() == 0
    assert s.get(QualityRecord, rec.id).datos["contraste_sap"][0]["estado"] == "PENDIENTE_SAP"
