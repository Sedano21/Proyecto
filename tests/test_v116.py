"""V116 (03-dic-2026): picking con el celular como RF. Modo ESCANEADO: foto de la etiqueta (PT unidad, PT paquete, GR o
MP) que se lee y se empareja con la OV para validarla; o el código de barras EAN del producto (tabla GS1) y el lote
reservado. Modo MANUAL (datos de SAP). Nada se registra sin validación. La API se simula: solo datos ficticios."""
import io

import pytest

from .test_v64 import _cliente

LINEAS = [{"id": 1, "sku": "PT-901", "descripcion": "ARVEJA VERDE PARTIDA * 500 G - MARCA DEMO", "reservados": ["DEMO101AA"],
           "validos": ["DEMO101AA", "DEMO102AA"], "gtins": ["7750000000017"]},
          {"id": 2, "sku": "GR-901", "descripcion": "LENTEJA ESTON GRANEL DEMO", "reservados": ["DEMO201BB"], "validos": [],
           "gtins": []}]


def test_emparejar_por_codigo_de_barras_y_por_nombre():
    from app.services.etiquetas_rf import emparejar
    r = emparejar({"producto": "ARVEJA VERDE PARTIDA", "codigo_barras": "7 750000 000017", "lote": "DEMO101AA",
                   "fecha_produccion": "2026-08-05", "fecha_vencimiento": "2027-08-05"}, LINEAS)
    assert r["line_id"] == 1 and r["estado"] == "OK" and r["por"] == "código de barras" and r["fv"] == "2027-08-05"
    r = emparejar({"producto": "LENTEJA ESTON", "codigo_barras": "", "lote": "DEMO201BB"}, LINEAS)  # saco GR/MP sin código
    assert r["line_id"] == 2 and r["estado"] == "OK" and r["por"] == "nombre del producto"
    r = emparejar({"producto": "ARVEJA VERDE PARTIDA", "codigo_barras": "7750000000017", "lote": "DEMO102AA"}, LINEAS)
    assert r["estado"] == "NO_RESERVADO"
    r = emparejar({"producto": "ARVEJA VERDE PARTIDA", "codigo_barras": "7750000000017", "lote": "999999ZZ"}, LINEAS)
    assert r["estado"] == "LOTE_INVALIDO" and "Corríjalo si se leyó mal" in r["aviso"]
    r = emparejar({"producto": "PANETON DEMO", "codigo_barras": "7700000000001", "lote": "X1"}, LINEAS)
    assert r["estado"] == "SIN_PRODUCTO" and r["line_id"] is None


def _tarea(s, U, new_order):
    from app.services import orders as osvc
    from app.services import picking as pk
    o = new_order([("PT-905", 5)])
    osvc.validate_picking_plan(o, U("lider.almacen"))
    t = (pk.tasks_of(o) or pk.preschedule(o, U("lider.almacen")))[0]
    s.commit()
    return o, t


def test_pantalla_escaneado_y_manual(app, s, U, new_order, monkeypatch):
    from app.services import etiquetas_rf as et
    o, t = _tarea(s, U, new_order)
    c = _cliente(app, "lider.almacen")
    monkeypatch.setattr(et, "configurado", lambda: True)
    html = c.get(f"/almacen/picking/{t.id}/escanear").get_data(as_text=True)
    assert "ESCANEADO" in html and "MANUAL (datos de SAP)" in html
    assert "Formato unidad" in html and "Formato paquete" in html and "Formato GR o MP" in html
    assert "Lote (valide lo leído)" in html  # lo leído se valida antes de registrar
    assert "ESCANEADO" in c.get(f"/almacen/picking/{t.id}").get_data(as_text=True)


def test_leer_etiqueta_con_foto_devuelve_lo_leido_sin_registrar(app, s, U, new_order, monkeypatch):
    from app.models import PickingRecord
    from app.services import etiquetas_rf as et
    o, t = _tarea(s, U, new_order)
    lote = next(r.lot.lote for l in o.lines for r in l.reservations if r.estado == "ACTIVA")
    monkeypatch.setattr(et, "configurado", lambda: True)
    monkeypatch.setattr(et, "_llamar", lambda path, formato: {"producto": "", "codigo_barras": "", "lote": lote,
                                                              "fecha_produccion": "", "fecha_vencimiento": "2027-08-05",
                                                              "presentacion": "", "legible": True,
                                                              "producto": o.lines[0].product.descripcion})
    c = _cliente(app, "lider.almacen")
    antes = s.query(PickingRecord).count()
    r = c.post(f"/almacen/picking/{t.id}/leer-etiqueta", data={"formato": "UNIDAD",
                                                               "foto": (io.BytesIO(b"\xff\xd8\xff demo"), "etiqueta.jpg")},
               content_type="multipart/form-data")
    d = r.get_json()
    assert r.status_code == 200 and d["ok"] and d["estado"] == "OK" and d["lote"] == lote and d["line_id"] == o.lines[0].id
    assert s.query(PickingRecord).count() == antes  # leer no registra: falta la validación de la persona
    r = c.post(f"/almacen/picking/{t.id}/leer-etiqueta", data={"formato": "OTRO",
                                                               "foto": (io.BytesIO(b"x"), "e.jpg")},
               content_type="multipart/form-data")
    assert r.status_code == 400 and "formato" in r.get_json()["error"]


def test_sin_clave_de_api_se_usa_el_modo_semimanual(app, s, U, new_order, monkeypatch):
    from app.services import etiquetas_rf as et
    from app.services.core import BusinessError
    monkeypatch.setattr(et, "configurado", lambda: False)
    with pytest.raises(BusinessError, match="semimanual"):
        et.leer("x.jpg", "UNIDAD", LINEAS)
    o, t = _tarea(s, U, new_order)
    html = _cliente(app, "lider.almacen").get(f"/almacen/picking/{t.id}/escanear").get_data(as_text=True)
    # V155: sin la clave del servidor, el mismo celular lee LOTE, FP y FV del sticker
    assert "Leer LOTE, FP y FV del sticker" in html and "data-ocr" in html
