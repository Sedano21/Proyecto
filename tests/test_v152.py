"""V152 (10-dic-2026): lo que Calidad observa del proceso (control no conforme, desviación de peso, observación de
línea) y la merma fuera de rango llegan como tarea al Jefe de Producción y a quien ingresó el parte; Producción la
levanta con su acción; Calidad solo reporta. El visor de fotos pasa por todas las del grupo. Datos ficticios."""
from datetime import date

import pytest
from werkzeug.datastructures import MultiDict

from app.services.core import BusinessError

from .conftest import alerts_of


def _parte(s, U, linea="TRUER", estado="EN PROCESO", pct=None):
    from app.models import ProductionReport
    r = ProductionReport(linea=linea, tipo="SELECCION", fecha=date.today(), product_code="PT-905", peso_entrada_kg=1000,
                         granel_kg=900, desmedro_pct=pct, lote="LV152", estado=estado, user_id=U("asist.produccion").id)
    s.add(r)
    s.flush()
    return r


@pytest.fixture
def cat(app, s):
    from app.seed import sync_catalogs
    sync_catalogs()
    s.flush()


def test_control_no_conforme_es_tarea_de_produccion_y_la_levanta_produccion(app, s, U, cat):
    from app.services import calidad_v74 as c74, produccion_obs as pobs
    r = _parte(s, U)
    c = c74.registrar_control(U("asist.calidad"), r, "Peso", "480 g", False, "bajo peso en 2 de 4 muestras")
    s.flush()
    a = [x for x in s.query(__import__("app.models", fromlist=["x"]).Alert).filter_by(type_code="CALIDAD_CONTROL_PROCESO")
         if x.dedup_key == pobs.clave_control(r, c["n"])][0]
    assert "JEFE_PRODUCCION" in a.roles and not {"JEFE_CALIDAD", "SUPERV_CALIDAD", "ASIST_PRODUCCION"} & set(a.roles)
    assert U("asist.produccion").id in (a.usuarios or [])  # quien ingresó el parte
    with pytest.raises(BusinessError, match="Calidad solo la reporta"):
        pobs.levantar_control(U("asist.calidad"), r, c["n"], "x")
    pobs.levantar_control(U("asist.produccion"), r, c["n"], "se recalibró la balanza de la envasadora")
    s.flush()
    assert r.controles_calidad[-1]["levantada"]["accion"].startswith("se recalibró")
    s.refresh(a)
    assert a.estado == "COMPLETADA"


def test_observacion_de_linea_la_levanta_produccion(app, s, U, cat):
    from app.models import Alert
    from app.services import quality_v13 as q
    r = _parte(s, U)
    o = q.observe_line(U("asist.calidad"), r.linea, "sacos con humedad en la tolva", report=r)
    s.flush()
    a = s.query(Alert).filter_by(type_code="OBS_LINEA", entidad_id=str(o.id)).one()
    assert "JEFE_PRODUCCION" in a.roles and not {"JEFE_CALIDAD", "SUPERV_CALIDAD", "ASIST_CALIDAD"} & set(a.roles)
    assert U("asist.produccion").id in (a.usuarios or [])
    with pytest.raises(BusinessError, match="Calidad solo la reporta"):
        q.advance_observation(U("jefe.calidad"), o, "CERRADA", "cerrado")
    q.advance_observation(U("jefe.produccion"), o, "CERRADA", "se secó la tolva y se cambió el lote")
    assert o.fase == "CERRADA" and "tolva" in o.motivo_cierre


def test_merma_fuera_de_rango_pide_accion_a_produccion(app, s, U, cat):
    from app.services import produccion_obs as pobs, quality_v13 as q
    r = _parte(s, U, estado="PENDIENTE", pct=9.0)
    mv = q.open_merma_validation(r)
    s.flush()
    a = alerts_of(s, "MERMA_ACCION_PRODUCCION", mv.id)
    assert a and a[0].roles == ["JEFE_PRODUCCION"] and U("asist.produccion").id in (a[0].usuarios or [])
    assert alerts_of(s, "MERMA_VALIDAR", mv.id)  # Calidad igual valida la merma
    pobs.registrar_accion_merma(U("jefe.produccion"), mv, "MP con mucho polvo; se pidió revisar al proveedor")
    s.flush()
    assert mv.accion_produccion["texto"].startswith("MP con mucho polvo")
    ok = _parte(s, U, estado="PENDIENTE", pct=2.0)
    mv2 = q.open_merma_validation(ok)
    s.flush()
    assert not alerts_of(s, "MERMA_ACCION_PRODUCCION", mv2.id)


def test_completar_la_tarea_desde_la_alerta_queda_en_el_parte(app, s, U, cat):
    from app.models import Alert
    from app.services import alerts, calidad_v74 as c74, produccion_obs as pobs
    r = _parte(s, U)
    c = c74.registrar_control(U("asist.calidad"), r, "Color", "", False, "grano manchado")
    s.flush()
    a = s.query(Alert).filter_by(dedup_key=pobs.clave_control(r, c["n"])).one()
    alerts.take(a, U("jefe.produccion"))
    alerts.complete(a, U("jefe.produccion"), "se separó el grano manchado", "reselección del lote")
    s.flush()
    assert "reselección del lote" in r.controles_calidad[-1]["levantada"]["accion"]


def test_pantalla_del_parte_y_visor(app, s, U, cat):
    from app.services import calidad_v74 as c74, quality_v13 as q
    r = _parte(s, U)
    c74.registrar_control(U("asist.calidad"), r, "Peso", "480 g", False, "bajo peso")
    q.observe_line(U("asist.calidad"), r.linea, "pallet mal armado", report=r)
    s.commit()
    from .test_web import login
    cl = app.test_client()
    login(cl, "asist.produccion")
    html = cl.get(f"/produccion/parte/{r.id}").get_data(as_text=True)
    assert "Levantar observación" in html and "Reportado por Calidad: lo levanta Producción" in html
    import os
    js = open(os.path.join(app.static_folder, "ux.js"), encoding="utf-8").read()
    assert "v-cuenta" in js and "de ' + grupo.length" in js
