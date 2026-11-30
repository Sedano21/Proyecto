"""V84 (30-nov-2026): con el plan de Producción, Almacén recibe qué entregar y cuándo, registra lo que va entregando y ve
si el traslado ya está en SAP o solo en el módulo. SAP se simula (solo lectura). Solo datos ficticios."""
from datetime import date, timedelta

import pytest

from app.services.core import BusinessError

from .conftest import alerts_of
from .test_v64 import _cliente


class _SL:
    """Service Layer simulado: devuelve los traslados (StockTransfers) que se le den."""

    def __init__(self, docs=()):
        self.docs = list(docs)
        self.cfg = {}

    def _req(self, method, path, body=None, headers=None):
        assert method == "GET", "la verificación es solo lectura"
        entry = int(path.split("(")[1].rstrip(")"))
        for d in self.docs:
            if d["DocEntry"] == entry:
                return d
        raise BusinessError("SAP respondió 404: No matching records found")

    def get_all(self, path, params=None):
        assert path == "StockTransfers"
        n = int(params["$filter"].split("eq ")[1])
        return [d for d in self.docs if d["DocNum"] == n]


def _plan(s, U):
    from app.services import plan_produccion_v72 as pv
    from app.services import production as prod
    manana = date.today() + timedelta(days=1)
    prod.add_plans(U("jefe.produccion"), "DIA", [{"fecha": manana, "product_code": "PT-901", "cantidad": 100, "line_code": "R1"}])
    s.commit()
    m = pv.materiales(date.today(), manana)
    return manana, m["filas"][0]


def _fila(componente, entregar_el):
    from app.services import entregas_produccion as ep
    from app.services import plan_produccion_v72 as pv
    m = ep.con_entregas(pv.materiales(date.today(), date.today() + timedelta(days=1)))
    return next(a for a in m["filas"] if a["componente"] == componente and a["entregar_el"] == entregar_el), m


def test_entregas_parciales_y_pendiente(s, U):
    from app.services import entregas_produccion as ep
    manana, a = _plan(s, U)
    req = a["requerido"]
    e = ep.registrar(U("lider.almacen"), a["componente"], req / 2, a["entregar_el"], a["fecha_produccion"], linea="R1",
                     recibe="Operario de prueba")
    s.commit()
    f, m = _fila(a["componente"], a["entregar_el"])
    assert f["estado_entrega"] == "PARCIAL" and abs(f["pendiente"] - req / 2) < 1e-3
    assert ep.estado_sap(e)["codigo"] == "SOLO_MODULO" and m["resumen"]["solo_modulo"] >= 1
    ep.registrar(U("lider.almacen"), a["componente"], req / 2, a["entregar_el"], a["fecha_produccion"])
    s.commit()
    f, _ = _fila(a["componente"], a["entregar_el"])
    assert f["estado_entrega"] == "ENTREGADO" and f["pendiente"] == 0
    ep.anular(U("lider.almacen"), e, "Registro duplicado de prueba")
    s.commit()
    f, _ = _fila(a["componente"], a["entregar_el"])
    assert f["estado_entrega"] == "PARCIAL"


def test_solo_almacen_registra_y_datos_obligatorios(s, U):
    from app.services import entregas_produccion as ep
    _, a = _plan(s, U)
    with pytest.raises(BusinessError):
        ep.registrar(U("jefe.produccion"), a["componente"], 1, a["entregar_el"])
    with pytest.raises(BusinessError):
        ep.registrar(U("lider.almacen"), a["componente"], 0, a["entregar_el"])
    with pytest.raises(BusinessError):
        ep.registrar(U("lider.almacen"), a["componente"], 1, a["entregar_el"], sap_docnum="ABC")


def test_verificar_traslado_hecho_en_sap(s, U):
    from app.services import entregas_produccion as ep
    _, a = _plan(s, U)
    e = ep.registrar(U("lider.almacen"), a["componente"], 25, a["entregar_el"], sap_docnum="7001")
    s.commit()
    assert ep.estado_sap(e)["codigo"] == "SIN_VERIFICAR"
    assert ep.verificar(U("lider.almacen"), e, _SL()) == "NO_ENCONTRADO"
    otro = {"DocEntry": 1, "DocNum": 7001, "StockTransferLines": [{"ItemCode": "MP-OTRO", "Quantity": 25}]}
    assert ep.verificar(U("lider.almacen"), e, _SL([otro])) == "DIFERENCIA"
    bien = {"DocEntry": 1, "DocNum": 7001, "DocDate": "2026-11-30", "FromWarehouse": "EXT-002", "ToWarehouse": "PROD",
            "StockTransferLines": [{"ItemCode": a["componente"], "Quantity": 25}]}
    assert ep.verificar(U("lider.almacen"), e, _SL([bien])) == "VERIFICADO"
    s.commit()
    st = ep.estado_sap(e)
    assert st["codigo"] == "VERIFICADO" and st["docnum"] == "7001"


def test_traslado_del_modulo_vinculado(s, U):
    from app.models import StockLot, Transfer
    from app.services import entregas_produccion as ep
    _, a = _plan(s, U)
    lot = s.query(StockLot).filter_by(product_code=a["componente"]).first()
    if lot is None:
        pytest.skip("el demo no tiene lote del material")
    t = Transfer(origen_lot_id=lot.id, destino_code="ALM-001" if lot.warehouse_code != "ALM-001" else "EXT-002",
                 cantidad=5, estado="RECIBIDO", cantidad_recibida=5, sap={"estado": "PENDIENTE"})
    s.add(t)
    s.flush()
    e = ep.registrar(U("lider.almacen"), a["componente"], 5, a["entregar_el"], lot_id=lot.id)
    ep.vincular(U("lider.almacen"), e, transfer_id=t.id)
    s.commit()
    assert ep.estado_sap(e)["codigo"] == "PENDIENTE"
    t.sap = {"estado": "ENVIADO", "docentry": 55, "docnum": "8100"}
    s.commit()
    assert ep.estado_sap(e)["codigo"] == "EN_SAP"
    doc = {"DocEntry": 55, "DocNum": 8100, "StockTransferLines": [{"ItemCode": a["componente"], "Quantity": 5}]}
    r = ep.verificar_todas(U("lider.almacen"), date.today(), date.today() + timedelta(days=1), sl=_SL([doc]))
    assert r == {"revisadas": 1, "verificadas": 1, "con_problema": 0}


def test_recordatorio_del_dia(s, U):
    from app.services import entregas_produccion as ep
    from app.services.core import param
    if int(param("plan_almacen_anticipacion_dias", 1) or 0) != 1:
        pytest.skip("la anticipación configurada no es de un día")
    _plan(s, U)
    assert ep.recordar_hoy(date.today()) >= 1
    s.commit()
    assert any(x.dedup_key == f"PLAN_MAT_HOY:{date.today()}" for x in alerts_of(s, "PLAN_MATERIALES_ALMACEN"))


def test_pantalla_registra_entrega(app, s, U):
    _, a = _plan(s, U)
    c = _cliente(app, "lider.almacen")
    url = f"/produccion/plan/materiales?desde={date.today()}&hasta={date.today() + timedelta(days=1)}"
    html = c.get(url).get_data(as_text=True)
    assert "Registrar entrega a Producción" in html and "Verificar en SAP" in html
    r = c.post("/produccion/plan/materiales/entregas", data={
        "componente": a["componente"], "cantidad": "3", "entregar_el": a["entregar_el"].isoformat(),
        "fecha_produccion": a["fecha_produccion"].isoformat(), "desde": date.today().isoformat(),
        "hasta": (date.today() + timedelta(days=1)).isoformat()}, follow_redirects=True)
    t = r.get_data(as_text=True)
    assert r.status_code == 200 and "Entrega registrada" in t and "Solo en el módulo" in t
    # Producción ve el avance, pero no registra entregas
    html = _cliente(app, "jefe.produccion").get(url).get_data(as_text=True)
    assert "Entregado" in html or "Parcial" in html
    assert 'data-open="dlg-ent"' not in html
