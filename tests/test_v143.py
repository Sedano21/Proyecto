"""V143 (07-dic-2026): «Mi ruta» es la única pantalla del chofer: avisa que la unidad está lista, ve (o marca) quiénes
cargan, revisa guía por guía con la guía como botón, registra que un cliente no sale o sale incompleto y lo que sube de
más, y da su visto bueno de salida cuando ya está lo necesario. El chofer solo ve guías, no OV. Datos ficticios."""
import re

import pytest

from app.services.core import BusinessError

from .test_v12 import _route
from .test_v64 import _cliente


def _ruta_del_chofer(s, U, cust):
    r, o = _route(s, U, cust)
    r.driver.user_id = U("conductor1").id
    s.flush()
    return r, o


def _lid(r, o):
    from app.services import ruta_chofer_v73 as rc
    g = rc.checklist_guia(r, o.id)
    return g["items"][0]["order_line_id"], g["items"][0]["cantidad"]


def test_quienes_cargan_salen_marcados_del_picking_y_el_chofer_los_puede_marcar(s, U, cust):
    from app.models import PickingTask
    from app.services import carga_v70 as cv, chofer_v143 as ch
    r, o = _ruta_del_chofer(s, U, cust)
    aux, mont = U("aux.almacen"), U("montacarguista")
    s.add(PickingTask(order_id=o.id, warehouse_code="1560", fecha=r.fecha, asignados=[aux.id, mont.id]))
    s.flush()
    assert ch.cargadores_sugeridos(r) == [aux.id, mont.id]
    assert [u.id for u in ch.personal_para_marcar(r)][:2] in ([aux.id, mont.id], [mont.id, aux.id])
    with pytest.raises(BusinessError, match="Primero avise"):
        ch.marcar_quienes_cargan(U("conductor1"), r, [aux.id])
    cv.unidad_lista(U("conductor1"), r, True, "Almacén 1560")
    rs = ch.marcar_quienes_cargan(U("conductor1"), r, [aux.id, mont.id])
    assert {x["id"] for x in rs["asignados"]} == {aux.id, mont.id} and r.aviso_carga["respuesta"]["por_chofer"]


def test_cliente_que_no_sale_y_producto_de_mas(s, U, cust):
    from app.services import ruta_chofer_v73 as rc
    r, o = _ruta_del_chofer(s, U, cust)
    lid, q = _lid(r, o)
    res, nov = rc.registrar_checklist(U("conductor1"), r, o.id, {str(lid): {"ok": True}}, no_sale=True)
    assert res["no_sale"] and res["lineas"][0]["cargado"] == 0
    assert (nov[0]["tipo"], nov[0]["cantidad"]) == ("FALTANTE", q) if q else not nov  # todo lo de la guía queda como faltante
    res, nov = rc.registrar_checklist(U("conductor1"), r, o.id, {str(lid): {"ok": True}},
                                      extras=[{"producto": "PT-903", "cantidad": "2"}, {"producto": "", "cantidad": ""}])
    assert res["extras"] == [{"producto": "PT-903", "cantidad": 2.0}]
    assert nov[-1]["tipo"] == "SOBRANTE" and nov[-1]["producto"] == "PT-903"


def test_revisar_todas_las_guias_es_la_validacion_del_chofer_y_habilita_su_visto_bueno(app, s, U, cust):
    from app.services import carga_v70 as cv, chofer_v143 as ch, ruta_chofer_v73 as rc
    r, o = _ruta_del_chofer(s, U, cust)
    lid, _ = _lid(r, o)
    req = ch.requisitos_salida(r, U("conductor1"))
    assert not req["puede_vb"] and "Avisé que la unidad está lista" in req["falta"]
    cv.unidad_lista(U("conductor1"), r, True, "Almacén 1560")
    cv.responder(U("lider.almacen"), r, [U("aux.almacen").id])
    rc.registrar_checklist(U("conductor1"), r, o.id, {str(lid): {"ok": True}})
    assert r.carga_chofer["conforme"]  # la revisión guía por guía cuenta como la validación del chofer
    req = ch.requisitos_salida(r, U("conductor1"))
    assert not req["puede_vb"] and req["falta"] == ["Camión cargado (carga confirmada)"]
    r.carga_validada = True
    req = ch.requisitos_salida(r, U("conductor1"))
    assert req["puede_vb"]
    s.commit()
    c = _cliente(app, "conductor1")
    html = c.get("/distribucion/mi-ruta").get_data(as_text=True)
    assert "Dar mi visto bueno de salida" in html
    tok = re.search(r'name="_csrf" value="([^"]+)"', html).group(1)
    c.post("/distribucion/mi-ruta", data={"_csrf": tok, "accion": "vb_chofer", "rid": r.id})
    s.expire_all()
    assert "CHOFER" in (r.vistos_buenos or {})


def test_el_chofer_usa_solo_mi_ruta_y_no_ve_ov(app, s, U, cust):
    r, o = _ruta_del_chofer(s, U, cust)
    s.commit()
    c = _cliente(app, "conductor1")
    rv = c.get("/almacen/carga")
    assert rv.status_code == 302 and "/distribucion/mi-ruta" in rv.headers["Location"]
    html = c.get("/distribucion/mi-ruta").get_data(as_text=True)
    assert "Avisar que la unidad está lista" in html and "Quiénes cargan" in html and "No sale nada de esta guía" in html
    assert "Ver guía" in html and "Lo que falta para salir" in html
    visible = re.sub(r"<script.*?</script>|<[^>]+>", " ", html, flags=re.S)
    assert o.numero not in visible  # el chofer no ve el número de OV (solo guía y cliente)
    menu = c.get("/").get_data(as_text=True)
    assert "Carga de unidades" not in menu
