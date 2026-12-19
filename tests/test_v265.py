"""V265: ¿el parte se liquidó en SAP? hora de la liquidación frente a cuando terminó el proceso (solo lectura)."""
from datetime import timedelta

from .test_v256 import _terminado


class _SL:
    """SAP simulado: un recibo de producción (BaseType 202) del producto y lote del parte, 2 h 5 min después."""
    def __init__(self, item, lote, ts, con_hora=True):
        self.item, self.lote, self.ts, self.con_hora, self.pedidos = item, lote, ts, con_hora, []

    def get_all(self, entidad, params):
        self.pedidos.append((entidad, params))
        if "DocTime" in params.get("$select", "") and not self.con_hora:
            raise RuntimeError("Property 'DocTime' is invalid")
        return [{"DocEntry": 1, "DocNum": 555, "DocDate": self.ts.date().isoformat(),
                 "DocTime": self.ts.strftime("%H:%M:%S") if self.con_hora else None,
                 "DocumentLines": [{"BaseType": 202, "BaseEntry": 77, "ItemCode": self.item, "Quantity": 950,
                                    "BatchNumbers": [{"BatchNumber": self.lote, "Quantity": 950}]},
                                   {"BaseType": -1, "ItemCode": "OTRO"}]}]

    def _req(self, metodo, ruta):
        assert metodo == "GET"   # solo lectura
        return {"DocumentNumber": 3110777}


def test_liquidado_en_sap_trae_of_y_hora(s, U):
    from app.services import parte_liq_sap as pls
    r = _terminado(s, U)
    assert r.estado == "PENDIENTE"
    sl = _SL(r.product_code, r.lote_pt or r.lote, r.fin_ts.replace(second=0, microsecond=0) + timedelta(minutes=125))
    assert pls.revisar([r], sl=sl) == 1
    x = r.indicadores["liq_sap"]
    assert r.estado == "LIQUIDADO" and r.of == "3110777" and x["entrada"] == 555 and x["con_hora"]
    assert x["minutos"] in (124, 125, 126)
    assert pls.texto_diferencia(125) == "2 h 5 min después de terminar"
    assert all(e == "InventoryGenEntries" for e, _ in sl.pedidos)


def test_sin_liquidar_queda_pendiente_y_sin_doctime_igual_funciona(s, U):
    from app.services import parte_liq_sap as pls
    r = _terminado(s, U)
    sl = _SL("OTRO-PRODUCTO", "XX", r.fin_ts + timedelta(hours=1))
    assert pls.revisar([r], sl=sl) == 0
    assert r.estado == "PENDIENTE" and r.indicadores["liq_sap"]["no_encontrado"]
    sl2 = _SL(r.product_code, r.lote_pt or r.lote, r.fin_ts + timedelta(hours=1), con_hora=False)
    assert pls.revisar([r], sl=sl2) == 1
    assert r.estado == "LIQUIDADO" and r.indicadores["liq_sap"]["minutos"] is None


def test_tarjetas_muestran_la_comparacion(app, s, U):
    from app.services import parte_liq_sap as pls
    from .test_v64 import _cliente
    r = _terminado(s, U)
    r2 = _terminado(s, U)
    pls.revisar([r], sl=_SL(r.product_code, r.lote_pt or r.lote, r.fin_ts + timedelta(minutes=90)))
    s.commit()
    c = _cliente(app, "asist.produccion")
    h = c.get("/produccion/partes").get_data(as_text=True)
    assert "Liquidado en SAP el" in h and ("1 h 30 min después de terminar" in h or "1 h 29 min después de terminar" in h)
    assert "Aún no aparece liquidado en SAP" in h and "Ver en SAP si ya se liquidaron" in h
    h = c.get(f"/produccion/parte/{r2.id}").get_data(as_text=True)
    assert "Ver en SAP si ya se liquidó" in h and "Aún no aparece liquidado en SAP" in h
