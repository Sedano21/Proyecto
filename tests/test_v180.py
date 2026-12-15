"""V180 (15-dic-2026): en el picking conjunto, al tocar una OV de «OV incluidas» se ve y se pica solo lo de esa OV
(primero el total, luego por OV); la versión del pie muestra la hora del cambio en hora de Perú. Datos ficticios."""
import re

from app.services import picking as pk
from app.services import picking_cliente as pc

from .test_v64 import _cliente
from .test_v164 import _dos_ov


def test_tocar_una_ov_muestra_y_pica_solo_esa(app, s, U, new_order):
    o1, o2, ts = _dos_ov(s, U, new_order)
    c = _cliente(app, "aux.almacen2")
    base = f"/almacen/picking/cliente/{o1.customer_id}/{o1.fecha_compromiso.isoformat()}/{ts[0].warehouse_code}"
    html = c.get(base).get_data(as_text=True)
    assert f'{base}?ov={ts[1].id}#formato' in html and ">Total</b>" in html
    assert re.search(r'"pedido":\s*7', html)  # total de las 2 OV (4 + 3)
    html = c.get(f"{base}?ov={ts[1].id}").get_data(as_text=True)
    assert f"solo la <b>OV {o2.numero}</b>" in html and re.search(r'"pedido":\s*3', html)
    lote = pc.consolidado(ts)[0]["lote"]
    j = c.post(f"{base}/escaneo?ov={ts[1].id}", data={"accion": "sumar", "line_id": "PT-905", "lote": lote,
                                                       "unidades": "2"}).get_json()
    assert j["ok"] and j["picado"] == 2 and j["pedido"] == 3
    s.expire_all()
    assert o1.lines[0].preparado == 0 and o2.lines[0].preparado == 2  # solo a la OV elegida
    # en el total se reparte como siempre
    j = c.post(f"{base}/escaneo", data={"accion": "sumar", "line_id": "PT-905", "lote": lote, "unidades": "4"}).get_json()
    s.expire_all()
    assert j["picado"] == 6 and o1.lines[0].preparado == 4 and o2.lines[0].preparado == 2


def test_manual_por_ov_registra_solo_en_esa(app, s, U, new_order):
    from .test_web import csrf
    o1, o2, ts = _dos_ov(s, U, new_order)
    c = _cliente(app, "aux.almacen2")
    base = f"/almacen/picking/cliente/{o1.customer_id}/{o1.fecha_compromiso.isoformat()}/{ts[0].warehouse_code}"
    lote = pc.consolidado(ts)[0]["lote"]
    r = c.post(f"{base}?ov={ts[1].id}", data={"_csrf": csrf(c), "accion": "registrar", "producto": "PT-905", "lote": lote,
                                             "cantidad": "3"})
    assert r.status_code == 302 and f"ov={ts[1].id}" in r.headers["Location"]
    s.expire_all()
    assert o1.lines[0].preparado == 0 and o2.lines[0].preparado == 3


def test_version_en_hora_de_peru(monkeypatch):
    import subprocess
    import app as appmod

    class R:
        returncode, stdout = 0, "abc1234 1797355980\n"  # 15/12/2026 17:33 UTC
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: R())
    assert appmod._git_version() == " · abc1234 15/12 12:33"
