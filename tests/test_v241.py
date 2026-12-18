"""V241 (18-dic-2026): rol «Asistente de Producción – Selección Manual» y su parte como la hoja «SEL. MANUAL» (los
cálculos automáticos de la hoja). Datos ficticios."""
from datetime import date

import pytest

from app.models import ProductionReport
from app.services import sel_manual as sm
from app.services.core import BusinessError, has_perm

from .test_v64 import _cliente
from .test_web import csrf


def test_calculos_como_la_hoja():
    # fila de la hoja: 4 sacos de 40 kg, 7:00–16:30 con 1 h de refrigerio, 7.9 kg de desmedro
    c = sm.calcular(40, [{"nombre": "A", "inicio": "07:00", "fin": "16:30", "refrigerio_min": 60, "sacos": 4,
                          "desmedro_kg": 7.9},
                         {"nombre": "B", "inicio": "07:00", "fin": "16:30", "refrigerio_min": 60, "sacos": 5,
                          "saldo_kg": 12, "desmedro_kg": 2.1},
                         {"nombre": "ZARANDA", "inicio": "22:00", "fin": "01:00"}])  # pasa la medianoche
    assert c["total_sacos"] == 9 and c["total_horas"] == 8.5 + 8.5 + 3
    assert c["total_mp_kg"] == 9 * 40 + 12 - 10  # sacos × peso + saldo − desmedro
    assert c["total_desmedro_kg"] == 10 and c["total_kg"] == 372
    assert c["rend_pct"] == round(100 * 362 / 372, 2) and c["desm_pct"] == round(100 * 10 / 372, 2)
    assert c["ratio_kg_hora"] == round(362 / 20, 2)


def test_rol_solo_lo_pedido(s, U):
    u = U("asist.selmanual")
    for p in ("stock.ver", "movimiento.solicitar", "produccion.sel_manual", "alertas.ver"):
        assert has_perm(u, p), p
    for p in ("produccion.ver", "produccion.registrar", "produccion.liquidar", "ov.ver"):
        assert not has_perm(u, p), p
    from app.services.parte import lines_for
    assert lines_for(u) == ["SEL_MANUAL"]


def test_pantallas_del_rol(app, s, U):
    c = _cliente(app, "asist.selmanual")
    for url in ("/produccion/seleccion-manual", "/almacen/stock", "/almacen/lotes"):
        r = c.get(url)
        assert r.status_code == 200, url
    html = c.get("/").get_data(as_text=True)
    assert "Selección manual (registrar)" in html and "Movimientos punto a punto" in html
    assert "Rotación y stock de seguridad" in html and "Producto fumigado almacenado" in html
    assert c.get("/produccion/plan-automatico").status_code in (302, 403)


def test_registrar_y_completar_el_parte(app, s, U):
    c = _cliente(app, "asist.selmanual")
    url = "/produccion/seleccion-manual"
    hoy = date.today().isoformat()
    datos = {"_csrf": csrf(c, url), "fecha": hoy, "turno": "TURNO 1", "producto": "MP-901", "calidad": "SUPERIOR",
             "lote": "L-SM1", "peso_saco": "50", "of": "123", "estado": "EN PROCESO",
             "nombre": ["ANA", "ZARANDA", ""], "inicio": ["08:00", "07:00", ""], "fin": ["", "09:00", ""],
             "refrigerio_min": ["0", "0", "0"], "sacos": ["3", "", ""], "saldo_kg": ["", "", ""],
             "desmedro_kg": ["1", "2", ""]}
    r = c.post(url, data=datos)
    assert r.status_code == 302
    rep = s.query(ProductionReport).filter_by(linea="SEL_MANUAL", lote="L-SM1").one()
    assert rep.mp_kg == 150 - 3 and rep.desmedro_kg == 3 and rep.estado == "EN PROCESO"
    assert rep.indicadores["calidad"] == "SUPERIOR" and len(rep.colaboradores) == 2 and rep.operarios == 1
    # al terminar completa la hora de salida y lo marca terminado
    datos.update({"_csrf": csrf(c, f"{url}/{rep.id}"), "fin": ["16:00", "09:00", ""], "estado": "PENDIENTE"})
    assert c.post(f"{url}/{rep.id}", data=datos).status_code == 302
    s.expire_all()
    rep = s.get(ProductionReport, rep.id)
    assert rep.estado == "PENDIENTE" and rep.horas == 10 and rep.motivo_estado == "liquidar"
    html = c.get(f"{url}/{rep.id}").get_data(as_text=True)
    assert "L-SM1" in html and "Ya terminó la selección" in html and "TOTAL MP - KG" in html and "T. HORAS X COLA." in html


def test_errores_claros_y_se_queda_lo_escrito(app, s, U):
    c = _cliente(app, "asist.selmanual")
    url = "/produccion/seleccion-manual"
    r = c.post(url, data={"_csrf": csrf(c, url), "fecha": date.today().isoformat(), "turno": "TURNO 1",
                          "producto": "MP-901", "calidad": "", "peso_saco": "50", "lote": "L-QUEDA",
                          "nombre": ["ANA"], "inicio": ["08:00"], "fin": [""], "refrigerio_min": ["0"], "sacos": ["1"],
                          "saldo_kg": [""], "desmedro_kg": [""]})
    html = r.get_data(as_text=True)
    assert r.status_code == 200 and "Elija la calidad" in html and "L-QUEDA" in html
    with pytest.raises(BusinessError, match="al menos una selectora"):
        sm.guardar(U("asist.selmanual"), {"fecha": date.today(), "turno": "TURNO 1", "producto": "MP-901",
                                          "calidad": "EXTRA", "peso_saco": 50}, [])
    with pytest.raises(BusinessError):
        sm.guardar(U("vendedor1"), {}, [])


def test_selectoras_salen_de_la_asistencia(app, s, U):
    from app.models import Attendance, Worker
    hoy = date.today()
    ws = [Worker(nombre="SELECTORA UNO", area="Producción", linea="SELECCIÓN MANUAL"),
          Worker(nombre="SELECTORA DOS", area="Producción", linea="", sublinea="Seleccion"),
          Worker(nombre="SELECTORA FALTA", area="Producción", linea="SEL_MANUAL"),
          Worker(nombre="MAQUINISTA R1", area="Producción", linea="R1"),
          Worker(nombre="AUX ALMACEN", area="Logística", linea="SELECCION")]
    s.add_all(ws)
    s.flush()
    s.add(Attendance(worker_id=ws[0].id, fecha=hoy, estado="ASISTENCIA"))
    s.add(Attendance(worker_id=ws[2].id, fecha=hoy, estado="FALTA"))
    s.commit()
    nombres = sm.nombres(hoy)
    assert nombres[0] == "SELECTORA UNO"  # vino hoy: primero
    assert "SELECTORA DOS" in nombres and "SELECTORA FALTA" not in nombres
    assert "MAQUINISTA R1" not in nombres and "AUX ALMACEN" not in nombres
    assert nombres[-2:] == ["ZARANDA", "EXTERNO"]
    html = _cliente(app, "asist.selmanual").get("/produccion/seleccion-manual").get_data(as_text=True)
    assert 'value="SELECTORA UNO"' in html and "MAQUINISTA R1" not in html and 'name="of"' not in html
