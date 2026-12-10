"""V156: los lotes nuevos que trae una carga SAP entran Disponibles; Calidad libera solo tras la fumigación."""
from datetime import timedelta

from sqlalchemy import delete

from app import catalogs as C
from app.models import AuditLog, Param
from app.seed import _apply_param_changes
from app.services.core import param


def test_parametro_por_defecto_disponible(app, s):
    fila = next(p for p in C.PARAMS if p[0] == "estado_lote_nuevo_carga")
    assert fila[1] == "DISPONIBLE" and "fumigación" in fila[4]
    assert param("estado_lote_nuevo_carga") == "DISPONIBLE"


def test_base_existente_con_valor_anterior_se_corrige_una_vez(app, s):
    p = s.get(Param, "estado_lote_nuevo_carga")
    p.valor = {"v": "PENDIENTE_REVISION"}
    s.execute(delete(AuditLog).where(AuditLog.accion == "PARAMETRO_CAMBIO_CATALOGO",
                                     AuditLog.entidad_id.like("estado_lote_nuevo_carga:%")))
    s.commit()
    _apply_param_changes()
    s.commit()
    assert s.get(Param, "estado_lote_nuevo_carga").valor["v"] == "DISPONIBLE"
    # no se vuelve a aplicar si alguien lo configura distinto después
    s.get(Param, "estado_lote_nuevo_carga").valor = {"v": "PENDIENTE_REVISION"}
    s.commit()
    _apply_param_changes()
    s.commit()
    assert s.get(Param, "estado_lote_nuevo_carga").valor["v"] == "PENDIENTE_REVISION"


def test_carga_sap_no_pierde_lotes_en_fumigacion_ni_en_otros_procesos(s, U, tmp_path, today):
    import os
    from app.demo_data import write_stock
    from app.models import StockLot
    from app.services import uploads as up
    disp = s.query(StockLot).filter_by(product_code="PT-901", lote="L901A", warehouse_code="ALM-001",
                                       estado="DISPONIBLE").one()
    disp.cantidad -= 60
    s.add_all([StockLot(product_code="PT-901", lote="L901A", warehouse_code="ALM-001", cantidad=40,
                        estado="EN_FUMIGACION", fecha_venc=disp.fecha_venc),
               StockLot(product_code="PT-901", lote="L901A", warehouse_code="ALM-001", cantidad=20,
                        estado="PENDIENTE_REVISION", estado_anterior="EN_FUMIGACION", fecha_venc=disp.fecha_venc)])
    s.commit()
    p = os.path.join(tmp_path, "s2.xlsx")
    write_stock(p, today, extra_rows=[("PT-905", "L905N", "ALM-001", 50, today + timedelta(days=300), None, None)])
    b = up.create_batch(U("coord.almacen"), "STOCK", p, "s2.xlsx")
    up.confirm(b, U("coord.almacen"))
    s.commit()
    segs = {l.estado: l.cantidad for l in s.query(StockLot).filter_by(product_code="PT-901", lote="L901A",
                                                                       warehouse_code="ALM-001")}
    assert segs == {"DISPONIBLE": 240, "EN_FUMIGACION": 40, "PENDIENTE_REVISION": 20}
    assert s.query(StockLot).filter_by(lote="L905N").one().estado == "DISPONIBLE"
