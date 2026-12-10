"""V155 (10-dic-2026): el escaneo va dentro del paso 2 del picking (ESCANEADO / MANUAL sin cambiar de pantalla) y el
celular lee LOTE, FP y FV del sticker; el escaneo conoce la FP, la FV y la condición de cada lote. Datos ficticios."""
import json
import re

from .test_v116 import _tarea
from .test_v64 import _cliente


def test_escaneo_dentro_del_paso_2(app, s, U, new_order):
    from datetime import datetime
    o, t = _tarea(s, U, new_order)
    t.estado, t.inicio_ts = "EN_PROCESO", datetime.now()  # el paso 2 aparece con el picking iniciado
    s.commit()
    html = _cliente(app, "lider.almacen").get(f"/almacen/picking/{t.id}?modo=escaneo").get_data(as_text=True)
    paso2 = html[html.index('id="formato"'):]
    assert 'data-modo="escaneo"' in paso2 and 'data-modo="manual"' in paso2
    assert 'data-modo-panel="escaneo"' in paso2 and "Leer LOTE, FP y FV del sticker" in paso2
    assert html.count('class="seg esc-modo') == 1  # ya no está arriba, solo dentro del paso 2
    datos = json.loads(re.search(r'<script id="esc-datos" type="application/json">(.*?)</script>', html, re.S).group(1))
    assert datos and all("lotes_info" in x for x in datos)
    reservado = next(iter(datos[0]["lotes_info"].values()))
    assert set(reservado) >= {"fp", "fv", "estado", "motivo"}
