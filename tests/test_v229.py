"""V229 (17-dic-2026): no hay en físico (a la 3.ª vez deja de recomendarse y vuelve si SAP trae otra cantidad),
sobrante, otra ubicación y peso real del granel con tolerancia. Datos ficticios."""
from types import SimpleNamespace

from app.models import Alert
from app.services import lote_por_liquidar as lpl
from app.services import picking_casos as pcs

from .test_v157 import _iniciada
from .test_v177 import _web
from .test_web import csrf


def test_no_hay_a_la_tercera_y_vuelve_si_sap_rellena(s, U, new_order):
    tareas = []
    for i in range(3):
        o, t, line, res = _iniciada(s, U, new_order, q=2)
        tareas.append((t, res.lot))
    lot = tareas[0][1]
    aux = U("aux.almacen2")
    r1 = pcs.no_hay(aux, tareas[0][0], "PT-905", lot.lote)
    r1b = pcs.no_hay(aux, tareas[0][0], "PT-905", lot.lote)  # el mismo picking no cuenta dos veces
    assert r1["veces"] == 1 and r1b["veces"] == 1 and lot.verificado
    pcs.no_hay(aux, tareas[1][0], "PT-905", lot.lote)
    r3 = pcs.no_hay(aux, tareas[2][0], "PT-905", lot.lote)
    s.commit()
    assert r3["bloqueado"] and not lot.verificado
    assert s.query(Alert).filter(Alert.type_code == "PICKING_LOTE_SIN_FISICO").count() >= 3
    lot.cantidad = (lot.cantidad or 0) + 40  # SAP trae más (se olvidaron de registrarlo)
    s.commit()
    lpl.al_cargar_stock(SimpleNamespace(id=0), U("coord.almacen"), [lot.warehouse_code])
    s.commit()
    assert lot.verificado and not lot.motivo_estado


def test_sobrante_y_ubicacion(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    c, _ = _web(app, "aux.almacen2")
    url = f"/almacen/picking/cliente/{o.customer_id}/{o.fecha_compromiso.isoformat()}/{t.warehouse_code}"
    h = c.get(url + "?modo=manual").get_data(as_text=True)
    assert "Otro caso con este lote" in h
    r = c.post(url, data={"_csrf": csrf(c, url + "?modo=manual"), "accion": "sobrante", "producto": "PT-905",
                          "lote": res.lot.lote, "cantidad": "3"})
    assert r.status_code == 302
    assert s.query(Alert).filter(Alert.type_code == "PICKING_SOBRANTE").count() == 1
    r = c.post(url, data={"_csrf": csrf(c, url + "?modo=manual"), "accion": "ubicacion_real", "producto": "PT-905",
                          "lote": res.lot.lote, "ubicacion": "rack z.9"})
    assert r.status_code == 302
    s.expire_all()
    assert res.lot.ubicacion == "RACK Z.9" and res.lot.ubicacion_hist[-1]["a"] == "RACK Z.9"


def test_v230_sticker_ilegible_se_separa_para_desmontaje(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    c, _ = _web(app, "aux.almacen2")
    url = f"/almacen/picking/cliente/{o.customer_id}/{o.fecha_compromiso.isoformat()}/{t.warehouse_code}"
    h = c.get(url + "?modo=manual").get_data(as_text=True)
    assert "Sticker ilegible: separar para desmontaje" in h
    antes = line.preparado or 0
    r = c.post(url, data={"_csrf": csrf(c, url + "?modo=manual"), "accion": "ilegible", "producto": "PT-905",
                          "cantidad": "4", "nota": "sin lote ni fecha"})
    assert r.status_code == 302
    s.expire_all()
    assert (line.preparado or 0) == antes  # no se pica
    a = s.query(Alert).filter(Alert.type_code == "PICKING_STICKER_ILEGIBLE").one()
    assert "desmontaje" in a.titulo
    from app.services.desembalaje import MOTIVOS
    assert "STICKER_ILEGIBLE" in MOTIVOS
