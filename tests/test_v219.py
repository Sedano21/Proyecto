"""V219 (17-dic-2026): la pre-guía propone y envía a SAP lo que la asistente escribe a mano: serie, tipo de operación,
motivo, transporte, conductor, placa, fecha de traslado y OC; correlativo único de la guía interna 001. Ficticio."""
from datetime import date, timedelta

import pytest

from app.services import guia_datos as gd
from app.services.core import BusinessError, param, set_param

from .test_v10 import FakeSL
from .test_v12 import _route


class _SL(FakeSL):
    def get_all(self, path, params=None):
        if path == "DeliveryNotes":
            serie = "0001" if "0001" in str(params) else "T001"
            return [{"DocEntry": 1, "FolioPrefixString": serie, "Series": 55 if serie == "T001" else 66,
                     "U_EXX_TIPOOPER": "01", "DocumentLines": [{"U_EXX_TIPOOPER": "01"}]}]
        if path == "UserFieldsMD":
            return [{"Name": "PLACA", "Description": "Placa del vehículo", "ValidValuesMD": []},
                    {"Name": "CONDUC", "Description": "Nombre del conductor", "ValidValuesMD": []},
                    {"Name": "MODTRA", "Description": "Modalidad de transporte",
                     "ValidValuesMD": [{"Value": "01", "Description": "Público"}, {"Value": "02", "Description": "Privado"}]},
                    {"Name": "FECTRA", "Description": "Fecha de inicio de traslado", "ValidValuesMD": []}]
        return []

    def _req(self, method, path, body=None, headers=None):
        self.llamadas.append((method, path, body, headers))
        return {"DocEntry": 9, "DocNum": 3009} if path == "DeliveryNotes" else {}


def _lista(s, U, cust):
    from app.services import guides
    from app.services import orders as osvc
    r, o = _route(s, U, cust)
    o.sap_docentry, o.sap_docnum, o.oc_numero = 77, "900077", "OC-FICT-1"
    o.lines[0].preparado = 5
    osvc.finish_preparation(o, U("coord.almacen"))
    return r, o, guides


def test_propuesta_y_envio_a_sap(s, U, cust):
    r, o, guides = _lista(s, U, cust)
    d = gd.propuesta(o)
    assert d["tipo_operacion"] == "01" and d["serie"] == "T001" and d["transporte"] == "privado"
    assert d["placa"] == r.vehicle.placa and d["conductor_nombre"] == r.driver.nombre and d["oc"] == "OC-FICT-1"
    nueva = (date.today() + timedelta(days=2)).isoformat()
    guides.review(U("coord.distribucion"), o, {"fecha_traslado": nueva, "serie": "T001", "tipo_operacion": "01"})
    guides.validate(U("coord.distribucion"), o, True, "ok")
    sl = _SL()
    sap = guides.try_push(o, U("coord.distribucion"), sl)
    m, p, body, _ = [x for x in sl.llamadas if x[1] == "DeliveryNotes"][-1]
    assert m == "POST" and body["Series"] == 55 and body["U_EXX_TIPOOPER"] == "01"
    assert body["U_PLACA"] == r.vehicle.placa and body["U_CONDUC"] == r.driver.nombre and body["U_MODTRA"] == "02"
    assert body["U_FECTRA"] == nueva and body["NumAtCard"] == "OC-FICT-1" and "FolioNumber" not in body
    assert sap["docnum"] == "3009" and sap["serie"] == "T001"


def test_guia_interna_001_correlativo_unico(s, U, cust):
    r, o, guides = _lista(s, U, cust)
    o.modalidad_entrega = "RECOJO"
    assert gd.propuesta(o)["serie"] == "0001"  # V387 (usuario 28-dic): la guía interna en SAP es la serie 0001
    guides.validate(U("coord.distribucion"), o, True, "ok")
    sap = guides.try_push(o, U("coord.distribucion"), _SL())
    assert sap["estado"] == "PENDIENTE" and "Nro SUNAT" in sap["error"]  # sin número en SAP ni en el módulo
    set_param("guia_interna_ultimo", 120, U("sistemas"))
    sl = _SL()
    sap = guides.try_push(o, U("coord.distribucion"), sl)
    body = [x for x in sl.llamadas if x[1] == "DeliveryNotes"][-1][2]
    assert body["FolioPrefixString"] == "0001" and body["FolioNumber"] == 121 and body["Series"] == 66
    assert sap["estado"] == "ENVIADA" and param("guia_interna_ultimo") == 121


def test_muestra_queda_pendiente_y_series_validas(s, U, cust):
    r, o, guides = _lista(s, U, cust)
    o.tipo_venta = "Muestra comercial"
    assert gd.propuesta(o)["tipo_operacion"] == "13" and gd.propuesta(o)["motivo"] == "Otros"  # V340: 13 = Otros, como SAP
    with pytest.raises(BusinessError, match="Serie"):
        gd.guardar({}, {"serie": "X99"})
    guides.validate(U("coord.distribucion"), o, True, "ok")
    sap = guides.try_push(o, U("coord.distribucion"), _SL())
    assert sap["estado"] == "PENDIENTE" and "muestra" in sap["error"].lower()


class _SLConUltima(_SL):
    """V387: SAP ya tiene guías internas 0001 hasta la 28790."""

    def get_all(self, path, params=None):
        if path == "DeliveryNotes" and "FolioNumber desc" in str(params):
            return [{"DocEntry": 7, "FolioNumber": 28790}]
        return super().get_all(path, params)


def test_v387_guia_interna_numero_de_sap_venta_peso_y_almacen(s, U, cust):
    r, o, guides = _lista(s, U, cust)
    o.modalidad_entrega = "RECOJO"
    d = gd.propuesta(o)
    assert d["serie"] == "0001" and d["transporte"] == "publico" and d["motivo_otros"] == "VENTA"
    assert gd.proximo_interna(_SLConUltima()) == 28791  # el que sigue según SAP
    pg = dict(o.preguia or {})
    gd.guardar(pg, {"almacen": "EXT-002", "peso": "9.84", "motivo_otros": ""})
    o.preguia = pg
    from app.services import sap_sl
    body, lines = sap_sl.delivery_body(o, o.preguia)
    assert lines and all(x["WarehouseCode"] == "EXT-002" for x in lines)
    d = gd.propuesta(o)
    assert d["peso"] == "9.84" and d["motivo_otros"] == ""  # lo vaciado queda vacío
    import pytest
    with pytest.raises(Exception):
        gd.guardar(dict(pg), {"transporte": "recojo"})  # solo público o privado


class _SLConDocnum(_SL):
    """V391: la última guía interna 0001-28790 es el documento 1901929 de la serie 66 de SAP."""

    def login(self):
        return None

    def logout(self):
        return None

    def get_all(self, path, params=None):
        p = str(params)
        if path == "DeliveryNotes" and "FolioNumber desc" in p:
            return [{"DocEntry": 7, "DocNum": 1901929, "Series": 66, "FolioNumber": 28790}]
        return super().get_all(path, params)


def test_v391_numero_de_documento_que_sigue_y_serie_primero(app, s, U, cust):
    leido = gd.leer_interna_sap(_SLConDocnum())
    assert leido == {"folio": 28790, "docnum": 1901929}  # los de la última guía interna
    pg = {}
    gd.guardar(pg, {"docnum": "1901930", "docnum_sugerido": "1901930"})
    assert pg["guia"]["docnum"] == ""  # sin cambiar: lo pone SAP
    gd.guardar(pg, {"docnum": "1901931", "docnum_sugerido": "1901930"})
    assert pg["guia"]["docnum"] == "1901931"  # la encargada lo corrigió
    assert gd.proximo_interna(None, leido) == 28791
    from flask import render_template_string
    with app.test_request_context():
        h = render_template_string("{% include '_guia_campos.html' %}", gd={"serie": "0001", "transporte": "publico"},
                                   gd_series=gd.SERIES, gd_tipos=gd.TIPOS_OPERACION, gd_motivos=gd.MOTIVOS_TRASLADO,
                                   gd_docs=gd.TIPOS_DOCUMENTO, gd_transportes=gd.TRANSPORTES, gd_almacenes=[],
                                   numero_sugerido=28791, docnum_sugerido=1901930)
    assert h.index('name="serie"') < h.index('name="tipo_operacion"')  # la serie va antes del tipo de operación
    assert 'value="1901930"' in h and 'value="28791"' in h


def test_v399_publico_no_envia_chofer_y_preguia_lee_numero(app, s, U, cust, monkeypatch):
    # V403: con transporte público las casillas vienen en blanco (no las de nuestras rutas); lo escrito sí se guarda y envía
    r, o, guides = _lista(s, U, cust)
    pg = dict(o.preguia or {})
    gd.guardar(pg, {"transporte": "publico"})
    o.preguia = pg
    d = gd.propuesta(o)
    assert d["placa"] == "" and d["conductor_nombre"] == "" and d["licencia"] == "" and d["marca"] == ""
    pg = dict(o.preguia)
    gd.guardar(pg, {"transporte": "publico", "placa": "ABC-123"})
    o.preguia = pg
    assert gd.propuesta(o)["placa"] == "ABC-123" and gd._G({"transporte": "publico", "placa": "ABC-123"}).placa == "ABC-123"
    from app.services import sap_sl
    monkeypatch.setattr(sap_sl, "configured", lambda: True)
    monkeypatch.setattr(sap_sl, "ServiceLayer", lambda: _SLConDocnum())
    gd._CACHE_INTERNA.update(ts=0.0, dato=None)
    sug = gd.sugerencias_interna()
    assert sug["numero"] == 28791 and sug["docnum"] == 1901930 and not sug["error"]


def test_v406_preguias_dice_ya_guiada_y_faltante_por_picar(app, s, U, cust):
    from app.models import SapMovement
    from app.services import guides as gsvc
    from app.services.sap_sl import docnum_de
    r, o, guides = _lista(s, U, cust)
    n = docnum_de(o)
    if n:
        s.add(SapMovement(clave=f"GUIA:99:{o.id}", tipo="GUIA", docentry=99, documento="T001-36515", ov_numero=n,
                          product_code=o.lines[0].product_code, cantidad=1, fecha=o.fecha_compromiso))
        s.commit()
        assert "T001-36515" in gsvc.guias_de(o)
    assert all("por_picar" in x for x in gsvc.registro_picking(o))


def test_v414_v415_comentario_con_campamento_y_campos_verificados(s, U, cust):
    r, o, guides = _lista(s, U, cust)
    o.comentarios = "CAMPAMENTO FICTICIO NORTE"
    guides.validate(U("coord.distribucion"), o, True, "ok")
    sl = _SL()
    sap = guides.try_push(o, U("coord.distribucion"), sl)
    body = [x for x in sl.llamadas if x[1] == "DeliveryNotes"][-1][2]
    assert body["Comments"].startswith("Basado en Pedidos de cliente") and "CAMPAMENTO FICTICIO NORTE" in body["Comments"]
    # SAP (simulado) no devolvió los campos al leerla: se completan con un PATCH y queda dicho
    parches = [x for x in sl.llamadas if x[0] == "PATCH" and x[1] == "DeliveryNotes(9)"]
    assert parches and "U_PLACA" in parches[0][2]
    assert sap["verif"]["faltaban"] and sap["verif"]["enviados"] >= 1


def test_v415_comentario_de_la_ov_en_sap(s, U, cust):
    r, o, guides = _lista(s, U, cust)
    guides.validate(U("coord.distribucion"), o, True, "ok")

    class _SL2(_SL):
        def _req(self, method, path, body=None, headers=None):
            if method == "GET" and path.startswith("Orders("):
                return {"Comments": "CAMPAMENTO FICTICIO SUR - ENTREGAR EN ALMACÉN 2"}
            return super()._req(method, path, body, headers)
    sl = _SL2()
    guides.try_push(o, U("coord.distribucion"), sl)
    body = [x for x in sl.llamadas if x[1] == "DeliveryNotes" and x[0] == "POST"][-1][2]
    assert "CAMPAMENTO FICTICIO SUR - ENTREGAR EN ALMACÉN 2" in body["Comments"]


def test_v424_siguiente_ov_del_despacho_y_lista_por_dia(app, s, U, cust):
    r, o, guides = _lista(s, U, cust)
    guides.validate(U("coord.distribucion"), o, True, "ok")
    s.commit()
    assert guides.siguiente_por_enviar(o) is None  # sola en su despacho
    from .test_web import login
    c = app.test_client(); login(c, "coord.distribucion")
    html = c.get("/distribucion/preguias").get_data(as_text=True)
    assert "Guías del " in html and "✎ Cambiar" in html and "Acciones" in html
    html = c.get(f"/distribucion/preguia/{o.id}?cambiar=1").get_data(as_text=True)
    assert "<details open" in html


def test_revision_igual_compara_bien():
    from app.services.sap_sl import _igual
    assert not _igual("1", "10") and not _igual(None, "0") and not _igual("Transporte público", "Transporte")
    assert _igual("2026-12-29T00:00:00Z", "2026-12-29") and _igual("120.0", "120") and _igual("01", "01")
