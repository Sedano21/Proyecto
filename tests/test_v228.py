"""V228 (17-dic-2026): casuísticas del picking con el inventario sin sincerar (se pica con normalidad y queda
registrado): lote bloqueado o fuera de vida útil, EAN no registrado, fechas del sticker; avance del picking de hoy a
los próximos días del mes. Datos ficticios."""
from datetime import date, timedelta

import pytest

from app.models import Alert, StockLot
from app.services import lote_por_liquidar as lpl
from app.services import picking as pk
from app.services import picking_validacion as pv
from app.services.core import BusinessError

from .test_v157 import _iniciada
from .test_v177 import _web


def _otro_lote(s, t, **kw):
    lot = StockLot(product_code="PT-905", warehouse_code=t.warehouse_code, lote=kw.pop("lote", "LT228"), cantidad=50,
                   estado=kw.pop("estado", "DISPONIBLE"), verificado=True, fecha_fab=date.today() - timedelta(days=5),
                   fecha_venc=kw.pop("fv", date.today() + timedelta(days=300)), **kw)
    s.add(lot)
    s.commit()
    return lot


def test_lote_bloqueado_se_pica_avisa_y_la_guia_espera(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    lot = _otro_lote(s, t, estado="OBSERVADO")
    pk.escaneo_sumar(t, U("aux.almacen2"), line.id, lot.lote, 3)
    s.commit()
    assert any(a.type_code == "PICKING_LOTE_CON_AVISO" for a in s.query(Alert).filter(Alert.entidad_id == str(t.id)))
    assert any(d["tipo"] == "LOTE_CON_AVISO" for d in pv.diferencias(t))
    assert "Calidad libere el lote LT228" in lpl.bloquea_guia(o)
    lot.estado = "DISPONIBLE"
    s.commit()
    assert "Calidad" not in lpl.bloquea_guia(o)


def test_vencido_no_se_pica(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    lot = _otro_lote(s, t, lote="LT228V", fv=date.today() - timedelta(days=1))
    with pytest.raises(BusinessError, match="Vencido"):
        pk.escaneo_sumar(t, U("aux.almacen2"), line.id, lot.lote, 1)


def test_fechas_del_sticker_avisan(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    lot = res.lot
    otra = (lot.fecha_venc or date.today()) + timedelta(days=30)
    pk.record(t, U("aux.almacen2"), line.id, 2, lot.lote, fecha_venc=otra)
    s.commit()
    assert s.query(Alert).filter(Alert.type_code == "PICKING_FECHAS_STICKER", Alert.entidad_id == str(lot.id)).count() == 1


def test_ean_no_registrado_avisa_a_sistemas(app, s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    c, _ = _web(app, "aux.almacen2")
    j = c.get(f"/almacen/picking/{t.id}/buscar-lote?ean=7759999999990").get_json()
    assert j["ean"] is None and j["avisado_sistemas"]
    a = s.query(Alert).filter(Alert.type_code == "PICKING_EAN_NO_REGISTRADO").one()
    assert "7759999999990" in a.titulo
