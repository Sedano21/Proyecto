"""V169 (14-dic-2026): la reserva se confirma al picar. El auxiliar ve el lote recomendado pero puede picar cualquier
lote válido del producto (sin formulario); lo recomendado a otra OV se toma y a esa OV se le recalcula otro lote; lo ya
picado o de una OV que terminó su picking no se toma; el picking no se bloquea por cobertura incompleta; lo picado no
se borra. Datos ficticios."""
from datetime import date, timedelta

import pytest

from app.models import PickingRecord, Reservation, StockLot
from app.services import picking as pk
from app.services.core import BusinessError
from app.services.stock import line_reserved

from .test_v157 import _iniciada


def _lote(s, lote, q, wh):
    x = StockLot(product_code="PT-905", lote=lote, warehouse_code=wh, cantidad=q, estado="DISPONIBLE",
                 fecha_venc=date.today() + timedelta(days=500), fecha_fab=date.today(), verificado=True)
    s.add(x)
    s.commit()
    return x


def test_otro_lote_valido_se_usa_directo_y_lo_revisa_el_lider(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=6)
    aux = U("aux.almacen2")
    recomendado = res.lot.lote
    pk.escaneo_sumar(t, aux, line.id, recomendado, 2)
    _lote(s, "L905X169", 50, res.lot.warehouse_code)
    pk.escaneo_sumar(t, aux, line.id, "L905X169", 4)  # otro lote del mismo producto, sin formulario
    s.commit()
    por_lote = {r.lot.lote: r.cantidad for r in line.reservations if r.estado == "ACTIVA"}
    assert por_lote == {recomendado: 2, "L905X169": 4}  # la reserva sigue a lo picado
    recs = {r.lote: r.cantidad for r in s.query(PickingRecord).filter_by(task_id=t.id)}
    assert recs == {recomendado: 2, "L905X169": 4}
    assert pk.finish(t, aux, "fin.jpg") == "POR_VALIDAR"
    assert t.validacion_final["diferencias"][0]["tipo"] == "LOTE_CAMBIADO"


def test_lo_recomendado_a_otra_ov_se_toma_y_esa_ov_se_recalcula(s, U, new_order):
    o1, t1, l1, r1 = _iniciada(s, U, new_order, q=4)
    wh = r1.lot.warehouse_code
    chico = _lote(s, "L905C169", 4, wh)
    # la OV 1 tiene recomendado el lote chico completo
    for r in list(l1.reservations):
        if r.estado == "ACTIVA":
            r.estado = "LIBERADA"
    s.add(Reservation(ov_line_id=l1.id, lot_id=chico.id, cantidad=4, estado="ACTIVA"))
    s.commit()
    s.expire_all()
    o2, t2, l2, r2 = _iniciada(s, U, new_order, q=3)
    pk.escaneo_sumar(t2, U("aux.almacen2"), l2.id, "L905C169", 3)
    s.commit()
    s.refresh(l1)
    assert line_reserved(l1) == 4  # a la OV 1 se le recalculó otro lote
    assert sum(r.cantidad for r in l1.reservations if r.estado == "ACTIVA" and r.lot_id == chico.id) == 1


def test_lo_ya_picado_o_terminado_no_se_toma(s, U, new_order):
    o1, t1, l1, r1 = _iniciada(s, U, new_order, q=4)
    wh = r1.lot.warehouse_code
    chico = _lote(s, "L905D169", 4, wh)
    for r in list(l1.reservations):
        if r.estado == "ACTIVA":
            r.estado = "LIBERADA"
    s.add(Reservation(ov_line_id=l1.id, lot_id=chico.id, cantidad=4, estado="ACTIVA"))
    s.commit()
    s.expire_all()
    pk.escaneo_sumar(t1, U("aux.almacen2"), l1.id, "L905D169", 4)  # la OV 1 ya lo picó
    s.commit()
    o2, t2, l2, r2 = _iniciada(s, U, new_order, q=3)
    with pytest.raises(BusinessError, match="ya está reservado"):
        pk.escaneo_sumar(t2, U("aux.almacen2"), l2.id, "L905D169", 1)


def test_el_picking_no_se_bloquea_por_cobertura_incompleta(s, U, new_order):
    o, t, line, res = _iniciada(s, U, new_order, q=6)
    o.estado_stock = "INCOMPLETA"
    s.commit()
    r = pk.escaneo_sumar(t, U("aux.almacen2"), line.id, res.lot.lote, 1)
    assert r["picado"] == 1
