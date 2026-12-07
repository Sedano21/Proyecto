"""V142 (07-dic-2026): «en Calidad sigue sin dejarle que coloque guion; en general para todo lo que Calidad registre que
le permita colocar guiones». Todo campo numérico que registra Calidad acepta «-» (no aplica). Datos ficticios."""
import re

import pytest
from werkzeug.datastructures import MultiDict

from app.services.core import BusinessError

PLANTILLAS = ("_v102_ficha_granos.html", "_v74_controles.html", "cal_linea.html", "cal_inspeccion.html",
              "cal_lote_fechas.html", "v74_informes_recepcion.html", "cal_form.html", "cal_record.html")


def test_ningun_campo_numerico_de_calidad_rechaza_el_guion(app):
    import os
    for nombre in PLANTILLAS:
        html = open(os.path.join(app.root_path, app.template_folder, nombre), encoding="utf-8").read()
        assert 'type="number"' not in html, nombre  # el campo numérico del navegador no deja escribir «-»
        assert "data-guion" in html, nombre


def test_helpers():
    from app.services.quality import es_no_aplica, sin_guion
    for v in ("-", " – ", "—", "--", "N/A", "na"):
        assert es_no_aplica(v) and sin_guion(v) == ""
    assert not es_no_aplica("-1") and sin_guion("0.5") == "0.5" and not es_no_aplica("")


def _parte(s):
    from app.models import ProductionReport
    from datetime import date
    r = ProductionReport(fecha=date.today(), linea="R1", tipo="ENVASADO", product_code="PT-905", peso_entrada_kg=500, presentacion_kg=0.5, lote="LV142", estado="EN PROCESO")
    s.add(r)
    s.flush()
    return r


def test_ficha_de_granos_con_guiones(app, s, U):
    from app.services import calidad_v74 as c74
    rep = _parte(s)
    f = MultiDict({"cantidad_muestra_kg": "0.4", "lugar_muestra": "R1", "humedad": "", "grano_enfermo": "-",
                   "grano_infestado": "0", "grano_picado": "0.08", "grano_partido": "0,12", "grano_cascara": "-"})
    rec = c74.registrar_ficha_granos(U("asist.calidad"), rep, f)
    assert rec.datos["grano_enfermo"] is None and rec.datos["grano_partido"] == 0.12
    assert set(rec.datos["_no_aplica"]) == {"grano_enfermo", "grano_cascara"}
    todo = MultiDict({k: "-" for k, _ in c74.FICHA_GRANOS_COLS})  # todo «no aplica» también se guarda
    rec2 = c74.registrar_ficha_granos(U("asist.calidad"), rep, todo)
    assert len(rec2.datos["_no_aplica"]) == len(c74.FICHA_GRANOS_COLS)
    with pytest.raises(BusinessError, match="al menos un resultado"):
        c74.registrar_ficha_granos(U("asist.calidad"), rep, MultiDict({"humedad": ""}))


def test_pesos_merma_inspeccion_y_cantidades_con_guion(app, s, U):
    from app.services import calidad_v74 as c74
    from app.services.quality import fumigation_lines
    rep = _parte(s)
    r = c74.registrar_desde_form(U("asist.calidad"), rep, MultiDict({"peso1": "500", "peso2": "-", "peso3": "501", "peso4": "–",
                                                                "unidad": "g"}))
    assert r["pesos"] == [500.0, None, 501.0, None]
    assert c74._num("-") is None
    assert fumigation_lines(MultiDict({"fum_producto": "PT-901", "fum_lote": "LV142", "fum_cantidad": "-"}))[0]["cantidad"] is None
    with pytest.raises(BusinessError, match="indique la fecha de llegada y la cantidad"):
        c74.leer_ingresos(["2026-12-07"], ["-"])


def test_pantalla_ficha_de_granos_trae_el_boton_guion(app, s, U):
    from .test_web import login
    c = app.test_client()
    login(c, "asist.calidad")
    html = c.get("/").get_data(as_text=True)
    assert "/static/v142.js" in html
