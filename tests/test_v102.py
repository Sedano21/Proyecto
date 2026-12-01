"""V102 (01-dic-2026): Calidad en el proceso: 4 pesos (en gramos o kilos), la ficha de control de calidad de granos
(CP-FO-CAL-14) dentro del parte con los datos que arrastra de Producción, y Calidad ve lo que Producción va
actualizando. Solo datos ficticios."""
from datetime import date

import pytest
from werkzeug.datastructures import MultiDict

from app.services.core import BusinessError

from .test_v64 import _cliente


def _parte(s, **kw):
    from app.models import ProductionReport
    r = ProductionReport(linea="R2", tipo="ENVASADO", fecha=date.today(), product_code="PT-905", peso_entrada_kg=500,
                         estado="EN PROCESO", presentacion_kg=0.5, lote_pt="L-DEMO-102", hora_inicio="07:00", **kw)
    s.add(r)
    s.commit()
    return r


def test_cuatro_pesos_en_gramos_y_registro_de_pesos(app, s, U):
    from app.models import QualityRecord
    from app.services import calidad_v74 as c74
    r = _parte(s)
    assert c74.unidad_peso_defecto(r) == "g"
    c = c74.registrar_desde_form(U("asist.calidad"), r, MultiDict([("peso1", "501"), ("peso2", "499,5"), ("peso3", "502"),
                                                                     ("peso4", "500"), ("unidad", "g"), ("conforme", "1")]))
    s.commit()
    assert c["pesos"] == [501, 499.5, 502, 500] and c["unidad"] == "g" and c["promedio"] == pytest.approx(500.625)
    assert c["parametro"] == "Peso" and c["nominal"] == 500 and "promedio" in c["valor"]
    rec = s.query(QualityRecord).filter_by(formato="CONTROL_PESOS", referencia_tipo="PARTE", referencia_id=r.id).one()
    assert rec.datos["peso1"] == pytest.approx(0.501) and rec.datos["unidad_registrada"] == "g"
    with pytest.raises(BusinessError):
        c74.registrar_desde_form(U("asist.calidad"), r, MultiDict([("peso1", "-1"), ("unidad", "g")]))
    html = _cliente(app, "asist.calidad").get(f"/produccion/parte/{r.id}").get_data(as_text=True)
    assert 'name="peso4"' in html and "nominal 500 g" in html


def test_ficha_de_granos_en_el_proceso_y_calidad_ve_lo_de_produccion(app, s, U):
    from app.services import calidad_v74 as c74
    r = _parte(s)
    pre = c74.ficha_prellenada(r)
    assert pre["lote"] == "L-DEMO-102" and pre["proceso"] == "ENVASADO AUTOMÁTICO" and pre["producto"]
    c = _cliente(app, "asist.calidad")
    resp = c.post("/calidad/linea", data={"accion": "ficha_granos", "report_id": r.id, "hora": "08:15",
                                          "proceso": "ENVASADO AUTOMÁTICO", "producto": pre["producto"],
                                          "marca_calidad": "MARCA DEMO SUPERIOR", "lote": "L-DEMO-102",
                                          "cantidad_muestra_kg": "1", "lugar_muestra": "R2", "humedad": "12.5",
                                          "grano_partido": "0.8", "grano_entero": "98"})
    assert resp.status_code == 302
    filas = c74.ficha_granos(r)
    assert len(filas) == 1 and filas[0].datos["humedad"] == 12.5 and filas[0].lote == "L-DEMO-102"
    assert c74.ficha_prellenada(r)["cantidad_muestra_kg"] == 1  # la siguiente fila arrastra la muestra
    with pytest.raises(BusinessError, match="al menos un resultado"):
        c74.registrar_ficha_granos(U("asist.calidad"), r, MultiDict([("hora", "09:00")]))
    with pytest.raises(BusinessError):
        c74.registrar_ficha_granos(U("jefe.produccion"), r, MultiDict([("humedad", "12")]))
    # Calidad ve también los partes del día ya terminados, con lo último que registró Producción
    t = _parte(s, hora_fin="10:00")
    t.estado = "FINALIZADO"
    s.commit()
    html = c.get("/calidad/linea").get_data(as_text=True)
    assert f'id="parte{t.id}"' in html and "fin 10:00" in html and "Ficha de control de calidad de granos" in html
    assert "MARCA DEMO SUPERIOR" in html
