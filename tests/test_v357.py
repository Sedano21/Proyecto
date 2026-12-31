"""V357 (23-dic-2026): liquidación automática en SAP desde el parte, como en el video de la asistente (orden de
fabricación con la lista de materiales, mano de obra = horas, empaques redondeados, almacén con stock, liberar,
emisión con lotes tipo 10, recibo con lote PT tipo 19, cerrar). Datos ficticios; SAP simulado."""
from datetime import date, datetime, timedelta

import pytest

from app.models import ProductionReport, StockLot
from app.services import liquidacion_sap as lsap
from app.services import sap_sl
from app.services.core import BusinessError, set_param


class SLFicticio:
    cfg = {"company": "DEMO"}

    def __init__(self):
        self.llamadas = []

    def login(self):
        pass

    def logout(self):
        pass

    def get_all(self, path, params=None):
        tabla = (params or {}).get("$filter", "")
        if path == "UserFieldsMD" and "OWOR" in tabla:
            return [{"Name": "TURNO", "Description": "Turno de Producción",
                     "ValidValuesMD": [{"Value": "1", "Description": "TURNO 01"}, {"Value": "2", "Description": "TURNO 02"}]},
                    {"Name": "OPER", "Description": "Cantidad de operarios",
                     "ValidValuesMD": [{"Value": "03", "Description": "03"}, {"Value": "04", "Description": "04"}]},
                    {"Name": "HORAS", "Description": "Cantidad de horas"},
                    {"Name": "RECURSO", "Description": "Recurso de Producción",
                     "ValidValuesMD": [{"Value": "0", "Description": "SELECCIONAR CAMPO"},
                                       {"Value": "10", "Description": "ENVASADO MANUAL"}]},
                    {"Name": "PROC", "Description": "Proceso",
                     "ValidValuesMD": [{"Value": "5", "Description": "ENVASADO MANUAL"},
                                       {"Value": "1", "Description": "SELECCION AUTOMATICA"}]}]
        if path == "UserFieldsMD":
            return [{"Name": "EXX_TIPOOPER", "Description": "Tipo Operación"}]
        return []

    def _req(self, metodo, url, body=None, **k):
        self.llamadas.append((metodo, url, body))
        if url.startswith("ProductTrees("):
            return {"TreeCode": "PT-905", "Quantity": 1, "Warehouse": "ALM-001", "ProductTreeLines": [
                {"ItemCode": "MP-905", "Quantity": 5, "Warehouse": "ALM-003", "ItemType": "pit_Item", "ItemName": "MP FICTICIA"},
                {"ItemCode": "EN-905", "Quantity": 0.25, "Warehouse": "ALM-001", "ItemType": "pit_Item", "ItemName": "SOBREEMPAQUE"},
                {"ItemCode": "RE-004", "Quantity": 0.000833, "Warehouse": "ALM-001", "ItemType": "pit_Resource",
                 "ItemName": "MANO DE OBRA / PROCESO"},
                {"ItemCode": "RE-008", "Quantity": 1, "Warehouse": "ALM-001", "ItemType": "pit_Resource", "ItemName": "COSTO CIF"}]}
        if url.startswith("Items('MP-905')"):
            return {"ManageBatchNumbers": "tYES", "InventoryUOM": "KILOGRAMO",
                    "ItemWarehouseInfoCollection": [{"WarehouseCode": "ALM-003", "InStock": 1000, "Committed": 0}]}
        if url.startswith("Items('EN-905')"):
            return {"ManageBatchNumbers": "tNO", "InventoryUOM": "UNIDAD",
                    "ItemWarehouseInfoCollection": [{"WarehouseCode": "ALM-001", "InStock": 5, "Committed": 0},
                                                    {"WarehouseCode": "EXT-002", "InStock": 900, "Committed": 0}]}
        if metodo == "POST" and url == "ProductionOrders":
            return {"AbsoluteEntry": 77, "DocumentNumber": 3120999,
                    "ProductionOrderLines": [{"LineNumber": i} for i in range(len(body["ProductionOrderLines"]))]}
        if metodo == "POST":
            return {"DocEntry": 500 + len(self.llamadas), "DocNum": 2700000 + len(self.llamadas)}
        return {}


def _parte(s):
    r = ProductionReport(linea="R1", maquina="MANUAL", tipo="ENVASADO", fecha=date.today(), product_code="PT-905",
                         peso_entrada_kg=630, unidades=126, horas=1.5, operarios=3, turno="TURNO 1", mp_codigo="MP-905",
                         lote="LOTEMP1", lote_pt="LOTEPT1", fv_pt=date.today() + timedelta(days=365), estado="PENDIENTE",
                         fin_ts=datetime.now())
    s.add(r)
    s.commit()
    return r


def test_vista_previa_segun_el_video(app, s, U):
    r = _parte(s)
    v = lsap.armar(r, SLFicticio(), usuario=U("jefe.produccion"))
    lin = {f["code"]: f for f in v["lineas"]}
    assert lin["MP-905"]["cantidad"] == 630 and lin["MP-905"]["lotes"] == [{"lote": "LOTEMP1", "cantidad": 630}]
    assert lin["EN-905"]["cantidad"] == 32 and lin["EN-905"]["almacen"] == "EXT-002"  # 31,5 → 32; ALM-001 no alcanza
    assert lin["RE-004"]["cantidad"] == 1.5 and lin["RE-008"]["cantidad"] == 126  # horas reales; CIF = unidades
    assert v["udf"] == {"U_TURNO": "1", "U_OPER": "03", "U_HORAS": 1.5, "U_RECURSO": "10", "U_PROC": "5"}
    assert not v["errores"] and v["campo_tipo_salida"] == "U_EXX_TIPOOPER"


def test_crear_la_liquidacion_completa(app, s, U, monkeypatch):
    r = _parte(s)
    sl = SLFicticio()
    monkeypatch.setattr(sap_sl, "write_enabled", lambda cfg=None: None)
    h = lsap.crear(U("jefe.produccion"), r, {}, sl=sl)
    s.commit()
    pasos = [(m, u.split("(")[0]) for m, u, _b in sl.llamadas if m in ("POST", "PATCH")]
    assert pasos == [("POST", "ProductionOrders"), ("PATCH", "ProductionOrders"), ("POST", "InventoryGenExits"),
                     ("POST", "InventoryGenEntries"), ("PATCH", "ProductionOrders")]
    salida = next(b for m, u, b in sl.llamadas if u == "InventoryGenExits")
    entrada = next(b for m, u, b in sl.llamadas if u == "InventoryGenEntries")
    assert salida["U_EXX_TIPOOPER"] == "10" and entrada["U_EXX_TIPOOPER"] == "19"
    assert salida["DocumentLines"][0]["BatchNumbers"] == [{"BatchNumber": "LOTEMP1", "Quantity": 630}]
    assert entrada["DocumentLines"][0]["BatchNumbers"][0]["BatchNumber"] == "LOTEPT1"
    assert r.of == "3120999" and r.estado == "LIQUIDADO" and h["cerrada"]["ok"]
    with pytest.raises(BusinessError, match="ya se liquidó"):
        lsap.crear(U("jefe.produccion"), r, {}, sl=sl)


def test_reintento_sigue_desde_lo_creado(app, s, U, monkeypatch):
    r = _parte(s)
    sl = SLFicticio()
    monkeypatch.setattr(sap_sl, "write_enabled", lambda cfg=None: None)
    original = sl._req

    def falla_recibo(m, url, body=None, **k):
        if m == "POST" and url == "InventoryGenEntries":
            raise BusinessError("SAP respondió 400: lote ficticio")
        return original(m, url, body, **k)
    sl._req = falla_recibo
    with pytest.raises(BusinessError):
        lsap.crear(U("jefe.produccion"), r, {}, sl=sl)
    assert r.indicadores["liq_auto"]["orden"]["docnum"] == 3120999 and "error" in r.indicadores["liq_auto"]
    sl._req = original
    lsap.crear(U("jefe.produccion"), r, {}, sl=sl)
    assert [u for m, u, _b in sl.llamadas if m == "POST"].count("ProductionOrders") == 1  # no se duplica la orden
    assert r.estado == "LIQUIDADO"


def test_pantallas(app, s, U):
    from .test_web import login
    r = _parte(s)
    c = app.test_client(); login(c, "jefe.produccion")
    assert "Revisar y liquidar en SAP" in c.get(f"/produccion/parte/{r.id}").get_data(as_text=True)
    h = c.get(f"/produccion/parte/{r.id}/liquidacion-sap").get_data(as_text=True)
    assert "Liquidación en SAP · parte" in h and "LOTEPT1" in h


def test_v360_al_finalizar_se_abre_la_liquidacion(app, s, U, monkeypatch):
    from app.views import produccion_mb2
    from app.services import parte as ptsvc
    from .test_web import csrf, login
    r = _parte(s)
    r.fin_ts = None
    s.commit()
    monkeypatch.setattr(ptsvc, "finish", lambda user, x, datos: x)
    c = app.test_client(); login(c, "jefe.produccion")
    url = f"/produccion/parte/{r.id}"
    resp = c.post(url, data={"_csrf": csrf(c, url), "accion": "finalizar"})
    assert resp.status_code == 302 and resp.headers["Location"].endswith(f"/produccion/parte/{r.id}/liquidacion-sap")


def test_v362_corregir_en_la_pantalla_y_se_guarda(app, s, U, monkeypatch):
    r = _parte(s)
    sl = SLFicticio()
    monkeypatch.setattr(sap_sl, "write_enabled", lambda cfg=None: None)
    v = lsap.armar(r, sl, {"unidades": "120", "cant_1": "30", "lote_pt": "LOTEPT2"}, U("jefe.produccion"))
    lin = {f["code"]: f for f in v["lineas"]}
    assert v["cantidad"] == 120 and lin["EN-905"]["cantidad"] == 30 and lin["MP-905"]["cantidad"] == 600
    lsap.crear(U("jefe.produccion"), r, {"unidades": "120", "lote_pt": "LOTEPT2"}, sl=sl)
    assert r.unidades == 120 and r.lote_pt == "LOTEPT2"
    entrada = next(b for m, u, b in sl.llamadas if u == "InventoryGenEntries")
    assert entrada["DocumentLines"][0]["Quantity"] == 120 and entrada["DocumentLines"][0]["BatchNumbers"][0]["BatchNumber"] == "LOTEPT2"


def test_v361_envasado_exige_datos_para_liquidar(app, s, U):
    from datetime import datetime as _dt
    from app.services import parte as ptsvc
    from app.services.core import BusinessError as _BE
    from app.services.core import set_param as _sp
    _sp("parte_envasado_datos_liquidacion", True)  # V386 (usuario 28-dic): por defecto ya no es obligatorio; aquí se prueba encendido
    r = ProductionReport(linea="R1", tipo="ENVASADO", fecha=date.today(), product_code="PT-905", peso_entrada_kg=100,
                         estado="EN PROCESO", hora_inicio="08:00", inicio_ts=_dt.now() - timedelta(hours=1))
    s.add(r)
    s.commit()
    with pytest.raises(_BE, match="falta: lote PT, vencimiento del PT, lote MP, turno"):
        ptsvc.finish(U("jefe.produccion"), r, {"operarios": "3", "unidades": "10"})


def test_v386_finalizar_sin_datos_y_la_liquidacion_lista_lo_que_falta(app, s, U):
    from datetime import datetime as _dt
    from app.services.core import param
    from .test_web import login
    assert param("parte_envasado_datos_liquidacion", False) is False  # ya no es obligatorio al finalizar
    r = ProductionReport(linea="R1", tipo="ENVASADO", fecha=date.today(), product_code="PT-905", peso_entrada_kg=100,
                         estado="EN PROCESO", hora_inicio="08:00", inicio_ts=_dt.now() - timedelta(hours=1))
    s.add(r)
    s.commit()
    c = app.test_client(); login(c, "jefe.produccion")
    html = c.get(f"/produccion/parte/{r.id}").get_data(as_text=True)
    assert html.count("Opcional por ahora") == 1  # el bloque sale una sola vez (antes, una vez por cada defecto)
    p = _parte(s)
    p.lote_pt, p.fv_pt, p.lote = "", None, ""
    s.commit()
    v = lsap.armar(p, SLFicticio(), usuario=U("jefe.produccion"))
    assert "lote_pt" in v["faltan"] and "fv_pt" in v["faltan"] and "lote_mp" in v["faltan"]
    assert any("lote PT" in e for e in v["errores"]) and any("vencimiento" in e for e in v["errores"])


def test_v393_almacen_de_cada_componente_como_en_sap(app, s, U):
    r = _parte(s)
    v = lsap.armar(r, SLFicticio(), usuario=U("jefe.produccion"))
    con = [f for f in v["lineas"] if f["almacenes"]]
    assert con and all({"codigo", "disponible", "stock", "comprometido"} <= set(w) for f in con for w in f["almacenes"])
    f = con[-1]
    otro = next((w["codigo"] for w in f["almacenes"] if w["codigo"] != f["almacen"]), None)
    if otro:  # el almacén elegido manda (sin aviso de «no tiene stock»)
        v2 = lsap.armar(r, SLFicticio(), {f"alm_{f['i']}": otro}, U("jefe.produccion"))
        assert next(x for x in v2["lineas"] if x["i"] == f["i"])["almacen"] == otro


def test_v393_otros_campos_del_panel_con_opciones_de_sap(app, s, U, monkeypatch):
    r = _parte(s)
    campos = [{"nombre": "U_TURNO", "descripcion": "Turno de Producción", "valores": [("1", "TURNO 01"), ("2", "TURNO 02")]},
              {"nombre": "U_DESMPRE", "descripcion": "Desmedro Pre-Limpia", "valores": []},
              {"nombre": "U_MOTDES", "descripcion": "Motivo de Desmontaje", "valores": [("0", "SELECCIONAR")]},
              {"nombre": "U_NOUSAR", "descripcion": "NO USAR Selección automática", "valores": []}]
    monkeypatch.setattr(lsap, "campos_usuario", lambda sl, t: campos if t == "OWOR" else [])
    v = lsap.armar(r, SLFicticio(), {"U_DESMPRE": "1.5", "U_MOTDES": "9", "U_NOUSAR": "x"}, U("jefe.produccion"))
    assert v["udf"].get("U_DESMPRE") == "1.5" and "U_NOUSAR" not in v["udf"]
    assert any("Motivo de Desmontaje" in e for e in v["errores"])  # 9 no es una opción de SAP


def test_v394_boton_de_liquidar_en_la_lista_de_partes(app, s, U):
    from .test_web import login
    r = _parte(s)
    c = app.test_client(); login(c, "jefe.produccion")
    h = c.get(f"/produccion/partes?f_desde={r.fecha.isoformat()}&f_hasta={r.fecha.isoformat()}").get_data(as_text=True)
    assert f'/produccion/parte/{r.id}/liquidacion-sap' in h  # en la tarjeta de cada parte terminado
    r.indicadores = dict(r.indicadores or {}, liq_sap={"ts": "2026-12-28T10:00:00", "of": "3120999", "minutos": 30, "con_hora": True})
    s.commit()
    h = c.get(f"/produccion/parte/{r.id}").get_data(as_text=True)
    assert "Revisar y liquidar en SAP" not in h  # ya liquidado: no se ofrece otra vez


def test_v396_recurso_proceso_y_registrado_por_desde_el_parte(app, s, U, monkeypatch):
    r = _parte(s)
    r.linea, r.maquina, r.user_id = "R1", "R1", U("jefe.produccion").id
    s.commit()
    campos = [{"nombre": "U_REC", "descripcion": "Recurso de Producción",
               "valores": [("0", "SELECCIONAR CAMPO"), ("1", "RAUMAK 1"), ("3", "RAUMAK 1 Y 2"), ("10", "ENVASADO MANUAL")]},
              {"nombre": "U_PRO", "descripcion": "Proceso",
               "valores": [("1", "SELECCION AUTOMATICA"), ("4", "ENVASADO AUTOMATICO"), ("5", "ENVASADO MANUAL")]},
              {"nombre": "U_REG", "descripcion": "Registrado por",
               "valores": [("10", "OTRA PERSONA"), ("19", U("jefe.produccion").nombre.upper())]}]
    monkeypatch.setattr(lsap, "campos_usuario", lambda sl, t: campos if t == "OWOR" else [])
    v = lsap.armar(r, SLFicticio(), usuario=U("sistemas"))
    assert v["udf"]["U_REC"] == "1" and v["udf"]["U_PRO"] == "4"  # RAUMAK 1 · ENVASADO AUTOMATICO, sin escribirlo
    assert v["udf"]["U_REG"] == "19"  # quien registró el parte


def test_v397_horas_reales_desde_la_liquidacion(app, s, U, monkeypatch):
    from app.services import parte as ptsvc
    r = _parte(s)
    r.hora_inicio, r.hora_fin, r.refrigerio_min = "10:15", "10:18", 0
    r.inicio_ts = datetime.combine(r.fecha, datetime.strptime("10:15", "%H:%M").time())
    r.fin_ts = datetime.combine(r.fecha, datetime.strptime("10:18", "%H:%M").time())
    ptsvc.compute(r)
    s.commit()
    campos = [{"nombre": "U_HORAS", "descripcion": "Cantidad de horas", "valores": []}]
    monkeypatch.setattr(lsap, "campos_usuario", lambda sl, t: campos if t == "OWOR" else [])
    v = lsap.armar(r, SLFicticio(), usuario=U("jefe.produccion"))
    assert v["corto"] is not None  # avisa: se registró a destiempo
    v = lsap.armar(r, SLFicticio(), {"hora_inicio": "07:30", "hora_fin": "10:18"}, U("jefe.produccion"))
    assert v["horas"] == 2.8 and v["udf"]["U_HORAS"] == 2.8  # 07:30–10:18 = 2 h 48 min
    lsap._aplicar_cambios(U("jefe.produccion"), r, {"hora_inicio": "07:30", "hora_fin": "10:18"})
    s.commit()
    assert r.hora_inicio == "07:30" and r.horas == 2.8 and ptsvc.duracion_corta(r) is None


def test_v426_recalcular_y_crear_con_error_guardan_lo_escrito(app, s, U, monkeypatch):
    from .test_web import csrf, login
    r = _parte(s)
    r.lote_pt, r.fv_pt = "", None
    s.commit()
    c = app.test_client(); login(c, "jefe.produccion")
    url = f"/produccion/parte/{r.id}/liquidacion-sap"
    resp = c.post(url, data={"_csrf": csrf(c, url), "accion": "recalcular", "lote_pt": "LOTE426", "fv_pt": "2027-12-31"})
    assert resp.status_code == 302 and "lote_pt=LOTE426" in resp.headers["Location"]
    s.expire_all()
    assert r.lote_pt == "LOTE426" and r.fv_pt.isoformat() == "2027-12-31"
    # «Crear» que falla por otro motivo: lo escrito igual queda guardado
    monkeypatch.setattr(lsap, "crear", lambda *a, **k: (_ for _ in ()).throw(BusinessError("falta stock de EN-097")))
    resp = c.post(url, data={"_csrf": csrf(c, url), "lote_pt": "LOTE427"})
    s.expire_all()
    assert resp.status_code == 302 and r.lote_pt == "LOTE427"


def test_revision_no_guarda_en_parte_sin_terminar_o_liquidado(app, s, U):
    from .test_web import csrf, login
    r = _parte(s)
    r.lote_pt, fin = "ORIG", r.fin_ts
    r.fin_ts = None
    s.commit()
    c = app.test_client(); login(c, "jefe.produccion")
    url = f"/produccion/parte/{r.id}/liquidacion-sap"
    c.post(url, data={"_csrf": csrf(c, url), "accion": "recalcular", "lote_pt": "NUEVO"})
    s.expire_all()
    assert r.lote_pt == "ORIG"
    r.fin_ts, r.indicadores = fin, {"liq_auto": {"cerrada": {"ok": True}}}
    s.commit()
    c.post(url, data={"_csrf": csrf(c, url), "accion": "recalcular", "lote_pt": "NUEVO"})
    s.expire_all()
    assert r.lote_pt == "ORIG"
