"""V177 (15-dic-2026): en el picking MANUAL, cuando el lote no está en el sistema (Producción aún no lo liquidó en SAP),
el auxiliar anota lote, FP y FV del sticker. Cuenta como picado, se avisa a Jefatura de Operaciones, Coordinación de
Logística, Jefatura de Producción y Asistente de Producción para liquidarlo, el líder lo ve en la validación final, la
guía espera la liquidación y, cuando SAP trae el lote, lo anotado se une solo. Datos ficticios."""
import os
from datetime import date, timedelta

import pytest

from app import catalogs as C
from app.models import Alert, PickingRecord, StockLot
from app.services import guides
from app.services import lote_por_liquidar as lpl
from app.services import picking as pk
from app.services import picking_validacion as pv
from app.services.core import BusinessError, param

from .conftest import alerts_of
from .test_v157 import _iniciada

FP = date.today() - timedelta(days=2)
FV = date.today() + timedelta(days=360)


def _alertas_lote(s):
    return [a for a in s.query(Alert).filter(Alert.type_code == "LOTE_POR_LIQUIDAR").all()]


def test_catalogo_alerta_parametro_y_tareas(app, s):
    t = next(x for x in C.ALERT_TYPES if x[0] == "LOTE_POR_LIQUIDAR")
    assert set(t[5]) == {"JEFE_OPERACIONES", "COORD_LOGISTICA", "JEFE_PRODUCCION", "ASIST_PRODUCCION"}
    assert param("lote_por_liquidar_horas_urgente") == 24
    assert set(param("tareas_del_cargo")["LOTE_POR_LIQUIDAR"]) == set(t[5])
    assert "GUIA_POR_VALIDAR" in param("tareas_del_cargo")  # lo anterior se conserva


def test_solo_se_anota_si_el_lote_no_esta_en_el_sistema(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    aux = U("aux.almacen2")
    # V247 (regla cambiada por el usuario): con OTRAS fechas del sticker se pica de ese lote; con las mismas de SAP, a
    # la lista
    with pytest.raises(BusinessError, match="sí está en el sistema"):
        lpl.anotar(t, aux, line, res.lot.lote, res.lot.fecha_fab, res.lot.fecha_venc, 5)
    with pytest.raises(BusinessError, match="obligatorias"):
        lpl.anotar(t, aux, line, "LSTK177", None, FV, 5)
    with pytest.raises(BusinessError, match="posterior a la de producción"):
        lpl.anotar(t, aux, line, "LSTK177", FP, FP - timedelta(days=1), 5)
    with pytest.raises(BusinessError, match="solo faltan"):
        lpl.anotar(t, aux, line, "LSTK177", FP, FV, 50)
    with pytest.raises(BusinessError, match="no le fue asignado"):
        lpl.anotar(t, U("aux.almacen"), line, "LSTK177", FP, FV, 5)


def test_cuenta_como_picado_avisa_y_lo_valida_el_lider(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    aux = U("aux.almacen2")
    pk.record(t, aux, line.id, 6, res.lot.lote)
    lot = lpl.anotar(t, aux, line, "lstk177", FP, FV, 4, "producción de ayer")
    s.commit()
    assert lot.estado == "POR_LIQUIDAR" and lot.lote == "LSTK177" and lot.cantidad == 4
    assert lot.fecha_fab == FP and lot.fecha_venc == FV
    assert line.preparado == 10 and pv.avance(o) == 100  # cuenta como picado
    assert sum(r.cantidad for r in line.reservations if r.estado == "ACTIVA") == 10  # lo recomendado bajó a lo picado
    rec = s.query(PickingRecord).filter_by(line_id=line.id, lote="LSTK177").one()
    assert rec.fecha_produccion == FP and rec.fecha_venc == FV and "sticker" in rec.comentario
    al = _alertas_lote(s)
    assert len(al) == 1 and set(al[0].roles) >= {"JEFE_OPERACIONES", "COORD_LOGISTICA", "JEFE_PRODUCCION", "ASIST_PRODUCCION"}
    assert "LSTK177" in al[0].titulo and o.numero in al[0].mensaje
    assert not alerts_of(s, "PICKING_LOTE_BLOQUEADO", t.id)  # no es un bloqueo de Calidad
    from app.services.alerts import is_assignee
    assert is_assignee(U("jefe.produccion"), al[0])  # en «Mis tareas»
    # el lote del sticker no se ofrece a otras OV
    assert lot not in pk.lot_options(t, line)
    # validación final: lo ve el líder
    assert pk.finish(t, aux, "fin.jpg") == "POR_VALIDAR"
    s.commit()
    difs = pv.diferencias(t)
    assert any(d["tipo"] == "LOTE_POR_LIQUIDAR" and "LSTK177" in d["detalle"] for d in difs)
    assert "sticker" in alerts_of(s, "PICKING_POR_VALIDAR", o.id)[0].titulo
    fila = pv.comparar(t)[0]
    assert fila["estado"] == "POR_LIQUIDAR" and fila["por_liquidar"] == ["LSTK177"]
    pv.validar(t, U("lider.almacen"), comentario="ok")
    s.commit()
    assert o.estado == "PREPARADA" and o.preguia
    lotes_pg = o.preguia["items"][0]["lotes"]
    assert any(x["lote"] == "LSTK177" and x["por_liquidar"] for x in lotes_pg)
    # la guía espera la liquidación en SAP
    with pytest.raises(BusinessError, match="espera la liquidación"):
        guides.validate(U("coord.distribucion"), o, True, "ok")
    return o, t, line


def test_mas_del_mismo_lote_se_suma_y_fechas_distintas_se_rechazan(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    aux = U("aux.almacen2")
    lpl.anotar(t, aux, line, "LSTK177B", FP, FV, 3)
    lot = lpl.anotar(t, aux, line, "LSTK177B", FP, FV, 2)
    s.commit()
    assert lot.cantidad == 5 and len(_alertas_lote(s)) == 1 and "5 unidades" in _alertas_lote(s)[0].mensaje
    # V280 (regla cambiada por el usuario el 21-dic-2026: «no hay que designar el lote con punto, solo tenerlo con el
    # lote y anotar la fecha»): otras fechas del mismo lote se anotan en el mismo lote, como variante
    lot = lpl.anotar(t, aux, line, "LSTK177B", FP - timedelta(days=1), FV, 2)
    s.commit()
    assert lot.lote == "LSTK177B" and lot.cantidad == 7 and (FP - timedelta(days=1), FV) in lpl.fechas_de_parte(lot)


def test_urgente_pasado_el_plazo(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    lpl.anotar(t, U("aux.almacen2"), line, "LSTK177C", FP, FV, 2)
    s.commit()
    assert lpl.avisar_urgentes() == 0
    a = _alertas_lote(s)[0]
    a.creado_ts = a.creado_ts - timedelta(hours=25)
    s.commit()
    assert lpl.avisar_urgentes() == 1
    s.commit()
    urg = [x for x in _alertas_lote(s) if x.titulo.startswith("URGENTE")]
    assert len(urg) == 1 and urg[0].prioridad == "ALTA"
    assert lpl.avisar_urgentes() == 1 and len([x for x in _alertas_lote(s) if x.titulo.startswith("URGENTE")]) == 1


def test_al_traer_sap_el_lote_se_une_solo_y_la_guia_se_habilita(s, U, new_order, tmp_path, today):
    from app.demo_data import write_stock
    from app.services import uploads as up
    o, t, line = test_cuenta_como_picado_avisa_y_lo_valida_el_lider(s, U, new_order)
    wh = t.warehouse_code
    otros = s.query(StockLot).filter(StockLot.product_code == "PT-905", StockLot.warehouse_code == wh,
                                     StockLot.estado == "DISPONIBLE").count()
    # una carga de SAP que aún no trae el lote no lo toca
    p = os.path.join(tmp_path, "s1.xlsx")
    write_stock(p, today)
    b = up.create_batch(U("coord.almacen"), "STOCK", p, "s1.xlsx")
    up.confirm(b, U("coord.almacen"))
    s.commit()
    assert s.query(StockLot).filter_by(lote="LSTK177", estado="POR_LIQUIDAR").one().cantidad == 4
    # ahora SAP lo trae (Producción liquidó)
    p = os.path.join(tmp_path, "s2.xlsx")
    write_stock(p, today, extra_rows=[("PT-905", "LSTK177", wh, 30, FV, FP, None)])
    b = up.create_batch(U("coord.almacen"), "STOCK", p, "s2.xlsx")
    up.confirm(b, U("coord.almacen"))
    s.commit()
    s.expire_all()
    assert not s.query(StockLot).filter_by(estado="POR_LIQUIDAR").all()
    real = s.query(StockLot).filter_by(lote="LSTK177", estado="DISPONIBLE").one()
    assert real.cantidad == 30
    assert sum(r.cantidad for r in real.reservations if r.estado == "ACTIVA" and r.ov_line_id == line.id) == 4
    assert all(a.estado in ("CERRADA", "COMPLETADA", "RESUELTA") or a.cerrado_ts for a in _alertas_lote(s))
    assert not any(x.get("por_liquidar") for x in o.preguia["items"][0]["lotes"])
    assert not lpl.bloquea_guia(o)
    guides.validate(U("coord.distribucion"), o, True, "ok")
    s.commit()
    assert o.preguia["estado"] == "VALIDADA"
    assert s.query(StockLot).filter(StockLot.product_code == "PT-905", StockLot.warehouse_code == wh,
                                    StockLot.estado == "DISPONIBLE").count() >= otros


def _web(app, username):
    from .test_web import login
    c = app.test_client()
    tok = login(c, username)[0]
    return c, tok


def test_pantallas_individual_y_conjunta(app, s, U, new_order):
    from .test_web import csrf
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    c, _ = _web(app, "aux.almacen2")
    url = f"/almacen/picking/cliente/{o.customer_id}/{o.fecha_compromiso.isoformat()}/{t.warehouse_code}"
    h = c.get(url + "?modo=manual").get_data(as_text=True)
    assert "Anotar el lote del sticker" in h and 'name="producto"' in h
    j = c.get(f"/almacen/picking/{t.id}/buscar-lote?sticker=1&producto=PT-905&lote={res.lot.lote}").get_json()
    assert j["en_sistema"] and j["en_sistema"]["lote"] == res.lot.lote
    j = c.get(f"/almacen/picking/{t.id}/buscar-lote?sticker=1&producto=PT-905&lote=LSTK177D").get_json()
    assert j["en_sistema"] is None and j["anotado"] is None
    r = c.post(url, data={"_csrf": csrf(c), "accion": "anotar_sticker", "producto": "PT-905", "lote": "LSTK177D", "fp": FP.isoformat(),
                          "fv": FV.isoformat(), "cantidad": "3", "observacion": "sin liquidar"})
    assert r.status_code == 302
    s.expire_all()
    assert s.query(StockLot).filter_by(lote="LSTK177D", estado="POR_LIQUIDAR").one().cantidad == 3
    j = c.get(f"/almacen/picking/{t.id}/buscar-lote?sticker=1&producto=PT-905&lote=LSTK177D").get_json()
    assert j["anotado"]["fp"] == FP.isoformat()
    lider, _ = _web(app, "lider.almacen")
    h = lider.get(f"/almacen/picking/{t.id}").get_data(as_text=True)
    assert "Anotar el lote del sticker" in h
    r = lider.post(f"/almacen/picking/{t.id}", data={"_csrf": csrf(lider), "accion": "anotar_sticker", "line_id": str(line.id), "lote": "LSTK177E",
                                                     "fp": FP.isoformat(), "fv": FV.isoformat(), "cantidad": "1"})
    assert r.status_code == 302
    s.expire_all()
    assert s.query(StockLot).filter_by(lote="LSTK177E", estado="POR_LIQUIDAR").one()


def test_v408_sap_ya_trae_el_lote_se_une_sin_carga_de_stock(app, s, U, new_order):
    """V408: el lote ya llegó de SAP (sin pasar por una carga de stock): al abrir las pre-guías se une y la nota se va."""
    o, t, line = test_cuenta_como_picado_avisa_y_lo_valida_el_lider(s, U, new_order)
    assert lpl.bloquea_guia(o)
    s.add(StockLot(product_code="PT-905", warehouse_code=t.warehouse_code, lote="LSTK177", cantidad=30,
                   fecha_fab=FP, fecha_venc=FV, estado="DISPONIBLE"))
    s.commit()
    from .test_web import login
    from app.views import distribucion_v12 as dv
    dv._ULTIMA_UNION = 0.0  # V425: la unión al abrir Pre-guías corre como máximo cada 2 minutos
    c = app.test_client(); login(c, "coord.distribucion")
    c.get("/distribucion/preguias")
    s.expire_all()
    assert not s.query(StockLot).filter_by(lote="LSTK177", estado="POR_LIQUIDAR").all()
    assert not lpl.bloquea_guia(o)


def test_v409_preguia_sin_lote_se_completa_con_lo_picado(s, U, new_order):
    from app.models import PickingRecord
    from app.services import guides as gsvc
    recs = [PickingRecord(lote="LOTEPICK", cantidad=5, fecha_produccion=FP, fecha_venc=FV)]
    out = gsvc.completar_con_registros([], recs, 5)
    assert out == [{"lote": "LOTEPICK", "cantidad": 5, "fp": FP.isoformat(), "fv": FV.isoformat(), "por_liquidar": False,
                    "del_picking": True}]
    assert gsvc.completar_con_registros([{"lote": "A", "cantidad": 5}], recs, 5) == [{"lote": "A", "cantidad": 5}]


def test_v411_anotado_en_cero_con_ov_y_guia_hecha_en_sap(app, s, U, new_order):
    """V411: el lote anotado quedó con cantidad 0 pero una OV aún lo usa, y lo ya guiado en SAP no se resta dos veces."""
    o, t, line = test_cuenta_como_picado_avisa_y_lo_valida_el_lider(s, U, new_order)
    p = s.query(StockLot).filter_by(lote="LSTK177", estado="POR_LIQUIDAR").one()
    p.cantidad = 0  # la cuenta llegó a 0 con la OV todavía apuntándolo
    real = StockLot(product_code="PT-905", warehouse_code=t.warehouse_code, lote="LSTK177", cantidad=30,
                    fecha_fab=FP, fecha_venc=FV, estado="DISPONIBLE")
    s.add(real)
    s.commit()
    assert lpl.unir_ya_en_sap(U("coord.distribucion")) == 1
    s.commit()
    s.expire_all()
    assert not s.query(StockLot).filter_by(lote="LSTK177", estado="POR_LIQUIDAR").all()
    assert not lpl.bloquea_guia(o)


def test_v412_marca_por_liquidar_vieja_se_quita(app, s, U, new_order):
    from app.services import guides as gsvc
    o, t, line = test_cuenta_como_picado_avisa_y_lo_valida_el_lider(s, U, new_order)
    pg = dict(o.preguia or {})
    if not pg.get("items"):
        return
    pg["estado"] = "POR_VALIDAR"
    pg["items"] = [dict(it, lotes=[dict(x, lote="YAENSAP", por_liquidar=True) for x in it.get("lotes") or []])
                   for it in pg["items"]]
    o.preguia = pg
    s.commit()
    assert gsvc.completar_lotes_pendientes([o]) == 1
    assert not any(x.get("por_liquidar") for it in o.preguia["items"] for x in it.get("lotes") or [])


def test_revision_anotado_nunca_negativo(app, s, U, new_order):
    o, t, line = test_cuenta_como_picado_avisa_y_lo_valida_el_lider(s, U, new_order)
    p = s.query(StockLot).filter_by(lote="LSTK177", estado="POR_LIQUIDAR").one()
    p.cantidad = 0
    s.add(StockLot(product_code="PT-905", warehouse_code=t.warehouse_code, lote="LSTK177", cantidad=2,
                   fecha_fab=FP, fecha_venc=FV, estado="DISPONIBLE"))
    s.commit()
    lpl.unir_ya_en_sap(U("coord.distribucion"))
    s.commit()
    s.expire_all()
    assert all((x.cantidad or 0) >= 0 for x in s.query(StockLot).filter_by(estado="POR_LIQUIDAR"))


def test_revision_completar_con_lotes_ya_en_la_lista():
    from types import SimpleNamespace as N
    from app.services import guides as gsvc
    rec = N(lote="B", cantidad=5, fecha_produccion=FP, fecha_venc=FV)
    out = gsvc.completar_con_registros([{"lote": "A", "cantidad": 2}], [rec], 5)
    assert [x["lote"] for x in out] == ["A", "B"] and out[1]["cantidad"] == 3
    out = gsvc.completar_con_registros([{"lote": "A", "cantidad": 2}], [rec], 5, {"B": 1})
    assert out[1]["cantidad"] == 3  # quedan 4 de B, falta 3
