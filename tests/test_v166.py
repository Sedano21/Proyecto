"""V166 (14-dic-2026): personal por área. Cada área ve y registra solo su personal; Calidad ve Producción, Almacén y
Distribución (y registra solo el suyo) y en su registro de higiene lista a quienes asistieron ese día (agrega o quita
solo para ese día); la Jefatura de Operaciones ve todo y registra el personal de cualquier área. Datos ficticios."""
from datetime import date

import pytest

from app.models import Attendance, Worker
from app.services import attendance as asvc
from app.services import quality_mgmt as qm
from app.services.core import BusinessError

from .test_v64 import _cliente


def _personal(s):
    ws = {a: Worker(nombre=f"COLABORADOR {a.upper()} DEMO", area=a, activo=True)
          for a in ("Producción", "Almacén", "Distribución", "Calidad")}
    s.add_all(ws.values())
    s.commit()
    return ws


def test_cada_area_ve_lo_suyo_y_calidad_ve_las_tres(app, s, U):
    ws = _personal(s)
    ver = lambda u: {w.area for w in asvc.workers_of(U(u), ver=True)}  # noqa: E731
    assert "Producción" not in ver("coord.almacen")
    assert {"Producción", "Almacén", "Distribución", "Calidad"} <= ver("jefe.calidad")
    assert {"Producción", "Almacén", "Distribución"} <= ver("superv.calidad")
    # Calidad registra solo su propio personal
    asvc.register_day(U("jefe.calidad"), date.today(), {str(ws["Producción"].id): "ASISTENCIA",
                                                        str(ws["Calidad"].id): "ASISTENCIA"})
    s.commit()
    marcadas = {a.worker_id for a in s.query(Attendance).filter_by(fecha=date.today())}
    assert ws["Calidad"].id in marcadas and ws["Producción"].id not in marcadas
    html = _cliente(app, "jefe.calidad").get("/produccion/asistencia").get_data(as_text=True)
    assert "disabled" in html.split(f'name="estado_{ws["Producción"].id}"')[1][:80]  # lo ve, no lo registra
    assert "disabled" not in html.split(f'name="estado_{ws["Calidad"].id}"')[1][:60]


def test_jefatura_de_operaciones_registra_en_cualquier_area(app, s, U):
    ws = _personal(s)
    jo = U("jefe.operaciones")
    for area in ("Almacén", "Distribución", "Producción"):
        asvc.elegir_area(jo, area)
        asvc.register_day(jo, date.today(), {str(ws[area].id): "ASISTENCIA"})
    asvc.elegir_area(jo, "Almacén")
    w = asvc.save_worker(jo, {"nombre": "NUEVO ALMACEN DEMO", "puesto": "Auxiliar"})
    s.commit()
    assert w.area == "Almacén"
    assert {a.worker_id for a in s.query(Attendance).filter_by(fecha=date.today())} >= {ws[a].id for a in ("Almacén", "Distribución", "Producción")}
    html = _cliente(app, "jefe.operaciones").get("/produccion/asistencia?area=Distribución").get_data(as_text=True)
    assert 'name="area"' in html and "registra: Distribución" in html
    assert asvc.elegir_area(U("coord.almacen"), "Producción") == "Almacén"  # sin autoridad sobre todas, no cambia de área


def test_higiene_de_calidad_con_el_personal_que_asistio(app, s, U):
    ws = _personal(s)
    hoy = date.today()
    s.add_all([Attendance(worker_id=ws["Producción"].id, fecha=hoy, estado="ASISTENCIA"),
               Attendance(worker_id=ws["Almacén"].id, fecha=hoy, estado="FALTA INJUSTIFICADA")])
    s.commit()
    d = qm.personal_del_dia(hoy)
    nombres = {p["nombre"] for p in d["personas"]}
    assert ws["Producción"].nombre in nombres and ws["Almacén"].nombre not in nombres  # faltó
    assert ws["Distribución"].nombre in nombres and "Distribución" in d["areas_sin_asistencia"]  # aún sin registrar
    assert ws["Calidad"].nombre not in nombres
    html = _cliente(app, "asist.calidad").get("/calidad/higiene-personal").get_data(as_text=True)
    assert "que asistió" in html and 'list="hp-todos"' in html
