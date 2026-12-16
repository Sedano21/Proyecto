"""V207 (16-dic-2026): «los despachos para el lunes deben picarse el sábado». Datos ficticios."""
from datetime import date, timedelta
from types import SimpleNamespace

from app.services.picking import _fecha_programada


def _lunes(desde):
    d = desde + timedelta(days=7)
    while d.weekday() != 0:
        d += timedelta(days=1)
    return d


def test_despacho_del_lunes_se_pica_el_sabado(s):
    hoy = date(2027, 3, 1)  # lunes ficticio, lejos de feriados
    lunes = _lunes(hoy)
    assert _fecha_programada(SimpleNamespace(fecha_compromiso=lunes), hoy) == lunes - timedelta(days=2)
    # un despacho del martes se sigue picando el lunes
    martes = lunes + timedelta(days=1)
    assert _fecha_programada(SimpleNamespace(fecha_compromiso=martes), hoy) == lunes


def test_si_el_sabado_ya_paso_se_pica_hoy_o_el_siguiente_habil(s):
    lunes = _lunes(date(2027, 3, 1))
    domingo = lunes - timedelta(days=1)
    # hoy es domingo: no hay día hábil antes; se pasa al siguiente hábil (el lunes del despacho)
    assert _fecha_programada(SimpleNamespace(fecha_compromiso=lunes), domingo) == lunes
