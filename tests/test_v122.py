"""V122 (04-dic-2026): Calidad (jefatura y supervisión) puede subir su informe de recepción en PDF o Excel aunque la compra
o la importación no aparezca en la lista, y tiene accesos para registrarlo en el sistema con los formatos de recepción.
Solo datos ficticios."""
import io
import re

import pytest

from app.services.core import BusinessError
from .test_v64 import _cliente


@pytest.mark.parametrize("usuario", ["jefe.calidad", "superv.calidad"])
def test_boton_para_subir_y_registrar(app, s, usuario):
    html = _cliente(app, usuario).get("/calidad/informes-recepcion").get_data(as_text=True)
    assert 'id="subir-informe"' in html and 'value="suelto"' in html and 'accept=".pdf,.xlsx,.xls"' in html
    assert "/calidad/registro/nuevo/RECEPCION_MP" in html and "/calidad/registro/nuevo/RECEPCION_IMPORTADO" in html


def test_subir_informe_suelto_por_la_web(app, s, U):
    from app.models import QualityRecord
    cl = _cliente(app, "superv.calidad")
    html = cl.get("/calidad/informes-recepcion").get_data(as_text=True)
    tok = re.search(r'name="_csrf" value="([^"]+)"', html).group(1)
    rv = cl.post("/calidad/informes-recepcion", data={
        "_csrf": tok, "tipo": "suelto", "tipo_compra": "IMPORTACION", "producto": "Insumo demo", "lote": "DEMO122AA",
        "proveedor": "Proveedor Demo SAC", "resultado": "CONFORME", "nota": "nota demo",
        "archivo": (io.BytesIO(b"%PDF-1.4 demo"), "informe_demo.pdf")}, content_type="multipart/form-data",
        follow_redirects=True)
    out = rv.get_data(as_text=True)
    assert "Informe de recepción guardado" in out and "informe_demo.pdf" in out and "Proveedor Demo SAC" in out
    rec = s.query(QualityRecord).filter_by(lote="DEMO122AA").one()
    assert rec.formato == "RECEPCION_IMPORTADO" and rec.codigo_formato == "REG-CAL-005" and rec.adjuntos
    assert rec.resultado == "CONFORME" and rec.datos["informe_subido"]["nombre"] == "informe_demo.pdf"


def test_validaciones(app, s, U):
    from app.services import calidad_v74 as c74
    with pytest.raises(BusinessError):
        c74.subir_informe_recepcion(U("superv.calidad"), "NACIONAL", None)
    with pytest.raises(BusinessError):
        c74.subir_informe_recepcion(U("asist.ventas"), "NACIONAL", "x.pdf")
    with pytest.raises(BusinessError):
        c74.subir_informe_recepcion(U("jefe.calidad"), "NACIONAL", "x.pdf", resultado="RARO")
    r = c74.subir_informe_recepcion(U("jefe.calidad"), "NACIONAL", "x.pdf", "x.pdf", producto="PT-901")
    assert r.formato == "RECEPCION_MP" and r.product_code == "PT-901" and r in c74.informes_subidos()
