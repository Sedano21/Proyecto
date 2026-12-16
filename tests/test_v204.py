"""V204 (16-dic-2026): la Bandeja de Calidad muestra los productos en fumigación: cantidad, dónde están, fecha de inicio,
de liberación y tiempo de fumigación. Datos ficticios."""
from datetime import date, timedelta

from app.models import StockLot

from .test_v64 import _cliente


def test_productos_en_fumigacion(app, s, U):
    hoy = date.today()
    s.add(StockLot(product_code="GR-901", lote="FUM204", warehouse_code="ALM-001", cantidad=1200, estado="EN_FUMIGACION",
                   fumigacion={"inicio": (hoy - timedelta(days=2)).isoformat(), "liberacion": (hoy + timedelta(days=3)).isoformat(),
                               "zona": "CONTENEDOR 2"}))
    s.commit()
    from app.views.calidad_v13 import productos_en_fumigacion
    x = next(f for f in productos_en_fumigacion() if f["lot"].lote == "FUM204")
    assert x["lugar"] == "CONTENEDOR 2" and x["dias"] == 2 and x["previstos"] == 5 and x["faltan"] == 3
    html = _cliente(app, "jefe.operaciones").get("/calidad/bandeja").get_data(as_text=True)
    assert "Productos en fumigación" in html and "FUM204" in html and "CONTENEDOR 2" in html and "faltan 3" in html
