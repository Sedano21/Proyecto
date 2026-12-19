"""V253 (18-dic-2026): correcciones de la revisión independiente de lo hecho hoy. Datos ficticios."""
from datetime import date, timedelta

import pytest

from app.models import Reservation, StockLot
from app.services import ov_cambios_sap as ocs
from app.services import picking as pk
from app.services import picking_cliente as pc
from app.services.core import BusinessError

from .test_v157 import _iniciada


def test_lote_de_sap_y_su_otra_parte_no_se_cuentan_dos_veces(s, U, new_order, today):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    lot = res.lot
    aux = U("aux.almacen2")
    fp, fv = today - timedelta(days=3), today + timedelta(days=400)
    pc.anotar_sticker(aux, [t], line.product_code, lot.lote, fp, fv, 4)  # otra parte con otras fechas
    s.commit()
    for _ in range(6):
        pk.escaneo_sumar(t, aux, line.id, lot.lote, 1)
        s.commit()
    assert line.preparado == 10
    with pytest.raises(BusinessError):
        pk.escaneo_sumar(t, aux, line.id, lot.lote, 1)  # ya completó: no sigue tomando del lote de SAP
    s.rollback()
    activas = [r for r in s.query(Reservation).filter_by(ov_line_id=line.id, estado="ACTIVA")]
    assert sum(r.cantidad for r in activas) == pytest.approx(10)  # 6 de SAP + 4 de la otra parte, no 14
    sap = next(r for r in activas if r.lot_id == lot.id)
    assert sap.cantidad == pytest.approx(6) and pk._picado_en(line, lot) == pytest.approx(6)
    filas = pc.consolidado([t])
    assert len([f for f in filas if f["lote"] == lot.lote]) == 2  # una fila por cada parte


def test_parpadea_solo_lo_que_se_borro(s, U, new_order):
    from app.views.almacen import _repicar
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pk.record(t, U("aux.almacen2"), line.id, 6, res.lot.lote)
    o.preguia = {"estado": "POR_VALIDAR", "items": []}  # con pre-guía no se borra
    s.commit()
    ocs.aplicar(o, None, [{"product_code": "PT-905", "cantidad": 8, "precio_unitario": 999.0}], origen="prueba")
    s.commit()
    assert _repicar(ocs.pendientes([o])) == []  # no se le dice «vuelva a picar desde 0»


def test_despacho_con_una_ov_validada_y_otra_por_picar(app, s, U, new_order):
    from app.services import picking_informe as pi
    from app.views.almacen import _tablero_picking
    from .test_v164 import _dos_ov
    o1, o2, ts = _dos_ov(s, U, new_order)
    ts[0].estado, ts[0].validacion_final = "LISTO", {"estado": "VALIDADO"}
    ts[1].estado, ts[1].validacion_final = "PROGRAMADO", {}
    s.commit()
    assert pi.estado_de(ts) == "POR_PICAR"  # no dice «Completo · validado» si falta una OV
    with app.test_request_context():
        g = _tablero_picking(ts)[0]
    assert g["estado"] == "POR_PICAR" and g["por_picar"] == 1


def test_variante_sin_fechas_se_puede_picar(app, s, U, new_order, today):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    res.lot.variantes = [{"fp": "", "fv": "", "cantidad": 3.0},
                         {"fp": res.lot.fecha_fab.isoformat(), "fv": res.lot.fecha_venc.isoformat(), "cantidad": 7.0}]
    s.commit()
    with app.test_request_context(method="POST", data={"variante": "|"}):
        from app.views.almacen import _fechas_sticker
        from flask import request
        fp, fv = _fechas_sticker(request.form)
        pk.record(t, U("aux.almacen2"), line.id, 2, res.lot.lote, fp, fv)
    s.commit()
    assert line.preparado == 2


def test_borrar_picado_descuenta_lo_anotado_del_sticker(s, U, new_order, today):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    aux = U("aux.almacen2")
    fp, fv = today - timedelta(days=3), today + timedelta(days=400)
    pc.anotar_sticker(aux, [t], line.product_code, "LSTK253", fp, fv, 4)
    s.commit()
    anotado = s.query(StockLot).filter_by(lote="LSTK253").one()
    assert anotado.cantidad == 4
    ocs.aplicar(o, None, [{"product_code": "PT-905", "cantidad": 8, "precio_unitario": 999.0}], origen="prueba")
    s.commit()
    assert line.preparado == 0 and anotado.cantidad == 0  # no queda «por liquidar» lo que se borró
    pc.anotar_sticker(aux, [t], line.product_code, "LSTK253", fp, fv, 4)
    s.commit()
    assert anotado.cantidad == 4  # no 8


def test_si_falla_el_cambio_de_sap_no_se_borra_lo_picado(s, U, new_order, monkeypatch):
    from app.services import orders
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    pk.record(t, U("aux.almacen2"), line.id, 6, res.lot.lote)
    s.commit()

    def falla(*a, **k):
        raise BusinessError("falla de prueba")
    monkeypatch.setattr(orders, "_apply_changes", falla)
    with pytest.raises(BusinessError):
        ocs.aplicar(o, None, [{"product_code": "PT-905", "cantidad": 8, "precio_unitario": 999.0}], origen="prueba")
    assert line.preparado == 6 and s.query(__import__("app.models", fromlist=["x"]).PickingRecord).filter_by(
        line_id=line.id).count() == 1
