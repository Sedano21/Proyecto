"""V123 (04-dic-2026):
- En celular las tablas con altura máxima (escrita en la plantilla) ya no se encima sobre lo que sigue (Stock, Calidad…).
- Programación: la OV que aún no está en el módulo (no llegó de SAP) o no se puede programar va como carga sin OV con su
  n.° y su motivo, visible en las rutas, y se vincula sola a la ruta cuando llega. Solo datos ficticios."""
from datetime import datetime

from openpyxl import Workbook

from .test_v64 import _cliente
from .test_v105 import _manana


def test_css_no_deja_tablas_encimadas_en_celular(app):
    css = open(app.static_folder + "/style.css", encoding="utf-8").read()
    bloque = css[css.index("/* V123"):]
    assert ".tbl[style]" in bloque and "max-height:none!important" in bloque and ".card-head{flex-wrap:wrap}" in bloque


def _subir(s, U, tmp_path, man, filas):
    from app.services import rutas_excel as rx
    wb = Workbook()
    ws = wb.active
    ws.title = "Programacion"
    ws.append(["Fecha despacho", "OV", "Cliente (referencia)", "Peso kg (referencia)", "Placa", "Chofer", "N° viaje"])
    for f in filas:
        ws.append([datetime(man.year, man.month, man.day)] + f)
    p = tmp_path / "prog.xlsx"
    wb.save(p)
    out = rx.procesar(U("coord.distribucion"), str(p), aplicar=True)
    s.commit()
    return out


def test_ov_que_no_llego_queda_en_espera_y_se_vincula_sola(app, s, U, new_order, tmp_path):
    from app.models import Route
    from app.services import rutas_excel as rx
    man = _manana()
    o1 = new_order([("PT-901", 2)])
    o1.fecha_compromiso = man
    s.commit()
    out = _subir(s, U, tmp_path, man, [[o1.numero, "Cliente Demo", 20, "DEM-4T5", "Chofer 1", "1ER VIAJE"],
                                       ["9123401", "Cliente Demo Dos", 15, "DEM-4T5", "Chofer 1", "1ER VIAJE"],
                                       ["9123401", "Cliente Demo Dos", 5, "DEM-4T5", "Chofer 1", "1ER VIAJE"]])
    rid = out["rutas"][0]["id"]
    r = s.get(Route, rid)
    pend = [x for x in r.carga_libre if x.get("ov_num") == "9123401"]
    assert pend and pend[0]["motivo"] == rx.MOTIVO_NO_LLEGO
    html = _cliente(app, "coord.distribucion").get(f"/distribucion/?fecha={man.isoformat()}").get_data(as_text=True)
    assert "OV de la programación en espera" in html and "OV 9123401 en espera" in html
    assert rx.vincular_ov_pendientes() == 0  # aún no llega
    o2 = new_order([("PT-901", 3)], ruc="20000000002")
    o2.numero, o2.fecha_compromiso = "9123401", man  # llegó de SAP
    s.commit()
    assert rx.vincular_ov_pendientes() == 1
    s.commit()
    r = s.get(Route, rid)
    assert {st.order.numero for st in r.stops} == {o1.numero, "9123401"}
    assert not [x for x in r.carga_libre if x.get("ov_num")]  # la fila repetida (otro producto) no queda suelta
    assert any(c["campo"].startswith("OV vinculada sola") for c in r.cambios)
    assert rx.vincular_ov_pendientes() == 0


def test_ov_que_no_se_puede_programar_guarda_su_motivo(app, s, U, new_order, tmp_path):
    from app.models import Route
    man = _manana()
    o = new_order([("PT-901", 2)])
    o.fecha_compromiso, o.estado = man, "BLOQUEADA"
    s.commit()
    out = _subir(s, U, tmp_path, man, [[o.numero, "Cliente Demo", 20, "DEM-4T5", "Chofer 1", ""]])
    r = s.get(Route, out["rutas"][0]["id"])
    x = next(x for x in r.carga_libre if x.get("ov_num") == o.numero)
    assert "bloqueada" in x["motivo"].lower()
