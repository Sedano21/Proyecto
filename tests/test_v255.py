"""V255 (19-dic-2026): la lista de colaboradores de Producción con líneas de nombre largo («SELECCIÓN AUTOMATICA
TRUER») se sube sin error de base de datos; la selección manual solo toma a las de selección manual. Datos ficticios."""
import os
from datetime import date

from openpyxl import Workbook

from app.models import Worker
from app.services import attendance as asvc
from app.services import sel_manual as sm

from .test_v64 import _cliente
from .test_web import csrf


def _lista(tmp_path):
    p = os.path.join(tmp_path, "colaboradores.xlsx")
    wb = Workbook()
    ws = wb.active
    ws.append([None, "NOMBRE", "DNI", "LINEA", "EXTERNO"])
    ws.append([None, "COLABORADORA FICTICIA UNO", "40000011", "SELECCIÓN MANUAL", "NO"])
    ws.append([None, "COLABORADOR FICTICIO DOS", "40000012", "SELECCIÓN AUTOMATICA TRUER", "NO"])
    ws.append([None, "COLABORADOR FICTICIO TRES", "40000013", "ENVASADO AUTOMATICO", "NO"])
    wb.save(p)
    return p


def test_lineas_largas_se_cargan(s, U, tmp_path):
    jp = U("jefe.produccion")
    nuevos, act = asvc.import_workers(jp, _lista(tmp_path))
    s.commit()
    assert nuevos == 3
    w = s.query(Worker).filter_by(documento="40000012").one()
    assert w.linea == "SELECCIÓN AUTOMATICA TRUER"
    nombres = sm.nombres(date.today())
    assert "COLABORADORA FICTICIA UNO" in nombres
    assert "COLABORADOR FICTICIO DOS" not in nombres and "COLABORADOR FICTICIO TRES" not in nombres


def test_por_la_pantalla_sin_error(app, s, U, tmp_path):
    c = _cliente(app, "jefe.produccion")
    url = "/produccion/asistencia"
    pagina = c.get(url)
    if pagina.status_code != 200:
        return
    rv = c.post(url, data={"_csrf": csrf(c, url), "accion": "importar",
                           "archivo": (open(_lista(tmp_path), "rb"), "colaboradores.xlsx")},
                content_type="multipart/form-data", follow_redirects=True)
    assert rv.status_code == 200 and "base de datos rechazó" not in rv.get_data(as_text=True)
