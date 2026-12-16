"""V207 (16-dic-2026): los días que no se laboran se saltan hacia atrás al programar el picking.
V216: el límite de picking es 3 días hábiles antes del despacho si el pedido supera 3 t; si no, 2 (regla del usuario
que reemplaza al «1 día antes» de V207). El sábado cuenta como día hábil; el domingo no. Datos ficticios."""
from datetime import date, timedelta
from types import SimpleNamespace

from app.services.picking import _fecha_programada


def _lunes(desde):
    d = desde + timedelta(days=7)
    while d.weekday() != 0:
        d += timedelta(days=1)
    return d


def _ov(fecha, kg=0):
    prod = SimpleNamespace(um="KG", peso_kg=None, code="MP-FICT", descripcion="")
    linea = SimpleNamespace(activa=True, cantidad=kg, despachado=0, product=prod)
    return SimpleNamespace(fecha_compromiso=fecha, lines=[linea] if kg else [])


def test_pedido_chico_dos_habiles_antes_y_grande_tres(s):
    hoy = date(2027, 3, 1)  # lunes ficticio, lejos de feriados
    lunes = _lunes(hoy)
    # despacho del lunes, pedido chico: sábado (1) y viernes (2)
    assert _fecha_programada(_ov(lunes), hoy) == lunes - timedelta(days=3)
    # pedido de más de 3 t: sábado, viernes, jueves
    assert _fecha_programada(_ov(lunes, 3500), hoy) == lunes - timedelta(days=4)
    # despacho del miércoles, chico: lunes
    assert _fecha_programada(_ov(lunes + timedelta(days=2)), hoy) == lunes


def test_si_el_limite_ya_paso_se_pica_hoy_o_el_siguiente_habil(s):
    lunes = _lunes(date(2027, 3, 1))
    domingo = lunes - timedelta(days=1)
    # hoy es domingo y el límite ya pasó: el siguiente día hábil (el lunes)
    assert _fecha_programada(_ov(lunes), domingo) == lunes
    sabado = lunes - timedelta(days=2)
    assert _fecha_programada(_ov(lunes), sabado) == sabado
