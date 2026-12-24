"""V201 (16-dic-2026): las órdenes que SAP cerró sin cambiar su fecha de actualización (al hacer la entrega o a mano)
seguían «abiertas» en el módulo: en cada lectura incremental se pregunta a SAP qué órdenes siguen abiertas y las demás se
releen. Solo lectura de SAP. Datos ficticios."""
from .test_v31 import _SLHist


class _SLCerro(_SLHist):
    """La segunda lectura: la 7002 se cerró en SAP pero su UpdateDate no cambió (no viene en «lo que cambió»)."""

    def get_all(self, path, params=None):
        f = (params or {}).get("$filter", "")
        self.filtros.append((path, f))
        if path == "Orders" and "UpdateDate ge" in f:
            return []
        if path == "Orders" and "DocumentStatus eq 'bost_Open'" in f:
            return []  # SAP: ya no hay órdenes abiertas
        if path == "Orders" and "DocNum eq 7002" in f:
            return [{"DocNum": 7002, "DocDate": "2026-08-03", "DocDueDate": "2026-08-05", "CardName": "Cliente Demo B",
                     "DocumentStatus": "bost_Close", "Cancelled": "tNO",
                     "DocumentLines": [{"ItemCode": "PT-902", "Quantity": 8, "RemainingOpenQuantity": 0}]}]
        if path in ("DeliveryNotes", "InventoryGenExits"):
            return []
        return super().get_all(path, params)


def test_orden_cerrada_en_sap_se_cierra_en_el_modulo(app, s, U):
    from app.services import despachos_sap as ds
    from app.services import sap_v31
    sap_v31.sync_historial(U("sistemas"), sl=_SLHist())
    s.commit()
    assert [f["ov"] for f in ds.conciliar_historial(situacion="ABIERTAS")["filas"]] == ["7002"]
    sl = _SLCerro()
    r = sap_v31.sync_historial(U("sistemas"), sl=sl)
    s.commit()
    assert r["modo"].startswith("cambios desde") and r["abiertas_releidas"] == 1
    assert ds.conciliar_historial(situacion="ABIERTAS")["filas"] == []
    por = {f["ov"]: f for f in ds.conciliar_historial(situacion="TODAS")["filas"]}
    # V381 (regla del usuario 24-dic: lo cerrado sin entregar no es despachado): se cerró con 5 de 8 guiados → PARCIAL
    assert por["7002"]["sap"] == "CERRADA" and por["7002"]["estado"] == "PARCIAL"
    assert any("DocumentStatus eq 'bost_Open'" in f for p, f in sl.filtros if p == "Orders")


class _SLParcial(_SLHist):
    """V380: segunda lectura: la 7002 (abierta) recibió otra guía parcial; SAP no cambió su UpdateDate."""

    def get_all(self, path, params=None):
        f = (params or {}).get("$filter", "")
        self.filtros.append((path, f))
        if path == "Orders" and "DocEntry eq" in f:
            return [{"DocEntry": 71, "DocNum": 7002}]
        if path == "Orders" and "UpdateDate ge" in f:
            return []
        if path == "Orders" and "DocumentStatus eq 'bost_Open'" in f:
            return [{"DocNum": 7002, "DocumentStatus": "bost_Open", "Cancelled": "tNO"}]
        if path == "Orders" and "DocNum eq 7002" in f:
            return [{"DocNum": 7002, "DocDate": "2026-08-03", "DocDueDate": "2026-08-05", "CardName": "Cliente Demo B",
                     "DocumentStatus": "bost_Open", "Cancelled": "tNO",
                     "DocumentLines": [{"ItemCode": "PT-902", "Quantity": 8, "RemainingOpenQuantity": 1}]}]
        if path == "DeliveryNotes" and "Cancelled eq 'tYES'" not in f and "csCancellation" not in f:
            return [{"DocEntry": 902, "DocNum": 92, "FolioPrefixString": "T001", "FolioNumber": 17, "DocDate": "2026-08-06",
                     "CardName": "Cliente Demo B", "DocumentLines": [{"LineNum": 0, "BaseType": 17, "BaseEntry": 71,
                                                                       "ItemCode": "PT-902", "Quantity": 2}]}]
        if path in ("DeliveryNotes", "InventoryGenExits", "InventoryGenEntries", "StockTransfers"):
            return []
        return super().get_all(path, params)


def test_v380_ov_con_guia_parcial_nueva_se_relee(app, s, U):
    from app.models import SapOrderLine
    from app.services import sap_v31
    sap_v31.sync_historial(U("sistemas"), sl=_SLHist())
    s.commit()
    assert s.query(SapOrderLine).filter_by(docnum="7002").one().entregado == 5
    sap_v31.sync_historial(U("sistemas"), sl=_SLParcial())
    s.commit()
    assert s.query(SapOrderLine).filter_by(docnum="7002").one().entregado == 7  # 8 − 1 pendiente


class _SLCerradaCorta(_SLHist):
    """V381: la 7001 se cerró en SAP con solo 6 de 10 guiados (pendiente 0 en SAP)."""

    def get_all(self, path, params=None):
        r = super().get_all(path, params)
        if path == "DeliveryNotes":
            r = [dict(d) for d in r]
            r[0] = dict(r[0], DocumentLines=[dict(r[0]["DocumentLines"][0], Quantity=6)])
        return r


def test_v381_cerrada_sin_entregar_no_cuenta_como_despachada(app, s, U):
    from app.models import SapOrderLine
    from app.services import sap_v31
    sap_v31.sync_historial(U("sistemas"), sl=_SLCerradaCorta())
    s.commit()
    assert s.query(SapOrderLine).filter_by(docnum="7001").one().entregado == 6  # antes 10 (10 − 0 pendiente)
    assert s.query(SapOrderLine).filter_by(docnum="7002").one().entregado == 5  # abierta: lo de SAP
