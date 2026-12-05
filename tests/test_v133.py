"""V133 (05-dic-2026):
- Informe de recepción de contenedores (CP-LOG-001) en el panel de Almacén: lo ven y registran los supervisores de
  almacén 1560 y 1524, la coordinación de logística y de almacén, el asistente de almacén, el jefe de logística, el jefe
  de operaciones y las gerencias; el reporte se descarga en Excel con el mismo diseño.
- Stock sin rotación: solo MP, GR, PT, MQ y AB (no láminas ni suministros).
Solo datos ficticios."""
import io
import re
from datetime import date, timedelta

import pytest

from .test_v64 import _cliente


def _png():
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (40, 30), (120, 160, 90)).save(b, "PNG")
    return b.getvalue()


@pytest.mark.parametrize("usuario", ["superv.almacen", "superv.almacen.mp", "coord.almacen", "coord.almacen.mp",
                                     "coord.logistica", "asist.almacen", "jefe.logistica", "jefe.operaciones",
                                     "gerente.general", "gerente.adjunto"])
def test_ven_y_registran(app, s, usuario):
    c = _cliente(app, usuario)
    html = c.get("/almacen/contenedores").get_data(as_text=True)
    assert "Informe de recepción de contenedores" in html and "Nuevo informe" in html
    assert "/almacen/contenedores" in c.get("/").get_data(as_text=True)


def test_no_lo_ven_otros(app, s):
    assert _cliente(app, "vendedor1").get("/almacen/contenedores").status_code in (302, 403)


def test_registrar_completar_y_reporte(app, s, U):
    from openpyxl import load_workbook
    from app.models import ContainerReport
    c = _cliente(app, "superv.almacen.mp")
    html = c.get("/almacen/contenedores/nuevo").get_data(as_text=True)
    tok = re.search(r'name="_csrf" value="([^"]+)"', html).group(1)
    hoy = date.today()
    datos = {"_csrf": tok, "warehouse_code": "EXT-002", "responsable": "Responsable Demo", "fecha": hoy.isoformat(),
             "hora_llegada": "11:45", "hora_termino": "12:42", "producto": "MP-902 · demo", "proveedor": "Proveedor Demo",
             "procedencia": "País Demo", "lote": "DEMO133", "calidad": "Grado demo",
             "fecha_produccion": (hoy - timedelta(days=60)).isoformat(), "fecha_vencimiento": (hoy + timedelta(days=600)).isoformat(),
             "empaque_primario": "Saco demo", "ticket_kg": "24670", "bultos": "544", "peso_saco_vacio": "0.1",
             "peso_neto": "45.36", "bultos_nc": "1", "rec_observacion": "llegó en buen estado",
             "transporte": "Transporte Demo", "contenedor": "DEMU0000001", "precinto": "PREC-DEMO-1", "tamano": "20",
             "cuadrilla": "Cuadrilla Demo", "tipo_descarga": "PALETIZADO", "costo_ton": "10", "costo_contenedor": "250",
             "muestra": ["45.5", "45.5", "45.45", "28.4", ""], "referencias": "foto de los sacos", "datos_adicionales": "sin novedad",
             "fotos": [(io.BytesIO(_png()), "foto_demo.png")]}
    rv = c.post("/almacen/contenedores/nuevo", data=datos, content_type="multipart/form-data", follow_redirects=True)
    out = rv.get_data(as_text=True)
    assert "Informe de contenedor N° 001 - 001 guardado" in out
    r = s.query(ContainerReport).one()
    assert r.product_code == "MP-902" and r.peso_ideal == pytest.approx(45.46) and r.muestras == [45.5, 45.5, 45.45, 28.4]
    assert len(r.fotos) == 1 and r.transporte["contenedor"] == "DEMU0000001"
    from app.services.contenedores import resumen
    res = resumen(r)
    assert res["tiempo"] == "00:57" and res["n"] == 4 and res["conformes"] == 2 and res["no_conformes"] == 2
    assert "No conforme (bultos)" in out and "00:57" in out
    # otro perfil lo completa
    c2 = _cliente(app, "jefe.logistica")
    html = c2.get(f"/almacen/contenedores/{r.id}").get_data(as_text=True)
    tok = re.search(r'name="_csrf" value="([^"]+)"', html).group(1)
    datos2 = {k: v for k, v in datos.items() if k != "fotos"}
    datos2.update({"_csrf": tok, "muestra": ["45.5", "45.5"], "datos_adicionales": "revisado por Logística"})
    c2.post(f"/almacen/contenedores/{r.id}", data=datos2, content_type="multipart/form-data")
    s.expire_all()
    r = s.get(ContainerReport, r.id)
    assert r.muestras == [45.5, 45.5] and r.actualizado_por == U("jefe.logistica").id and len(r.fotos) == 1
    # reporte en Excel con el diseño del formato
    x = c2.get(f"/almacen/contenedores/{r.id}/excel")
    assert x.status_code == 200
    ws = load_workbook(io.BytesIO(x.data))["INFORME_RM"]
    assert ws["C2"].value == "INFORME DE RECEPCIÓN DE CONTENEDORES" and ws["H2"].value == "CP- LOG - 001"
    assert ws["B8"].value == "DATOS DE ALMACÉN" and ws["E8"].value == "DATOS DEL PRODUCTO" and ws["B15"].value == "CONTROL DE RECEPCIÓN"
    assert ws["B17"].value == 24670 and ws["D21"].value == "DEMU0000001" and ws["F25"].value == "00:57"
    assert ws["C30"].value == 45.5 and ws["G32"].value == "TAMAÑO DE MUESTRA" and ws["H33"].value == 2
    assert len(ws._images) >= 2  # logo y la foto
    lista = c2.get("/almacen/contenedores?formato=xlsx")
    assert lista.status_code == 200 and load_workbook(io.BytesIO(lista.data)).active["I2"].value == "DEMU0000001"


def test_validaciones(app, s, U):
    from app.services import contenedores as cs
    from app.services.core import BusinessError
    with pytest.raises(BusinessError):
        cs.guardar(U("vendedor1"), {"fecha": date.today().isoformat(), "descripcion": "x"})
    with pytest.raises(BusinessError):
        cs.guardar(U("superv.almacen"), {"descripcion": "x"})
    with pytest.raises(BusinessError):
        cs.guardar(U("superv.almacen"), {"fecha": date.today().isoformat(), "descripcion": "x", "hora_llegada": "25"})


def test_stock_sin_rotacion_solo_mp_gr_pt_mq_ab(app, s):
    from app.models import StockLot
    from app.services.supply import no_rotation
    hace = date.today() - timedelta(days=400)
    s.add_all([StockLot(product_code="EN-901", lote="ROT-EN", warehouse_code="ALM-001", cantidad=50, fecha_admision=hace),
               StockLot(product_code="GR-901", lote="ROT-GR", warehouse_code="ALM-001", cantidad=50, fecha_admision=hace)])
    s.commit()
    codes = {x["code"] for x in no_rotation()["filas"]}
    assert "EN-901" not in codes and "SU-901" not in codes
    assert all(c[:2] in ("MP", "GR", "PT", "MQ", "AB") for c in codes)
