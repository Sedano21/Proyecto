"""V82 (29-nov-2026): desembalaje de PT para volver a proceso, con los lotes de origen y el lote resultante.
Solo datos ficticios."""
import pytest

from app.services.core import BusinessError

from .test_v64 import _cliente


def _pt_lot(s):
    from app.models import Product, StockLot
    return (s.query(StockLot).join(Product, Product.code == StockLot.product_code)
            .filter(Product.tipo == "PT", StockLot.cantidad > 4, StockLot.estado == "DISPONIBLE").first())


def _destino(s):
    from app.models import Product
    return s.query(Product).filter(Product.tipo == "GR").first()


def test_flujo_completo_con_trazabilidad(s, U):
    from app.models import AuditLog
    from app.services import desembalaje as dsb
    from app.services.stock import free_qty
    lot = _pt_lot(s)
    dest = _destino(s)
    antes, libre = lot.cantidad, free_qty(lot)
    u = dsb.registrar(U("coord.almacen"), "RECHAZO_CLIENTE", [(lot.id, 2)], dest.code, lot.warehouse_code,
                      "rechazo ficticio por empaque")
    s.flush()
    assert u.estado == "REGISTRADO" and u.lineas[0]["lote"] == lot.lote and u.kg_teoricos >= 0
    assert free_qty(lot) == pytest.approx(libre - 2)  # retenido: no se reserva ni se pica
    with pytest.raises(BusinessError, match="no está por ejecutar"):
        dsb.ejecutar(U("jefe.produccion"), u, 1, "DES-X")
    with pytest.raises(BusinessError, match="Calidad"):
        dsb.decidir_calidad(U("coord.almacen"), u, True)
    dsb.decidir_calidad(U("jefe.calidad"), u, True, "apto para reproceso")
    assert u.estado == "APROBADO"
    kg = max(u.kg_teoricos * 0.9, 0.5) if u.kg_teoricos else 0.5
    if u.kg_teoricos == 0:
        u.kg_teoricos = 1.0
    nuevo = dsb.ejecutar(U("jefe.produccion"), u, kg, "des-fict-1", empaque="bolsas desechadas")
    s.flush()
    assert u.estado == "EJECUTADO" and lot.cantidad == pytest.approx(antes - 2)
    assert nuevo.product_code == dest.code and nuevo.lote == "DES-FICT-1" and nuevo.estado == "PENDIENTE_REVISION"
    assert nuevo.origen == f"DESEMBALAJE-{u.id}" and u.lot_resultante_id == nuevo.id and u.ejecucion["merma_kg"] >= 0
    assert free_qty(lot) == pytest.approx(lot.cantidad - (antes - libre))  # la retención terminó
    assert u in dsb.de_lote(lot) and u in dsb.de_lote(nuevo)
    assert s.query(AuditLog).filter(AuditLog.accion.like("DESEMBALAJE_%"), AuditLog.entidad_id == str(u.id)).count() == 3


def test_validaciones_y_anulacion(s, U):
    from app.models import Product
    from app.services import desembalaje as dsb
    from app.services.stock import free_qty
    lot = _pt_lot(s)
    dest = _destino(s)
    pt = s.query(Product).filter(Product.tipo == "PT").first()
    with pytest.raises(BusinessError, match="granel ni materia prima"):
        dsb.registrar(U("coord.almacen"), "DEVOLUCION", [(lot.id, 1)], pt.code, lot.warehouse_code)
    with pytest.raises(BusinessError, match="solo tiene"):
        dsb.registrar(U("coord.almacen"), "DEVOLUCION", [(lot.id, lot.cantidad + 100)], dest.code, lot.warehouse_code)
    with pytest.raises(BusinessError, match="Describa"):
        dsb.registrar(U("coord.almacen"), "OTRO", [(lot.id, 1)], dest.code, lot.warehouse_code)
    with pytest.raises(BusinessError, match="no registra"):
        dsb.registrar(U("vendedor1"), "DEVOLUCION", [(lot.id, 1)], dest.code, lot.warehouse_code)
    libre = free_qty(lot)
    u = dsb.registrar(U("coord.almacen"), "DEVOLUCION", [(lot.id, 1)], dest.code, lot.warehouse_code)
    assert free_qty(lot) == pytest.approx(libre - 1)
    dsb.anular(U("coord.almacen"), u, "se despachó a otro cliente")
    assert u.estado == "RECHAZADO" and free_qty(lot) == pytest.approx(libre)
    u2 = dsb.registrar(U("coord.almacen"), "DEVOLUCION", [(lot.id, 1)], dest.code, lot.warehouse_code)
    with pytest.raises(BusinessError, match="por qué"):
        dsb.decidir_calidad(U("jefe.calidad"), u2, False)
    dsb.decidir_calidad(U("jefe.calidad"), u2, False, "producto contaminado: no vuelve a proceso")
    assert u2.estado == "RECHAZADO"


def test_pantallas(app, s, U):
    from app.services import desembalaje as dsb
    lot = _pt_lot(s)
    dest = _destino(s)
    u = dsb.registrar(U("coord.almacen"), "RECHAZO_CLIENTE", [(lot.id, 1)], dest.code, lot.warehouse_code)
    s.commit()
    c = _cliente(app, "coord.almacen")
    html = c.get("/almacen/desembalajes").get_data(as_text=True)
    assert "Nuevo desembalaje" in html and f"Desembalaje #{u.id}" in html and "Desembalaje de PT" in html
    j = c.get(f"/almacen/desembalajes/lotes?producto={lot.product_code}").get_json()
    assert any(x["id"] == lot.id for x in j["lotes"])
    html = _cliente(app, "jefe.calidad").get(f"/almacen/desembalajes/{u.id}").get_data(as_text=True)
    assert "¿Puede volver a proceso?" in html and lot.lote in html
    rv = c.post("/almacen/desembalajes", data={"motivo": "DEVOLUCION", "d_lot": [str(lot.id)], "d_cant": ["1"],
                                                "producto_destino": dest.code, "warehouse_destino": lot.warehouse_code},
                follow_redirects=True)
    assert "Desembalaje registrado" in rv.get_data(as_text=True)


def test_lotes_sin_cantidad_se_ignoran(s, U):
    from app.services import desembalaje as dsb
    lot = _pt_lot(s)
    u = dsb.registrar(U("coord.almacen"), "DEVOLUCION", [(lot.id, "1"), ("999999", ""), (str(lot.id + 1), "0")],
                      _destino(s).code, lot.warehouse_code)
    assert len(u.lineas) == 1
