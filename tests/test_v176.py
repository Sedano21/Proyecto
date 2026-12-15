"""V176 (15-dic-2026): partes de producción: registrar paradas de máquina después del cierre, ajustar la duración real
(inicio o fin marcados tarde), la hora corregida mueve también la marca del sistema, las personas asignadas al iniciar
vienen cargadas al terminar y los lotes se corrigen aunque el parte esté cerrado o liquidado. Datos ficticios."""
from datetime import date, datetime, timedelta

import pytest

from app.models import ProductionReport
from app.services import parte as pt
from app.services.core import BusinessError

from .test_v64 import _cliente


def _cerrado(s, estado="PENDIENTE"):
    ini = datetime.combine(date.today() - timedelta(days=1), datetime.min.time()).replace(hour=8)
    r = ProductionReport(linea="R1", tipo="ENVASADO", fecha=ini.date(), product_code="PT-901", peso_entrada_kg=500,
                         granel_kg=480, estado=estado, hora_inicio="08:00", hora_fin="12:00", operarios=2,
                         inicio_ts=ini, fin_ts=ini + timedelta(hours=4), presentacion_kg=0.5, unidades=900)
    s.add(r)
    s.commit()
    return r, ini


def test_parada_despues_del_cierre_y_reglas(s, U):
    r, ini = _cerrado(s)
    causa = pt.causes(r.tipo)[0]
    pt.agregar_parada(U("jefe.produccion"), r, causa, ini + timedelta(hours=1), ini + timedelta(hours=1, minutes=30),
                      "", "no se marcó a tiempo")
    s.commit()
    assert len(r.pausas) == 1 and r.pausas[0]["registrada_despues"] and r.correcciones
    with pytest.raises(BusinessError, match="Se cruza"):
        pt.agregar_parada(U("jefe.produccion"), r, causa, ini + timedelta(hours=1, minutes=10),
                          ini + timedelta(hours=1, minutes=40), "", "x")
    with pytest.raises(BusinessError, match="dentro del horario"):
        pt.agregar_parada(U("jefe.produccion"), r, causa, ini + timedelta(hours=5), ini + timedelta(hours=6), "", "x")
    pt.quitar_parada(U("jefe.produccion"), r, 0, "estaba repetida")
    assert r.pausas == []


def test_ajustar_duracion_y_hora_corregida(s, U):
    r, ini = _cerrado(s)
    pt.ajustar_duracion(U("jefe.produccion"), r, ini - timedelta(minutes=30), ini + timedelta(hours=4), "se inició tarde")
    assert r.hora_inicio == "07:30" and r.inicio_ts == ini - timedelta(minutes=30)
    pt.corregir(U("jefe.produccion"), r, {"hora_inicio": "07:45"}, "ajuste fino")
    assert r.inicio_ts.strftime("%H:%M") == "07:45"  # la corrección de hora también mueve la marca del sistema
    with pytest.raises(BusinessError, match="posterior"):
        pt.ajustar_duracion(U("jefe.produccion"), r, ini + timedelta(hours=5), ini + timedelta(hours=4), "x")


def test_lotes_se_corrigen_con_el_parte_liquidado(s, U):
    r, ini = _cerrado(s, estado="LIQUIDADO")
    pt.corregir(U("jefe.produccion"), r, {"lote": "LMP176", "lote_pt": "LPT176"}, "lote mal escrito")
    assert r.lote == "LMP176" and r.lote_pt == "LPT176"
    with pytest.raises(BusinessError, match="solo se corrigen los lotes"):
        pt.corregir(U("jefe.produccion"), r, {"operarios": "5"}, "x")


def test_pantalla_del_parte(app, s, U):
    r, ini = _cerrado(s)
    r.colaboradores = [{"worker_id": 1, "nombre": "COLABORADOR DEMO", "inicio": "08:00", "fin": "", "refrigerio_min": "",
                        "kg": ""}]
    s.commit()
    html = _cliente(app, "jefe.produccion").get(f"/produccion/parte/{r.id}").get_data(as_text=True)
    assert 'value="parada_posterior"' in html and 'value="ajustar_duracion"' in html
