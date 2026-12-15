"""V181 (15-dic-2026): quienes validan el picking corrigen al final lo que picaron los auxiliares (lote y cantidad):
con el picking por validar, o si salió «coincide» o ya se validó, mientras la pre-guía no esté validada por
Distribución; desde la pantalla de la OV de quien valida. Datos ficticios."""
from datetime import date, timedelta

import pytest

from app.models import PickingRecord, StockLot
from app.services import guides
from app.services import picking as pk
from app.services import picking_correccion as pc
from app.services import picking_validacion as pv
from app.services.core import BusinessError

from .test_v157 import _iniciada
from .test_v64 import _cliente


def _otro(s, res, lote="L905V181"):
    x = StockLot(product_code="PT-905", lote=lote, warehouse_code=res.lot.warehouse_code, cantidad=500, estado="DISPONIBLE",
                 fecha_venc=date.today() + timedelta(days=400), fecha_fab=date.today() - timedelta(days=5), verificado=True)
    s.add(x)
    s.commit()
    return x


def _rec(s, t):
    return s.query(PickingRecord).filter_by(task_id=t.id).order_by(PickingRecord.id).all()


def test_el_auxiliar_no_corrige_lo_registrado(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pk.record(t, U("aux.almacen2"), line.id, 10, res.lot.lote)
    s.commit()
    r = _rec(s, t)[0]
    assert pc.puede_corregir(t)[0]  # V184: también mientras pican (antes solo al final)
    assert pk.finish(t, U("aux.almacen2"), "fin.jpg") == "POR_VALIDAR"  # V183
    s.commit()
    with pytest.raises(BusinessError, match="quienes validan"):
        pc.corregir(t, U("aux.almacen2"), r.id, res.lot.lote, 8, "x")


def test_por_validar_corrige_lote_y_cantidad(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    otro = _otro(s, res)
    pk.record(t, U("aux.almacen2"), line.id, 6, res.lot.lote)
    assert pk.finish(t, U("aux.almacen2"), "fin.jpg", "solo había 6", "INCOMPLETO") == "POR_VALIDAR"
    s.commit()
    r = _rec(s, t)[0]
    with pytest.raises(BusinessError, match="motivo"):
        pc.corregir(t, U("lider.almacen"), r.id, otro.lote, 10, "")
    with pytest.raises(BusinessError, match="se pidieron"):
        pc.corregir(t, U("lider.almacen"), r.id, otro.lote, 11, "x")
    pc.corregir(t, U("lider.almacen"), r.id, otro.lote, 10, "el lote real es el del rack B y eran 10")
    s.commit()
    s.expire_all()
    recs = _rec(s, t)
    assert [(x.lote, x.cantidad) for x in recs] == [("L905V181", 10)] and line.preparado == 10
    assert recs[0].fecha_venc == otro.fecha_venc and "Corregido por" in recs[0].comentario
    activas = {r.lot.lote: r.cantidad for r in line.reservations if r.estado == "ACTIVA"}
    assert activas.get("L905V181") == 10 and sum(activas.values()) == 10
    difs = t.validacion_final["diferencias"]
    assert any(d["tipo"] == "CORREGIDO" for d in difs) and not any(d["tipo"] == "INCOMPLETO" for d in difs)
    assert pv.comparar(t)[0]["estado"] == "OK"  # completo con el lote corregido
    pv.validar(t, U("lider.almacen"), comentario="corregido")
    s.commit()
    assert o.estado == "PREPARADA" and o.preguia["items"][0]["lotes"][0]["lote"] == "L905V181"


def test_despues_de_coincide_hasta_la_preguia_validada(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    otro = _otro(s, res, "L905W181")
    pk.record(t, U("aux.almacen2"), line.id, 10, res.lot.lote)
    assert pk.finish(t, U("aux.almacen2"), "fin.jpg") == "POR_VALIDAR"  # V183: también se valida si coincide
    pv.validar(t, U("lider.almacen"))
    s.commit()
    assert o.estado == "PREPARADA" and o.preguia
    r = _rec(s, t)[0]
    with pytest.raises(BusinessError, match="pasó como completa"):
        pc.corregir(t, U("coord.almacen"), r.id, res.lot.lote, 7, "contó de más")
    pc.corregir(t, U("coord.almacen"), r.id, otro.lote, 10, "era el lote del rack B")
    s.commit()
    assert o.preguia["estado"] == "POR_VALIDAR"
    assert [x["lote"] for x in o.preguia["items"][0]["lotes"]] == ["L905W181"]
    guides.validate(U("coord.distribucion"), o, True, "ok")
    s.commit()
    r = _rec(s, t)[0]
    with pytest.raises(BusinessError, match="ya es la guía"):
        pc.corregir(t, U("coord.almacen"), r.id, res.lot.lote, 10, "x")


def test_pantalla_de_quien_valida(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    otro = _otro(s, res, "L905P181")
    pk.record(t, U("aux.almacen2"), line.id, 6, res.lot.lote)
    pk.finish(t, U("aux.almacen2"), "fin.jpg", "solo había 6", "INCOMPLETO")
    s.commit()
    from .test_web import csrf
    c = _cliente(app, "lider.almacen")
    html = c.get(f"/almacen/picking/{t.id}").get_data(as_text=True)
    assert "Corregir lo picado" in html and 'value="corregir_picado"' in html and "L905P181" in html
    r = _rec(s, t)[0]
    resp = c.post(f"/almacen/picking/{t.id}", data={"_csrf": csrf(c, f"/almacen/picking/{t.id}"), "accion": "corregir_picado",
                                                   "record_id": r.id, "lote": otro.lote, "cantidad": "6", "motivo": "rack B"})
    assert resp.status_code == 302
    s.expire_all()
    assert [(x.lote, x.cantidad) for x in _rec(s, t)] == [("L905P181", 6)]


def test_v184_corrige_mientras_pican_desde_la_tabla_manual(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    otro = _otro(s, res, "L905M184")
    pk.record(t, U("aux.almacen2"), line.id, 4, res.lot.lote)
    s.commit()
    c = _cliente(app, "lider.almacen")
    html = c.get(f"/almacen/picking/{t.id}").get_data(as_text=True)
    assert 'href="#corregir"' in html and "Corregir lo picado" in html  # en la fila registrada de la tabla MANUAL
    pc.corregir(t, U("asist.almacen") if s.query(__import__("app.models", fromlist=["x"]).User).filter_by(
        username="asist.almacen").first() else U("lider.almacen"), _rec(s, t)[0].id, otro.lote, 4, "picaron el del rack B")
    s.commit()
    s.expire_all()
    assert [(x.lote, x.cantidad) for x in _rec(s, t)] == [("L905M184", 4)] and line.preparado == 4
    assert t.estado == "EN_PROCESO"
    pk.record(t, U("aux.almacen2"), line.id, 6, res.lot.lote)  # los auxiliares siguen picando
    s.commit()
    assert line.preparado == 10
