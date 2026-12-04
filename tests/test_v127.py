"""V127 (04-dic-2026): «si un producto ha sido fumigado en GR o MP y pasado 15 días no ha sido procesado debe llegarle
la alerta a Calidad y Almacén para la revisión correspondiente o disposición». Solo datos ficticios."""
from datetime import date, timedelta


def test_gr_fumigado_sin_procesar_a_los_15_dias(app, s, U):
    from app.models import Alert, AlertType, StockLot
    from app.seed import sync_catalogs
    from app.services import fumigados
    sync_catalogs()
    hoy = date.today()
    def lote(cod, nombre, dias):
        l = StockLot(product_code="GR-901", lote=nombre, warehouse_code="ALM-001", cantidad=300, estado="DISPONIBLE",
                     fumigacion={"inicio": (hoy - timedelta(days=dias + 3)).isoformat(), "fin": (hoy - timedelta(days=dias)).isoformat()})
        s.add(l)
        return l
    a15, a10 = lote("GR-901", "GRF15", 15), lote("GR-901", "GRF10", 10)
    s.flush()
    fumigados.revisar(hoy)
    s.flush()
    al = [a for a in s.query(Alert).filter_by(type_code="FUMIGADO_ESTANCADO") if a.entidad_id == str(a15.id)]
    assert len(al) == 1 and "sin procesar" in al[0].titulo and "disposición" in al[0].mensaje
    assert {"JEFE_CALIDAD", "COORD_ALMACEN", "SUPERV_ALMACEN", "LIDER_ALMACEN"} <= set(al[0].roles)
    assert not [a for a in s.query(Alert).filter_by(type_code="FUMIGADO_ESTANCADO") if a.entidad_id == str(a10.id)]
    fumigados.revisar(hoy)  # una sola vez por nivel
    s.flush()
    assert len([a for a in s.query(Alert).filter_by(type_code="FUMIGADO_ESTANCADO") if a.entidad_id == str(a15.id)]) == 1
