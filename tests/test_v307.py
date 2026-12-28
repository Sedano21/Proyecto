"""V307: indicadores comerciales con las fórmulas de Comercial. Solo datos ficticios."""
from datetime import date, timedelta


def _linea(s, docnum, codigo, cant, entregado, total, emision, despacho, estado="ABIERTA", cliente="CLIENTE FICTICIO A",
           linea_cerrada=False):
    from app.models import SapOrderLine
    s.add(SapOrderLine(docnum=docnum, product_code=codigo, cantidad=cant, entregado=entregado, total=total, igv=0,
                       fecha=emision, fecha_entrega=despacho, estado=estado, cliente=cliente, linea_cerrada=linea_cerrada))


def _guia(s, docnum, codigo, cant, fecha, n):
    from app.models import SapMovement
    s.add(SapMovement(clave=f"G307-{n}", tipo="GUIA", documento=f"T001-{n}", docentry=9000 + n, fecha=fecha,
                      product_code=codigo, cantidad=cant, cliente="CLIENTE FICTICIO A", ov_numero=docnum))


def test_formulas_de_comercial(app, s, U):
    from app.services import indicadores_comerciales as ic
    hoy = date(2026, 12, 22)
    ini = date(2026, 12, 1)
    # 1) PT abierta, vencida (despacho 10/12), entregó 4 de 10 (precio 10): atrasado = 6 × 10 = 60
    _linea(s, "9001", "PT-905", 10, 4, 100, ini, date(2026, 12, 10))
    _guia(s, "9001", "PT-905", 4, date(2026, 12, 10), 1)
    # 2) GR abierta con despacho 24/12, nada entregado (200): pendiente 200
    _linea(s, "9002", "GR-901", 100, 0, 200, date(2026, 12, 5), date(2026, 12, 24))
    # 3) MP cerrada: entregó 50 de 80 (precio 2): perdido 30 × 2 = 60
    _linea(s, "9003", "MP-902", 80, 50, 160, date(2026, 12, 2), date(2026, 12, 8), estado="CERRADA")
    _guia(s, "9003", "MP-902", 50, date(2026, 12, 8), 3)
    # 4) PT completa en dos fechas, la segunda tarde: fill sí, OTIF no
    _linea(s, "9004", "PT-901", 10, 10, 50, date(2026, 12, 3), date(2026, 12, 12))
    _guia(s, "9004", "PT-901", 5, date(2026, 12, 12), 4)
    _guia(s, "9004", "PT-901", 5, date(2026, 12, 15), 5)
    # 5) PT completa a tiempo: fill sí, OTIF sí
    _linea(s, "9005", "PT-905", 2, 2, 20, date(2026, 12, 4), date(2026, 12, 11), estado="CERRADA")
    _guia(s, "9005", "PT-905", 2, date(2026, 12, 11), 6)
    s.commit()
    d = ic.calcular(ini, date(2026, 12, 31), hoy=hoy)
    dem, may, tot = d["grupos"]["DEMAS"], d["grupos"]["MAYORISTAS"], d["grupos"]["TOTAL"]
    assert dem["atrasado"] == 60 and dem["atrasado_ov"] == 1
    assert may["pendiente"] == 200 and may["perdido"] == 60 and may["atrasado"] == 0
    assert tot["por_despachar"] == 260 and tot["perdido"] == 60
    # fill rate (V379, regla del usuario 24-dic: solo las OV que debían salir en el periodo): 9001, 9003, 9004 y 9005
    # (9002 se despacha el 24/12: aún no cuenta); completas: 9004 y 9005
    assert tot["fill_n"] == (2, 4) and tot["fill_rate"] == 50.0
    assert dem["fill_n"] == (2, 3)
    # OTIF: con despacho hasta el 21/12: 9001, 9003, 9004, 9005 → solo 9005 completa y a tiempo
    assert tot["otif_n"] == (1, 4) and tot["otif"] == 25.0
    assert d["por"]["cliente"]["TOTAL"][0][0] == "CLIENTE FICTICIO A"


def test_pantalla(app, s, U):
    from .test_web import login
    _linea(s, "9101", "PT-905", 10, 4, 100, date.today().replace(day=1), date.today().replace(day=1))
    s.commit()
    c = app.test_client(); login(c, "jefe.operaciones")
    h = c.get("/gestion/indicadores-comerciales?ver=cliente&nombre=CLIENTE FICTICIO A").get_data(as_text=True)
    assert "Mayoristas (granel y MP)" in h and "Demás canales (MQ y PT)" in h and "Fill rate" in h and "OTIF" in h
    assert "OV de CLIENTE FICTICIO A" in h and "9101" in h


def test_v320_atrasados_anteriores_aparte_y_sin_facturar(app, s, U):
    from datetime import date as _d
    from app.services import indicadores_comerciales as ic
    from .test_web import login
    hoy = _d(2026, 12, 22)
    _linea(s, "9201", "PT-905", 10, 0, 100, _d(2026, 11, 1), _d(2026, 11, 20))   # atrasado de noviembre
    _linea(s, "9202", "PT-905", 10, 0, 50, _d(2026, 12, 1), _d(2026, 12, 10))    # atrasado de diciembre
    s.commit()
    d = ic.calcular(_d(2026, 12, 1), _d(2026, 12, 31), hoy=hoy)
    t = d["grupos"]["TOTAL"]
    assert t["atrasado"] == 50 and t["atrasado_anterior"] == 100 and t["atrasado_anterior_ov"] == 1
    c = app.test_client(); login(c, "jefe.operaciones")
    h = c.get("/gestion/indicadores-comerciales?desde=2026-12-01&hasta=2026-12-31&tipo=atrasado").get_data(as_text=True)
    assert "Atrasados de meses anteriores" in h
    assert c.get("/gestion/despachado-sin-facturar").status_code == 200


def test_v321_canal_con_nombre_distinto_en_sap(app, s, U, cust):
    from datetime import date as _d
    from app.services import indicadores_comerciales as ic
    c = cust if not callable(cust) else cust()
    c.canal_precio = "MAYORISTA FICTICIO"
    nombre_sap = c.nombre.replace(".", "").lower()  # «S.A.C.» en el maestro, «sac» en SAP
    _linea(s, "9301", "PT-905", 10, 0, 100, _d(2026, 12, 1), _d(2026, 12, 10), cliente=nombre_sap)
    s.commit()
    d = ic.calcular(_d(2026, 12, 1), _d(2026, 12, 31), hoy=_d(2026, 12, 22))
    assert [n for n, _ in d["por"]["canal"]["TOTAL"]] == ["MAYORISTA FICTICIO"]


def test_v322_conciliacion_despacho_vs_facturacion(app, s, U):
    from datetime import date as _d
    from app.models import SapBilling, SapMovement
    from app.services import facturacion_sap as fs
    ini, fin = _d(2026, 12, 1), _d(2026, 12, 31)
    _linea(s, "9401", "PT-905", 10, 10, 100, ini, _d(2026, 12, 5))   # OV de diciembre
    _linea(s, "9402", "PT-905", 10, 10, 200, ini, _d(2026, 11, 28))  # OV de noviembre (atrasada) que salió en diciembre
    def guia(e, ov, f, total, fact=""):
        s.add(SapMovement(clave=f"G322-{e}", tipo="GUIA", docentry=e, documento=f"T001-{e}", fecha=f, product_code="PT-905",
                          cantidad=10, total=total, igv=0, cliente="CLIENTE FICTICIO A", ov_numero=ov, factura=fact))
    guia(1, "9401", _d(2026, 12, 6), 100)                    # facturada en diciembre
    guia(2, "9402", _d(2026, 12, 7), 200, fact="F001-RES")   # salió de una factura de reserva (anterior)
    guia(3, "9401", _d(2026, 12, 8), 50)                      # sin factura
    guia(4, "9401", _d(2026, 11, 29), 70)                     # guía de noviembre
    def fact(n, f, total, guias=(), ovs=()):
        s.add(SapBilling(clave=f"FACTURA:{n}", tipo="FACTURA", numero=f"F001-{n}", fecha=f, cliente="CLIENTE FICTICIO A",
                         total=total, igv=0, origenes={"guias": list(guias), "ovs": list(ovs), "leido": True}))
    fact(1, _d(2026, 12, 9), 100, guias=[1])    # de guía del periodo
    fact(2, _d(2026, 12, 10), 70, guias=[4])    # de guía de noviembre
    fact(3, _d(2026, 12, 11), 30)               # sin guía (servicio)
    s.commit()
    c = fs.conciliacion(ini, fin)
    assert c["despachado"] == 350
    assert c["por_ov"] == {"del_periodo": 150.0, "otros_meses": 200.0, "sin_ov": 0.0}
    assert c["por_factura"]["facturada_periodo"] == 100 and c["por_factura"]["facturada_antes"] == 200
    assert c["por_factura"]["sin_factura"] == 50
    assert c["facturas"] == {"de_guias_periodo": 100.0, "de_guias_anteriores": 70.0, "sin_guia": 30.0}
    assert c["facturado"] == 200


def test_v324_produccion_liquidada_en_sap(app, s, U):
    from datetime import date as _d
    from app.models import SapMovement
    from app.services import empresa_v24
    hoy = _d.today()
    s.add(SapMovement(clave="PRODUCCION:77:0", tipo="PRODUCCION", docentry=77, documento="77", fecha=hoy,
                      product_code="GR-901", cantidad=1500, cliente=""))
    s.commit()
    c = next(x for x in empresa_v24.tablero()["cards"] if x["titulo"].startswith("Producción liquidada en SAP"))
    assert c["valor"] == "1,500 kg" and "partes del módulo" in c["corto"]


def test_v325_avance_contra_la_demanda(app, s, U, new_order):
    from datetime import date as _d
    from app.models import DemandForecast
    from app.services import demanda_v23
    from .test_web import login
    mes = _d.today().strftime("%Y-%m")
    s.add(DemandForecast(mes=mes, product_code="PT-905", cantidad=1000))
    s.commit()
    ini = _d.today().replace(day=1)
    cu = demanda_v23.cumplimiento(ini, demanda_v23._rango_mes(mes)[1], "SEMANA")
    assert "por_grupo" in cu and cu["por_grupo"]["DEMAS"]["proyectado_kg"] > 0
    assert cu["por_grupo"]["DEMAS"]["sobre_kg"] < 0  # sin pedidos: debajo de la demanda
    c = app.test_client(); login(c, "jefe.operaciones")
    h = c.get(f"/analisis/demanda?mes={mes}").get_data(as_text=True)
    assert "Avance contra la demanda proyectada" in h and "Debajo de la demanda" in h


def test_v326_canal_del_ejecutivo_y_aviso_sin_canal(app, s, U, cust):
    from datetime import date as _d
    from app.services import indicadores_comerciales as ic
    from .test_web import login
    c = cust if not callable(cust) else cust()
    c.canal_precio, c.canales, c.grupo = "", [], ""
    from app.models import User
    ej = s.query(User).filter_by(role_code="EJECUTIVO_VENTAS").first()
    ej.canales = ["CANAL FICTICIO"]
    c.vendedor_id = ej.id
    _linea(s, "9501", "PT-905", 10, 0, 100, _d(2026, 12, 1), _d(2026, 12, 10), cliente=c.nombre)
    _linea(s, "9502", "PT-905", 10, 0, 50, _d(2026, 12, 1), _d(2026, 12, 10), cliente="CLIENTE QUE NO EXISTE")
    s.commit()
    d = ic.calcular(_d(2026, 12, 1), _d(2026, 12, 31), hoy=_d(2026, 12, 22))
    assert "CANAL FICTICIO" in [n for n, _ in d["por"]["canal"]["TOTAL"]]
    assert d["sin_canal"] == {"clientes": 1, "no_maestro": 1, "valor": 50.0}
    cl = app.test_client(); login(cl, "jefe.operaciones")
    h = cl.get("/gestion/indicadores-comerciales?desde=2026-12-01&hasta=2026-12-31&ver=canal").get_data(as_text=True)
    assert "Perdido: cerrado sin entregar" in h and "Por despachar (S/ sin IGV)" in h


def test_v326_canal_de_la_orden_de_sap(app, s, U):
    from datetime import date as _d
    from app.services import indicadores_comerciales as ic, sap_v31
    from app.services.core import param

    class SL:
        def _req(self, m, url, **k):
            return {"value": [{"DocNum": 1, "U_CANAL_VENTA": "MAYORISTA", "Comments": ""}]}

        def get_all(self, path, params=None):
            assert "U_CANAL_VENTA" in params["$select"]
            return [{"DocNum": 9601, "DocDate": "2026-12-01", "DocDueDate": "2026-12-10", "CardName": "CLIENTE X",
                     "DocumentStatus": "bost_Open", "Cancelled": "tNO", "DocType": "dDocument_Items", "Series": 1,
                     "U_CANAL_VENTA": "mayorista",
                     "DocumentLines": [{"ItemCode": "PT-905", "Quantity": 10, "RemainingOpenQuantity": 10,
                                        "LineTotal": 100, "TaxTotal": 18}]}]
    filas = sap_v31.rows_ordenes(SL(), _d(2026, 12, 1))
    sap_v31.guardar_ordenes(filas, False)
    s.commit()
    assert param("sap_campo_canal_ov") == "U_CANAL_VENTA" and param("sap_canal_ov")["9601"] == "MAYORISTA"
    d = ic.calcular(_d(2026, 12, 1), _d(2026, 12, 31), hoy=_d(2026, 12, 22))
    assert [n for n, _ in d["por"]["canal"]["TOTAL"]] == ["MAYORISTA"]


def test_v327_guias_anuladas_y_cancelacion_no_cuentan(app, s, U):
    from datetime import date as _d
    from app.models import SapMovement
    from app.services import facturacion_sap as fs, sap_v31

    class SL:
        def get_all(self, path, params=None):
            f = params["$filter"]
            if "Cancelled eq 'tYES'" in f:
                return [{"DocEntry": 801, "Cancelled": "tYES"}]
            if "csCancellation" in f:
                return [{"DocEntry": 802, "CancelStatus": "csCancellation"}]
            return [{"DocEntry": 803, "DocNum": 803, "DocDate": "2026-12-05", "CardName": "C", "CancelStatus": "csNo",
                     "DocumentLines": [{"ItemCode": "PT-905", "Quantity": 10, "LineTotal": 100, "BaseType": -1}]},
                    {"DocEntry": 802, "DocNum": 802, "DocDate": "2026-12-05", "CardName": "C", "CancelStatus": "csCancellation",
                     "DocumentLines": [{"ItemCode": "PT-905", "Quantity": 10, "LineTotal": 100, "BaseType": -1}]}]

        def _req(self, *a, **k):
            return {}
    filas = sap_v31.rows_guias(SL(), _d(2026, 12, 1))
    assert {f["docentry"] for f in filas} == {803}  # el documento de cancelación no es un despacho
    s.add(SapMovement(clave="GUIA:801:0", tipo="GUIA", docentry=801, documento="T-801", fecha=_d(2026, 12, 3),
                      product_code="PT-905", cantidad=5, total=50, cliente="C", ov_numero="9701"))
    s.commit()
    assert sap_v31.quitar_guias(sap_v31.guias_anuladas(SL(), _d(2026, 12, 1))) == 1
    # comparación por OV: «ya salió» vs sus guías
    _linea(s, "9702", "PT-905", 10, 5, 100, _d(2026, 12, 1), _d(2026, 12, 10))
    s.add(SapMovement(clave="GUIA:804:0", tipo="GUIA", docentry=804, documento="T-804", fecha=_d(2026, 12, 9),
                      product_code="PT-905", cantidad=10, total=100, cliente="C", ov_numero="9702"))
    s.commit()
    om = fs.conciliacion(_d(2026, 12, 1), _d(2026, 12, 31))["ov_mes"]
    assert om["salio"] == 50 and om["guias"] == 100 and om["diferencias"][0]["ov"] == "9702"


def test_v328_ov_consolidado_por_fecha_y_sku(app, s, U, new_order):
    from .test_web import login
    o1 = new_order([("PT-905", 10)], dias=3)
    o2 = new_order([("PT-905", 5)], dias=3)
    s.commit()
    c = app.test_client(); login(c, "jefe.operaciones")
    h = c.get("/ov/?vista=consolidado").get_data(as_text=True)
    assert "Ver consolidado (SKU por fecha)" in h and "PT-905" in h
    assert f"{o1.numero}: 10.00" in h and f"{o2.numero}: 5.00" in h and "15.00" in h


def test_v329_ubicar_ov_de_sap_y_linea_base(app, s, U, new_order):
    from app.services import sap_sl
    o = new_order([("PT-905", 10)], dias=3)
    o.customer.codigo_sap = "C20000000001"
    o.sap_docnum = "1637607"
    s.flush()

    class SL:
        def _req(self, m, url, *a, **k):
            assert "DocNum+eq+1637607" in url or "DocNum eq 1637607" in url
            return {"value": [{"DocEntry": 5501, "DocNum": 1637607, "CardCode": "C20000000001", "Cancelled": "tNO",
                               "NumAtCard": "OC-0001-000001172",
                               "DocumentLines": [{"ItemCode": "PT-999", "LineNum": 0}, {"ItemCode": "PT-905", "LineNum": 3}]},
                              {"DocEntry": 77, "DocNum": 1637607, "CardCode": "COTRO", "Cancelled": "tNO", "DocumentLines": []}]}
    pg = {"items": [{"codigo": "PT-905", "preparado": 10, "lotes": []}], "fecha_guia": "2026-12-23"}
    sap_sl.ubicar_ov(o, pg, SL())
    assert o.sap_docentry == 5501 and pg["sap_lineas"] == {"PT-999": [0], "PT-905": [3]}
    from app.services import guia_datos as gd
    assert pg["sap_oc"] == "OC-0001-000001172" and gd.propuesta(o, pg)["oc"] == "OC-0001-000001172"  # V334
    body, lines = sap_sl.delivery_body(o, pg)
    assert lines[0]["BaseEntry"] == 5501 and lines[0]["BaseLine"] == 3
    pg["guia"] = {"comentario": "Mi comentario"}
    assert sap_sl.delivery_body(o, pg)[0]["Comments"] == "Mi comentario"


def test_v330_tipo_11_y_series_por_tipo(app, s, U):
    import pytest
    from app.services import guia_datos as gd
    from app.services.core import BusinessError
    assert "11" in gd.TIPOS_OPERACION
    with pytest.raises(BusinessError, match="solo va con la serie T001"):
        gd.guardar({}, {"tipo_operacion": "01", "serie": "T003"})
    with pytest.raises(BusinessError, match="T003"):
        gd.guardar({}, {"tipo_operacion": "11", "serie": "T001"})
    pg = gd.guardar({}, {"tipo_operacion": "11", "serie": "T003"})
    assert pg["guia"]["motivo"].startswith("Traslado entre establecimientos")
    assert gd.guardar({}, {"tipo_operacion": "01", "serie": "07"})["guia"]["serie"] == "07"
    assert gd._G({"motivo_codigo": "04"}).transporte["motivo_codigo"] == "04"


def test_v332_campos_de_la_preguia(app, s, U):
    import pytest
    from app.services import guia_datos as gd, guias_sunat
    from app.services.core import BusinessError
    pg = gd.guardar({}, {"tipo_operacion": "11", "serie": "T003", "motivo_otros": "Reposición a tienda"})
    assert pg["guia"]["motivo_codigo"] == "04"
    assert gd.guardar({}, {"tipo_operacion": "13"})["guia"]["motivo_codigo"] == "13"
    with pytest.raises(BusinessError):
        gd.guardar({}, {"tipo_documento": "99"})
    g = gd._G(dict(pg["guia"], transporte="publico"))
    metas = [{"nombre": "FEX_GR_IND_VH", "descripcion": "FEX GR IND VH M1 L", "valores": [("Y", "Sí"), ("N", "No")]},
             {"nombre": "FEX_GR_UM", "descripcion": "FEX GR UM PESO BRUTO", "valores": [("KGM", "KGM - kilogramo"), ("TNE", "Tonelada")]},
             {"nombre": "FEX_MOT_OT", "descripcion": "Motivo de traslado otros", "valores": []},
             {"nombre": "FEX_MOT", "descripcion": "Motivo de traslado", "valores": [("01", "Venta"), ("04", "Traslado entre establecimientos")]}]
    out = guias_sunat.campos_guia_remision(g, metas)
    assert out["U_FEX_GR_IND_VH"] == "Y" and out["U_FEX_GR_UM"] == "KGM"
    assert out["U_FEX_MOT_OT"] == "Reposición a tienda" and out["U_FEX_MOT"] == "04"
    g2 = gd._G({"transporte": "privado"})
    assert guias_sunat.campos_guia_remision(g2, metas[:1])["U_FEX_GR_IND_VH"] == "N"


def test_v333_fecha_de_entrega_propia(app, s, U):
    from app.services import guia_datos as gd, guias_sunat
    g = gd._G({"fecha_traslado": "2026-12-23", "fecha_entrega": "2026-12-24"})
    metas = [{"nombre": "FEX_GR_FEC_ENT", "descripcion": "FEX GR Fecha entrega", "valores": []},
             {"nombre": "FEX_GR_FEC_TR", "descripcion": "Fecha de inicio del traslado", "valores": []}]
    out = guias_sunat.campos_guia_remision(g, metas)
    assert out["U_FEX_GR_FEC_ENT"] == "2026-12-24" and out["U_FEX_GR_FEC_TR"] == "2026-12-23"
    assert gd.guardar({}, {"fecha_entrega": "2026-12-24"})["guia"]["fecha_entrega"] == "2026-12-24"


def test_v335_vacio_queda_vacio_y_un_solo_motivo(app, s, U, new_order):
    from app.services import guia_datos as gd
    o = new_order([("PT-905", 10)], dias=3)
    pg = gd.guardar({}, {"placa": "", "conductor_nombre": "", "licencia": "", "motivo_codigo": "01", "motivo_otros": "VENTAS"})
    d = gd.propuesta(o, pg)
    assert d["placa"] == "" and d["conductor_nombre"] == "" and d["licencia"] == ""
    assert d["motivo"] == "Venta" and d["motivo_otros"] == "VENTAS"
    assert gd.propuesta(o, gd.guardar({}, {"motivo_codigo": "04"}))["motivo"].startswith("Traslado entre")


def test_v336_tipo_de_cambio_explicado(app, s, U, new_order, monkeypatch):
    from app.services import guides, sap_sl
    from app.services.core import BusinessError
    o = new_order([("PT-905", 10)], dias=3)
    o.preguia = {"estado": "VALIDADA", "fecha_guia": "2026-12-23", "sap": {"estado": "POR_ENVIAR"}, "items": []}

    def boom(*a, **k):
        raise BusinessError("SAP respondió 400: Update the exchange rate")
    monkeypatch.setattr(sap_sl, "push_delivery", boom)
    r = guides.enviar_sap(U("asist.distribucion"), o, {})
    assert "tipo de cambio del 2026-12-23" in r["error"] and o.preguia["sap"]["estado"] == "POR_ENVIAR"


def test_v336_fecha_del_documento_es_hoy(app, s, U, new_order):
    from datetime import date as _d
    from app.services import sap_sl
    o = new_order([("PT-905", 10)], dias=3)
    o.sap_docentry = 1
    pg = {"items": [{"codigo": "PT-905", "preparado": 10, "lotes": []}], "fecha_guia": "2099-12-31"}
    body, _l = sap_sl.delivery_body(o, pg)
    assert body["DocDate"] == _d.today().isoformat() == body["TaxDate"]


def test_v338_indicador_vehiculo_con_valores_de_sap(app, s, U):
    from app.services import guia_datos as gd, guias_sunat
    metas = [{"nombre": "FEX_IND", "descripcion": "FEX GR Ind.VH M1-L",
              "valores": [("0", "Sin IndicadorTrasladoVehiculo"), ("1", "Con IndicadorTrasladoVehiculo")]}]
    assert guias_sunat.campos_guia_remision(gd._G({"transporte": "publico"}), metas)["U_FEX_IND"] == "1"
    assert guias_sunat.campos_guia_remision(gd._G({"transporte": "privado"}), metas)["U_FEX_IND"] == "0"


def test_v338_respaldo_sin_userfieldsmd(app, s, U):
    from app.services import guia_datos as gd, guias_sunat

    class SL:
        def get_all(self, path, params=None):
            if path == "UserFieldsMD":
                raise RuntimeError("403 sin permiso")
            return [{"DocEntry": 1, "U_EXX_MOTTRA": "01", "U_EXX_FECINI": None, "U_EXX_OTROS": "", "U_EXX_PLACA": "X",
                     "U_OTRO_RARO": "1"}]
    metas = guias_sunat._metas_entrega(SL())
    assert {m["nombre"] for m in metas} == {"EXX_MOTTRA", "EXX_FECINI", "EXX_OTROS", "EXX_PLACA"}
    # V399 (usuario 28-dic): la placa va solo con transporte privado
    g = gd._G({"motivo_codigo": "01", "fecha_traslado": "2026-12-23", "motivo_otros": "VENTA", "placa": "ABC",
               "transporte": "privado"})
    out = guias_sunat.campos_guia_remision(g, metas)
    assert {k: out[k] for k in ("U_EXX_MOTTRA", "U_EXX_FECINI", "U_EXX_OTROS", "U_EXX_PLACA")} == {
        "U_EXX_MOTTRA": "01", "U_EXX_FECINI": "2026-12-23", "U_EXX_OTROS": "VENTA", "U_EXX_PLACA": "ABC"}


def test_v339_transportista_privado_fijo_publico_nada(app, s, U):
    from app.services import guia_datos as gd, guias_sunat
    metas = [{"nombre": "EXX_CODTRA", "descripcion": "Código de transportista", "valores": []},
             {"nombre": "EXX_NOMTRA", "descripcion": "Nombre de transportista", "valores": []},
             {"nombre": "EXX_RUCTRA", "descripcion": "RUC del transportista", "valores": []},
             {"nombre": "EXX_DIRTRA", "descripcion": "Dirección de transportista", "valores": []}]
    out = guias_sunat.campos_guia_remision(gd._G({"transporte": "privado"}), metas)
    assert out == {"U_EXX_CODTRA": "P20517540341", "U_EXX_NOMTRA": "CORPORACION PRODUCTIVA SOCIEDAD ANONIMA CERRADA",
                   "U_EXX_RUCTRA": "20517540341", "U_EXX_DIRTRA": "AV. AVIACION NRO. 1560"}
    assert guias_sunat.campos_guia_remision(gd._G({"transporte": "publico", "transportista_nombre": "X"}), metas) == {}


def test_v341_corregir_campos_en_sap(app, s, U, new_order, monkeypatch):
    from app.services import guides, sap_sl
    o = new_order([("PT-905", 10)], dias=3)
    o.sap_docentry = 5501
    o.preguia = {"estado": "VALIDADA", "fecha_guia": "2026-12-23", "items": [{"codigo": "PT-905", "preparado": 10, "lotes": []}],
                 "sap": {"estado": "ENVIADA", "docentry": 900, "docnum": "1836389"}, "sap_oc": "OC-1"}
    enviado = {}

    class SL:
        cfg = {}

        def login(self): pass

        def logout(self): pass

        def get_all(self, path, params=None):
            if path == "UserFieldsMD":
                return [{"Name": "EXX_MOTTRA", "Description": "Motivo de Traslado"},
                        {"Name": "EXX_OTROS", "Description": "Motivo Traslado / Otros"}]
            return []

        def _req(self, m, url, body=None, **k):
            enviado.update(metodo=m, url=url, body=body)
            return {}
    monkeypatch.setattr(sap_sl, "ServiceLayer", SL)
    monkeypatch.setattr(sap_sl, "write_enabled", lambda cfg=None: None)
    c = guides.corregir_sap(U("asist.distribucion"), o, {"motivo_codigo": "01", "motivo_otros": "VENTA"})
    assert enviado["metodo"] == "PATCH" and enviado["url"] == "DeliveryNotes(900)"
    assert enviado["body"]["U_EXX_MOTTRA"] == "01" and enviado["body"]["U_EXX_OTROS"] == "VENTA"
    assert enviado["body"]["NumAtCard"] == "OC-1" and "Quantity" not in str(enviado["body"])
    assert o.preguia["sap"]["corregido_por"] and c


def test_v346_qa_guias(app, s, U, new_order, monkeypatch):
    import pytest
    from app.services import guides, sap_sl, guia_datos as gd
    from app.services.core import BusinessError
    o = new_order([("PT-905", 10)], dias=3)
    o.sap_docentry = 1
    # línea cerrada en SAP: error, nunca la posición de otro producto
    pg = {"items": [{"codigo": "PT-905", "preparado": 10, "lotes": []}], "fecha_guia": "2026-12-23", "sap_lineas": {"PT-999": [0]}}
    with pytest.raises(BusinessError, match="no está abierto"):
        sap_sl.delivery_body(o, pg)
    # OV de otro cliente con el mismo número: no se toma
    o.customer.codigo_sap = "CMIO"

    class SL:
        def _req(self, *a, **k):
            return {"value": [{"DocEntry": 77, "DocNum": 5, "CardCode": "COTRO", "Cancelled": "tNO", "DocumentLines": []}]}
    o.sap_docentry, o.sap_docnum = None, "5"
    assert sap_sl.ubicar_ov(o, {}, SL()) is None and o.sap_docentry is None
    # tipo 11 siempre con motivo 04
    assert gd.guardar({}, {"tipo_operacion": "11", "serie": "T003", "motivo_codigo": "01"})["guia"]["motivo_codigo"] == "04"
    # cambio de fecha: también las fechas de traslado y entrega guardadas
    pg2 = {"guia": {"fecha_traslado": "2026-12-23", "fecha_entrega": "2026-12-23"}}
    guides._fechas_guia(pg2, "2026-12-26")
    assert pg2["guia"]["fecha_traslado"] == pg2["guia"]["fecha_entrega"] == "2026-12-26"
    # doble envío: una guía «enviando» no se vuelve a enviar
    from app.models import now
    o.preguia = {"estado": "VALIDADA", "fecha_guia": "2026-12-23", "items": [],
                 "sap": {"estado": "ENVIANDO", "enviando_ts": now().isoformat(timespec="seconds")}}
    with pytest.raises(BusinessError, match="se está enviando"):
        guides.enviar_sap(U("asist.distribucion"), o, {})


def test_v358_consolidado_automatico_al_buscar(app, s, U, new_order):
    from .test_web import login
    o1 = new_order([("PT-905", 10)], dias=3)
    o2 = new_order([("PT-905", 5)], dias=3)
    s.commit()
    c = app.test_client(); login(c, "jefe.operaciones")
    h = c.get(f"/ov/?buscar={o1.customer.nombre.split()[0]}").get_data(as_text=True)
    assert "Consolidado de las OV con la misma fecha" in h and f"{o1.numero}: 10.00" in h


def test_v384_consolidado_a_la_vista_en_la_lista_y_en_otra_pagina(app, s, U, new_order):
    from .test_web import login
    o1 = new_order([("PT-905", 10)], dias=3)
    new_order([("PT-905", 5)], dias=3)
    s.commit()
    c = app.test_client(); login(c, "jefe.operaciones")
    nombre = o1.customer.nombre.split()[0]
    h = c.get(f"/ov/?buscar={nombre}&por=1&page=2").get_data(as_text=True)
    ancla = f"dia-{o1.fecha_compromiso:%Y%m%d}"
    assert "Consolidado por fecha de despacho" in h and f'href="#{ancla}"' in h and f'id="{ancla}"' in h
    assert "ver consolidado del día" in h


def test_v389_subida_en_el_consolidado_y_reporte_de_ov_nuevas(app, s, U, new_order):
    from .test_web import login
    o1 = new_order([("PT-905", 10)], dias=1)
    new_order([("PT-905", 5)], dias=1)
    s.commit()
    c = app.test_client(); login(c, "jefe.operaciones")
    h = c.get(f"/ov/?buscar={o1.customer.nombre.split()[0]}").get_data(as_text=True)
    assert "🆕 subida" in h and "Reporte de OV nuevas y cambios" in h
    r = c.get("/almacen/cambios-sap-ov").get_data(as_text=True)
    assert "OV nuevas" in r and o1.numero in r and "de última hora" in r
