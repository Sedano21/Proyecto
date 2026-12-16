"""V195 (16-dic-2026): el auxiliar pide corregir lo que ya guardó en el picking (lote, cantidad, FP o FV) y lo autoriza
cualquiera de: Líder Operativo, Coordinador o Supervisor de Almacén, Jefe de Logística o Jefe de Operaciones. La FP y la
FV corregidas quedan en el picking y la pre-guía; el lote del sistema (SAP) no cambia. Datos ficticios."""
from datetime import date, timedelta

import pytest

from app.models import PickingRecord, StockLot
from app.services import picking as pk
from app.services import picking_correccion as pc
from app.services import picking_validacion as pv
from app.services.core import BusinessError, has_perm

from .conftest import alerts_of
from .test_v157 import _iniciada
from .test_v64 import _cliente


def test_quienes_autorizan(app, s, U):
    for u in ("lider.almacen", "coord.almacen", "superv.almacen", "jefe.logistica", "jefe.operaciones"):
        assert has_perm(U(u), "picking.autorizar_correccion"), u
    assert not has_perm(U("aux.almacen2"), "picking.autorizar_correccion")


def test_pide_y_autoriza_fechas_y_lote(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    aux = U("aux.almacen2")
    pk.record(t, aux, line.id, 10, res.lot.lote)
    s.commit()
    rec = s.query(PickingRecord).filter_by(task_id=t.id).one()
    fp, fv = date.today() - timedelta(days=3), date.today() + timedelta(days=300)
    with pytest.raises(BusinessError, match="motivo"):
        pc.solicitar(t, aux, rec.id, fp=fp, fv=fv)
    sol = pc.solicitar(t, aux, rec.id, fp=fp, fv=fv, motivo="el sticker dice otra fecha")
    s.commit()
    assert sol["estado"] == "PENDIENTE" and alerts_of(s, "PICKING_CORRECCION_SOLICITADA", t.id)
    with pytest.raises(BusinessError, match="pendiente"):
        pc.solicitar(t, aux, rec.id, fp=fp, motivo="otra vez")
    with pytest.raises(BusinessError, match="Autoriza"):
        pc.resolver(t, aux, sol["id"], True)
    lote_fv = res.lot.fecha_venc
    pc.resolver(t, U("superv.almacen"), sol["id"], True, "ok")
    s.commit()
    s.expire_all()
    rec = s.query(PickingRecord).filter_by(task_id=t.id).one()
    assert rec.fecha_produccion == fp and rec.fecha_venc == fv and rec.user_id == aux.id
    assert s.get(StockLot, res.lot_id).fecha_venc == lote_fv  # el lote de SAP no cambia
    assert t.solicitudes[0]["estado"] == "AUTORIZADA" and alerts_of(s, "PICKING_CORRECCION_RESUELTA", t.id)
    # la pre-guía lleva la fecha corregida
    pk.finish(t, aux, "fin.jpg")
    pv.validar(t, U("lider.almacen"))
    s.commit()
    assert o.preguia["items"][0]["lotes"][0]["fv"] == fv.isoformat()


def test_rechazo_pide_motivo_y_pantallas(app, s, U, new_order):
    from .test_web import csrf
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    aux = U("aux.almacen2")
    pk.record(t, aux, line.id, 4, res.lot.lote)
    s.commit()
    c = _cliente(app, "aux.almacen2")
    url = f"/almacen/picking/cliente/{o.customer_id}/{o.fecha_compromiso.isoformat()}/{t.warehouse_code}"
    html = c.get(url + "?modo=manual").get_data(as_text=True)
    assert "Pedir corrección de lo ya guardado" in html
    rec = s.query(PickingRecord).filter_by(task_id=t.id).one()
    r = c.post(f"/almacen/picking/{t.id}", data={"_csrf": csrf(c, url), "accion": "solicitar_correccion", "record_id": rec.id,
                                                "lote": rec.lote, "cantidad": "3", "motivo": "conté una de más", "volver": url})
    assert r.status_code == 302
    s.expire_all()
    assert t.solicitudes and t.solicitudes[0]["cantidad"] == 3
    lider = _cliente(app, "lider.almacen")
    html = lider.get(f"/almacen/picking/{t.id}").get_data(as_text=True)
    assert "Correcciones por autorizar" in html
    with pytest.raises(BusinessError, match="por qué"):
        pc.resolver(t, U("lider.almacen"), 1, False, "")
    pc.resolver(t, U("lider.almacen"), 1, False, "sí eran 4")
    s.commit()
    assert t.solicitudes[0]["estado"] == "RECHAZADA" and line.preparado == 4
