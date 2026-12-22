"""V86 (30-nov-2026): cifras (venta con SAP, notas de crédito, devoluciones), maestro de SKUs, picking con escaneo,
seguridad, mantenimiento, distribución, costos y presupuestos. SAP se simula. Solo datos ficticios."""
from datetime import date, timedelta

import pytest

from app.services.core import BusinessError

from .conftest import alerts_of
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


# ------------------------------------------------------------------ 5. mantenimiento
def test_limpieza_solo_en_areas_comunes_y_racks(s, U):
    from app.models import SanitationZone, Worker
    from app.services import limpieza as lp
    zonas = {z.nombre: z for z in s.query(SanitationZone)}
    assert zonas["Almacén Producto Terminado – Zona A"].tipo_zona == "RACK"
    assert zonas["Almacén Producto Terminado – Zona B"].tipo_zona == "RACK"
    assert zonas["Servicios higiénicos"].tipo_zona == "AREA_COMUN"
    w = Worker(nombre="LIMPIEZA DEMO", area="Mantenimiento")
    s.add(w)
    s.flush()
    jefe = U("jefe.mantenimiento")
    with pytest.raises(BusinessError, match="áreas comunes"):
        lp.assign(jefe, date.today(), w.id, [zonas["Selección Manual"].id])
    nueva = lp.save_zone(jefe, {"nombre": "Comedor del personal", "grupo": "Comedor"})
    assert nueva.tipo_zona == "AREA_COMUN"
    lp.save_zone(jefe, {"nombre": "Comedor principal", "grupo": "Comedor"}, nueva)  # el jefe le cambia el nombre
    assert len(lp.assign(jefe, date.today(), w.id, [nueva.id, zonas["Servicios higiénicos"].id])) == 2
    assert all(z.tipo_zona == "AREA_COMUN" for z in lp.zones(tipo="AREA_COMUN"))


def test_tickets_del_jefe_de_mantenimiento_solo_de_su_area(s, U):
    from app.services import tickets as tk
    t = tk.create(U("vendedor1"), "MANTENIMIENTO", "Luz / eléctrico", "Fluorescente quemado", "Oficinas administrativas")
    ts = tk.create(U("vendedor1"), "SISTEMAS", "Tintas / tóner", "Sin tóner")
    s.commit()
    vistos = {x.id for x in tk.visible(U("jefe.mantenimiento"))}
    assert t.id in vistos and ts.id not in vistos
    assert ts.id in {x.id for x in tk.visible(U("sistemas"))}


def test_equipos_por_zona(app, s, U):
    from app.models import SanitationZone
    from app.services import mant_v86
    z = s.query(SanitationZone).filter_by(nombre="Selección Manual").one()
    eq = mant_v86.guardar_equipo(U("jefe.mantenimiento"), z, {"nombre": "Compresor 1", "tipo": "COMPRESOR", "marca": "DEMO"})
    mant_v86.guardar_equipo(U("jefe.mantenimiento"), z, {"nombre": "Tablero eléctrico", "tipo": "ELECTRICO"})
    s.commit()
    assert [e.nombre for e in mant_v86.equipos_por_zona()[z.id]] == ["Compresor 1", "Tablero eléctrico"]
    with pytest.raises(BusinessError):
        mant_v86.guardar_equipo(U("vendedor1"), z, {"nombre": "x"})
    mant_v86.quitar_equipo(U("jefe.mantenimiento"), eq)
    s.commit()
    assert len(mant_v86.equipos(z.id)) == 1
    html = _cliente(app, "jefe.mantenimiento").get("/mantenimiento/?tab=saneamiento").get_data(as_text=True)
    assert "Tablero eléctrico" in html and "Agregar equipo" in html and "Racks" in html


def test_reporte_diario_del_tecnico(app, s, U):
    from app.models import AlertType, MaintenanceDailyReport, Worker
    from app.services import mant_trabajos as mt
    from app.services import mant_v86
    hoy = date.today()
    tec = s.query(Worker).filter_by(user_id=U("tecnico.mant1").id).first()
    if tec is None:
        tec = Worker(nombre="TECNICO PRUEBA", area="Mantenimiento", user_id=U("tecnico.mant1").id)
        s.add(tec)
        s.flush()
    jefe, tu = U("jefe.mantenimiento"), U("tecnico.mant1")
    wo = mt.save(jefe, {"tipo": "CORRECTIVO", "titulo": "Cambio de faja", "fecha_programada": hoy, "asignado_worker_id": tec.id,
                        "maquina": ""})
    mt.start(tu, wo, ["antes.jpg"])
    mt.finish(tu, wo, ["despues.jpg"], "faja nueva")
    s.commit()
    mon = {m["worker"].id: m for m in mant_v86.monitoreo(hoy)}
    assert mon[tec.id]["asignados"] == 1 and mon[tec.id]["terminados"] == 1
    r = mant_v86.mio(tu, hoy)
    s.commit()
    assert r.filas[0]["work_order_id"] == wo.id and r.filas[0]["tipo"] == "CORRECTIVO"
    assert "Cambio de faja" in r.filas[0]["descripcion"]
    with pytest.raises(BusinessError, match="propio"):
        mant_v86.generar(U("vendedor1"), tec, hoy)

    class F(dict):
        def getlist(self, k):
            return self.get(k, [])
    mant_v86.guardar(tu, r, F(wo=[str(wo.id), ""], hora_inicio=["08:00", "10:00"], hora_fin=["09:30", ""],
                              linea=["Selección", "Oficinas"], equipo=["Faja", ""], tipo=["CORRECTIVO", "PREVENTIVO"],
                              descripcion=["Cambio de faja", "Revisión de luminarias"], detalle_general="Sin novedades"))
    with pytest.raises(BusinessError, match="fila"):
        mant_v86.validar(tu, r)
    r.filas = [dict(r.filas[0])]
    mant_v86.validar(tu, r)
    s.commit()
    assert r.estado == "VALIDADO" and r.filas[0]["duracion_min"] == 90
    assert alerts_of(s, "REPORTE_MANTENIMIENTO_DIARIO", r.id)
    assert mant_v86.pdf(r)[:4] == b"%PDF"
    c = _cliente(app, "tecnico.mant1")
    assert c.get(f"/planta/reporte-diario?id={r.id}").status_code == 200
    assert c.get(f"/planta/reporte-diario?id={r.id}&salida=pdf").status_code == 200
    assert _cliente(app, "jefe.mantenimiento").get("/planta/").status_code == 200
    mant_v86.revisar(jefe, r, "ok")
    assert r.estado == "REVISADO"
    # al día siguiente, el reporte que no se validó se envía igual al jefe
    wo2 = mt.save(jefe, {"tipo": "PREVENTIVO", "titulo": "Engrase", "fecha_programada": hoy - timedelta(days=1),
                         "asignado_worker_id": tec.id})
    s.query(MaintenanceDailyReport).filter_by(fecha=hoy - timedelta(days=1)).delete()
    s.commit()
    assert mant_v86.cierre_diario(hoy) == 1
    r2 = s.query(MaintenanceDailyReport).filter_by(worker_id=tec.id, fecha=hoy - timedelta(days=1)).one()
    assert r2.estado == "SIN_VALIDAR" and r2.filas[0]["work_order_id"] == wo2.id
    assert s.get(AlertType, "REPORTE_MANTENIMIENTO_DIARIO") is not None


# ------------------------------------------------------------------ 10. asistente de distribución
def _guia_s(s, o=None, numero="901", **kw):
    from app.models import SunatGuide
    g = SunatGuide(serie="T001", numero=numero, lineas=[{"codigo": "PT-901", "descripcion": "LENTEJA DEMO", "lote": "L-ERRADO",
                                                          "cantidad": 12, "fp": "", "fv": ""}],
                   sap_ov="1636999", order_id=o.id if o else None, archivo="", estado="REGISTRADA",
                   inventario=kw.get("inventario", {}), sap=kw.get("sap", {}), prestamo={}, destinatario="CLIENTE DEMO")
    s.add(g)
    s.commit()
    return g


def test_comentario_de_la_guia_oc_primero_y_ov_al_final(s, new_order):
    from app.services import guias_v86
    o = new_order([("PT-901", 4)])
    o.oc_numero, o.sap_docnum = "OC-100", "1636999"
    txt = guias_v86.comentario_guia(o)
    # V334: igual que SAP: solo «Basado en Pedidos de cliente N.» (la OC va en Referencia Serie / N.°)
    assert txt == "Basado en Pedidos de cliente 1636999."


def test_guia_sunat_anular_y_corregir_lote_despues_de_sap(app, s, U, new_order):
    from werkzeug.datastructures import MultiDict
    from app.services import guias_sunat as gs
    from app.services import guias_v86
    u = U("asist.distribucion")
    o = new_order([("PT-901", 12)])
    g = _guia_s(s, o, sap={"estado": "OK", "docnum": "55"})
    lote = MultiDict([("codigo", "PT-901"), ("lote", "L-CORRECTO"), ("cantidad", "12"), ("motivo", "picaron tarde")])
    gs.editar(u, g, lote)
    s.commit()
    assert g.lineas[0]["lote"] == "L-CORRECTO" and g.sap["lote_corregido_en_modulo"]
    with pytest.raises(BusinessError, match="anule"):
        gs.editar(u, g, MultiDict([("codigo", "PT-901"), ("lote", "L-CORRECTO"), ("cantidad", "10"), ("motivo", "salió menos")]))
    with pytest.raises(BusinessError, match="por qué"):
        guias_v86.anular(u, g, "")
    guias_v86.anular(u, g, "cambió la cantidad, se carga de nuevo")
    s.commit()
    assert g.estado == "ANULADA" and g.sap["anular_en_sap"]
    with pytest.raises(BusinessError, match="anulada"):
        guias_v86.anular(u, g, "otra vez por error")
    filas = guias_v86.detalle()
    assert any(x["guia"] == "T001-901" and x["estado"] == "ANULADA" and x["lote"] == "L-CORRECTO" for x in filas)
    c = _cliente(app, "asist.distribucion")
    assert "T001-901" in c.get("/operacion/guias/detalle?desde=2000-01-01").get_data(as_text=True)
    assert c.get("/operacion/guias/detalle?salida=xlsx").data[:2] == b"PK"
    assert "Anular la guía" not in c.get("/operacion/guias-sunat").get_data(as_text=True).split("T001-901")[1][:3000]


def test_anular_guia_devuelve_el_stock_descontado(s, U):
    from app.models import StockLot
    from app.services import guias_v86
    lot = StockLot(product_code="PT-901", warehouse_code="ALM-001", lote="L-DEV", cantidad=8, estado="DISPONIBLE")
    s.add(lot)
    s.flush()
    g = _guia_s(s, numero="902", inventario={"decision": "DESCONTADO", "detalle": [
        {"producto": "PT-901", "lote": "L-DEV", "almacen": "ALM-001", "cantidad": 4}]})
    guias_v86.anular(U("asist.distribucion"), g, "no debió subirse")
    s.commit()
    assert lot.cantidad == 12 and g.inventario["devuelto_al_anular"]


def test_solicitudes_de_traslado_de_sap(app, s, U):
    from app.models import SapTransferRequest
    from app.services import solicitudes_traslado as st
    docs = [{"DocEntry": 1516, "DocNum": 1516, "DocDate": date.today().isoformat(), "FromWarehouse": "EXT-002",
             "ToWarehouse": "ALM-003", "DocumentStatus": "bost_Open", "CardName": "EMPRESA DEMO",
             "StockTransferLines": [{"ItemCode": "GR-271", "ItemDescription": "LENTEJA DEMO", "Quantity": 4536,
                                     "FromWarehouseCode": "EXT-002", "WarehouseCode": "ALM-003"}]},
            {"DocEntry": 1517, "DocNum": 1517, "DocDate": date.today().isoformat(), "FromWarehouse": "ALM-003",
             "ToWarehouse": "ALM-001", "DocumentStatus": "bost_Open", "StockTransferLines": []}]
    r = st.guardar(docs)
    s.commit()
    assert r == {"nuevas": 2, "cerradas": 0, "avisos": 1}
    x = s.query(SapTransferRequest).filter_by(docentry=1516).one()
    assert x.tipo == "RECEPCION" and alerts_of(s, "SOLICITUD_TRASLADO_SAP", x.id)
    assert st.resumen()["recepcion"] == 1
    trs = [{"DocEntry": 900, "DocNum": 900, "DocDate": date.today().isoformat(), "FolioPrefixString": "T001",
            "FolioNumber": 35827, "StockTransferLines": [{"BaseType": "1250000001", "BaseEntry": 1516}]}]
    assert st.guardar(docs[:1], trs)["cerradas"] == 1
    s.commit()
    assert x.estado == "CERRADA" and x.transferencias[0]["guia"] == "T001-35827"
    c = _cliente(app, "asist.distribucion")
    assert "T001-35827" in c.get("/operacion/solicitudes-traslado?estado=CERRADA").get_data(as_text=True)
    assert "1517" in c.get("/operacion/solicitudes-traslado").get_data(as_text=True)


def test_devolucion_con_validacion_del_chofer_e_ingreso_sap(app, s, U, new_order):
    from app.models import Route
    from app.services import devoluciones as dev
    from app.services.core import set_param
    set_param("devolucion_validacion_chofer", True)
    o = new_order([("PT-901", 10)])
    o.lines[0].despachado = 10
    ruta = Route(fecha=date.today(), estado="EN_RUTA")
    s.add(ruta)
    s.flush()
    r = dev.create_for(o, U("coord.distribucion"), "PARCIAL", lineas=[{"line_id": o.lines[0].id, "devuelto": 4}])
    r.route_id = ruta.id
    s.commit()
    lid = str(o.lines[0].id)
    with pytest.raises(BusinessError, match="chofer valida"):
        dev.receive(U("lider.almacen"), r, {lid: {"cantidad": 4}})
    with pytest.raises(BusinessError, match="chofer de la ruta"):
        dev.validar_chofer(U("lider.almacen"), r, {lid: 4})
    dev.validar_chofer(U("coord.distribucion"), r, {lid: "3"}, "un saco se quedó en el cliente")
    difs = dev.receive(U("lider.almacen"), r, {lid: {"cantidad": 3}}, ["foto.jpg"])
    assert any("guía 4" in d for d in difs) and not any("chofer declaró" in d for d in difs)
    with pytest.raises(BusinessError, match="número"):
        dev.registrar_ingreso_sap(U("coord.distribucion"), r, "")
    dev.registrar_ingreso_sap(U("coord.distribucion"), r, "DEV-500")
    s.commit()
    assert r.sap_ingreso["numero"] == "DEV-500" and r.chofer["en_nombre_del_chofer"]
    html = _cliente(app, "coord.distribucion").get("/operacion/devoluciones?estado=TODAS").get_data(as_text=True)
    assert "DEV-500" in html and "Validada por el chofer" in html


def test_ingreso_de_muestra_parcial(app, s, U, new_order):
    from app.services import devoluciones as dev
    o = new_order([("PT-901", 10)])
    o.tipo_venta = "MUESTRA"
    o.lines[0].despachado = 10
    s.commit()
    with pytest.raises(BusinessError, match="más de lo que salió"):
        dev.devolucion_muestra(U("coord.distribucion"), o, [{"line_id": o.lines[0].id, "devuelto": 11}])
    estado = o.estado
    r = dev.devolucion_muestra(U("coord.distribucion"), o, [{"line_id": o.lines[0].id, "devuelto": 4}])
    s.commit()
    assert r.tipo == "MUESTRA" and r.esperado[0]["cantidad"] == 4 and o.estado == estado
    c = _cliente(app, "coord.distribucion")
    assert c.post(f"/operacion/ov/{o.id}/muestra-devuelta", data={"line_id": [o.lines[0].id], "devuelto": ["2"]}).status_code == 302


def test_quitar_chofer_de_la_ruta_y_carga_del_dia(app, s, U, new_order):
    from app.models import Driver, Route, RouteStop, Vehicle
    from app.services import rutas_manual as rm
    v = s.query(Vehicle).first()
    d = Driver(nombre="CHOFER DEMO")
    s.add(d)
    s.flush()
    r = Route(fecha=date.today(), estado="PROPUESTA", vehicle_id=v.id, driver_id=d.id, peso_total=1000)
    s.add(r)
    s.flush()
    s.add(RouteStop(route_id=r.id, order_id=new_order([("PT-901", 2)]).id, orden=1, peso_kg=1000))
    s.commit()
    rm.modify(r, U("coord.distribucion"), "el chofer no vino", driver_id="0")
    s.commit()
    assert r.driver_id is None
    fila = [x for x in rm.daily_loads(date.today()) if x["v"] and x["v"].id == v.id][0]
    assert fila["kg"] >= 1000 and r in fila["rutas"]
    html = _cliente(app, "coord.distribucion").get("/operacion/flota/cargas").get_data(as_text=True)
    assert "Carga del día" in html and v.placa in html


def test_chofer_externo_con_foto_del_dni(app, s, U):
    import io
    from app.models import Driver
    c = _cliente(app, "coord.distribucion")
    r = c.post("/distribucion/flota", data={"tipo": "conductor", "nombre": "EXTERNO DEMO", "externo": "1", "disponible": "1"})
    assert s.query(Driver).filter_by(nombre="EXTERNO DEMO").count() == 0  # sin DNI ni foto no se guarda
    c.post("/distribucion/flota", data={"tipo": "conductor", "nombre": "EXTERNO DEMO", "externo": "1", "disponible": "1",
                                        "documento": "00000001", "empresa": "TRANSPORTES DEMO",
                                        "foto_dni": (io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"0" * 64), "dni.png")},
           content_type="multipart/form-data")
    s.expire_all()
    d = s.query(Driver).filter_by(nombre="EXTERNO DEMO").one()
    assert d.documento == "00000001" and d.foto_dni and d.empresa == "TRANSPORTES DEMO"


def test_practica_por_rol_no_guarda_nada(app, s, U):
    from app.models import ReturnReceipt, SalesOrder, SunatGuide
    from app.services import practica
    antes = (s.query(SalesOrder).count(), s.query(ReturnReceipt).count(), s.query(SunatGuide).count())
    u = U("coord.distribucion")
    assert {e["id"] for e in practica.de_rol(u)} >= {"devolucion_chofer", "anular_guia"}
    ok, msg = practica.ensayar(u, "devolucion_chofer", {"devuelve": "5", "numero_sap": "DEV-1"})
    assert ok and "DEV-1" in msg
    ok, msg = practica.ensayar(u, "corregir_lote", {"lote": "L-BIEN", "cantidad": "10", "motivo": "x"})
    assert not ok and "anule" in msg
    ok, msg = practica.ensayar(u, "anular_guia", {"motivo": ""})
    assert not ok and "por qué" in msg
    with pytest.raises(BusinessError, match="otro perfil"):
        practica.ensayar(U("vendedor1"), "anular_guia", {"motivo": "no corresponde"})
    s.commit()
    assert (s.query(SalesOrder).count(), s.query(ReturnReceipt).count(), s.query(SunatGuide).count()) == antes
    c = _cliente(app, "coord.distribucion")
    html = c.get("/practica").get_data(as_text=True)
    assert "Devolución: validación del chofer" in html and "Validar mi reporte diario" not in html
    html = c.post("/practica", data={"ejercicio": "anular_guia", "motivo": "no debió subirse"}).get_data(as_text=True)
    assert "quedó ANULADA" in html
    assert s.query(SunatGuide).count() == antes[2]
    ok, msg = practica.ensayar(U("tecnico.mant1"), "reporte_tecnico", {"hora_inicio": "08:00", "hora_fin": "09:00",
                                                                       "descripcion": "Cambio de fluorescente"})
    assert ok, msg
    ok, msg = practica.ensayar(U("jefe.mantenimiento"), "limpieza", {"zona": "Planta X", "tipo_zona": "PLANTA"})
    assert not ok and "áreas comunes" in msg


# ------------------------------------------------------------------ 8. OV por almacén y respaldo mensual
def test_lista_de_ov_por_almacen_de_despacho(app, s, U, new_order):
    from app.services.carga_v70 import _clave_almacen
    o = new_order([("PT-901", 2)])
    a = _clave_almacen(o.lines[0].product)
    c = _cliente(app, "coord.ventas")
    html = c.get(f"/ov/?almacen={a}").get_data(as_text=True)
    assert "Almacén de despacho" in html and o.numero in html
    otro = "1524" if a == "1560" else "1560"
    assert o.numero not in c.get(f"/ov/?almacen={otro}").get_data(as_text=True)


def test_respaldo_mensual_activable(app, s, U, tmp_path, monkeypatch):
    import zipfile
    from app.services import respaldo
    from app.services.core import set_param
    monkeypatch.setenv("RESPALDO_DIR", str(tmp_path))
    hoy = date.today().replace(day=1)
    assert respaldo.mensual(hoy) == "desactivado"
    set_param("respaldo_mensual_activo", True)
    set_param("respaldo_mensual_dia", 1)
    assert respaldo.mensual(hoy.replace(day=2)) == "no toca"
    assert respaldo.mensual(hoy) == "generado"
    assert respaldo.mensual(hoy) == "ya hecho"
    arch = respaldo.listar()
    assert len(arch) == 1
    with zipfile.ZipFile(tmp_path / arch[0]["archivo"]) as z:
        assert "indice.json" in z.namelist() and "sales_orders.jsonl" in z.namelist()
    c = _cliente(app, "sistemas")
    assert arch[0]["archivo"] in c.get("/sistemas/respaldos").get_data(as_text=True)
    assert c.get(f"/sistemas/respaldos?descargar={arch[0]['archivo']}").data[:2] == b"PK"
    assert c.get("/sistemas/respaldos?descargar=../../etc/passwd").status_code == 302
    assert _cliente(app, "vendedor1").get("/sistemas/respaldos").status_code in (302, 403)


# ------------------------------------------------------------------ 6. distribución (coordinador)
def test_cuadro_con_folio_cita_despacho_y_excel_de_programacion(app, s, U, new_order):
    import io
    from openpyxl import load_workbook
    from app.models import Route, RouteStop, Vehicle
    from app.services import rutas_manual as rm
    o = new_order([("PT-901", 4)])
    o.hora_cita, o.lugar_entrega = "08:30", "ALMACÉN DEL CLIENTE DEMO"
    o.preguia = {"estado": "POR_VALIDAR", "items": [{"codigo": "PT-901", "pedido": 4, "preparado": 3}]}
    v = s.query(Vehicle).first()
    r = Route(fecha=date.today(), estado="PROPUESTA", vehicle_id=v.id, hora_salida_prog="07:00", peso_total=100)
    s.add(r)
    s.flush()
    s.add(RouteStop(route_id=r.id, order_id=o.id, orden=1, peso_kg=100))
    r.cambios = [{"campo": "ruta adicional", "a": "Despacho de último momento"}]
    s.commit()
    f = [x for x in rm.daily_board(date.today())["filas"] if x["r"].id == r.id][0]
    it = f["clientes"][o.customer.nombre][0]
    assert it["folio"] == f"R{r.id}-01" and it["cita"] == "08:30" and it["despacho"] == "INCOMPLETO"
    assert f["incompletas"] == [o.numero] and f["adicional"] == "Despacho de último momento"
    c = _cliente(app, "coord.distribucion")
    html = c.get("/operacion/despacho").get_data(as_text=True)
    assert f"R{r.id}-01" in html and "Despacho incompleto" in html and "ALMACÉN DEL CLIENTE DEMO" in html
    data = c.get("/operacion/despacho?salida=programa_xlsx").data
    ws = load_workbook(io.BytesIO(data)).active
    valores = [cell.value for row in ws.iter_rows() for cell in row if cell.value]
    assert "HR SALIDA PROGRAMADA" in valores and "PERSONAL" in valores and "07:00" in valores and o.customer.nombre in valores


def test_checklist_del_dia_en_pdf_y_reporte_mensual_de_terceros(app, s, U):
    c = _cliente(app, "coord.distribucion")
    r = c.get(f"/distribucion/checklists?dia={date.today().isoformat()}&salida=pdf")
    assert r.status_code == 200 and r.data[:4] == b"%PDF"
    r = c.get(f"/distribucion/terceros?salida=mensual&mes={date.today():%Y-%m}")
    assert r.status_code == 200 and r.data[:2] == b"PK"
    assert "Reporte mensual" in c.get("/distribucion/terceros").get_data(as_text=True)


def test_mi_ruta_muestra_la_guia_y_no_la_ov(app, s, U):
    c = _cliente(app, "conductor1")
    html = c.get("/distribucion/mi-ruta/practica").get_data(as_text=True)
    assert "Guía T999-0001" in html and "OV PRACTICA-01" not in html


# ------------------------------------------------------------------ 7. costos y presupuestos
def test_ventas_con_costo_nc_por_precio_no_resta_kilos(app, s, U):
    from app.models import ProductCost, SapBilling
    from app.services import costos_v86 as cv
    from app.services import facturacion_sap as fs
    hoy = date.today()
    s.add(ProductCost(product_code="PT-901", unidad="KG", costo=2.0, vigente=True))
    fact = {"DocumentLines": [{"ItemCode": "PT-901", "Quantity": 1000, "LineTotal": 3000, "BaseType": 15, "BaseEntry": 1}]}
    nc_p = {"DocType": "dDocument_Items", "DocumentLines": [{"ItemCode": "PT-901", "Quantity": 1000, "LineTotal": 200,
                                                             "BaseType": 13, "BaseEntry": 9101, "WithoutInventoryMovement": "tYES"}]}
    nc_d = {"DocType": "dDocument_Items", "DocumentLines": [{"ItemCode": "PT-901", "Quantity": 100, "LineTotal": 300,
                                                             "BaseType": 13, "BaseEntry": 9101, "WithoutInventoryMovement": "tNO"}]}
    s.add(SapBilling(clave="FACTURA:9101", tipo="FACTURA", numero="F1", fecha=hoy, cliente="CLIENTE DEMO", total=3540, igv=540,
                     origenes=fs.origenes(fact)))
    s.add(SapBilling(clave="NOTA_CREDITO:9201", tipo="NOTA_CREDITO", numero="NC1", fecha=hoy, cliente="CLIENTE DEMO", total=236,
                     igv=36, origenes=fs.origenes(nc_p)))
    s.add(SapBilling(clave="NOTA_CREDITO:9202", tipo="NOTA_CREDITO", numero="NC2", fecha=hoy, cliente="CLIENTE DEMO", total=354,
                     igv=54, origenes=fs.origenes(nc_d)))
    s.commit()
    v = cv.ventas_con_costo(hoy.replace(day=1), hoy)
    f = [x for x in v["filas"] if x["codigo"] == "PT-901"][0]
    from app.models import Product
    p = s.get(Product, "PT-901")
    kg = (lambda q: q if (p.um or "").upper().startswith("K") else q * (p.peso_kg or 0))
    assert f["nc_precio_soles"] == 200 and f["nc_dev_kg"] == round(kg(100), 2)
    assert f["neto_kg"] == round(kg(1000) - kg(100), 2) and f["neto_soles"] == 2500
    c = _cliente(app, "costos.presupuestos")
    assert "Ventas con costo" in c.get("/gestion/costos/analisis-v86").get_data(as_text=True)
    assert c.get("/gestion/costos/analisis-v86?salida=xlsx").data[:2] == b"PK"
    for tab in ("precios", "muestras", "of", "auditoria"):
        assert c.get(f"/gestion/costos/analisis-v86?tab={tab}").status_code == 200
    html = c.get("/gestion/costos/analisis-v86?tab=auditoria&sku=PT-901").get_data(as_text=True)
    assert "Stock en el módulo" in html


def test_costo_empresa_y_precio_minimo_por_canal(s, U):
    from app.models import Product, ProductCost
    from app.services import costos_v86 as cv
    from app.services.core import set_param
    s.add(ProductCost(product_code="PT-901", unidad="KG", costo=2.0, vigente=True))
    s.commit()
    set_param("costo_empresa_gasto_administrativo_pct", 10)
    set_param("costo_empresa_gasto_venta_pct", 5)
    set_param("margen_minimo_por_canal", {"MAYORISTA": 10})
    costo, emp = cv.costo_empresa_kg(s.get(Product, "PT-901"))
    assert costo == 2.0 and emp == 2.3
    fila = [x for x in cv.precios_minimos("PT-901") if x["producto"].code == "PT-901"][0]
    assert fila["canales"]["MAYORISTA"]["minimo_kg"] == 2.53


def test_of_observadas_almacen_cambio_de_lote_y_reproceso(s, U):
    from app.services import costos_v86 as cv
    from app.services.core import set_param
    set_param("of_almacen_produccion", "ALM-003")
    ordenes = [{"orden": "501", "producto": "PT-901", "almacen": "ALM-001", "comentario": "",
                "componentes": [{"producto": "GR-001"}]},
               {"orden": "502", "producto": "PT-901", "almacen": "ALM-003", "comentario": "cambio de lote",
                "componentes": [{"producto": "PT-901"}]},
               {"orden": "503", "producto": "PT-902", "almacen": "ALM-003", "comentario": "Reproceso por humedad",
                "componentes": [{"producto": "GR-001"}]}]
    r = cv.revisar_of(U("costos.presupuestos"), ordenes)
    s.commit()
    assert (r["fuera_almacen"], r["cambio_lote"], r["reprocesos"]) == (1, 1, 1)
    assert alerts_of(s, "OF_OBSERVADA", "501") and alerts_of(s, "OF_OBSERVADA", "502")


# ------------------------------------------------------------------ 9. revisión de errores
def test_recorrido_de_rutas_con_identificador_sin_errores(app, new_order):
    """Todas las pantallas GET que reciben un identificador (1 y 2) con varios perfiles: ninguna responde error 500."""
    from .test_web import login
    new_order([("PT-901", 2)])
    saltar = ("/logout", "/static", "/demo/")
    reglas = [r for r in app.url_map.iter_rules() if "GET" in r.methods and r.arguments and not r.rule.startswith(saltar)]
    errores = []
    for un in ("sistemas", "coord.distribucion", "lider.almacen", "jefe.mantenimiento", "costos.presupuestos", "conductor1"):
        c = app.test_client()
        login(c, un)
        for r in reglas:
            for v in (1, 2):
                p = r.rule
                for a in r.arguments:
                    p = (p.replace(f"<int:{a}>", str(v)).replace(f"<{a}>", str(v)).replace(f"<path:{a}>", "x")
                         .replace(f"<string:{a}>", "x"))
                if "<" in p:
                    continue
                st = c.get(p).status_code
                if st >= 500:
                    errores.append((un, p, st))
    assert not errores, errores[:20]
