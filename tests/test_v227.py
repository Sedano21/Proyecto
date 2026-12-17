"""V227 (17-dic-2026): la carga de personal lee el encabezado aunque no esté en la primera fila, y la Jefatura de
Operaciones recibe los permisos de todas las áreas (salvo Sistemas y Gerencia). Datos ficticios."""
import os

from openpyxl import Workbook

from app import catalogs as C
from app.models import Worker
from app.services import attendance as asvc
from app.services.core import has_perm


def test_encabezado_en_la_segunda_fila(s, U, tmp_path):
    p = os.path.join(tmp_path, "lista.xlsx")
    wb = Workbook()
    ws = wb.active
    ws.append([None, None, None, None])
    ws.append(["NOMBRE", "DOCUMENTO", "PUESTO", "EXTERNO"])
    ws.append(["COLABORADOR FICTICIO UNO", 40000001, "AUXILIAR DE ALMACEN", "NO"])
    ws.append(["COLABORADOR FICTICIO DOS", "40000002", "JEFE DE ALMACEN ", "NO"])
    wb.save(p)
    jop = U("jefe.operaciones")
    asvc.elegir_area(jop, "Almacén")
    nuevos, act = asvc.import_workers(jop, p)
    s.commit()
    assert nuevos == 2 and act == 0
    w = s.query(Worker).filter_by(documento="40000001").one()
    assert w.nombre == "COLABORADOR FICTICIO UNO" and w.puesto == "AUXILIAR DE ALMACEN" and not w.externo


def test_jefe_operaciones_tiene_todas_las_areas(app, s, U):
    assert {"Calidad", "Comercial", "Mantenimiento", "Importaciones"} <= set(C.JOP_TODO_AREAS)
    assert "Sistemas" not in C.JOP_TODO_AREAS and "Gerencia" not in C.JOP_TODO_AREAS
    from app.seed import _jefe_operaciones_todo
    _jefe_operaciones_todo()
    s.commit()
    jop = U("jefe.operaciones")
    assert has_perm(jop, "importaciones.gestionar") or has_perm(jop, "importaciones.ver")
    assert has_perm(jop, "calidad.registrar")
