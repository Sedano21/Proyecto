"""V136 (05-dic-2026):
- La programación que sube Distribución se conserva: Logística (y quien ve la programación) la ve en pantalla o la
  descarga.
- Movimientos punto a punto: plano de la planta para marcar el punto 1 y el punto 2; el montacarguista ve «Ubicaciones
  exactas». Solo datos ficticios."""
import io
import re
from datetime import datetime

import pytest
from openpyxl import Workbook

from app.services.core import BusinessError
from .test_v64 import _cliente
from .test_v105 import _manana


def _png():
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (80, 50), (200, 200, 200)).save(b, "PNG")
    return b.getvalue()


def test_logistica_ve_y_descarga_la_programacion(app, s, U, tmp_path):
    man = _manana()
    wb = Workbook()
    ws = wb.active
    ws.title = "Programacion"
    ws.append(["Fecha despacho", "OV", "Cliente (referencia)", "Peso kg (referencia)", "Placa", "Chofer"])
    ws.append([datetime(man.year, man.month, man.day), "", "CLIENTE DEMO PROG", 50, "DEM-4T5", "Chofer 1"])
    buf = io.BytesIO()
    wb.save(buf)
    c = _cliente(app, "coord.distribucion")
    html = c.get(f"/distribucion/programacion-excel?fecha={man.isoformat()}").get_data(as_text=True)
    tok = re.search(r'name="_csrf" value="([^"]+)"', html).group(1)
    rv = c.post(f"/distribucion/programacion-excel?fecha={man.isoformat()}",
                data={"_csrf": tok, "accion": "revisar", "archivo": (io.BytesIO(buf.getvalue()), "programacion_demo.xlsx")},
                content_type="multipart/form-data")
    out = rv.get_data(as_text=True)
    arch = re.search(r'name="archivo" value="([^"]+)"', out).group(1)
    c.post(f"/distribucion/programacion-excel?fecha={man.isoformat()}", data={"_csrf": tok, "accion": "aplicar", "archivo": arch,
                                                                     "nombre": "programacion_demo.xlsx"})
    lg = _cliente(app, "coord.logistica")
    rutas = lg.get(f"/distribucion/?fecha={man.isoformat()}").get_data(as_text=True)
    assert "Programación subida por Distribución" in rutas and "programacion_demo.xlsx" in rutas
    aid = re.search(r"/distribucion/programacion-subida/(\d+)\"", rutas).group(1)
    ver = lg.get(f"/distribucion/programacion-subida/{aid}").get_data(as_text=True)
    assert "CLIENTE DEMO PROG" in ver and "DEM-4T5" in ver
    d = lg.get(f"/distribucion/programacion-subida/{aid}?descargar=1")
    assert d.status_code == 200 and "programacion_demo.xlsx" in d.headers.get("Content-Disposition", "")


def test_plano_y_ubicaciones_exactas(app, s, U):
    from app.services import supply
    with pytest.raises(BusinessError, match="Aún no hay un plano"):
        supply.marcas_plano("10,20", "")
    c = _cliente(app, "jefe.logistica")
    html = c.get("/suministro/movimientos").get_data(as_text=True)
    tok = re.search(r'name="_csrf" value="([^"]+)"', html).group(1)
    c.post("/suministro/movimientos", data={"_csrf": tok, "accion": "plano", "plano": (io.BytesIO(_png()), "plano.png")},
           content_type="multipart/form-data")
    assert supply.plano_planta().startswith("plano_planta_")
    html = c.get("/suministro/movimientos").get_data(as_text=True)
    assert "data-mapa" in html and 'name="plano_p1"' in html
    c.post("/suministro/movimientos", data={"_csrf": tok, "accion": "solicitar", "origen_zona": "Almacén 1560",
                                            "origen_ubicacion": "Miniracks", "destino_zona": "Almacén 1560",
                                            "destino_ubicacion": "Acumulativos", "carga_tipo": "PALLET_PT", "carga_cantidad": "1",
                                            "carga_producto": "PT-905", "prioridad": "MEDIA", "plano_p1": "12.5,40",
                                            "plano_p2": "80,75.25"})
    from app.models import MoveRequest
    m = s.query(MoveRequest).order_by(MoveRequest.id.desc()).first()
    assert m.carga["plano"]["p1"] == [12.5, 40.0] and m.carga["plano"]["p2"] == [80.0, 75.25]
    mc = _cliente(app, "montacarguista").get("/suministro/movimientos").get_data(as_text=True)
    assert f'data-open="plano-{m.id}"' in mc and "left:12.5%;top:40.0%" in mc
    with pytest.raises(BusinessError):
        supply.marcas_plano("120,5", "")
