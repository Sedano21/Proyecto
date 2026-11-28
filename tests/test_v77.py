"""V77 (28-nov-2026): panel diario de Seguridad (contraste del checklist, unidades, traslados y llegadas), Mi ruta
rediseñada con ruta de práctica, documentos como hoja y lista de sugerencias dentro de los diálogos.
Solo datos ficticios."""
from datetime import date

import pytest

from app.services.core import BusinessError

from .conftest import alerts_of
from .test_v12 import _route
from .test_v64 import _cliente


def _vals(m="B"):
    from app.services import vehicle_checklist as vc
    return {code: m for code, *_ in vc.items()}


def _checklist(s, U):
    from app.models import Vehicle
    from app.services import vehicle_checklist as vc
    v = s.query(Vehicle).filter(Vehicle.propio.is_(True)).first()
    c = vc.register_daily(U("conductor1"), v, "INICIO_DIA", _vals(), 1000, foto_adelante="a.jpg", foto_atras="b.jpg")
    s.flush()
    return c


def test_contraste_del_checklist_coincide_y_valida(s, U):
    from app.services import seguridad_v77 as sv
    c = _checklist(s, U)
    with pytest.raises(BusinessError, match="Marque todos"):
        sv.contrastar(U("seguridad"), c, {}, 1000)
    with pytest.raises(BusinessError, match="El checklist lo valida Seguridad"):
        sv.contrastar(U("conductor1"), c, dict(c.items), 1000)
    sv.contrastar(U("seguridad"), c, dict(c.items), 1005)
    assert c.estado == "VALIDADO" and c.km_seguridad == 1005 and c.items_seguridad["diferencias"] == []
    assert not alerts_of(s, "CHECKLIST_CONTRASTE", c.id)


def test_contraste_con_diferencias_queda_observado_y_avisa(s, U):
    from app.services import seguridad_v77 as sv
    c = _checklist(s, U)
    k = next(iter(c.items))
    otro = dict(c.items, **{k: "M"})
    sv.contrastar(U("seguridad"), c, otro, 1000, "revisado en garita")
    assert c.estado == "OBSERVADO" and c.items_seguridad["diferencias"] == [k]
    assert "Diferencias con el chofer" in c.nota_seguridad and "revisado en garita" in c.nota_seguridad
    assert alerts_of(s, "CHECKLIST_CONTRASTE", c.id)
    fila = next(x for x in sv.contraste(c) if x["codigo"] == k)
    assert fila["difiere"] and fila["chofer"] == "B" and fila["seguridad"] == "M"


def test_unidad_programada_conforme_deja_la_validacion_de_carga(s, U, cust):
    from app.services import seguridad_v77 as sv
    from app.services.distribution import expected_lines
    r, o = _route(s, U, cust)
    lineas = expected_lines(r)
    cont = {e["order_line_id"]: e["esperado"] for e in lineas}
    c = sv.validar(U("seguridad"), "RUTA", r.id, cont, placa=r.vehicle.placa)
    assert c.conforme and c.tipo == "RUTA" and c.estado_ok and c.vehiculo_ok
    assert r.seguridad and r.seguridad["conforme"]  # la validación que exige el despacho
    p = sv.panel()
    x = next(x for x in p["rutas"] if x["r"].id == r.id)
    assert x["checks"] and p["pendientes"]["rutas"] == sum(1 for y in p["rutas"] if y["validable"] and not y["checks"])


def test_unidad_con_incidente_placa_distinta_y_faltante(s, U, cust):
    from app.services import seguridad_v77 as sv
    from app.services.distribution import expected_lines
    r, o = _route(s, U, cust)
    e = expected_lines(r)[0]
    with pytest.raises(BusinessError, match="cantidad contada"):
        sv.validar(U("seguridad"), "RUTA", r.id, {})
    with pytest.raises(BusinessError, match="estado de la mercadería"):
        sv.validar(U("seguridad"), "RUTA", r.id, {e["order_line_id"]: e["esperado"]}, estado_ok=False)
    with pytest.raises(BusinessError, match="la registra Seguridad"):
        sv.validar(U("vendedor1"), "RUTA", r.id, {e["order_line_id"]: e["esperado"]})
    c = sv.validar(U("seguridad"), "RUTA", r.id, {e["order_line_id"]: e["esperado"] + 1}, placa="ZZZ-999",
                   incidente="Caja abierta en el furgón", fotos=["f1.jpg", "f2.jpg"])
    assert not c.conforme and not c.vehiculo_ok and "ZZZ-999" in c.motivo and "Caja abierta" in c.motivo
    assert c.detalle["fotos"] == ["f1.jpg", "f2.jpg"] and c.detalle["lineas"][0]["diferencia"] == 1
    assert alerts_of(s, "SEGURIDAD_INCIDENTE", r.id) and not r.seguridad["conforme"]


def test_ruta_propuesta_no_se_valida(s, U, cust):
    from app.services import seguridad_v77 as sv
    r, o = _route(s, U, cust)
    r.estado = "PROPUESTA"
    s.flush()
    with pytest.raises(BusinessError, match="confirma la ruta"):
        sv.validar(U("seguridad"), "RUTA", r.id, {})


def test_traslado_y_llegada(s, U):
    from app.models import StockLot, Transfer, Warehouse
    from app.services import purchasing as buy
    from app.services import seguridad_v77 as sv
    lot = s.query(StockLot).filter(StockLot.cantidad > 5, StockLot.estado == "DISPONIBLE").first()
    destino = next(w.code for w in s.query(Warehouse).all() if w.code != lot.warehouse_code)
    t = Transfer(origen_lot_id=lot.id, destino_code=destino, cantidad=2, estado="EN_TRANSITO")
    s.add(t)
    s.flush()
    assert any(x["t"].id == t.id for x in sv.panel()["traslados"])
    c = sv.validar(U("seguridad"), "TRASLADO", t.id, {t.id: 2}, vehiculo_ok=False, vehiculo_obs="Llanta baja")
    assert not c.conforme and alerts_of(s, "SEGURIDAD_INCIDENTE", t.id)
    r = buy.create_request(U("coord.almacen"), "EN-901", 5)
    r.estado, r.numero_oc, r.fecha_prevista, r.warehouse_code = "ORDEN_GENERADA", "OC-FICT-1", date.today(), "EXT-002"
    s.flush()
    a = next(a for a in sv.panel()["llegadas"] if a["tipo"] == "COMPRA" and a["id"] == r.id)
    c = sv.validar(U("seguridad"), "COMPRA", r.id, {a["id"]: 5}, estado_ok=False, estado_obs="Sacos húmedos",
                   fotos=["h.jpg"])
    assert not c.conforme and c.cantidad_ingresa == 5 and c.foto == "h.jpg" and alerts_of(s, "LLEGADA_INCIDENTE", r.id)


def test_seguridad_recibe_aviso_de_llegadas_y_programacion(s):
    from app.models import AlertType
    for code in ("COMPRA_RECEPCION_PROGRAMAR", "IMPORT_LLEGADA", "TRASLADO_LLEGADA", "DIST_PROGRAMACION"):
        t = s.get(AlertType, code)
        assert "SEGURIDAD" in (t.roles or []), code


def test_panel_de_seguridad_en_pantalla(app, s, U, cust):
    r, o = _route(s, U, cust)
    _checklist(s, U)
    s.commit()
    c = _cliente(app, "seguridad")
    html = c.get("/distribucion/seguridad/hoy").get_data(as_text=True)
    assert "Checklists por contrastar" in html and "Contrastar y validar" in html and "Unidades programadas" in html
    assert "Todo cuadra" in html and 'name="fotos"' in html and "Seguridad: validaciones de hoy" in html
    assert _cliente(app, "vendedor1").get("/distribucion/seguridad/hoy").status_code == 403


def test_mi_ruta_y_practica(app, s, U, cust):
    r, o = _route(s, U, cust)
    r.auxiliares = [U("aux.despacho").id]
    s.commit()
    c = _cliente(app, "aux.despacho")
    html = c.get("/distribucion/mi-ruta").get_data(as_text=True)
    assert "Practicar con un ejemplo" in html and "Confirmar esta guía" in html and "mr-guia" in html
    rv = c.get("/distribucion/mi-ruta/practica")
    html = rv.get_data(as_text=True)
    assert rv.status_code == 200 and "PRACTICA" in html.upper() and "DEMO-000" in html


def test_folio_con_botones_y_dialogo_del_plan(app, s, U, cust):
    r, o = _route(s, U, cust)
    s.commit()
    html = _cliente(app, "coord.distribucion").get(f"/distribucion/ruta/{r.id}/folio?volver=/distribucion/rutas").get_data(as_text=True)
    assert 'class="acciones noprint"' in html and 'href="/distribucion/rutas"' in html and "Imprimir" in html
    html = _cliente(app, "jefe.produccion").get("/produccion/plan").get_data(as_text=True)
    assert 'class="modal ancho"' in html and "plan-fila" in html


def test_sugerencias_dentro_del_dialogo():
    import pathlib
    js = (pathlib.Path(__file__).resolve().parents[1] / "app" / "static" / "v76.js").read_text(encoding="utf-8")
    assert "closest('dialog')" in js and "position" in js
