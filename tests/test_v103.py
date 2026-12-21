"""V103 (02-dic-2026): Calidad corrige lo del Asistente, EAN de GS1 por unidad o por paquete emparejados por descripción,
Jefe y Asistente de Producción en todas las líneas, eliminar partes de prueba, personal por área y solicitud de traslado
a SAP. Solo datos ficticios."""
from datetime import date

import pytest
from werkzeug.datastructures import MultiDict

from app.services.core import BusinessError

from .test_v64 import _cliente


def _parte(s, **kw):
    from app.models import ProductionReport
    r = ProductionReport(linea="R2", tipo="ENVASADO", fecha=date.today(), product_code="PT-905", peso_entrada_kg=500,
                         estado="EN PROCESO", presentacion_kg=0.5, **kw)
    s.add(r)
    s.commit()
    return r


def test_jefatura_y_supervision_de_calidad_corrigen_lo_del_asistente(app, s, U):
    from app.services import calidad_v74 as c74
    r = _parte(s)
    c74.registrar_desde_form(U("asist.calidad"), r, MultiDict([("peso1", "490"), ("peso2", "500"), ("unidad", "g"),
                                                                 ("conforme", "1")]))
    rec = c74.registrar_ficha_granos(U("asist.calidad"), r, MultiDict([("humedad", "15"), ("grano_partido", "1")]))
    s.commit()
    with pytest.raises(BusinessError):
        c74.editar_control(U("asist.calidad"), r, 1, MultiDict([("motivo", "x"), ("peso1", "500")]))
    c = c74.editar_control(U("superv.calidad"), r, 1, MultiDict([("motivo", "pesó mal la #1"), ("peso1", "500"),
                                                                  ("peso2", "500"), ("unidad", "g")]))
    assert c["pesos"][:2] == [500, 500] and c["ediciones"][0]["antes"]["pesos"][0] == 490
    cambios = c74.editar_registro(U("jefe.calidad"), rec, MultiDict([("humedad", "13.5"), ("motivo", "digitó mal")]))
    s.commit()
    assert rec.datos["humedad"] == 13.5 and "humedad" in cambios and rec.datos["_ediciones"][0]["user"]
    with pytest.raises(BusinessError, match="motivo"):
        c74.editar_registro(U("jefe.calidad"), rec, MultiDict([("humedad", "12")]))
    html = _cliente(app, "superv.calidad").get(f"/calidad/registro/{rec.id}").get_data(as_text=True)
    assert "Corregir este registro" in html and "digitó mal" in html


def test_ean_de_gs1_por_paquete_se_empareja_por_descripcion(app, s, U):
    from app.models import Product, ProductGTIN
    from app.services import parte
    s.add_all([Product(code="PT-DEMO-Q1", descripcion="QUINUA DEMO PERLADA * 500 G - MARCA DEMO", marca="MARCA DEMO",
                       tipo="PT", peso_kg=0.5),
               Product(code="PT-DEMO-L1", descripcion="LENTEJA DEMO BEBE * 500 G - MARCA DEMO", marca="MARCA DEMO",
                       tipo="PT", peso_kg=0.5),
               ProductGTIN(gtin="7750000000109", product_code="", marca="MARCA DEMO",
                           descripcion="QUINUA MARCA DEMO PERLADA BOLSA PLASTICA X 500 GR", contenido="500.00", unidad="GRAMOS"),
               ProductGTIN(gtin="17750000000106", product_code="", marca="MARCA DEMO",  # paquete de 10 unidades
                           descripcion="QUINUA MARCA DEMO PERLADA PAQUETE 10 X 500 GR", contenido="5000.00", unidad="GRAMOS")])
    s.commit()
    sug = parte.sugerencias_gtin("MARCA DEMO", "QUINUA MARCA DEMO PERLADA PAQUETE 10 X 500 GR", "5000.00", "GRAMOS")
    assert sug[0][0] == "PT-DEMO-Q1"
    asig, sigue = parte.reemparejar_gtins(U("jefe.produccion"))
    s.commit()
    assert s.get(ProductGTIN, "7750000000109").product_code == "PT-DEMO-Q1"
    assert s.get(ProductGTIN, "17750000000106").product_code == "PT-DEMO-Q1" and asig >= 2


def test_produccion_todas_las_lineas_eliminar_parte_y_personal(app, s, U):
    from app.models import ProductionReport, Worker
    from app.services import attendance as asvc, parte
    from app.services.core import set_param
    from app.services.lineas_prod import lineas
    asist = U("asist.produccion")
    set_param("produccion_alcance_usuarios", {asist.username: {"lineas": ["ENV_MANUAL"]}})
    s.commit()
    # V277: además del catálogo, el parte único «RAUMAK 1 y 2» (R1+R2) para quien ve R1 y R2
    assert set(parte.lines_for(asist)) == {c for c, _, _ in lineas()} | {parte.LINEA_COMBINADA}
    r = _parte(s, of="OF-DEMO")
    with pytest.raises(BusinessError):
        parte.eliminar(asist, r, "prueba")
    rid = r.id
    assert _cliente(app, "jefe.produccion").post(f"/produccion/parte/{rid}", data={"accion": "eliminar_parte",
                                                                                   "motivo": "parte de prueba"}).status_code == 302
    s.expire_all()
    assert s.get(ProductionReport, rid) is None
    # el Asistente de Producción agrega, edita y quita personal
    assert asvc.can_register(asist)
    w = asvc.save_worker(asist, {"nombre": "COLABORADOR DEMO V103", "puesto": "OPERARIO"})
    s.commit()
    asvc.save_worker(asist, {"nombre": "COLABORADOR DEMO V103 EDITADO", "puesto": "OPERARIO"}, w)
    assert asvc.eliminar_worker(asist, w, "ya no trabaja") == "eliminado"
    s.commit()
    assert s.get(Worker, w.id) is None
    from app.services.core import has_perm
    assert has_perm(U("asist.calidad"), "asistencia.area") and has_perm(U("asist.distribucion"), "asistencia.area")


class _SL:
    cfg = {"company": "SBO_DEMO"}

    def __init__(self):
        self.enviado = None

    def get_all(self, path, params=None):
        return [{"SalesEmployeeCode": 7, "SalesEmployeeName": "VENDEDOR DEMO"}] if path == "SalesPersons" else []

    def _req(self, method, path, body=None, headers=None):
        self.enviado = (method, path, body)
        return {"DocEntry": 99, "DocNum": 1234}


def test_solicitud_de_traslado_desde_el_modulo_a_sap(app, s, U):
    from app.services import traslado_modulo as tm
    from app.services.core import set_param
    u = U("asist.produccion")
    f = MultiDict([("cardcode", "C00000000001"), ("cardname", "EMPRESA DEMO"), ("origen", "EXT-DEMO"),
                   ("destino", "ALM-DEMO"), ("tipo_operacion", "11"), ("vendedor", "VENDEDOR DEMO"),
                   ("codigo", "MP-901"), ("cantidad", "2000"), ("linea_origen", ""), ("linea_destino", "")])
    sol = tm.registrar(u, f)
    s.commit()
    assert sol.lineas[0]["descripcion"] and sol.lineas[0]["origen"] == "EXT-DEMO" and sol.lineas[0]["destino"] == "ALM-DEMO"
    sl = _SL()
    tm.enviar(u, sol, sl)
    assert sol.estado == "ERROR" and "desactivado" in sol.sap["error"] and sl.enviado is None  # sin autorización no escribe
    set_param("sap_escritura_traslados", True)
    set_param("sap_escritura_empresas", ["SBO_DEMO"])
    set_param("traslado_campo_tipo_operacion", "U_DEMO_TIPOOPER")
    s.commit()
    tm.enviar(u, sol, sl)
    m, path, body = sl.enviado
    assert sol.estado == "EN_SAP" and sol.sap["docnum"] == 1234 and path == "InventoryTransferRequests"
    assert body["SalesPersonCode"] == 7 and body["U_DEMO_TIPOOPER"] == "11"
    assert body["StockTransferLines"][0] == {"ItemCode": "MP-901", "Quantity": 2000, "FromWarehouseCode": "EXT-DEMO",
                                             "WarehouseCode": "ALM-DEMO"}
    with pytest.raises(BusinessError):
        tm.registrar(U("vendedor1"), f)
    with pytest.raises(BusinessError, match="mismo"):
        tm.registrar(u, MultiDict([("cardcode", "C1"), ("origen", "A1"), ("destino", "A1"), ("codigo", "MP-901"),
                                   ("cantidad", "1")]))
    html = _cliente(app, "asist.produccion").get("/operacion/solicitud-traslado").get_data(as_text=True)
    assert "Registrar y enviar a SAP" in html and "1234" in html
