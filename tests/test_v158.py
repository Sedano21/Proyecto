"""V158 (11-dic-2026, autorizado): se liberan una sola vez los lotes que quedaron «Pendiente de revisión» solo por venir de
una carga de SAP; los que están en algún proceso del módulo (fumigación, solicitud a Calidad, etc.) no se tocan. La
carga de SAP no borra la información de fumigación. Datos ficticios."""
import os
from datetime import date, timedelta

from sqlalchemy import delete

from app.models import Alert, AuditLog, StockLot
from app.services import liberar_lotes_sap as lib


def _pend(s, lote, q=50, **kw):
    l = StockLot(product_code=kw.pop("product_code", "PT-905"), lote=lote, warehouse_code=kw.pop("warehouse_code", "ALM-001"),
                 cantidad=q, estado="PENDIENTE_REVISION", origen=kw.pop("origen", "CARGA_SAP"), verificado=True,
                 fecha_venc=date.today() + timedelta(days=400), fecha_fab=date.today() - timedelta(days=10), **kw)
    s.add(l)
    return l


def _reiniciar(s):
    s.execute(delete(AuditLog).where(AuditLog.accion == lib.MARCA))
    s.commit()


def test_libera_solo_los_que_no_estan_en_un_proceso_y_reevalua_las_ov(s, new_order):
    o = new_order([("PT-905", 3000)])
    assert o.estado_stock != "COMPLETA"
    libre = _pend(s, "SAP158A", 5000)
    fumigado = _pend(s, "SAP158B", estado_anterior="EN_FUMIGACION", motivo_estado="Fin de fumigación")
    programado = _pend(s, "SAP158C", fumigacion_programada=date.today() + timedelta(days=3))
    solicitado = _pend(s, "SAP158D", liberacion_solicitada={"user": "Demo", "ts": "2026-12-10"})
    produccion = _pend(s, "SAP158E", origen="PRODUCCION")
    _reiniciar(s)
    assert lib.aplicar_una_vez() == 1
    s.commit()
    assert libre.estado == "DISPONIBLE" and libre.estado_anterior == "PENDIENTE_REVISION"
    for l in (fumigado, programado, solicitado, produccion):
        assert l.estado == "PENDIENTE_REVISION"
    assert o.estado_stock == "COMPLETA"  # la OV con faltante se reevaluó con el lote liberado
    reg = s.query(AuditLog).filter_by(accion=lib.MARCA).one()
    omit = {x["lote"]: x["motivo"] for x in reg.detalle["omitidos"]}
    assert "fumigación" in omit["SAP158C"] and "Calidad" in omit["SAP158D"] and "SAP158E" not in omit
    assert s.query(Alert).filter_by(type_code="LOTES_SAP_LIBERADOS").count() == 1
    assert lib.aplicar_una_vez() == 0  # una sola vez


def test_si_ya_hay_parte_disponible_del_lote_se_suma(s):
    disp = s.query(StockLot).filter_by(product_code="PT-905", lote="L905A", warehouse_code="ALM-001",
                                       estado="DISPONIBLE").one()
    antes = disp.cantidad
    pend = _pend(s, "L905A", 30)
    _reiniciar(s)
    lib.aplicar_una_vez()
    s.commit()
    assert disp.cantidad == antes + 30 and pend.cantidad == 0


def test_la_carga_de_sap_no_borra_la_informacion_de_fumigacion(s, U, tmp_path, today):
    from app.demo_data import write_stock
    from app.services import uploads as up
    disp = s.query(StockLot).filter_by(product_code="PT-901", lote="L901A", warehouse_code="ALM-001",
                                       estado="DISPONIBLE").one()
    disp.cantidad -= 40
    disp.fumigacion_programada = today + timedelta(days=5)
    fum = StockLot(product_code="PT-901", lote="L901A", warehouse_code="ALM-001", cantidad=40, estado="EN_FUMIGACION",
                   fecha_venc=disp.fecha_venc, fumigacion={"inicio": "2026-12-09T08:00", "zona": "Cámara demo",
                                                           "liberacion": "2026-12-12T08:00"})
    s.add(fum)
    s.commit()
    p = os.path.join(tmp_path, "s3.xlsx")
    write_stock(p, today)
    b = up.create_batch(U("coord.almacen"), "STOCK", p, "s3.xlsx")
    up.confirm(b, U("coord.almacen"))
    s.commit()
    assert fum.estado == "EN_FUMIGACION" and fum.cantidad == 40
    assert fum.fumigacion["liberacion"] == "2026-12-12T08:00" and fum.fumigacion["zona"] == "Cámara demo"
    assert disp.fumigacion_programada == today + timedelta(days=5) and disp.cantidad == 260
