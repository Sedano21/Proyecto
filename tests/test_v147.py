"""V147 (07-dic-2026): cuando Calidad bloquea un lote, avisa a todas las áreas de Operaciones, Almacén, Distribución
y Producción. Datos ficticios."""
from app.models import Alert, StockLot


def _lote(s, lote="LV147", estado="DISPONIBLE"):
    lot = StockLot(product_code="PT-905", lote=lote, warehouse_code="ALM-001", cantidad=100, estado=estado)
    s.add(lot)
    s.flush()
    return lot


def _avisos(s, lot):
    return s.query(Alert).filter_by(type_code="LOTE_BLOQUEADO_CALIDAD", entidad_id=str(lot.id)).all()


def test_calidad_bloquea_y_avisa_a_toda_operaciones(app, s, U):
    from app.seed import sync_catalogs
    from app.services.stock import change_lot_state
    sync_catalogs()
    lot = _lote(s)
    change_lot_state(lot, "OBSERVADO", U("jefe.calidad"), "plaga detectada")
    s.flush()
    a = _avisos(s, lot)
    assert len(a) == 1 and "observado" in a[0].mensaje and "plaga detectada" in a[0].mensaje
    for rol in ("JEFE_OPERACIONES", "COORD_ALMACEN", "COORD_DISTRIBUCION", "JEFE_PRODUCCION", "JEFE_LOGISTICA"):
        assert rol in a[0].roles, rol


def test_lo_que_cambia_almacen_no_dispara_este_aviso(app, s, U):
    from app.services.stock import change_lot_state
    lot = _lote(s, "LV147B")
    change_lot_state(lot, "DANADO", U("coord.almacen"), "sacos rotos")
    s.flush()
    assert not _avisos(s, lot)


def test_restriccion_por_cliente_tambien_avisa(app, s, U, cust):
    from app.seed import sync_catalogs
    from app.services.lotes_v70 import restringir_clientes
    sync_catalogs()
    lot = _lote(s, "LV147C")
    c = cust()
    restringir_clientes(U("jefe.calidad"), lot, "EXCEPTO", [c.id], "reclamo del cliente")
    s.flush()
    a = _avisos(s, lot)
    assert len(a) == 1 and "quedó bloqueado para" in a[0].mensaje
