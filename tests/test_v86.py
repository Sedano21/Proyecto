"""V86 (30-nov-2026): cifras (venta con SAP, notas de crédito, devoluciones), maestro de SKUs, picking con escaneo,
seguridad, mantenimiento, distribución, costos y presupuestos. SAP se simula. Solo datos ficticios."""
from datetime import date, timedelta

import pytest

from app.services.core import BusinessError

from .test_v64 import _cliente


# ------------------------------------------------------------------ 1. cifras
def test_devolucion_no_deja_la_ov_como_despachada_completa(s, U, new_order):
    from app.services import devoluciones as dev
    o = new_order([("PT-901", 4)])
    for l in o.lines:
        l.despachado = l.cantidad
    o.estado = "DESPACHADA"
    s.commit()
    dev.create_for(o, U("coord.distribucion"), "PARCIAL", lineas=[{"line_id": o.lines[0].id, "devuelto": 1}])
    s.commit()
    assert o.estado == "ENTREGA_PARCIAL"
    dev.create_for(o, U("coord.distribucion"), "TOTAL")
    s.commit()
    assert o.estado == "DEVUELTA"


def test_notas_de_credito_por_precio_y_de_otro_mes(s):
    from app.models import SapBilling
    from app.services import facturacion_sap as fs
    hoy = date.today()
    ant = (hoy.replace(day=1) - timedelta(days=5))
    s.add(SapBilling(clave="FACTURA:9001", tipo="FACTURA", numero="F001-1", fecha=ant, cliente="CLIENTE DEMO", total=1180, igv=180))
    s.add(SapBilling(clave="FACTURA:9002", tipo="FACTURA", numero="F001-2", fecha=hoy, cliente="CLIENTE DEMO", total=2360, igv=360))
    nc_precio = {"DocType": "dDocument_Items", "DocumentLines": [{"BaseType": 13, "BaseEntry": 9001, "Quantity": 30000,
                                                                  "WithoutInventoryMovement": "tYES"}], "Comments": "Diferencia de precio"}
    nc_dev = {"DocType": "dDocument_Items", "DocumentLines": [{"BaseType": 13, "BaseEntry": 9002, "Quantity": 50,
                                                               "WithoutInventoryMovement": "tNO"}]}
    s.add(SapBilling(clave="NOTA_CREDITO:7001", tipo="NOTA_CREDITO", numero="NC01-1", fecha=hoy, cliente="CLIENTE DEMO",
                     total=236, igv=36, origenes=fs.origenes(nc_precio)))
    s.add(SapBilling(clave="NOTA_CREDITO:7002", tipo="NOTA_CREDITO", numero="NC01-2", fecha=hoy, cliente="CLIENTE DEMO",
                     total=118, igv=18, origenes=fs.origenes(nc_dev)))
    s.commit()
    o = fs.origenes(nc_precio)
    assert o["nc_tipo"] == "PRECIO" and o["cantidad_devuelta"] == 0 and "Diferencia" in o["comentario"]
    assert fs.origenes(nc_dev)["nc_tipo"] == "DEVOLUCION"
    r = fs.resumen(hoy.replace(day=1), hoy)
    assert r["nc_precio"] == 236 and r["nc_devolucion"] == 118 and r["n_nc_otro_mes"] == 1 and r["nc_otro_mes"] == 236


def test_venta_del_mes_incluye_ov_cerradas_de_sap(s, U):
    from app.models import SapOrderLine
    from app.services import commercial_mgmt as cm
    hoy = date.today()
    ini = hoy.replace(day=1)
    s.add(SapOrderLine(docnum="900001", clase="VENTA", fecha=ini, fecha_entrega=ini, cliente="CLIENTE CERRADO DEMO",
                       estado="CERRADA", product_code="PT-901", cantidad=10, entregado=10, total=1000, igv=180))
    s.add(SapOrderLine(docnum="900002", clase="VENTA", fecha=ini, fecha_entrega=ini, cliente="CLIENTE ANULADO DEMO",
                       estado="CANCELADA", product_code="PT-901", cantidad=5, total=500, igv=90))
    s.commit()
    d = cm.gestion(ini, hoy)
    assert d["ingresadas"]["soles"] >= 1180 and "SAP" in d["ingresadas"]["fuente"]
    assert any(x["nombre"] == "CLIENTE CERRADO DEMO" for x in d["ingresadas"]["por_cliente"])
    assert not any(x["nombre"] == "CLIENTE ANULADO DEMO" for x in d["ingresadas"]["por_cliente"])


# ------------------------------------------------------------------ 2. maestro de SKUs
def _xlsx(tmp_path, nombre, hoja, filas):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = hoja
    for f in filas:
        ws.append(f)
    p = tmp_path / nombre
    wb.save(p)
    return str(p)


def test_maestro_skus_importa_exporta_y_reconoce_codigo(s, U, tmp_path, cust):
    import io
    from openpyxl import load_workbook
    from app.services import maestro_skus as ms
    ruc = cust("20000000001").ruc
    p = _xlsx(tmp_path, "maestro.xlsx", "DICCIONARIO", [
        ["RUC", "Cliente (SAP)", "SKU interno", "Descripción SAP", "Último precio SAP", "Última compra SAP", "Afectación (SAP)",
         "Código cliente", "Descripción en la OC", "Estado", "Notas", "CLAVE"],
        [ruc, "CLIENTE DEMO", "PT-901", "PRODUCTO DEMO", 10.5, None, "IGV", "C-001", "PRODUCTO DEMO BOLSA", "OK", "", ""],
        [ruc, "CLIENTE DEMO", "PT-902", "OTRO DEMO", 8, None, "EXO/INAF", "", "", "PENDIENTE", "", ""]])
    r = ms.importar(U("coord.ventas"), p)
    s.commit()
    assert r == {"nuevos": 2, "actualizados": 0, "omitidos": 0}
    assert ms.sku_de(ruc, "C-001") == "PT-901"
    datos, _ = ms.exportar(ruc)
    wb = load_workbook(io.BytesIO(datos))
    assert wb["DICCIONARIO"].max_row == 3 and "Corporación Productiva" in wb["PROMPT"]["A1"].value
    with pytest.raises(BusinessError):
        ms.importar(U("conductor1"), p)


def test_carga_del_archivo_de_la_ia_separa_igv_y_bloquea_revisar(s, U, tmp_path, cust):
    from app.models import SalesOrder
    from app.services import carga_ov
    ruc = cust("20000000001").ruc
    cab = ["N° OC", "Cliente", "RUC", "SKU interno", "Descripción SAP", "Cantidad", "Precio", "Total", "TAX (IGV o EXO)", "Estado", "Notas"]
    p = _xlsx(tmp_path, "OV_SUBIR_DEMO.xlsx", "OV", [
        cab,
        ["OC-DEMO-1", "CLIENTE DEMO", ruc, "PT-901", "x", 2, 999, 1998, "IGV", "CONFIRMADO POR CÓDIGO", ""],
        ["OC-DEMO-1", "CLIENTE DEMO", ruc, "PT-902", "x", 3, 999, 2997, "EXO", "CONFIRMADO POR DESCRIPCIÓN", ""],
        ["OC-DEMO-2", "CLIENTE DEMO", ruc, "", "x", 1, 999, 999, "IGV", "REVISAR", "SKU no encontrado"],
        ["OC-DEMO-2", "CLIENTE DEMO", ruc, "PT-901", "x", 1, 999, 999, "IGV", "CONFIRMADO POR CÓDIGO", ""]])
    antes = s.query(SalesOrder).count()
    r = carga_ov.importar(U("coord.ventas"), p, "OV_SUBIR_DEMO.xlsx", date.today() + timedelta(days=4))
    s.commit()
    ovs = s.query(SalesOrder).filter(SalesOrder.oc_numero == "OC-DEMO-1").all()
    assert len(ovs) == 2  # una OV con IGV y otra exonerada
    assert not s.query(SalesOrder).filter(SalesOrder.oc_numero == "OC-DEMO-2").count()  # la OC con REVISAR no se carga
    assert any("REVISAR" in e for e in r["errores"]) and s.query(SalesOrder).count() == antes + 2


def test_estiba_sugerida_por_historial(s, U, new_order):
    from app.services import maestro_skus as ms
    os_ = [new_order([("PT-901", 1)]) for _ in range(4)]
    for o in os_[:3]:
        o.requiere_estiba = True
    s.commit()
    sug, motivo = ms.sugerencias_estiba()[os_[0].customer_id]
    assert sug is True and "3 de sus últimas 4" in motivo


# ------------------------------------------------------------------ 3. picking con escaneo y ubicación por movimiento
def _decodificar_code128(svg):
    """Decodificador mínimo para la prueba: lee los anchos de las barras y espacios del SVG y los traduce a texto."""
    import re
    from app.services.codigo_barras import _PATRONES
    rects = [(int(x), int(w)) for x, w in re.findall(r'<rect x="(\d+)" y="0" width="(\d+)"', svg)]
    mod = rects[0][1] // int(_PATRONES[104][0])
    anchos, fin_ant = [], None
    for x, w in rects:
        if fin_ant is not None:
            anchos.append((x - fin_ant) // mod)
        anchos.append(w // mod)
        fin_ant = x + w
    simbolos, i = [], 0
    while i < len(anchos):
        pat = "".join(str(a) for a in anchos[i:i + 6])
        if pat == "233111":  # inicio del fin (7 elementos)
            break
        simbolos.append(_PATRONES.index(pat))
        i += 6
    assert simbolos[0] == 104
    datos, control = simbolos[1:-1], simbolos[-1]
    assert (104 + sum(k * v for k, v in enumerate(datos, start=1))) % 103 == control
    return "".join(chr(v + 32) for v in datos)


def test_codigo_de_barras_code128_se_lee(s):
    from app.services import codigo_barras as cb
    assert all(sum(int(c) for c in p) == 11 for p in cb._PATRONES[:-1]) and sum(int(c) for c in cb._PATRONES[-1]) == 13
    for texto in ("PT-901|260104HA", "MP-036|L-2026/01"):
        assert _decodificar_code128(cb.svg(texto)) == texto
    assert cb.leer("PT-901|260104HA") == ("PT-901", "260104HA") and cb.leer("pt-901 L1") == ("PT-901", "L1")
    with pytest.raises(ValueError):
        cb.svg("LOTE ÑANDÚ")


def test_etiqueta_de_lote_y_vista_de_escaneo(app, s, U):
    from app.models import PickingTask, StockLot
    lot = s.query(StockLot).filter(StockLot.cantidad > 0).first()
    c = _cliente(app, "lider.almacen")
    html = c.get(f"/almacen/lote/{lot.id}/etiqueta").get_data(as_text=True)
    assert "<svg" in html and lot.lote in html
    t = s.query(PickingTask).first()
    if t is not None:
        c2 = _cliente(app, "gerente.general") if False else c
        r = c2.get(f"/almacen/picking/{t.id}/escanear")
        assert r.status_code in (200, 403)
        if r.status_code == 200:
            assert "Escanear con la cámara" in r.get_data(as_text=True)


def test_movimiento_actualiza_la_ubicacion_del_lote(s, U):
    from app.models import StockLot
    from app.services import supply
    lot = s.query(StockLot).filter(StockLot.cantidad >= 10, StockLot.lote != "").first()
    lot.ubicacion, lot.ubicaciones = "RACK-A1", []
    s.commit()
    # una parte del lote: se resta del origen y se suma al destino
    m = supply.request_move(U("jefe.produccion"), "RACK-A1", "ZONA-DESPACHO", f"{lot.product_code} lote {lot.lote}", "4",
                            asignado_id=U("montacarguista").id, almacen=lot.warehouse_code)
    supply.start_move(U("montacarguista"), m, "ini.jpg")
    supply.finish_move(U("montacarguista"), m, "fin.jpg")
    s.commit()
    us = {x["ubicacion"]: x["cantidad"] for x in __import__("app.services.v30", fromlist=["x"]).ubicaciones_de(lot)}
    assert us["ZONA-DESPACHO"] == 4 and abs(us["RACK-A1"] - (lot.cantidad - 4)) < 1e-6
    assert "actualizado por el movimiento" in m.observacion
    # todo el lote
    m2 = supply.request_move(U("jefe.produccion"), "ZONA-DESPACHO", "RACK-B2", f"lote {lot.lote}", "",
                             asignado_id=U("montacarguista").id, almacen=lot.warehouse_code)
    supply.start_move(U("montacarguista"), m2, "ini.jpg")
    supply.finish_move(U("montacarguista"), m2, "fin.jpg")
    s.commit()
    assert lot.ubicacion == "RACK-B2"


# ------------------------------------------------------------------ 4. seguridad: fumigación
def test_fumigacion_planificada_y_registrada_por_seguridad(app, s, U):
    from app.services import fumigacion_visitas as fv
    from .conftest import alerts_of
    v = fv.planificar(U("jefe.calidad"), date.today(), "09:30", "PLANTA", "Almacén 1524", "Fumigadora demo")
    s.commit()
    assert alerts_of(s, "FUMIGACION_PROGRAMADA_SEGURIDAD", v.id)
    with pytest.raises(BusinessError):
        fv.planificar(U("conductor1"), date.today(), "", "PLANTA", "x")
    c = _cliente(app, "seguridad")
    html = c.get("/distribucion/seguridad/hoy").get_data(as_text=True)
    assert "Fumigaciones programadas por Calidad" in html and "Fumigadora demo" in html
    r = c.post("/distribucion/seguridad/hoy", data={"accion": "fumi_ingreso", "vid": v.id, "hora": "09:45", "personas": "3",
                                                     "placa": "abc123"}, follow_redirects=True)
    assert r.status_code == 200
    s.refresh(v)
    assert v.estado == "EN_PLANTA" and v.ingreso["ts"].endswith("09:45") and v.ingreso["placa"] == "ABC123"
    c.post("/distribucion/seguridad/hoy", data={"accion": "fumi_salida", "vid": v.id, "hora": "11:00"})
    s.refresh(v)
    assert v.estado == "TERMINADA"
    assert _cliente(app, "jefe.calidad").get("/calidad/fumigacion/planificacion").status_code == 200
