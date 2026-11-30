"""V81 (29-nov-2026): control de costos de importación, precios de mercado de compras nacionales (visitas y reporte
semanal), conteo físico didáctico y ajuste de inventario con trazabilidad, ubicaciones del lote para todo Almacén,
Logística y Operaciones, visibles en el picking. Solo datos ficticios."""
import io
from datetime import date, timedelta

import pytest

from app.services.core import BusinessError

from .test_v64 import _cliente


# ------------------------------------------------------------------ 1. costos de importación
def _prod(s, tipo="GR"):
    from app.models import Product
    return s.query(Product).filter(Product.tipo == tipo).first() or s.query(Product).first()


def test_costo_importacion_calcula_como_el_excel(s, U):
    from app.services import abastecimiento_v81 as av
    p = _prod(s)
    x = av.guardar_costo(U("asist.importaciones"), {"product_code": p.code, "proveedor": "Proveedor Ficticio",
                                                    "estado": "COTIZACIÓN", "fecha_cotizacion": "2026-09-01",
                                                    "cantidad": 100, "costo_tm": 700, "tc": 3.45})
    k = av.calculo(x)
    assert x.descripcion == p.descripcion and x.proveedor == "PROVEEDOR FICTICIO"
    assert k["total"] == 70000 and k["ft_kg"] == pytest.approx(0.7) and k["planta_usd_kg"] == pytest.approx(0.742)
    assert k["planta_pen_kg"] == pytest.approx(0.742 * 3.45)
    with pytest.raises(BusinessError, match="fecha de cierre"):
        av.guardar_costo(U("importaciones"), {"product_code": p.code, "proveedor": "X", "estado": "CONTRATO CERRADO"}, x)
    av.guardar_costo(U("importaciones"), {"product_code": p.code, "proveedor": "Proveedor Ficticio",
                                          "estado": "CONTRATO_CERRADO", "fecha_cotizacion": "2026-09-01",
                                          "fecha_cierre": "2026-09-15", "cantidad": 100, "costo_tm": 690, "tc": 3.45}, x)
    assert x.estado == "CONTRATO_CERRADO" and any(h["campo"] == "costo_tm" and h["de"] == 700 for h in x.historial)
    with pytest.raises(BusinessError, match="orden"):
        av.guardar_costo(U("importaciones"), {"product_code": p.code, "proveedor": "X", "estado": "INGRESADO EN SAP",
                                              "fecha_cierre": "2026-09-15", "fecha_sap": "2026-09-01"}, x)
    with pytest.raises(BusinessError, match="Importaciones"):
        av.guardar_costo(U("vendedor1"), {"product_code": p.code, "proveedor": "X"})


def test_costos_importar_y_exportar_excel(s, U, tmp_path):
    from openpyxl import Workbook, load_workbook
    from app.services import abastecimiento_v81 as av
    p = _prod(s)
    wb = Workbook()
    ws = wb.active
    ws.append([None, "IMPORTACIONES - COSTOS"])
    ws.append([None, "FECHA DE COTIZACIÓN", "FECHA DE CIERRE DE CONTRATO", "FECHA DE REGISTRO EN SAP", "SKU", "DESCRIPCIÓN",
               "TIPO", "FAMILIA", "SUB FAMILIA", "PROVEEDOR", "ESTADO", "CANTIDAD (TM)", "COSTO (TM)", "TOTAL",
               "COSTO $     FT (KG)", "COSTO $ PUESTO EN PLANTA (KG)", "TC"])
    ws.append([None, date(2026, 9, 1), date(2026, 9, 15), date(2026, 10, 1), p.code, "DESC FICTICIA", "GRANEL", "FAM",
               "SUB", "PROV FICTICIO", "INGRESADO EN SAP", 50, 650, None, None, None, 3.4])
    ws.append([None, None, None, None, "NO-EXISTE", "", "", "", "", "PROV", "COTIZACIÓN", 1, 1])
    path = tmp_path / "control.xlsx"
    wb.save(path)
    r = av.importar_costos(U("importaciones"), str(path), "control.xlsx")
    assert r["creados"] == 1 and "NO-EXISTE" in r["errores"][0]
    x = av.costos(estado="INGRESADO_SAP")[0]
    assert x.fecha_sap == date(2026, 10, 1) and x.tc == 3.4
    out = load_workbook(io.BytesIO(av.exportar_costos([x]))).active
    fila = [c.value for c in out[3]]
    assert fila[3] == p.code and fila[9] == "INGRESADO EN SAP" and fila[13] == 50 * 650  # V83: columna CANTIDAD (KG) agregada


def test_pantalla_costos_importacion(app, s, U):
    c = _cliente(app, "asist.importaciones")
    html = c.get("/abastecimiento/importaciones/costos").get_data(as_text=True)
    assert "Control de costos de importación" in html and "Nuevo registro" in html
    assert c.get("/abastecimiento/importaciones/costos?excel=1").data[:2] == b"PK"
    assert _cliente(app, "vendedor1").get("/abastecimiento/importaciones/costos").status_code == 403


# ------------------------------------------------------------------ 2. precios de mercado
def test_visitas_y_reporte_semanal(s, U):
    from app.services import abastecimiento_v81 as av
    p = _prod(s)
    hoy = date.today()
    lun = av.lunes(hoy)
    d1 = lun if lun <= hoy else hoy
    av.registrar_visita(U("compras"), d1, "Mercado ficticio A", [(p.code, "5.00", "", "")])
    v2 = av.registrar_visita(U("compras"), hoy, "Mercado ficticio B", [(p.code, "6.00", "PROV", "nota")])
    av.registrar_visita(U("compras"), lun - timedelta(days=7), "Mercado ficticio A", [(p.code, "4.00", "", "")])
    s.commit()
    rep = av.reporte_precios(lun - timedelta(days=14), hoy)
    f = next(x for x in rep["filas"] if x["code"] == p.code)
    c = f["celdas"][rep["semanas"].index(lun)]
    assert c["n"] == 2 and c["precio"] == pytest.approx(5.5) and c["var"] == pytest.approx(37.5)  # promedio vs 4.00
    assert v2.items[0].proveedor == "PROV"
    with pytest.raises(BusinessError, match="lugar"):
        av.registrar_visita(U("compras"), hoy, "", [(p.code, "5", "", "")])
    with pytest.raises(BusinessError, match="dos veces"):
        av.registrar_visita(U("compras"), hoy, "X", [(p.code, "5", "", ""), (p.code, "6", "", "")])
    with pytest.raises(BusinessError, match="futura"):
        av.registrar_visita(U("compras"), hoy + timedelta(days=1), "X", [(p.code, "5", "", "")])
    with pytest.raises(BusinessError, match="Compras"):
        av.registrar_visita(U("vendedor1"), hoy, "X", [(p.code, "5", "", "")])


def test_reporte_compras_por_semana_y_excel(s, U):
    from openpyxl import load_workbook
    from app.models import PurchaseRequest
    from app.services import abastecimiento_v81 as av
    p = _prod(s)
    hoy = date.today()
    s.add(PurchaseRequest(product_code=p.code, cantidad=100, estado="ORDEN_GENERADA", numero_oc="OC-FICT-81",
                          precio=3.0, proveedor="Prov Ficticio", fecha_prevista=hoy.replace(day=2)))
    s.add(PurchaseRequest(product_code=p.code, cantidad=300, estado="ORDEN_GENERADA", numero_oc="OC-FICT-82",
                          precio=4.0, proveedor="Prov Ficticio", fecha_prevista=hoy.replace(day=5)))
    s.commit()
    sap = av.reporte_compras_sap(hoy.year)
    f = next(x for x in sap["filas"] if x["code"] == p.code)
    c = f["celdas"][(hoy.month, 1)]
    assert c["qty"] == 400 and c["cost"] == pytest.approx(3.75)  # promedio ponderado
    wb = load_workbook(io.BytesIO(av.exportar_precios(av.reporte_precios(), sap)))
    assert wb.sheetnames == ["CN| PRECIOS MERCADO", "CN| REG SAP"]


def test_pantalla_precios_mercado(app, s, U):
    c = _cliente(app, "compras")
    html = c.get("/abastecimiento/compras/precios-mercado").get_data(as_text=True)
    assert "Registrar visita" in html and "precios de mercado" in html.lower()
    p = _prod(s)
    rv = c.post("/abastecimiento/compras/precios-mercado", data={"fecha": date.today().isoformat(), "lugar": "Mercado ficticio",
                                                                 "v_sku": [p.code], "v_precio": ["5.5"], "v_prov": [""], "v_obs": [""]},
                follow_redirects=True)
    assert "Visita registrada" in rv.get_data(as_text=True)
    assert c.get("/abastecimiento/compras/precios-mercado?excel=1").data[:2] == b"PK"


# ------------------------------------------------------------------ 3. conteo físico y ajuste
def _lot(s):
    from app.models import StockLot
    q = s.query(StockLot).filter(StockLot.cantidad > 5, StockLot.estado == "DISPONIBLE")
    return q.filter(StockLot.warehouse_code.like("ALM-%")).first() or q.first()


def test_conteo_por_productos_elegidos_y_por_tipo(s, U):
    from app.models import Product
    from app.services import inventory as isvc
    lot = _lot(s)
    sin_stock = s.query(Product).filter(Product.code != lot.product_code).first()
    c = isvc.open_count(U("coord.almacen"), lot.warehouse_code, codigos=[lot.product_code, sin_stock.code])
    codes = {l.product_code for l in c.lines}
    assert lot.product_code in codes and sin_stock.code in codes  # lo elegido sin stock también se cuenta
    tipo = lot.product.tipo
    c2 = isvc.open_count(U("coord.almacen"), lot.warehouse_code, tipos=[tipo])
    assert c2.lines and all(s.get(Product, l.product_code).tipo == tipo for l in c2.lines)


def test_ajuste_de_inventario_queda_por_validar_y_trazable(s, U):
    from app.models import AuditLog
    from app.services import inventory as isvc
    lot = _lot(s)
    with pytest.raises(BusinessError, match="motivo"):
        isvc.ajuste(U("coord.almacen"), lot.warehouse_code, lot.product_code, 3, "", lot.id)
    c = isvc.ajuste(U("coord.almacen"), lot.warehouse_code, lot.product_code, lot.cantidad - 2, "Rotura", lot.id)
    assert c.tipo == "AJUSTE" and c.estado == "POR_VALIDAR" and c.lines[0].faltante == pytest.approx(2)
    assert lot.cantidad_verificada is None  # no cambia nada hasta que lo valide el Jefe de Logística
    isvc.validate_count(c, U("jefe.logistica"), True, "ok")
    assert c.estado == "CERRADO" and lot.cantidad_verificada == pytest.approx(lot.cantidad - 2)
    assert s.query(AuditLog).filter_by(accion="AJUSTE_INVENTARIO", entidad_id=str(c.id)).count() == 1
    n = isvc.ajuste(U("coord.almacen"), lot.warehouse_code, lot.product_code, 4, "Producto hallado sin registro",
                    lote_nuevo="L-FICT-HALLADO")
    assert n.lines[0].lot_id is None and n.lines[0].sobrante == 4


def test_pantalla_conteo_didactico(app, s, U):
    lot = _lot(s)
    s.commit()
    c = _cliente(app, "coord.almacen")
    html = c.get("/almacen/conteos").get_data(as_text=True)
    assert "Contar productos que elijo" in html and "Ajuste de inventario" in html and "cf-prods" in html
    js = c.get(f"/almacen/conteos/lotes?almacen={lot.warehouse_code}&producto={lot.product_code}").get_json()
    assert any(x["id"] == lot.id for x in js)
    rv = c.post("/almacen/conteos", data={"modo": "AJUSTE", "warehouse_code": lot.warehouse_code,
                                          "aj_producto": f"{lot.product_code} desc", "aj_lot_id": str(lot.id),
                                          "aj_cantidad": "1", "aj_motivo": "Merma"}, follow_redirects=True)
    assert "por validar" in rv.get_data(as_text=True)


# ------------------------------------------------------------------ 4. ubicaciones del lote
def test_ubicaciones_varias_y_permisos(s, U):
    from app.services import v30
    lot = _lot(s)
    for u in ("coord.almacen", "jefe.operaciones", "jefe.logistica"):
        v30.guardar_ubicaciones(U(u), lot, [("RACK A.5", "3"), ("RACK B.3", "2"), ("", "")])
    assert v30.ubicaciones_de(lot) == [{"ubicacion": "RACK A.5", "cantidad": 3.0}, {"ubicacion": "RACK B.3", "cantidad": 2.0}]
    assert v30.sin_ubicar(lot) == pytest.approx(lot.cantidad - 5)
    with pytest.raises(BusinessError, match="cantidad de cada una"):
        v30.guardar_ubicaciones(U("coord.almacen"), lot, [("RACK A.5", ""), ("RACK B.3", "2")])
    with pytest.raises(BusinessError, match="suman"):
        v30.guardar_ubicaciones(U("coord.almacen"), lot, [("A", str(lot.cantidad)), ("B", "1")])
    with pytest.raises(BusinessError):
        v30.guardar_ubicaciones(U("vendedor1"), lot, [("A", "1")])


def test_picking_muestra_ubicaciones_y_respeta_al_cliente(app, s, U, new_order):
    from app.services import v30
    from app.services.picking import format_rows
    from app.services.stock import lot_usable
    o = new_order([("PT-901", 5)])
    res = [r for l in o.lines for r in l.reservations if r.estado == "ACTIVA"]
    if not res:
        pytest.skip("sin reserva en el escenario")
    lot = res[0].lot
    v30.guardar_ubicaciones(U("coord.almacen"), lot, [("RACK A.5", "1"), ("RACK B.3", "1")])
    s.commit()
    from app.models import PickingTask
    from app.services.picking import preschedule
    preschedule(o)
    s.flush()
    t = s.query(PickingTask).filter_by(order_id=o.id, warehouse_code=lot.warehouse_code).first()
    if t is None:
        t = PickingTask(order_id=o.id, warehouse_code=lot.warehouse_code, fecha=date.today(), asignados=[])
        s.add(t)
        s.flush()
    filas = format_rows([t])
    assert any("RACK A.5: 1" in (f.get("ubicacion") or "") for f in filas)
    # un lote bloqueado para el cliente no se puede usar
    lot.restriccion_clientes = {"modo": "EXCEPTO", "clientes": [{"id": o.customer.id, "nombre": o.customer.nombre}]}
    ok, why = lot_usable(lot, o.fecha_compromiso, o.customer)
    assert not ok and "Calidad" in why
