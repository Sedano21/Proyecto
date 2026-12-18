"""V251 (18-dic-2026): lo que registra la encargada de selección manual lo ven el Jefe y el Asistente de Producción
(Producción → Selección manual, con filtro de fechas), se descarga en Excel como la hoja «SEL. MANUAL» y les llega
una alerta al registrar y al terminar. Datos ficticios."""
import io
from datetime import date

from openpyxl import load_workbook

from app.models import Alert
from app.services import sel_manual as sm

from .test_v64 import _cliente


def _parte(U, estado="EN PROCESO"):
    return sm.guardar(U("asist.selmanual"), {"fecha": date.today(), "turno": "TURNO 1", "producto": "MP-901",
                                             "calidad": "SUPERIOR", "lote": "L-SM251", "peso_saco": 50,
                                             "estado": estado},
                      [{"nombre": "ANA", "inicio": "07:00", "fin": "16:30", "refrigerio_min": 60, "sacos": 5,
                        "saldo_kg": 12, "desmedro_kg": 2.5},
                       {"nombre": "ZARANDA", "inicio": "07:00", "fin": "09:45", "desmedro_kg": 1.45}])


def test_alertas_al_registrar_y_al_terminar(s, U):
    rep = _parte(U)
    s.commit()
    a = s.query(Alert).filter_by(type_code="SEL_MANUAL_REGISTRADA").one()
    assert "JEFE_PRODUCCION" in a.roles and "ASIST_PRODUCCION" in a.roles and "L-SM251" in a.titulo
    assert not s.query(Alert).filter_by(type_code="SEL_MANUAL_TERMINADA").all()
    sm.guardar(U("asist.selmanual"), {"fecha": date.today(), "turno": "TURNO 1", "producto": "MP-901",
                                      "calidad": "SUPERIOR", "lote": "L-SM251", "peso_saco": 50, "estado": "PENDIENTE"},
               rep.colaboradores, rep)
    s.commit()
    t = s.query(Alert).filter_by(type_code="SEL_MANUAL_TERMINADA").one()
    assert "liquidar" in t.titulo.lower()
    assert len(s.query(Alert).filter_by(type_code="SEL_MANUAL_REGISTRADA").all()) == 1  # no se repite al corregir


def test_jefe_y_asistente_ven_y_descargan_excel(app, s, U):
    _parte(U)
    s.commit()
    for u in ("jefe.produccion", "asist.produccion", "asist.selmanual"):
        c = _cliente(app, u)
        html = c.get("/produccion/seleccion-manual").get_data(as_text=True)
        assert "L-SM251" in html and "Descargar Excel" in html, u
        x = c.get(f"/produccion/seleccion-manual?formato=xlsx&desde={date.today().isoformat()}")
        ws = load_workbook(io.BytesIO(x.data))["SEL. MANUAL"]
        assert ws["A2"].value == "FECHA" and ws["T2"].value == "TOTAL  MP - KG"
        assert ws["H3"].value == "L-SM251" and ws["J3"].value == "ANA" and ws["J4"].value == "ZARANDA"
        assert ws["T3"].value == 5 * 50 + 12 - 3.95 and ws["H4"].value is None  # el bloque: datos en su 1.ª fila
