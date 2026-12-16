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
    assert por["7002"]["sap"] == "CERRADA" and por["7002"]["estado"] == "COMPLETO"
    assert any("DocumentStatus eq 'bost_Open'" in f for p, f in sl.filtros if p == "Orders")
