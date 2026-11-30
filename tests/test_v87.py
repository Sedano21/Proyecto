"""V87 (01-dic-2026): preprogramaciones (facturas de reserva) en preparación y picking; importaciones desde el
reporte RE001 (BD-IMPO). Solo datos ficticios."""
from datetime import date, timedelta

import pytest

from app.services.core import BusinessError

from .test_v64 import _cliente


def test_factura_de_reserva_aprobada_pasa_a_preparacion_y_picking(app, s, U, cust):
    from app.models import SapReserveInvoiceLine, SalesOrder
    from app.services import facturas_reserva as fr
    c = cust("20000000001")
    c.codigo_sap = "C20000000001"
    s.add(SapReserveInvoiceLine(clave="9001:0", numero="F001-900", docnum="900", fecha=date.today(),
                                fecha_entrega=date.today() + timedelta(days=2), cliente=c.nombre, codigo_cliente="C20000000001",
                                ov_numero="1999001", product_code="PT-901", descripcion="DEMO", cantidad=5, pendiente=5,
                                vigente=True, aprobacion={"estado": "APROBADA"}))
    s.commit()
    assert "F001-900" in fr.por_preparar()
    html = _cliente(app, "lider.almacen").get("/ov/preparacion").get_data(as_text=True)
    assert "facturas de reserva por entregar" in html and "F001-900" in html
    with pytest.raises(BusinessError):
        fr.crear_ov_entrega(U("vendedor1"), "F001-900")
    o = fr.crear_ov_entrega(U("lider.almacen"), "F001-900")
    s.commit()
    assert o.numero == "FR-F001-900" and o.origen == "RESERVA_SAP" and o.lines[0].cantidad == 5
    assert "F001-900" not in fr.por_preparar()
    with pytest.raises(BusinessError):
        fr.crear_ov_entrega(U("lider.almacen"), "F001-900")
    from app.services.orders import preparation_queue, ready_for_preparation
    assert ready_for_preparation(o) and o in preparation_queue()
    assert s.query(SalesOrder).filter_by(numero="FR-F001-900").count() == 1


def test_ov_lista_sin_picking_se_programa(app, s, U, new_order):
    from app.models import PickingTask
    from app.services import picking as pk
    from app.services.orders import ready_for_preparation
    o = new_order([("PT-901", 2)])
    for t in pk.tasks_of(o):
        s.delete(t)
    s.commit()
    c = _cliente(app, "lider.almacen")
    html = c.get("/almacen/picking").get_data(as_text=True)
    assert ready_for_preparation(o)
    if True:
        assert "OV listas sin picking programado" in html and o.numero in html
        tok = __import__("re").search(r'name="_csrf" value="([^"]+)"', html).group(1)
        c.post("/almacen/picking/preprogramar", data={"oid": o.id, "_csrf": tok})
        s.expire_all()
        assert s.query(PickingTask).filter_by(order_id=o.id).count() >= 1


# ------------------------------------------------------------------ importaciones RE001
def _excel_re001(path):
    """Excel ficticio con el formato del reporte RE001 (BD-IMPO, BD-RETIROS, PRIORIDADES DE PAGO, MULTAS SENASA)."""
    from datetime import datetime
    from openpyxl import Workbook
    from app.services import importaciones_bd as ib
    wb = Workbook()
    ws = wb.active
    ws.title = "BD-IMPO"
    ws.append([h for _, h, _ in ib.COLUMNAS])
    hoy = datetime.now()
    def fila(contrato, item, bl, llegada, status, precio, tn, pfi, adelanto=0):
        d = {"orden_agentes": "OA-1", "agencia_aduanas": "AGENCIA DEMO", "deposito_temporal": "DEPOSITO DEMO",
             "contrato": contrato, "registrado_sistema": "NO", "liquidacion_contabilidad": "PENDIENTE DE RECIBIR",
             "pfi_emision": pfi, "proveedor": "PROVEEDOR DEMO", "condiciones": "PREPAGADO", "sku": "GR-901", "item": item,
             "calidad": "CALIDAD #1", "pais_origen": "CANADÁ", "peso": 50, "toneladas": tn, "bl": bl, "puerto": "APM",
             "nave": "NAVE DEMO 01", "contenedores": 2, "fecha_llegada": llegada, "dias_libres": 13,
             "status_senasa": "PENDIENTE", "status": status, "precio_tm": precio, "adelanto": adelanto, "descuento": 0}
        return [d.get(k) for k, _, _ in ib.COLUMNAS]
    ws.append(fila("CT-001", "LENTEJA DEMO", "BL-1", hoy + timedelta(days=5), "PENDIENTE", 800, 50, hoy - timedelta(days=80), 4000))
    ws.append(fila("CT-002", "FRIJOL DEMO", "BL-2", hoy - timedelta(days=20), "RETIRADO", 1000, 25, hoy - timedelta(days=10)))
    r = wb.create_sheet("BD-RETIROS")
    r.append(["DETALLE DE RETIROS"])
    r.append(["CONTRATO", "PROVEEDOR", "ITEM", "CONTENEDORES", "FECHA DE RETIRO", "ALMACÉN 1524", "ALMACÉN 1560",
              "ALMACENERA TRUJILLO-ATSAC 1", "VENTA DIRECTA", "ALMACÉN ISABELITA", "CLIENTE", "COMENTARIOS"])
    r.append(["CT-002", "PROVEEDOR DEMO", "FRIJOL DEMO", 2, hoy - timedelta(days=8), 1, None, None, 1, None, "CLIENTE DEMO", ""])
    p = wb.create_sheet("PRIORIDADES DE PAGO")
    p.append(["CONTRATO", "PROVEEDOR", "ITEM", "CONTENEDORES", "ETA CALLAO", "DÍAS", "DÍA DE FINALIZACIÓN", "VALOR", "SEMANA 23", "STATUS"])
    p.append(["CT-002", "PROVEEDOR DEMO", "FRIJOL DEMO", 2, None, 13, None, 25000, "PAGADO", ""])
    m = wb.create_sheet("MULTAS SENASA")
    m.append(["EXPEDIENTE", "CONTRATO", "PROVEEDOR", "ITEM", "MOTIVO", "AÑO", "STATUS"])
    m.append(["EXP-1", "CT-001", "PROVEEDOR DEMO", "LENTEJA DEMO", "Solicitud de roleo", "2026", "Pendiente de pago"])
    wb.save(path)


def test_base_de_importaciones_desde_el_re001(app, s, U, tmp_path):
    from app.models import ImportFollowup
    from app.services import importaciones_bd as ib
    p = tmp_path / "re001.xlsx"
    _excel_re001(p)
    with pytest.raises(BusinessError):
        ib.importar(U("vendedor1"), str(p))
    u = s.query(__import__("app.models", fromlist=["User"]).User).filter_by(role_code="IMPORTACIONES").first()
    r = ib.importar(u, str(p), "re001.xlsx")
    s.commit()
    assert r["filas"] == 2 and r["nuevos"] == 2 and r["retiros"] == 1 and r["multas"] == 1 and r["multas_sin_contrato"] == 0
    f1 = s.query(ImportFollowup).filter_by(contrato="CT-001").one()
    d = f1.bd
    assert d["valor_total"] == 40000 and d["costo_invoice_kg"] == 0.8 and round(d["costo_aprox_cp"], 2) == 0.86
    assert d["pago_final"] == 36000 and d["bultos"] == 1000 and f1.estado == "EN_TRANSITO" and f1.kg == 50000
    assert any(i["tipo"] == "MULTA SENASA" for i in f1.incidencias)
    f2 = s.query(ImportFollowup).filter_by(contrato="CT-002").one()
    assert f2.estado == "RETIRADO" and f2.bd["status_pago"] == "PAGADO" and f2.bd["retiros"][0]["destinos"]["ALMACÉN 1524"] == 1
    assert ib.importar(u, str(p))["actualizados"] == 2  # volver a cargar actualiza, no duplica
    s.commit()
    assert s.query(ImportFollowup).filter(ImportFollowup.clave_bd != "").count() == 2
    res = ib.resumen()
    assert res["por_retirar"] == 1 and res["pfi_por_vencer"] == 1 and res["pendiente_pago_usd"] == 36000
    assert [x["f"].contrato for x in ib.prioridades_pago()] == ["CT-001"]
    assert ib.retiros()["total"]["ALMACÉN 1524"] == 1
    assert ib.check_alerts() == 1
    c = _cliente(app, u.username)
    for tab in ("resumen", "base", "llegadas", "pagos", "pfi", "retiros", "contabilidad"):
        html = c.get(f"/gestion/importaciones/base?tab={tab}").get_data(as_text=True)
        assert c.get(f"/gestion/importaciones/base?tab={tab}").status_code == 200, tab
    assert "CT-001" in c.get("/gestion/importaciones/base?tab=base").get_data(as_text=True)
    x = c.get("/gestion/importaciones/base?salida=xlsx").data
    from openpyxl import load_workbook
    import io
    ws = load_workbook(io.BytesIO(x)).active
    assert ws.cell(1, 1).value == "ORDEN AGENTES" and ws.max_row == 3
    assert "CT-001" in c.get("/gestion/importaciones").get_data(as_text=True)  # también en el seguimiento
