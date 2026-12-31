"""V254 (19-dic-2026): en el parte de producción, al editar se pueden cambiar la hora de inicio, la hora de fin y el
lote; al finalizar se elige «termina ahora» u otra hora de fin. Datos ficticios."""
from datetime import datetime, timedelta

import pytest

from app.services import parte
from app.services.core import BusinessError

from .test_v64 import _cliente
from .test_web import csrf


def _parte(U):
    r = parte.start(U("asist.produccion2"), {"linea": "TRUER", "product_code": "GR-901", "peso_entrada_kg": 1000,
                                             "velocidad_maquina": 900, "lote": "LMP-254"})
    r.inicio_ts = datetime.now().replace(second=0, microsecond=0) - timedelta(hours=3)
    r.hora_inicio = f"{r.inicio_ts:%H:%M}"
    return r


def test_finalizar_con_otra_hora_de_fin(s, U):
    r = _parte(U)
    s.commit()
    fin = r.inicio_ts + timedelta(hours=2)
    parte.finish(U("asist.produccion2"), r, {"operarios": 2, "granel_kg": 950, "desmedro_kg": 30,
                                             "fin_modo": "OTRA", "hora_fin": f"{fin:%H:%M}"})
    s.commit()
    assert r.hora_fin == f"{fin:%H:%M}" and r.fin_ts == fin and r.estado == "PENDIENTE"


def test_finalizar_ahora_y_hora_futura_no(s, U):
    r = _parte(U)
    s.commit()
    futura = datetime.now() + timedelta(hours=2)
    if futura.date() == r.inicio_ts.date():
        with pytest.raises(BusinessError, match="posterior a la hora actual"):
            parte.finish(U("asist.produccion2"), r, {"operarios": 2, "granel_kg": 950, "desmedro_kg": 30,
                                                     "fin_modo": "OTRA", "hora_fin": f"{futura:%H:%M}"})
        s.rollback()
        r = s.get(type(r), r.id)
    parte.finish(U("asist.produccion2"), r, {"operarios": 2, "granel_kg": 950, "desmedro_kg": 30, "fin_modo": "AHORA",
                                             "hora_fin": "01:00"})
    s.commit()
    assert abs((r.fin_ts - datetime.now()).total_seconds()) < 120  # la del cierre, aunque se haya escrito otra hora


def test_editar_horas_y_lote(app, s, U):
    r = _parte(U)
    s.commit()
    parte.finish(U("asist.produccion2"), r, {"operarios": 2, "granel_kg": 950, "desmedro_kg": 30})
    s.commit()
    horas_antes = r.horas
    ini = r.inicio_ts - timedelta(hours=1)
    c = _cliente(app, "asist.produccion")
    url = f"/produccion/parte/{r.id}"
    html = c.get(url).get_data(as_text=True)
    assert 'name="hora_inicio"' in html and 'name="lote"' in html and "¿A qué hora terminó?" not in html
    rv = c.post(url, data={"_csrf": csrf(c, url), "accion": "editar", "fecha": r.fecha.isoformat(), "cantidad": "1000",
                           "hora_inicio": f"{ini:%H:%M}", "hora_fin": r.hora_fin, "lote": "lmp-254b",
                           "motivo": "se corrigió la hora y el lote"})
    assert rv.status_code == 302
    s.expire_all()
    r = s.get(type(r), r.id)
    assert r.hora_inicio == f"{ini:%H:%M}" and r.lote == "LMP-254B"
    assert r.horas != horas_antes  # se recalculan las horas con el nuevo inicio


def test_en_proceso_no_se_pone_hora_de_fin_al_editar(s, U):
    r = _parte(U)
    s.commit()
    with pytest.raises(BusinessError, match="al finalizar"):
        parte.edit_program(U("asist.produccion"), r, None, None, "x", None, "10:00")


def test_v419_al_finalizar_se_corrige_la_hora_de_inicio(s, U):
    r = _parte(U)
    s.commit()
    nuevo = r.inicio_ts - timedelta(minutes=30)
    if nuevo.date() != r.fecha:
        pytest.skip("cruza la medianoche")
    parte.finish(U("asist.produccion2"), r, {"operarios": 2, "granel_kg": 950, "desmedro_kg": 30, "fin_modo": "AHORA",
                                             "hora_inicio": f"{nuevo:%H:%M}"})
    s.commit()
    assert r.hora_inicio == f"{nuevo:%H:%M}" and r.inicio_ts == nuevo
    from app.models import AuditLog
    assert s.query(AuditLog).filter_by(accion="PARTE_HORA_INICIO_CORREGIDA", entidad_id=str(r.id)).count() == 1
    if (datetime.now() + timedelta(hours=1)).date() != datetime.now().date():
        return
    r2 = _parte(U)
    s.commit()
    with pytest.raises(BusinessError):
        parte.finish(U("asist.produccion2"), r2, {"operarios": 2, "granel_kg": 950, "fin_modo": "AHORA",
                                                  "hora_inicio": f"{datetime.now() + timedelta(hours=1):%H:%M}"})


def test_revision_inicio_de_turno_de_noche_al_finalizar(s, U):
    r = _parte(U)
    ahora = datetime.now().replace(second=0, microsecond=0)
    r.inicio_ts = ahora - timedelta(minutes=20)  # se abrió hace 20 min…
    r.hora_inicio = f"{r.inicio_ts:%H:%M}"
    s.commit()
    real = r.inicio_ts - timedelta(minutes=30)  # …pero empezó 30 min antes (puede ser el día anterior)
    parte.finish(U("asist.produccion2"), r, {"operarios": 2, "granel_kg": 400, "desmedro_kg": 10, "fin_modo": "AHORA",
                                             "hora_inicio": f"{real:%H:%M}"})
    assert r.inicio_ts == real
