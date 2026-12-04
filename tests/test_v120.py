"""V120 (04-dic-2026): lo que trae SAP se aplica solo y TAL CUAL, sin que un área lo valide. Una fila con un dato
observado (p. ej. una fecha mal digitada) se carga igual, sin vaciar nada, y la observación queda registrada en la carga
para auditoría. Solo lo que no se puede guardar (una cantidad ilegible) conserva lo que tenía. SAP se simula: solo datos
ficticios."""
from datetime import date, timedelta

from app.models import Alert, StockLot


class _SL:
    """Sesión de SAP simulada (la sincronización recibe la sesión ya abierta)."""


def _filas(hoy):
    fv = (hoy + timedelta(days=300)).isoformat()
    return [
        {"ItemCode": "MP-901", "ItemName": "MAIZ DEMO", "DistNumber": "LV120A", "WhsCode": "ALM-001", "Quantity": 2950,
         "ExpDate": fv, "MnfDate": None, "InDate": None},
        {"ItemCode": "MP-901", "ItemName": "MAIZ DEMO", "DistNumber": "LV120B", "WhsCode": "ALM-001", "Quantity": 40,
         "ExpDate": "2207-02-01", "MnfDate": None, "InDate": None},  # año mal digitado en SAP
        {"ItemCode": "MP-901", "ItemName": "MAIZ DEMO", "DistNumber": "LV120C", "WhsCode": "ALM-001", "Quantity": "abc",
         "ExpDate": fv, "MnfDate": None, "InDate": None},  # cantidad ilegible
    ]


def test_el_stock_de_sap_se_aplica_solo_aunque_haya_errores(app, s, U, tmp_path, monkeypatch):
    from app.services import sap_sl
    from app.services.core import set_param
    hoy = date.today()
    s.add_all([StockLot(product_code="MP-901", lote="LV120A", warehouse_code="ALM-001", cantidad=12600, estado="DISPONIBLE"),
               StockLot(product_code="MP-901", lote="LV120C", warehouse_code="ALM-001", cantidad=77, estado="DISPONIBLE")])
    s.commit()
    set_param("sap_autoconfirmar", [])  # aunque el stock no esté entre los que se autoconfirmaban
    monkeypatch.setattr(sap_sl, "fetch", lambda tipo, sl: _filas(hoy))
    b = sap_sl.sync("STOCK", U("sistemas"), str(tmp_path), sl=_SL())
    s.commit()
    assert b.estado == "CONFIRMADO"  # sin que nadie lo valide
    lote = lambda l: s.query(StockLot).filter_by(product_code="MP-901", lote=l, warehouse_code="ALM-001").all()  # noqa: E731
    assert sum(x.cantidad for x in lote("LV120A")) == 2950            # actualizado a SAP
    b_ = lote("LV120B")
    assert sum(x.cantidad for x in b_) == 40 and all(x.fecha_venc == date(2207, 2, 1) for x in b_)  # tal cual en SAP
    assert sum(x.cantidad for x in lote("LV120C")) == 77              # cantidad ilegible: conserva lo que tenía (no 0)
    assert not [r for r in b.rows if r.excluida]                       # ninguna fila quedó fuera de la carga
    fila_b = next(r for r in b.rows if r.datos.get("lote") == "LV120B")
    assert any("fuera de rango" in a for a in fila_b.advertencias)    # la observación queda registrada
    a = s.query(Alert).filter_by(type_code="SAP_DATOS_CON_ERRORES").first()
    assert a is not None and a.roles == ["SISTEMAS"] and "#" + str(b.id) in a.mensaje


def test_con_el_parametro_en_no_vuelve_la_validacion(app, s, U, tmp_path, monkeypatch):
    from app.services import sap_sl
    from app.services.core import set_param
    set_param("sap_aplicar_siempre", False)
    set_param("sap_autoconfirmar", [])
    monkeypatch.setattr(sap_sl, "fetch", lambda tipo, sl: _filas(date.today())[:1])
    b = sap_sl.sync("STOCK", U("sistemas"), str(tmp_path), sl=_SL())
    assert b.estado != "CONFIRMADO"


def test_el_vigilante_trae_stock_guias_y_liquidaciones_aunque_no_esten_configurados(app, s, U, monkeypatch):
    import inspect
    from app.services import sap_vigia
    assert '("STOCK", "DESPACHOS", "LIQUIDACION")' in inspect.getsource(sap_vigia.ciclo)


def test_una_carga_detenida_se_vuelve_a_aplicar_aunque_sap_no_cambie(app, s, U, tmp_path, monkeypatch):
    from app.services import sap_sl
    from app.services.core import set_param
    filas = _filas(date.today())[:1]
    monkeypatch.setattr(sap_sl, "fetch", lambda tipo, sl: filas)
    set_param("sap_aplicar_siempre", False)
    set_param("sap_autoconfirmar", [])
    b1 = sap_sl.sync("STOCK", U("sistemas"), str(tmp_path), sl=_SL(), solo_si_cambia=True)
    s.commit()
    assert b1.estado != "CONFIRMADO"  # quedó detenida (como la carga del servidor)
    set_param("sap_aplicar_siempre", True)
    b2 = sap_sl.sync("STOCK", U("sistemas"), str(tmp_path), sl=_SL(), solo_si_cambia=True)  # SAP no cambió
    s.commit()
    assert b2 is not None and b2.estado == "CONFIRMADO"
    assert sap_sl.sync("STOCK", U("sistemas"), str(tmp_path), sl=_SL(), solo_si_cambia=True) is None  # ya aplicada
