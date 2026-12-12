"""V161 (12-dic-2026): corregir el enlace EAN ↔ SAP equivocado; solo Sistemas y la Jefatura de Producción, con motivo y
historial. Datos ficticios."""
import pytest

from app.models import ProductGTIN
from app.services import parte as pt
from app.services.core import BusinessError

from .test_v64 import _cliente


def test_corregir_y_quitar_el_enlace(app, s, U):
    s.add(ProductGTIN(gtin="7700000161011", tipo="EAN13", product_code="PT-901", descripcion="QUINUA DEMO"))
    s.commit()
    with pytest.raises(BusinessError, match="Sistemas"):
        pt.corregir_gtin(U("coord.almacen"), "7700000161011", "PT-905", "equivocado")
    with pytest.raises(BusinessError, match="motivo"):
        pt.corregir_gtin(U("jefe.produccion"), "7700000161011", "PT-905", "")
    with pytest.raises(BusinessError, match="PT"):
        pt.corregir_gtin(U("jefe.produccion"), "7700000161011", "MP-901", "no es PT")
    pt.corregir_gtin(U("jefe.produccion"), "7700000161011", "PT-905", "era la quinua, no la arveja")
    s.commit()
    assert s.get(ProductGTIN, "7700000161011").product_code == "PT-905"
    pt.corregir_gtin(U("sistemas"), "7700000161011", "", "revisar con Producción")
    s.commit()
    assert s.get(ProductGTIN, "7700000161011").product_code == ""
    h = pt.historial_gtin()
    assert h[0].detalle["anterior"] == "PT-905" and h[0].detalle["nuevo"] == ""


def test_pantalla_de_configuracion_muestra_la_correccion(app, s, U):
    s.add(ProductGTIN(gtin="7700000161028", tipo="EAN13", product_code="PT-901", descripcion="ARVEJA DEMO"))
    s.commit()
    html = _cliente(app, "jefe.produccion").get("/produccion/configuracion").get_data(as_text=True)
    assert 'value="gtin_corregir"' in html and 'id="gs1-filtro"' in html
