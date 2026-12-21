"""V278: «Guías con detalle» muestra todas las guías: también las de SAP que no son de una OV (traslados, internas)."""
from datetime import date

from app.models import SapMovement


class _SL:
    def get_all(self, entidad, params):
        assert entidad == "StockTransfers"
        return [{"DocEntry": 7, "DocNum": 70, "DocDate": date.today().isoformat(), "FolioPrefixString": "T003",
                 "FolioNumber": 836, "FromWarehouse": "ALM-001", "ToWarehouse": "EXT-002", "CardName": "",
                 "StockTransferLines": [{"LineNum": 0, "ItemCode": "PT-905", "Quantity": 12}]},
                {"DocEntry": 8, "DocNum": 71, "DocDate": date.today().isoformat(), "FolioNumber": None,
                 "StockTransferLines": [{"LineNum": 0, "ItemCode": "PT-905", "Quantity": 3}]}]


def test_traslados_con_guia_se_leen_y_se_ven(app, s, U):
    from app.services import guias_v86, sap_v31
    filas = sap_v31.rows_traslados(_SL(), date.today())
    assert len(filas) == 1 and filas[0]["documento"] == "T003-836" and "ALM-001 → EXT-002" in filas[0]["cliente"]
    sap_v31.guardar_movimientos(filas, False, ("TRASLADO",))
    s.add(SapMovement(clave="GUIA:9:0", tipo="GUIA", docentry=9, documento="T001-555", fecha=date.today(),
                      cliente="CLIENTE SIN OV DEMO", product_code="PT-905", cantidad=4))
    s.commit()
    d = guias_v86.detalle(date.today(), date.today(), q="T003-836")
    assert len(d) == 1 and d[0]["origen"] == "SAP · TRASLADO" and d[0]["cantidad"] == 12 and d[0]["url"][0] == "com.sap_guide"
    d2 = guias_v86.detalle(date.today(), date.today(), q="T001-555")
    assert len(d2) == 1 and d2[0]["origen"] == "SAP · ENTREGA"
    from .test_web import login
    c = app.test_client(); login(c, "coord.distribucion")
    h = c.get(f"/operacion/guias/detalle?desde={date.today()}&hasta={date.today()}&q=T003-836").get_data(as_text=True)
    assert "T003-836" in h and "SAP · TRASLADO" in h



def test_v281_la_guia_de_traslado_se_ve_y_se_descarga_en_pdf(app, s, U):
    from app.services import sap_v31
    sap_v31.guardar_movimientos(sap_v31.rows_traslados(_SL(), date.today()), False, ("TRASLADO",))
    s.commit()
    from .test_web import login
    c = app.test_client(); login(c, "coord.distribucion")
    h = c.get("/ov/guia-sap?doc=T003-836&sap=0").get_data(as_text=True)
    # V282: con el formato impreso de la guía de la empresa, sin mandar a SAP
    assert "GUÍA ELECTRÓNICA" in h and "T003-836" in h and "PT-905" in h and "Imprimir / guardar PDF" in h
    assert "Traslado entre establecimientos de la misma empresa" in h and "se imprime desde SAP" not in h
    assert "Almacén EXT-002" in h or "AVIACION" in h  # partida y llegada salen aunque SAP no responda


def test_v282_pdf_de_sap_adjunto_y_formato(app, s, U, monkeypatch):
    from app.services import ov_sap, sap_v31
    sap_v31.guardar_movimientos(sap_v31.rows_traslados(_SL(), date.today()), False, ("TRASLADO",))
    s.commit()
    monkeypatch.setattr(ov_sap, "pdf_de_sap", lambda de, tipo="GUIA": ("T003-836.pdf", b"%PDF-1.4 prueba"))
    from .test_web import login
    c = app.test_client(); login(c, "coord.distribucion")
    r = c.get("/ov/guia-sap/7/pdf-sap?tipo=TRASLADO")
    assert r.status_code == 200 and r.mimetype == "application/pdf" and r.data.startswith(b"%PDF")
    r = c.get("/ov/guia-sap/7/pdf-sap?tipo=TRASLADO&descargar=1")
    assert "attachment" in r.headers.get("Content-Disposition", "")
    monkeypatch.setattr(ov_sap, "pdf_de_sap", lambda de, tipo="GUIA": None)
    r = c.get("/ov/guia-sap/7/pdf-sap?tipo=TRASLADO")
    assert r.status_code == 302  # sin PDF adjunto en SAP: la guía con el mismo formato desde el módulo
    h = c.get("/ov/guia-sap?doc=T003-836&sap=0").get_data(as_text=True)
    assert "Modalidad de Traslado" in h and "N° de orden de compra" in h and "Peso Total" in h


def test_v283_guia_sunat_que_esta_en_sap_abre_la_guia_de_sap(app, s, U):
    from app.models import SunatGuide
    from app.services import guias_v86
    s.add(SapMovement(clave="GUIA:21:0", tipo="GUIA", docentry=21, documento="T001-900", fecha=date.today(),
                      cliente="CLIENTE DEMO", product_code="PT-905", cantidad=2))
    s.add(SunatGuide(serie="T001", numero="900", fecha_emision=date.today(), destinatario="CLIENTE DEMO",
                     lineas=[{"codigo": "PT-905", "descripcion": "Demo", "cantidad": 2}]))
    s.commit()
    d = guias_v86.detalle(date.today(), date.today(), q="T001-900")
    assert d and all(x["url"] == ("com.sap_guide", {"doc": "T001-900"}) for x in d)
