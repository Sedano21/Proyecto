"""V112 (03-dic-2026): «sigue saliendo error: permite subir la ruta y solo alerta los errores, no bloquees la carga».
Lo que impedía crear una ruta de la programación subida pasa a ser un aviso y la ruta se crea igual. Datos ficticios."""
from datetime import datetime

from openpyxl import Workbook


def _plantilla(path, man, filas):
    wb = Workbook()
    ws = wb.active
    ws.title = "Programacion"
    ws.append(["Fecha despacho", "Ruta", "OV", "Placa", "Chofer"])
    for ruta, ov, placa, chofer in filas:
        ws.append([datetime(man.year, man.month, man.day), ruta, ov, placa, chofer])
    wb.save(path)
    return str(path)


def test_el_excel_reemplaza_cualquier_ruta_programada(app, s, U, new_order, tmp_path):
    """«El Excel reemplaza cualquier ruta anterior programada»: también la confirmada (aún no salida)."""
    from app.models import Route
    from app.services import distribution as dist
    from app.services import rutas_excel as rx
    from .test_v105 import _manana
    man = _manana()
    o1, o2 = new_order([("PT-901", 2)]), new_order([("PT-901", 3)])
    o1.fecha_compromiso = o2.fecha_compromiso = man
    s.commit()
    res = rx.procesar(U("coord.distribucion"), _plantilla(tmp_path / "a.xlsx", man, [("A", o1.numero, "DEM-4T5", "Chofer 1")]),
                      aplicar=True)
    s.commit()
    previa = s.get(Route, res["creadas"][0])
    dist.confirm_route(previa, U("coord.distribucion"))
    s.commit()
    assert previa.estado == "CONFIRMADA"
    p = _plantilla(tmp_path / "b.xlsx", man, [("B", o1.numero, "DEM-4T5", "Chofer 1"), ("B", o2.numero, "", "")])
    res = rx.procesar(U("coord.distribucion"), p, aplicar=True)
    s.commit()
    assert not res["errores"] and res["con_error"] == 0 and res["ok"] == 1, res
    nueva = s.get(Route, res["creadas"][0])
    assert s.get(Route, previa.id).estado == "ANULADA"  # la confirmada se reemplazó
    assert sorted(st.order_id for st in nueva.stops) == sorted([o1.id, o2.id]) and nueva.vehicle.placa == "DEM-4T5"


def test_ov_de_una_ruta_que_ya_salio_no_bloquea(app, s, U, new_order, tmp_path):
    """Una ruta que ya salió no se toca: su OV va como entrega sin OV en la ruta subida, con aviso, y la ruta se crea."""
    from app.models import Route
    from app.services import rutas_excel as rx
    from .test_v105 import _manana
    man = _manana()
    o1, o2 = new_order([("PT-901", 2)]), new_order([("PT-901", 3)])
    o1.fecha_compromiso = o2.fecha_compromiso = man
    s.commit()
    res = rx.procesar(U("coord.distribucion"), _plantilla(tmp_path / "a.xlsx", man, [("A", o1.numero, "DEM-4T5", "Chofer 1")]),
                      aplicar=True)
    s.commit()
    previa = s.get(Route, res["creadas"][0])
    previa.estado = "EN_RUTA"  # ya salió
    s.commit()
    p = _plantilla(tmp_path / "b.xlsx", man, [("B", o1.numero, "DEM-4T5", "Chofer 1"), ("B", o2.numero, "", "")])
    res = rx.procesar(U("coord.distribucion"), p, aplicar=False)
    assert not res["errores"] and res["con_error"] == 0 and res["ok"] == 1, res
    r = res["rutas"][0]
    av = " ".join(r["avisos"])
    assert "ya está en otra ruta activa" in av and "va como entrega sin OV" in av
    assert "La ruta se carga sin unidad" in av and "sin chofer" in av  # la unidad y el chofer siguen en esa ruta
    assert r["ov"] == [o2.numero] and any(o1.numero in x for x in r["libre"])
    res = rx.procesar(U("coord.distribucion"), p, aplicar=True)
    s.commit()
    nueva = s.get(Route, res["creadas"][0])
    assert nueva.vehicle is None and [st.order_id for st in nueva.stops] == [o2.id]
    assert s.get(Route, previa.id).estado == "EN_RUTA"


def test_auxiliar_ausente_no_bloquea(app, s, U, new_order, tmp_path):
    from app.services import ausencias
    from app.services import rutas_excel as rx
    from .test_v105 import _manana
    man = _manana()
    o1 = new_order([("PT-901", 2)])
    o1.fecha_compromiso = man
    s.commit()
    aux = U("aux.despacho")
    from app.models import Absence
    s.add(Absence(persona_tipo="USER", persona_id=aux.id, tipo="VACACIONES", desde=man, hasta=man, motivo="demo"))
    s.commit()
    assert ausencias.ausencia_de("USER", aux.id, man)
    wb = Workbook()
    ws = wb.active
    ws.title = "Programacion"
    ws.append(["Fecha despacho", "Ruta", "OV", "Placa", "Chofer", "Auxiliar 1"])
    ws.append([datetime(man.year, man.month, man.day), "A", o1.numero, "DEM-4T5", "Chofer 1", aux.nombre])
    p = tmp_path / "c.xlsx"
    wb.save(p)
    res = rx.procesar(U("coord.distribucion"), str(p), aplicar=False)
    assert not res["errores"] and res["ok"] == 1, res
    assert any("sin ese auxiliar" in a for a in res["rutas"][0]["avisos"])
