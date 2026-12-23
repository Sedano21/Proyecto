"""V256 (19-dic-2026): pestañas del Excel de Control de Producción en el Monitoreo (listado en tabla), OF de SAP en el
parte (queda liquidado) y alerta si pasa un día sin OF. Datos ficticios."""
from datetime import date, timedelta

import pytest

from app.models import Alert, Liquidation
from app.services import parte
from app.services import parte_of
from app.services.core import BusinessError

from .test_v64 import _cliente
from .test_web import csrf


def _terminado(s, U, linea="TRUER", producto="GR-901"):
    r = parte.start(U("asist.produccion2"), {"linea": linea, "product_code": producto, "peso_entrada_kg": 1000,
                                             "velocidad_maquina": 900, "lote": "LMP-256"})
    parte.finish(U("asist.produccion2"), r, {"operarios": 2, "granel_kg": 950, "desmedro_kg": 30})
    s.commit()
    return r


def _liq(s, numero, producto="GR-901"):
    s.add(Liquidation(numero_documento=numero, product_code=producto, fecha=date.today(), cantidad_planificada=1000,
                      cantidad_completada=950, lote="L-OF-256"))
    s.commit()


def test_registrar_of_buscada_en_lo_traido_de_sap(app, s, U):
    r = _terminado(s, U)
    _liq(s, "3119999")
    c = _cliente(app, "asist.produccion")
    j = c.get("/produccion/of/3119999").get_json()
    assert j["ok"] and j["producto"] == "GR-901" and j["completada"] == 950
    url = f"/produccion/parte/{r.id}"
    assert "Registrar la OF" in c.get(url).get_data(as_text=True)
    rv = c.post(url, data={"_csrf": csrf(c, url), "accion": "registrar_of", "of": "3119999"})
    assert rv.status_code == 302
    s.expire_all()
    r = s.get(type(r), r.id)
    assert r.of == "3119999" and r.estado == "LIQUIDADO" and r.indicadores["of_sap"]["lotes"] == ["L-OF-256"]


def test_of_inexistente_y_parte_en_proceso(s, U):
    r = _terminado(s, U)
    with pytest.raises(BusinessError, match="no está en SAP"):
        parte_of.asignar(U("asist.produccion"), r, "999")
    p2 = parte.start(U("asist.produccion2"), {"linea": "TRUER", "product_code": "GR-901", "peso_entrada_kg": 10,
                                              "velocidad_maquina": 900})
    _liq(s, "3118888")
    with pytest.raises(BusinessError, match="finalice"):
        parte_of.asignar(U("asist.produccion"), p2, "3118888")


def test_alerta_si_pasa_un_dia_sin_of_y_se_cierra_al_registrar(s, U):
    r = _terminado(s, U)
    r.fin_ts = r.fin_ts - timedelta(hours=30)
    s.commit()
    assert parte_of.revisar_sin_of() == 1
    s.commit()
    a = s.query(Alert).filter_by(type_code="PARTE_SIN_OF").one()
    assert "JEFE_PRODUCCION" in a.roles and a.estado not in ("COMPLETADA", "CERRADA")
    assert parte_of.revisar_sin_of() == 1 and s.query(Alert).filter_by(type_code="PARTE_SIN_OF").count() == 1
    _liq(s, "3117777")
    parte_of.asignar(U("asist.produccion"), r, "3117777")
    s.commit()
    s.refresh(a)
    from app.services.alerts import CERRADOS
    assert a.estado in CERRADOS


def test_monitoreo_con_pestanas_del_excel(app, s, U):
    from app.services.core import set_param as _sp359
    _sp359("parte_bloquear_imposibles", False)  # V359: el parte de prueba dura segundos (OEE sin sentido); no es lo que se prueba
    _terminado(s, U)
    _terminado(s, U, "CIMBRIA")
    c = _cliente(app, "jefe.produccion")
    html = c.get("/produccion/monitoreo").get_data(as_text=True)
    for n in ("General", "ENV. MANUAL", "ENVASADO R1 R2 R3", "IQ+CIMB", "TRUER", "SEL. MANUAL"):
        assert f">{n} <span" in html, n
    assert "CANARIO SUMAQ" not in html  # V260: se quitó esa pestaña
    assert 'data-refresh="60"' in html  # se actualiza sola con lo registrado en el módulo
    html = c.get("/produccion/monitoreo?pestana=truer").get_data(as_text=True)
    assert "% REND. GLOBAL" in html and "RATIO KG / HR" in html and "LMP-256" in html
    html = c.get("/produccion/monitoreo?pestana=sel_manual").get_data(as_text=True)
    assert "No hay partes de «SEL. MANUAL»" in html


def test_finalizar_con_of(s, U):
    r = parte.start(U("asist.produccion2"), {"linea": "TRUER", "product_code": "GR-901", "peso_entrada_kg": 1000,
                                             "velocidad_maquina": 900})
    s.commit()
    _liq(s, "3116666")
    parte.finish(U("asist.produccion2"), r, {"operarios": 2, "granel_kg": 950, "desmedro_kg": 30})
    parte_of.asignar(U("asist.produccion2"), r, "3116666")
    s.commit()
    assert r.estado == "LIQUIDADO" and r.of == "3116666"


def test_cada_pestana_se_actualiza_con_lo_registrado(app, s, U):
    c = _cliente(app, "jefe.produccion")
    antes = c.get("/produccion/monitoreo?pestana=iq_cimb").get_data(as_text=True)
    assert "LMP-256" not in antes
    _terminado(s, U, "CIMBRIA")  # se registra un parte en el módulo
    despues = c.get("/produccion/monitoreo?pestana=iq_cimb").get_data(as_text=True)
    assert "LMP-256" in despues and ">IQ+CIMB <span class=\"v256-n\">1</span>" in despues
