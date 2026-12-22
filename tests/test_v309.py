"""V309: las liquidaciones e ingresos de SAP van restando de lo anotado del sticker (queda el saldo), sin contar dos
veces lo que ya salió con guía registrada en SAP. Datos ficticios."""
from datetime import timedelta
from types import SimpleNamespace

from app.models import Reservation, StockLot
from app.services import lote_por_liquidar as lpl

from .test_v157 import _iniciada


def test_va_restando_y_queda_el_saldo(s, U, new_order, today):
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    aux = U("aux.almacen2")
    fp, fv = today - timedelta(days=2), today + timedelta(days=300)
    p = lpl.anotar(t, aux, line, "STK309", fp, fv, 10)
    s.commit()
    assert p.estado == "POR_LIQUIDAR" and lpl.bloquea_guia(o)
    real = StockLot(product_code=p.product_code, warehouse_code=p.warehouse_code, lote="STK309", cantidad=4,
                    estado="DISPONIBLE", fecha_fab=fp, fecha_venc=fv)
    s.add(real); s.commit()
    # SAP liquidó solo 4: se descuentan 4 y quedan 6 por liquidar (la guía sigue esperando)
    lpl.al_cargar_stock(SimpleNamespace(id=1), U("coord.almacen"), [t.warehouse_code])
    s.commit()
    s.refresh(p)
    assert abs(p.cantidad - 6) < 1e-9 and p.estado == "POR_LIQUIDAR"
    assert sum(r.cantidad for r in real.reservations if r.estado == "ACTIVA") == 4
    assert lpl.bloquea_guia(o)
    # otra carga igual (SAP sigue con 4, ya tomados): no descuenta de nuevo
    lpl.al_cargar_stock(SimpleNamespace(id=2), U("coord.almacen"), [t.warehouse_code])
    s.commit()
    s.refresh(p)
    assert abs(p.cantidad - 6) < 1e-9
    # SAP ya tiene los 10: se une el saldo y se libera la guía
    real.cantidad = 10
    s.commit()
    lpl.al_cargar_stock(SimpleNamespace(id=3), U("coord.almacen"), [t.warehouse_code])
    s.commit()
    s.expire_all()
    assert not s.query(StockLot).filter_by(lote="STK309", estado="POR_LIQUIDAR").all()
    assert sum(r.cantidad for r in real.reservations if r.estado == "ACTIVA") == 10
    assert not lpl.bloquea_guia(o)


def test_lo_guiado_en_sap_no_se_cuenta_dos_veces(s, U, new_order, today):
    """«La guía también resta del stock»: lo despachado con guía ya registrada en SAP no ocupa el lote que trae SAP."""
    o, t, line, res = _iniciada(s, U, new_order, q=10)
    o2 = new_order([("PT-905", 3)])
    real = res.lot
    r = Reservation(ov_line_id=o2.lines[0].id, lot_id=real.id, cantidad=3, estado="CONSUMIDA")
    s.add(r); s.flush()
    s.refresh(real)
    base = lpl._ocupado(real)
    o2.preguia = {"sap": {"docnum": "70001"}}  # su guía ya está en SAP: SAP ya la descontó
    s.flush()
    assert abs(lpl._ocupado(real) - (base - 3)) < 1e-9


def test_alertas_de_mas_de_15_dias_se_ocultan_salvo_programadas(app, s, U):
    from datetime import datetime
    from app.models import Alert
    from app.services import alerts
    from app.services.core import set_param
    viejo = datetime.now() - timedelta(days=20)
    a1 = Alert(type_code="LOTE_POR_LIQUIDAR", titulo="Vieja ficticia", mensaje="x", prioridad="MEDIA", area="Almacén",
               roles=["SISTEMAS"], estado="PENDIENTE", creado_ts=viejo)
    a2 = Alert(type_code="PICKING_PROGRAMADO", titulo="Programada ficticia", mensaje="x", prioridad="MEDIA",
               area="Almacén", roles=["SISTEMAS"], estado="PENDIENTE", creado_ts=viejo)
    a3 = Alert(type_code="LOTE_POR_LIQUIDAR", titulo="Nueva ficticia", mensaje="x", prioridad="MEDIA", area="Almacén",
               roles=["SISTEMAS"], estado="PENDIENTE")
    s.add_all([a1, a2, a3]); s.commit()
    # V309: por defecto los lotes por liquidar se ven siempre («Lotes siempre visibles»)
    assert a1.id in {a.id for a in alerts.visible_alerts(U("sistemas"), solo_abiertas=True)}
    set_param("alertas_tipos_siempre_visibles", [], U("sistemas"))
    s.commit()
    ids = {a.id for a in alerts.visible_alerts(U("sistemas"), solo_abiertas=True)}
    assert a1.id not in ids and a2.id in ids and a3.id in ids
    assert a1.id in {a.id for a in alerts.visible_alerts(U("sistemas"), solo_abiertas=True, ventana=False)}
    set_param("alertas_tipos_siempre_visibles", ["LOTE_POR_LIQUIDAR"], U("sistemas"))
    s.commit()
    assert a1.id in {a.id for a in alerts.visible_alerts(U("sistemas"), solo_abiertas=True)}
    from .test_web import login
    c = app.test_client(); login(c, "sistemas")
    assert c.get(f"/alertas?desde={(viejo.date() - timedelta(days=1)).isoformat()}").status_code == 200
