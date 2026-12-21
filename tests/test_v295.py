"""V295: vista previa de la guía como se enviaría a SAP, sin enviarla."""
from datetime import date, timedelta


def test_vista_previa_no_envia_y_avisa_lo_que_falta(app, s, U, cust, monkeypatch):
    from app.services import guia_vista_previa as gvp, sap_sl
    from .test_v18 import _preguia
    from .test_web import login
    r, o = _preguia(s, U, cust)
    it = dict(o.preguia["items"][0], preparado=5, lotes=[{"lote": "L-DEMO", "cantidad": 5}])
    o.preguia = dict(o.preguia, fecha_guia=(date.today() + timedelta(days=1)).isoformat(), items=[it])
    llamado = []
    monkeypatch.setattr(sap_sl.ServiceLayer, "_req", lambda *a, **k: llamado.append(a) or {})
    o.sap_docentry, o.sap_docnum = None, ""
    s.commit()
    v = gvp.armar(o)
    assert not v["ok"] and any("no está registrada en SAP" in e for e in v["errores"])
    assert v["filas"] and v["filas"][0]["cantidad"] > 0
    o.sap_docentry, o.sap_docnum = 999, "12345"
    o.customer.codigo_sap = o.customer.codigo_sap or "C20000000001"
    s.commit()
    v = gvp.armar(o)
    assert v["body"]["DocumentLines"][0]["BaseEntry"] == 999 and v["body"]["CardCode"]
    assert dict(v["datos"])["OV en SAP (base de la guía)"] == "12345"
    c = app.test_client(); login(c, "asist.distribucion")
    page = c.get(f"/distribucion/preguia/{o.id}").get_data(as_text=True)
    assert f"/distribucion/preguia/{o.id}/vista-sap" in page
    h = c.get(f"/distribucion/preguia/{o.id}/vista-sap").get_data(as_text=True)
    assert "VISTA PREVIA · NO ENVIADA A SAP" in h and "Datos que irían a SAP" in h and "DocumentLines" in h
    assert not llamado  # no se envió nada a SAP
    assert (o.preguia or {}).get("estado") != "VALIDADA"
