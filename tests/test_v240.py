"""V240 (18-dic-2026): SAP trae el mismo lote con otra FP y FV (mala práctica, pero pasa): ya no es «Duplicado»; el lote
entra sumado con sus variantes de fechas, se reserva y se pica todo; al picar (manual o escaneo) se elige la FP/FV del
sticker y cada fecha queda en su registro (la pre-guía sale separada). Datos ficticios."""
import os
from datetime import timedelta

import pytest

from app.models import Alert, PickingRecord, StockLot
from app.services import picking as pk
from app.services import uploads as up
from app.services.core import BusinessError

from .test_v157 import _iniciada


def test_carga_del_mismo_lote_con_dos_fechas(s, U, tmp_path, today):
    from app.demo_data import write_stock
    p = os.path.join(tmp_path, "var.xlsx")
    fv1, fp1 = today + timedelta(days=365), today - timedelta(days=6)
    fv2, fp2 = today + timedelta(days=2), today
    write_stock(p, today, extra_rows=[("PT-905", "LXX22", "ALM-001", 50, fv1, fp1, None),
                                      ("PT-905", "LXX22", "ALM-001", 20, fv2, fp2, None)])
    b = up.create_batch(U("coord.almacen"), "STOCK", p, "var.xlsx")
    assert not any("Duplicado" in " ".join(r.errores or []) for r in b.rows)
    up.confirm(b, U("coord.almacen"))
    s.commit()
    lot = s.query(StockLot).filter_by(lote="LXX22", warehouse_code="ALM-001").one()
    assert lot.cantidad == 70 and len(lot.variantes) == 2
    assert lot.fecha_venc == fv1  # la más lejana: la variante por vencer no bloquea a las demás
    assert {(v["fv"], v["cantidad"]) for v in lot.variantes} == {(fv1.isoformat(), 50), (fv2.isoformat(), 20)}


def test_mismas_fechas_se_suman_con_aviso_y_nada_queda_fuera(s, U, tmp_path, today):
    """V244: «si es mismo lote con misma fecha normal se suma… todo se debe traer de SAP»."""
    from app.demo_data import write_stock
    p = os.path.join(tmp_path, "dup.xlsx")
    fv = today + timedelta(days=200)
    write_stock(p, today, extra_rows=[("PT-905", "LDUP1", "ALM-001", 5, fv, today, None),
                                      ("PT-905", "LDUP1", "ALM-001", 6, fv, today, None),
                                      ("PT-905", "LDUP2", "ALM-001", 3, fv, today, None),
                                      ("PT-905", "LDUP2", "ALM-001", 4, None, None, None)])
    b = up.create_batch(U("coord.almacen"), "STOCK", p, "dup.xlsx")
    assert not any("Duplicado" in " ".join(r.errores or []) for r in b.rows)
    assert sum(1 for r in b.rows if any("Fila repetida" in w for w in (r.advertencias or []))) == 2
    up.confirm(b, U("coord.almacen"))
    s.commit()
    l1 = s.query(StockLot).filter_by(lote="LDUP1", warehouse_code="ALM-001").one()
    assert l1.cantidad == 11 and l1.variantes == []  # misma fecha: una sola, sumada
    l2 = s.query(StockLot).filter_by(lote="LDUP2", warehouse_code="ALM-001").one()
    assert l2.cantidad == 7 and len(l2.variantes) == 2 and l2.fecha_venc == fv  # con y sin fecha: por separado


def _con_variantes(s, lot, today):
    fv1, fv2 = lot.fecha_venc or today + timedelta(days=300), today + timedelta(days=40)
    lot.variantes = [{"fp": (today - timedelta(days=10)).isoformat(), "fv": fv2.isoformat(), "cantidad": 3.0},
                     {"fp": (today - timedelta(days=5)).isoformat(), "fv": fv1.isoformat(), "cantidad": lot.cantidad - 3}]
    s.commit()
    return fv1, fv2


def test_picar_pide_la_fecha_del_sticker_y_la_registra(s, U, new_order, today):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    fv1, fv2 = _con_variantes(s, res.lot, today)
    with pytest.raises(BusinessError, match="fechas distintas en SAP"):
        pk.record(t, U("aux.almacen2"), line.id, 2, res.lot.lote)
    s.rollback()
    pk.record(t, U("aux.almacen2"), line.id, 2, res.lot.lote, fecha_venc=fv2)  # con la FV basta: la FP sale de SAP
    s.commit()  # (cada escaneo es una petición aparte)
    pk.escaneo_sumar(t, U("aux.almacen2"), line.id, res.lot.lote, 3, None, fv1)
    s.commit()
    pk.escaneo_sumar(t, U("aux.almacen2"), line.id, res.lot.lote, 1, None, fv2)
    s.commit()
    recs = s.query(PickingRecord).filter_by(line_id=line.id).all()
    por_fv = {}
    for r in recs:
        por_fv[r.fecha_venc] = por_fv.get(r.fecha_venc, 0) + r.cantidad
    assert por_fv == {fv2: 3, fv1: 3} and line.preparado == 6
    assert all(r.fecha_produccion for r in recs)
    # son fechas de SAP (otra variante del lote): no se pide corregirlas
    assert not s.query(Alert).filter(Alert.type_code.in_(["PICKING_FECHAS_STICKER", "CARGA_INCONGRUENCIA"])).all()


def test_variante_vencida_no_se_pica(s, U, new_order, today):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    vieja = today - timedelta(days=1)
    res.lot.variantes = [{"fp": "", "fv": vieja.isoformat(), "cantidad": 1.0},
                         {"fp": "", "fv": (today + timedelta(days=300)).isoformat(), "cantidad": 5.0}]
    s.commit()
    with pytest.raises(BusinessError, match="vencida"):
        pk.record(t, U("aux.almacen2"), line.id, 1, res.lot.lote, fecha_venc=vieja)


def test_stock_y_lotes_muestran_cada_fecha(app, s, U, new_order, today):
    from .test_v64 import _cliente
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    fv1, fv2 = _con_variantes(s, res.lot, today)
    c = _cliente(app, "lider.almacen")
    html = c.get(f"/almacen/stock?q={res.lot.lote}").get_data(as_text=True)
    assert "2 fechas en SAP" in html and f"FV {fv2:%d/%m/%Y}" in html
    html = c.get(f"/almacen/lotes?q={res.lot.lote}").get_data(as_text=True)
    assert "otra fecha" in html and f"{fv2:%d/%m/%Y}" in html


def test_manual_muestra_las_fechas_para_elegir(app, s, U, new_order, today):
    from .test_v64 import _cliente
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    fv1, fv2 = _con_variantes(s, res.lot, today)
    c = _cliente(app, "aux.almacen2")
    html = c.get(f"/almacen/picking/{t.id}", follow_redirects=True).get_data(as_text=True)
    assert f"FV {fv2:%d/%m/%Y}" in html and 'name="variante"' in html


def test_manual_por_cliente_con_la_fecha_elegida_y_preguia_separada(app, s, U, new_order, today):
    from app.services import guides
    from app.services import picking_cliente as pc
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    fv1, fv2 = _con_variantes(s, res.lot, today)
    ts = [t]
    with pytest.raises(BusinessError, match="elija la FP/FV"):
        pc.registrar(U("aux.almacen2"), ts, line.product_code, res.lot.lote, 2)
    s.rollback()
    pc.registrar(U("aux.almacen2"), ts, line.product_code, res.lot.lote, 2, None, None, fv2)
    s.commit()
    pc.registrar(U("aux.almacen2"), ts, line.product_code, res.lot.lote, 3, None, None, fv1)
    s.commit()
    pg = guides.generate(o, U("lider.almacen"))
    filas = [x for i in pg["items"] for x in i["lotes"] if x["lote"] == res.lot.lote]
    assert len(filas) == 2 and {x["cantidad"] for x in filas} == {2, 3}  # una fila por fecha del sticker
