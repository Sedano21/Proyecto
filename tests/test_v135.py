"""V135 (05-dic-2026):
- «Requerimientos a Producción»: crear la solicitud ya no da «NameError: cannot access free variable 'g'».
- Movimientos punto a punto dentro del mismo almacén: en el 1560 se elige la ubicación (miniracks o acumulativos) de
  origen y destino; el campo «Producto terminado» solo lista PT y MQ.
Solo datos ficticios."""
import re
from datetime import date, timedelta

import pytest
from werkzeug.datastructures import MultiDict

from app.services.core import BusinessError
from .test_v64 import _cliente


def test_crear_solicitud_a_produccion_desde_la_web(app, s, U):
    from app.models import ProductionRequest
    c = _cliente(app, "lider.almacen")
    html = c.get("/produccion/").get_data(as_text=True)
    tok = re.search(r'name="_csrf" value="([^"]+)"', html).group(1)
    antes = s.query(ProductionRequest).count()
    rv = c.post("/produccion/", data={"_csrf": tok, "product_code": "PT-901 · demo", "cantidad": "12",
                                      "fecha_requerida": (date.today() + timedelta(days=7)).isoformat(), "observacion": "demo"},
                follow_redirects=True)
    out = rv.get_data(as_text=True)
    assert rv.status_code == 200 and "NameError" not in out and "Ocurrió un fallo" not in out
    assert s.query(ProductionRequest).count() == antes + 1


def test_mover_dentro_del_1560(app, s, U):
    from app.services import supply
    jp = U("lider.almacen")
    f = MultiDict({"origen_zona": "Almacén 1560", "origen_ubicacion": "Miniracks",
                   "destino_zona": "Almacén 1560", "destino_ubicacion": "Acumulativos"})
    o, d = supply.zone_from_form(f, "origen"), supply.zone_from_form(f, "destino")
    assert o == "Almacén 1560 · Miniracks" and d == "Almacén 1560 · Acumulativos"
    m = supply.request_move(jp, o, d, carga={"tipo": "PALLET_PT", "cantidad": "2", "producto": "PT-905"})
    assert m.origen == o and m.destino == d
    with pytest.raises(BusinessError, match="elija la ubicación"):
        supply.request_move(jp, "Almacén 1560", "Almacén 1560", carga={"tipo": "PALLET_PT", "cantidad": "1", "producto": "PT-905"})
    with pytest.raises(BusinessError, match="mismo punto"):
        supply.request_move(jp, o, o, carga={"tipo": "PALLET_PT", "cantidad": "1", "producto": "PT-905"})
    with pytest.raises(BusinessError, match="Ubicación no válida"):
        supply.zone_from_form(MultiDict({"origen_zona": "Almacén 1560", "origen_ubicacion": "Otra"}), "origen")


def test_formulario_ubicaciones_y_solo_pt_mq(app, s):
    html = _cliente(app, "lider.almacen").get("/suministro/movimientos").get_data(as_text=True)
    assert 'name="origen_ubicacion"' in html and 'name="destino_ubicacion"' in html and "Miniracks" in html
    dl = html.split('<datalist id="dl-pt">')[1].split("</datalist>")[0]
    codigos = re.findall(r'value="([A-Z0-9]{2})-', dl)
    assert codigos and set(codigos) <= {"PT", "MQ"}
